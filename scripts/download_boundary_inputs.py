"""Cache boundary hours needed to complete 2024 in fixed Central Standard Time."""
import hashlib
import json
from pathlib import Path
from download_historical_inputs import get_json, SITES

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw'


def main():
    metadata = []
    for site, (lat, lon) in SITES.items():
        path = RAW / f'weather_{site}_2025_boundary.json'
        if not path.exists():
            payload = get_json('https://archive-api.open-meteo.com/v1/archive', {
                'latitude': lat, 'longitude': lon, 'start_date': '2025-01-01',
                'end_date': '2025-01-01', 'timezone': 'UTC', 'models': 'era5',
                'wind_speed_unit': 'ms',
                'hourly': 'temperature_2m,wind_speed_10m,wind_speed_100m,shortwave_radiation,direct_normal_irradiance,diffuse_radiation'})
            path.write_text(json.dumps(payload))
        metadata.append({'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    path = RAW / 'eia_ERCO_demand_2025_boundary.json'
    if not path.exists():
        import os
        payload = get_json('https://api.eia.gov/v2/electricity/rto/region-data/data/', {
            'api_key': os.environ.get('EIA_API_KEY','DEMO_KEY'), 'frequency':'hourly',
            'data[0]':'value','facets[respondent][]':'ERCO','facets[type][]':'D',
            'start':'2025-01-01T00','end':'2025-01-01T23',
            'sort[0][column]':'period','sort[0][direction]':'asc','length':24})
        records = payload['response']['data']
        if len(records) != 24:
            raise ValueError('Expected 24 boundary demand rows')
        path.write_text(json.dumps({'source':'EIA-930','data':records}))
    metadata.append({'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    (ROOT/'data/boundary_manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print('Boundary snapshots cached:',len(metadata))

if __name__ == '__main__':
    main()
