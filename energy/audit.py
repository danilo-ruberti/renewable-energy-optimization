"""Validate the downloaded source snapshots without needing network access."""
import calendar
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path


def audit_sources(root):
    root = Path(root)
    manifest = json.loads((root / 'data/historical_input_manifest.json').read_text())
    if manifest['status'] != 'complete' or manifest['failures']:
        raise ValueError('The download manifest is incomplete.')
    expected_names = {f'eia_ERCO_demand_{y}.json' for y in [2022, 2023, 2024]}
    expected_names.update(f'weather_{s}_{y}.json' for s in ['wind_west_texas', 'solar_central_texas'] for y in [2022, 2023, 2024])
    if {item['file'] for item in manifest['files']} != expected_names:
        raise ValueError('Expected demand and two weather sites for all three years.')
    rows = []
    for item in sorted(manifest['files'], key=lambda x: x['file']):
        path = root / 'data/raw' / item['file']
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != item['sha256']:
            raise ValueError(f'Source hash mismatch: {path.name}')
        payload = json.loads(path.read_text())
        expected = 8784 if calendar.isleap(item['year']) else 8760
        if item['source'] == 'EIA-930':
            records = payload['data']
            times = [r['period'] for r in records]
            values = [float(r['value']) for r in records]
            if not all(math.isfinite(v) and v > 0 for v in values):
                raise ValueError(f'Invalid demand: {path.name}')
            if any(r['respondent'] != 'ERCO' or r['type'] != 'D' or r['value-units'] != 'megawatthours' for r in records):
                raise ValueError(f'Unexpected demand units or region: {path.name}')
        else:
            hourly = payload['hourly']
            times = hourly['time']
            for field, values in hourly.items():
                if field == 'time':
                    continue
                if len(values) != expected or not all(v is not None and math.isfinite(float(v)) for v in values):
                    raise ValueError(f'Invalid weather values: {path.name}: {field}')
        parsed = [datetime.fromisoformat(t) for t in times]
        if len(times) != expected or len(set(times)) != expected or item['hours'] != expected:
            raise ValueError(f'Unexpected hourly count: {path.name}')
        if parsed[0] != datetime(item['year'], 1, 1) or parsed[-1] != datetime(item['year'], 12, 31, 23):
            raise ValueError(f'Unexpected date bounds: {path.name}')
        if any(b - a != timedelta(hours=1) for a, b in zip(parsed, parsed[1:])):
            raise ValueError(f'Hourly gaps or unsorted timestamps: {path.name}')
        rows.append({'file': path.name, 'hours': len(times), 'sha256_matches': True})
        print(f'PASS {path.name}: {len(times):,} hourly records')
    report = {'status': 'passed', 'checks': rows,
              'note': 'Raw file integrity and hourly completeness only. Interval alignment and physical weather conversion remain pending.'}
    target = root / 'results/source_audit.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + '\n')
    return report
