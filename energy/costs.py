"""Curate ATB costs with explicit filters, units, and a separate assumption ledger."""
import hashlib
import json
import numpy as np
import pandas as pd

ATB_URL = 'https://oedi-data-lake.s3.amazonaws.com/ATB/electricity/csv/2025/v2.0.0/ATBe.csv'


def load_settings(root):
    target = root / 'data/processed/atb_selected_rows.csv'
    if target.exists():
        rows = pd.read_csv(target)
    else:
        df = pd.read_csv(root/'data/raw/ATB_2025_v2.csv', low_memory=False)
        rows = df[(df.core_metric_variable == 2026) & (df.scenario == 'Moderate') &
                  (df.core_metric_case == 'R&D') & (df.crpyears == 30)]
        chosen = (((rows.technology == 'UtilityPV') & (rows.techdetail == 'Class5')) |
                  ((rows.technology == 'LandbasedWind') & (rows.techdetail == 'Class4')) |
                  ((rows.technology == 'NaturalGas_FE') & (rows.techdetail == 'NG Combustion Turbine (F-Frame)')) |
                  (rows.technology == 'Utility-Scale Battery Storage'))
        rows = rows[chosen & rows.core_metric_parameter.isin(['OCC','Fixed O&M','Variable O&M','Heat Rate','Round-Trip Efficiency'])]
        rows.to_csv(target, index=False)

    def get(technology, detail, metric, unit):
        v = rows[(rows.technology == technology) & (rows.techdetail == detail) & (rows.core_metric_parameter == metric)]
        if len(v) != 1 or v.units.iloc[0] != unit:
            raise ValueError(f'Ambiguous or wrong-unit cost row: {technology}, {metric}')
        return float(v.value.iloc[0])

    specs = [('UtilityPV','Class5'), ('LandbasedWind','Class4'),
             ('NaturalGas_FE','NG Combustion Turbine (F-Frame)')]
    capex = [1000*get(t,d,'OCC','$/kW') for t,d in specs]
    fom = [1000*get(t,d,'Fixed O&M','$/kW-yr') for t,d in specs]
    # Exact linear power/energy decomposition across all five published durations.
    durations = np.array([2,4,6,8,10.])
    design = np.column_stack([np.ones(5),durations])
    fit_report = {}
    for metric, unit, dest in [('OCC','$/kW',capex),('Fixed O&M','$/kW-yr',fom)]:
        observed = np.array([get('Utility-Scale Battery Storage', f'{int(h)}Hr Battery Storage', metric, unit) for h in durations])
        coefficients = np.linalg.lstsq(design, observed, rcond=None)[0]
        residual = float(np.max(np.abs(design @ coefficients - observed)))
        if residual > 1e-5 or np.any(coefficients < 0):
            raise ValueError('Battery cost decomposition was not linear and positive')
        dest.extend((coefficients*1000).tolist())
        fit_report[metric] = {'power_component_per_kw':coefficients[0],
                              'energy_component_per_kwh':coefficients[1], 'maximum_residual':residual}
    rate = .05
    lifetimes = np.array([30,30,30,15,15])
    crf = rate / (1 - (1+rate)**(-lifetimes))
    heat_rate = get(*specs[2], 'Heat Rate','MMBtu/MWh')
    variable_om = get(*specs[2], 'Variable O&M','$/MWh')
    settings = {
        'capex_per_unit':capex, 'annual_fixed_om_per_unit':fom,
        'capital_recovery_factor':crf.tolist(), 'capacity_upper':[250,250,120,120,1200],
        'investment_budget':400_000_000., 'gas_variable_cost':2.65/1.036*heat_rate+variable_om,
        'value_of_lost_load':10000., 'battery_throughput_cost':1.,
        'eta_charge':np.sqrt(.85), 'eta_discharge':np.sqrt(.85),
        'initial_soc_fraction':.5,'dt_hours':1., 'days_per_year':365.,
        'highs_solver':'choose', 'minimum_renewable_share':0., 'battery_duration_bounds_hours':[2.,10.]}
    ledger = {
        'cost_currency':'2023 real USD', 'atb_edition':2025, 'projection_year':2026,
        'filters':{'scenario':'Moderate','core_metric_case':'R&D','crpyears':30},
        'investment_basis':'OCC: overnight costs; our own CRF. ATB construction financing and tax-credit financial model are not used.',
        'atb_url':ATB_URL, 'technology_cost_classes':specs,
        'battery_linear_decomposition':fit_report,
        'gas_fuel':{'price_usd_per_mcf':2.65, 'year':2023,
                    'source':'https://www.eia.gov/dnav/ng/hist/n3045tx3a.htm',
                    'assumed_mmbtu_per_mcf':1.036,'heat_rate_mmbtu_per_mwh':heat_rate,
                    'variable_om_usd_per_mwh':variable_om},
        'research_assumptions':{
            'real_discount_rate':rate, 'lifetimes_years':lifetimes.tolist(),
            'investment_budget_usd':400_000_000, 'capacity_upper_mw_mwh':settings['capacity_upper'],
            'voll_usd_per_mwh':10000,'throughput_usd_per_mwh_each_direction':1,
            'battery_duration_range_hours':[2,10],
            'note':'Budget, capacity bounds, discount rate, lifetimes, fuel heat-content conversion, VOLL and throughput cost are study assumptions, not measured ERCOT parameters. Wind power curve is an IEA reference turbine, not the exact ATB cost turbine.'},
        'settings':settings}
    full = root/'data/raw/ATB_2025_v2.csv'
    ledger['atb_snapshot_sha256'] = hashlib.sha256(full.read_bytes()).hexdigest() if full.exists() else '3f47995c827970f18e574aef852f8b8b8ee5e2aabb5a172dc0e9a75d70d45fb3'
    (root/'config/ercot_assumptions.json').write_text(json.dumps(ledger,indent=2)+'\n')
    return settings
