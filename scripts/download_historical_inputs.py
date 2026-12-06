"""Download public source snapshots for the ERCOT course case study.

Standard library only. Run from any directory. Does not fit or solve a model.
EIA's public DEMO_KEY is suitable for a small access check, subject to limits.
Set EIA_API_KEY locally if a larger refresh is rate-limited. Keys are not saved.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1] / "data"
RAW = ROOT / "raw"
SITES = {"wind_west_texas": (32.45, -100.0),
         "solar_central_texas": (30.2672, -97.7431)}


def get_json(base, params):
    url = base + "?" + urllib.parse.urlencode(params)
    # Explicit system CA bundle fixes Python installations without bundled roots.
    context = ssl.create_default_context(
        cafile="/etc/ssl/cert.pem" if Path("/etc/ssl/cert.pem").exists() else None)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, context=context, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"Source HTTP error {exc.code}") from None
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("Source request did not complete")


def weather(year, site):
    path = RAW / f"weather_{site}_{year}.json"
    if not path.exists():
        lat, lon = SITES[site]
        data = get_json("https://archive-api.open-meteo.com/v1/archive", {
            "latitude": lat, "longitude": lon,
            "start_date": f"{year}-01-01", "end_date": f"{year}-12-31",
            "hourly": "temperature_2m,wind_speed_10m,wind_speed_100m,shortwave_radiation,direct_normal_irradiance,diffuse_radiation",
            "models": "era5", "timezone": "UTC", "wind_speed_unit": "ms"})
        path.write_text(json.dumps(data))
    data = json.loads(path.read_text())
    hours = data["hourly"]["time"]
    expected = 8784 if year % 4 == 0 else 8760
    assert len(hours) == expected and len(set(hours)) == expected
    assert all(len(values) == expected for values in data["hourly"].values())
    assert all(value is not None for key, values in data["hourly"].items()
               if key != "time" for value in values)
    return {"file": path.name, "source": "Open-Meteo ERA5", "year": year,
            "site": site, "hours": len(hours), "units": data["hourly_units"],
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def demand(year):
    path = RAW / f"eia_ERCO_demand_{year}.json"
    if not path.exists():
        rows, offset, total = [], 0, None
        while total is None or offset < total:
            data = get_json("https://api.eia.gov/v2/electricity/rto/region-data/data/", {
                "api_key": os.environ.get("EIA_API_KEY", "DEMO_KEY"),
                "frequency": "hourly", "data[0]": "value",
                "facets[respondent][]": "ERCO", "facets[type][]": "D",
                "start": f"{year}-01-01T00", "end": f"{year}-12-31T23",
                "sort[0][column]": "period", "sort[0][direction]": "asc",
                "length": 5000, "offset": offset})
            response = data["response"]
            batch = response["data"]
            total = int(response["total"])
            if not batch:
                raise RuntimeError("EIA returned an empty page before total rows")
            rows.extend(batch)
            offset += len(batch)
            time.sleep(1)
        path.write_text(json.dumps({"source": "EIA-930", "respondent": "ERCO",
                                    "year": year, "data": rows}))
    data = json.loads(path.read_text())["data"]
    expected = 8784 if year % 4 == 0 else 8760
    assert len(data) == expected and len({row["period"] for row in data}) == expected
    values = [float(row["value"]) for row in data]
    assert all(value > 0 for value in values)
    return {"file": path.name, "source": "EIA-930", "year": year,
            "hours": len(data), "source_units": sorted({row["value-units"] for row in data}),
            "minimum": min(values), "maximum": max(values),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", nargs="+", type=int, default=[2022, 2023, 2024])
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    jobs = [(weather, (year, site)) for year in args.years for site in SITES]
    jobs += [(demand, (year,)) for year in args.years]
    results, failures = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(fn, *values): values for fn, values in jobs}
        for future in concurrent.futures.as_completed(futures):
            try:
                result = future.result()
                results.append(result)
                print(result["file"], result["hours"], "hours", flush=True)
            except Exception as exc:
                failure = {"job": futures[future], "error": str(exc)}
                failures.append(failure)
                print("FAILED", failure, flush=True)
    (ROOT / "historical_input_manifest.json").write_text(json.dumps({
        "retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sites": SITES, "files": results, "failures": failures,
        "status": "complete" if not failures else "incomplete",
        "note": "Raw source snapshots. Timestamps still need interval alignment; weather must be converted to capacity factors. No optimization results are implied."
    }, indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
