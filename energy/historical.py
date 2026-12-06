"""Align real hourly records, model renewable output, and select real training days."""
from datetime import timezone, timedelta
import calendar
import hashlib
import json
import numpy as np
import pandas as pd
import pvlib
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

CST = timezone(timedelta(hours=-6))
FIELDS = ['demand_mw','solar_cf','wind_cf']


def _weather(root, site):
    frames = []
    for path in sorted((root/'data/raw').glob(f'weather_{site}_*.json')):
        p = json.loads(path.read_text())
        frame = pd.DataFrame(p['hourly']).set_index('time')
        frame.index = pd.to_datetime(frame.index, utc=True)
        if p['hourly_units']['wind_speed_100m'] != 'm/s':
            raise ValueError('Weather wind speed must be m/s')
        frames.append(frame)
    result = pd.concat(frames).sort_index()
    if result.index.has_duplicates:
        raise ValueError('Duplicate source weather timestamps')
    return result


def build_hourly(root):
    for record in json.loads((root/'data/boundary_manifest.json').read_text()):
        if hashlib.sha256((root/'data/raw'/record['file']).read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('Boundary source integrity mismatch')
    for record in json.loads((root/'references/wind_curve_provenance.json').read_text())['files']:
        if hashlib.sha256((root/record['file']).read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('Wind curve source integrity mismatch')
    records = []
    for path in sorted((root/'data/raw').glob('eia_ERCO_demand_*.json')):
        records.extend(json.loads(path.read_text())['data'])
    demand = pd.DataFrame(records)
    demand.index = pd.to_datetime(demand.period, utc=True)
    if demand.index.has_duplicates or not set(demand['value-units']) == {'megawatthours'}:
        raise ValueError('Invalid demand timestamps or units')
    demand['raw_demand_mw'] = pd.to_numeric(demand.value)  # MWh / 1 hour.
    index = pd.date_range('2022-01-01T07:00Z','2025-01-01T06:00Z',freq='h')
    wind = _weather(root,'wind_west_texas')
    solar = _weather(root,'solar_central_texas')
    # Radiation already describes the preceding interval. Instantaneous wind and
    # temperature are averaged at the two interval endpoints as a proxy mean.
    wind_mid = (wind + wind.shift(1))/2
    solar_mid = (solar[['temperature_2m','wind_speed_10m']] + solar[['temperature_2m','wind_speed_10m']].shift(1))/2
    w = wind_mid.reindex(index)
    s = solar.reindex(index)
    met = solar_mid.reindex(index)
    if w.isna().any().any() or s.isna().any().any() or met.isna().any().any():
        raise ValueError('Missing source hours at aligned timestamps')
    midpoints = index - pd.Timedelta(minutes=30)
    position = pvlib.solarposition.get_solarposition(midpoints,30.2672,-97.7431)
    position.index = index
    tracker = pvlib.tracking.singleaxis(position.apparent_zenith,position.azimuth,
                                       axis_tilt=0,axis_azimuth=180,max_angle=60,backtrack=True,gcr=.35)
    poa = pvlib.irradiance.get_total_irradiance(
        tracker.surface_tilt.fillna(0),tracker.surface_azimuth.fillna(180),
        position.apparent_zenith,position.azimuth,
        s.direct_normal_irradiance,s.shortwave_radiation,s.diffuse_radiation,
        model='isotropic',albedo=.2).poa_global.clip(lower=0)
    poa = poa.where(position.apparent_zenith < 90,0)
    cell_temp = pvlib.temperature.faiman(poa,met.temperature_2m,met.wind_speed_10m)
    # 1 MWac nameplate, 1.3 MWdc modules, 14% other DC losses, PVWatts inverter.
    pdc = pvlib.pvsystem.pvwatts_dc(poa,cell_temp,pdc0=1.3,gamma_pdc=-.0035)*.86
    solar_cf = pvlib.inverter.pvwatts(pdc,pdc0=1/.96,eta_inv_nom=.96).clip(lower=0,upper=1)
    curve = pd.read_csv(root/'references/IEA_Reference_3.4MW_130.csv')
    speed = w.wind_speed_100m.to_numpy()*(110/100)**.14
    curve_speed = curve['Wind Speed [m/s]'].to_numpy()
    curve_power = curve['Power [kW]'].to_numpy()
    output = np.interp(speed,curve_speed,curve_power,left=0,right=0)
    output[(speed < 4) | (speed >= 25)] = 0
    wind_cf = np.clip(output/3370*.90,0,1)
    table = pd.DataFrame({'raw_demand_mw':demand.raw_demand_mw.reindex(index),
                          'solar_cf':solar_cf,'wind_cf':wind_cf},index=index)
    table.index.name = 'interval_end_utc'
    local_start = (index-pd.Timedelta(hours=1)).tz_convert(CST)
    table['local_date'] = local_start.strftime('%Y-%m-%d')
    table['local_hour'] = local_start.hour
    table['year'] = local_start.year
    train_peak = table.loc[table.year.isin([2022,2023]),'raw_demand_mw'].max()
    table['demand_mw'] = table.raw_demand_mw/train_peak*100
    if table.isna().any().any() or not np.isfinite(table[FIELDS].to_numpy()).all():
        raise ValueError('Non-finite processed inputs')
    if not (table.raw_demand_mw > 0).all() or not table[['solar_cf','wind_cf']].ge(0).all().all() or not table[['solar_cf','wind_cf']].le(1).all().all():
        raise ValueError('Processed input ranges invalid')
    for year in [2022,2023,2024]:
        expected = (366 if calendar.isleap(year) else 365)*24
        subset = table[table.year==year]
        if len(subset) != expected or not subset.groupby('local_date').size().eq(24).all():
            raise ValueError('Incomplete local calendar days')
    table.to_csv(root/'data/processed/ercot_hourly.csv')
    summary = table.groupby('year').agg(hours=('demand_mw','size'),peak_demand_mw=('demand_mw','max'),
                 mean_demand_mw=('demand_mw','mean'),mean_solar_cf=('solar_cf','mean'),mean_wind_cf=('wind_cf','mean'))
    summary.to_csv(root/'data/processed/hourly_summary.csv')
    metadata = {'training_peak_raw_mw':float(train_peak),'demand_scale':100/float(train_peak),
                'timezone':'fixed UTC-06:00; no DST', 'intervals':'end timestamps in UTC; local date from interval start',
                'solar':'single-axis tracking, +/-60 deg, GCR .35; isotropic POA at midpoint; Faiman temperature; PVWatts; DC/AC 1.3; DC losses 14%; inverter nominal efficiency 96%; gamma -.0035/K',
                'wind':'IEA 3.4 MW/130 m tabular curve, 3370 kW rating; 110 m hub via .14 shear; 10% aggregate losses; zero below documented 4 m/s cut-in and at >=25 m/s cut-out. Simplified reference technology, not exact ATB T1 turbine.',
                'status':'modeled capacity factors from reanalysis, not measured generation'}
    (root/'data/processed/preprocessing.json').write_text(json.dumps(metadata,indent=2)+'\n')
    return table


def daily_arrays(table, years):
    subset = table[table.year.isin(years)].sort_index()
    dates = subset.local_date.drop_duplicates().tolist()
    n = len(dates)
    return {**{key:subset[key].to_numpy().reshape(n,24) for key in FIELDS},
            'probability':np.full(n,1/n), 'dates':dates}


def select_scenarios(data, clusters=24):
    # Hold out four distinct training extremes as singleton days before clustering.
    demand, solar, wind = [data[k] for k in FIELDS]
    scores = [demand.max(axis=1),-wind.mean(axis=1),-solar.mean(axis=1),
              (demand-100*solar-100*wind).max(axis=1)]
    extremes = sorted(set(int(np.argmax(s)) for s in scores))
    remaining = np.array([i for i in range(len(demand)) if i not in extremes])
    features = np.concatenate([demand/100,solar,wind],axis=1)
    z = StandardScaler().fit_transform(features[remaining])
    labels = KMeans(n_clusters=clusters,random_state=32013,n_init=20).fit(z)
    chosen, counts = list(extremes), [1]*len(extremes)
    assignments = {i:i for i in extremes}
    for cluster in range(clusters):
        members = np.flatnonzero(labels.labels_==cluster)
        distance = ((z[members]-labels.cluster_centers_[cluster])**2).sum(axis=1)
        representative = int(remaining[members[np.argmin(distance)]])
        chosen.append(representative); counts.append(len(members))
        assignments.update({int(remaining[m]):representative for m in members})
    probabilities = np.array(counts)/len(demand)
    selected = {**{k:data[k][chosen] for k in FIELDS},'probability':probabilities,
                'dates':[data['dates'][i] for i in chosen]}
    rows = pd.DataFrame({'date':selected['dates'],'training_day_count':counts,
                         'probability':probabilities,'preserved_extreme':[i in extremes for i in chosen]})
    mapping = pd.DataFrame({'training_date':data['dates'],
                            'representative_date':[data['dates'][assignments[i]] for i in range(len(demand))]})
    if sum(counts) != len(demand) or not np.isclose(probabilities.sum(),1):
        raise ValueError('Scenario weights do not reproduce training days')
    return selected, rows, mapping
