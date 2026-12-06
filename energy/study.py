"""Reproducible historical ERCOT resource study with synthetic demo kept separate."""
import json
import hashlib
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from energy.audit import audit_sources
from energy.costs import load_settings
from energy.historical import build_hourly, daily_arrays, select_scenarios, FIELDS
from energy.model import solve_capacity_plan, compare_average_and_stochastic, validate_solution


def metrics(result, data, settings):
    d, p = result['dispatch'], data['probability']
    annual = settings['days_per_year']*settings['dt_hours']
    energy = {k:float(annual*(p @ v.sum(axis=1))) for k,v in d.items() if k != 'soc'}
    demand = float(annual*(p @ data['demand_mw'].sum(axis=1)))
    served = demand-energy['unserved']
    return {'annual_total_usd':result['annual_total_cost'],
            'annual_investment_usd':result['annual_investment_cost'],
            'annual_operation_usd':result['annual_operating_cost'],
            'annual_gas_cost_usd':energy['gas']*settings['gas_variable_cost'],
            'annual_shortage_penalty_usd':energy['unserved']*settings['value_of_lost_load'],
            'annual_battery_throughput_cost_usd':(energy['charge']+energy['discharge'])*settings['battery_throughput_cost'],
            'annual_demand_mwh':demand,'annual_unserved_mwh':energy['unserved'],
            'annual_curtailment_mwh':result['annual_curtailment_mwh'],
            'annual_gas_mwh':energy['gas'],
            'renewable_share_of_served_energy':1-energy['gas']/served if served>0 else None,
            'unserved_fraction':energy['unserved']/demand,
            'wall_seconds':result['wall_seconds']}


def evaluate_days(capacity, data, settings, batch_size=32):
    """Daily cyclic storage; independent days may be solved in small exact batches."""
    if settings.get('minimum_renewable_share',0)>0:
        raise ValueError('Batch evaluation requires no cross-day renewable constraint')
    n = len(data['dates']); results = []; diagnostics=[]; weighted={}
    for first in range(0,n,batch_size):
        last = min(n,first+batch_size); count=last-first
        batch={k:data[k][first:last] for k in FIELDS}
        batch['probability']=np.full(count,1/count)
        result=solve_capacity_plan(batch,settings,fixed_capacity=capacity)
        checks=validate_solution(result,batch,settings)
        if not np.allclose(result['capacity'],capacity,atol=1e-5):
            raise ValueError('Evaluation changed the investment policy')
        diagnostics.append(checks.to_dict())
        for key,value in metrics(result,batch,settings).items():
            if key=='wall_seconds':
                weighted[key]=weighted.get(key,0)+value
            elif value is not None:
                weighted[key]=weighted.get(key,0)+value*count/n
        for i in range(count):
            daily_unserved=float(result['dispatch']['unserved'][i].sum())
            results.append({'date':data['dates'][first+i], 'unserved_mwh':daily_unserved,
                            'gas_mwh':float(result['dispatch']['gas'][i].sum()),
                            'curtailment_mwh':float(result['curtailment'][i].sum())})
    # The share is a ratio of annual totals, not an average of batch ratios.
    weighted['unserved_fraction']=weighted['annual_unserved_mwh']/weighted['annual_demand_mwh']
    weighted['renewable_share_of_served_energy']=1-weighted['annual_gas_mwh']/(weighted['annual_demand_mwh']-weighted['annual_unserved_mwh'])
    return weighted,pd.DataFrame(results),pd.DataFrame(diagnostics)


def plots(root, comparison, data, settings, capacities, costs, sensitivities):
    folder=root/'figures/ercot';folder.mkdir(parents=True,exist_ok=True)
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    capacities.iloc[:4].plot.bar(ax=axes[0]); axes[0].set(ylabel='Installed power (MW)',xlabel='',title='Historical training scenarios: capacity policies')
    capacities.iloc[4:].plot.bar(ax=axes[1],legend=False);axes[1].set(ylabel='Stored energy (MWh)',xlabel='',title='Battery energy')
    for ax in axes:ax.tick_params(axis='x',rotation=20)
    fig.tight_layout();fig.savefig(folder/'capacity_mix.png',dpi=170);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4))
    columns=['annual_investment_usd','annual_gas_cost_usd','annual_shortage_penalty_usd','annual_battery_throughput_cost_usd']
    (costs[columns]/1e6).plot.bar(stacked=True,ax=ax)
    ax.set(ylabel='Million 2023 USD per year',xlabel='Evaluation experiment',title='Costs: RP and EEV share original training scenarios')
    ax.tick_params(axis='x',rotation=15);ax.legend(['Annualized capital + fixed O&M','Gas + variable O&M','Shortage penalty','Battery throughput'],fontsize=8)
    fig.tight_layout();fig.savefig(folder/'cost_comparison.png',dpi=170);plt.close(fig)
    rp=comparison['stochastic'];d=rp['dispatch']
    daily_features=np.concatenate([data['demand_mw']/100,data['solar_cf'],data['wind_cf']],axis=1)
    typical=int(np.argmin(((daily_features-daily_features.mean(axis=0))**2).sum(axis=1)))
    net=data['demand_mw']-data['solar_cf']*rp['capacity'][0]-data['wind_cf']*rp['capacity'][1]
    stress=int(np.argmax(net.max(axis=1)))
    fig,axes=plt.subplots(2,2,figsize=(12,7))
    for col,(label,day) in enumerate([('Actual day closest to the mean profile',typical),('Actual day with largest net load',stress)]):
        ax=axes[0,col]
        ax.stackplot(np.arange(24),*[d[k][day] for k in ['solar','wind','gas','discharge','unserved']],labels=['Solar','Wind','Gas','Battery discharge','Unserved'])
        ax.plot(np.arange(24),data['demand_mw'][day]+d['charge'][day],color='black',label='Demand + charging')
        ax.set(title=f'{label}\n{data["dates"][day]}',ylabel='Power (MW)',xlabel='Hour beginning, fixed CST')
        axes[1,col].step(np.arange(25),d['soc'][day],where='post')
        axes[1,col].axhline(rp['capacity'][4],color='gray',linestyle='--')
        axes[1,col].set(ylabel='State of charge (MWh)',xlabel='Hour boundary, fixed CST',
                        title='Baseline selects no battery' if rp['capacity'][4] < 1e-6 else 'Battery operation')
    axes[0,0].legend(fontsize=7,ncol=2)
    fig.suptitle('Modeled dispatch from 2022–2023 training-day scenarios; daily cyclic storage')
    fig.tight_layout();fig.savefig(folder/'dispatch_and_storage.png',dpi=170);plt.close(fig)
    fig,axes=plt.subplots(2,2,figsize=(11,7))
    for col,kind in enumerate(['battery_cost_multiplier','renewable_share']):
        sub=sensitivities[sensitivities.experiment==kind]
        for row,(metric,label) in enumerate([('RP_usd_per_year','Stochastic RP'),('EEV_usd_per_year','Fixed average-plan EEV')]):
            ax=axes[row,col]
            ax.plot(sub.setting,sub[metric]/1e6,marker='o')
            ax.set(xlabel='Battery capital-cost multiplier' if kind=='battery_cost_multiplier' else 'Minimum renewable share of served energy',
                   ylabel='Million 2023 USD per year',title=label+' — '+kind.replace('_',' '))
            ax.ticklabel_format(axis='y',style='plain',useOffset=False)
    fig.suptitle('2022–2023 empirical scenarios; separate cost scales expose policy sensitivity')
    fig.tight_layout();fig.savefig(folder/'sensitivities.png',dpi=170);plt.close(fig)



def run_study(root, sensitivities=True):
    root=Path(root); out=root/'results/ercot';out.mkdir(parents=True,exist_ok=True)
    audit_sources(root)
    print('Building aligned historical inputs...',flush=True)
    hourly=build_hourly(root);settings=load_settings(root)
    train=daily_arrays(hourly,[2022,2023]);holdout=daily_arrays(hourly,[2024])
    representative, representative_weights, mapping=select_scenarios(train)
    representative_weights.to_csv(root/'data/processed/representative_scenarios.csv',index=False)
    mapping.to_csv(root/'data/processed/scenario_assignments.csv',index=False)
    # The complete 730-day LP is fast enough: retain every training day for the
    # primary result, rather than rely on scenario compression accuracy.
    scenarios=train
    weights=pd.DataFrame({'date':train['dates'],'probability':train['probability']})
    weights.to_csv(root/'data/processed/training_scenarios.csv',index=False)
    np.savez_compressed(root/'data/processed/training_arrays.npz',**{k:scenarios[k] for k in FIELDS+['probability']})
    print(f'Solving {len(weights)} weighted real training days...',flush=True)
    comparison=compare_average_and_stochastic(scenarios,settings)
    checks=pd.DataFrame({name:validate_solution(comparison[key],scenarios,settings) for name,key in [('RP','stochastic'),('EEV','evaluated_average')]})
    if comparison['vss'] < -.01 or not np.allclose(comparison['evaluated_average']['capacity'],comparison['average_plan']['capacity'],atol=1e-6):
        raise ValueError('VSS ordering or fixed-policy check failed')
    capacities=pd.DataFrame({'stochastic_RP':comparison['stochastic']['capacity'],'average_EV':comparison['average_plan']['capacity']},index=comparison['stochastic']['capacity_names'])
    capacities.to_csv(out/'capacities.csv'); checks.to_csv(out/'validation.csv')
    costs=pd.DataFrame({name:metrics(comparison[key],scenarios,settings) for name,key in [('training_RP','stochastic'),('training_EEV','evaluated_average')]}).T
    evaluations={}
    for period,inputs,days in [('all_training_days',train,365),('holdout_2024',holdout,366)]:
        for policy,key in [('stochastic','stochastic'),('average','average_plan')]:
            print(f'Evaluating {policy} on {period}: {len(inputs["dates"])} actual days...',flush=True)
            evaluation,daily,diagnostics=evaluate_days(comparison[key]['capacity'],inputs,{**settings,'days_per_year':days})
            name=f'{period}_{policy}';evaluations[name]=evaluation
            daily.to_csv(out/f'{name}_daily.csv',index=False);diagnostics.to_csv(out/f'{name}_checks.csv',index=False)
    gas_only=np.array([0.,0.,float(train['demand_mw'].max()),0.,0.])
    for period,inputs,days in [('all_training_days',train,365),('holdout_2024',holdout,366)]:
        evaluated,daily,diagnostics=evaluate_days(gas_only,inputs,{**settings,'days_per_year':days})
        evaluations[f'{period}_gas_only']=evaluated
        daily.to_csv(out/f'{period}_gas_only_daily.csv',index=False)
        diagnostics.to_csv(out/f'{period}_gas_only_checks.csv',index=False)
    pd.DataFrame(evaluations).T.to_csv(out/'full_day_evaluations.csv')
    # Quantify approximation error against the now-available full empirical RP.
    reduced=compare_average_and_stochastic(representative,settings)
    reduced_evaluation,_,_=evaluate_days(reduced['stochastic']['capacity'],train,settings)
    compression={'representative_day_count':len(representative_weights),
                 'representative_RP_usd_per_year':reduced['stochastic']['annual_total_cost'],
                 'representative_policy_full_training_cost_usd':reduced_evaluation['annual_total_usd'],
                 'full_730_day_RP_usd_per_year':comparison['stochastic']['annual_total_cost'],
                 'policy_cost_gap_fraction':reduced_evaluation['annual_total_usd']/comparison['stochastic']['annual_total_cost']-1}
    (out/'scenario_compression_check.json').write_text(json.dumps(compression,indent=2)+'\n')
    if not np.isclose(evaluations['all_training_days_stochastic']['annual_total_usd'],comparison['stochastic']['annual_total_cost'],rtol=1e-7):
        raise ValueError('Full RP disagrees with independently batched fixed-policy evaluation')
    if evaluations['all_training_days_gas_only']['annual_total_usd'] < comparison['stochastic']['annual_total_cost']-.01:
        raise ValueError('Gas-only benchmark improperly beats the full training optimum')
    costs.to_csv(out/'training_costs.csv')
    rows=[]
    if sensitivities:
        for experiment,values in [('battery_cost_multiplier',[.5,1.,1.5]),('renewable_share',[.4,.6,.8]),('value_of_lost_load',[5000.,20000.]),('gas_fuel_usd_per_mmbtu',[4.,6.])]:
            for value in values:
                changed={**settings,'capex_per_unit':np.array(settings['capex_per_unit']).copy()}
                if experiment=='battery_cost_multiplier':changed['capex_per_unit'][3:]*=value
                elif experiment=='renewable_share':changed['minimum_renewable_share']=value
                elif experiment=='value_of_lost_load':changed['value_of_lost_load']=value
                else:changed['gas_variable_cost']=value*9.717+8.5
                print('Sensitivity',experiment,value,flush=True)
                rp=solve_capacity_plan(scenarios,changed);validate_solution(rp,scenarios,changed)
                ev_inputs={k:np.average(scenarios[k],axis=0,weights=scenarios['probability'],keepdims=True) for k in FIELDS};ev_inputs['probability']=np.array([1.])
                ev=solve_capacity_plan(ev_inputs,changed)
                row={'experiment':experiment,'setting':value,'RP_usd_per_year':rp['annual_total_cost'],
                     'EEV_usd_per_year':None,'VSS_usd_per_year':None,
                     'RP_unserved_mwh':rp['annual_unserved_mwh'],
                     'RP_renewable_share':metrics(rp,scenarios,changed)['renewable_share_of_served_energy'],
                     'EEV_unserved_mwh':None,**dict(zip(rp['capacity_names'],rp['capacity']))}
                try:
                    eev=solve_capacity_plan(scenarios,changed,fixed_capacity=ev['capacity']);validate_solution(eev,scenarios,changed)
                    row.update(EEV_unserved_mwh=eev['annual_unserved_mwh'],EEV_usd_per_year=eev['annual_total_cost'],VSS_usd_per_year=eev['annual_total_cost']-rp['annual_total_cost'],status='optimal')
                    if row['VSS_usd_per_year'] < -.01:raise ValueError('Negative VSS in sensitivity')
                except RuntimeError as error:
                    if 'infeasible' not in str(error):raise
                    row['status']='EV capacities infeasible under original-scenario target; finite VSS unavailable'
                rows.append(row)
    sensitivity=pd.DataFrame(rows);sensitivity.to_csv(out/'sensitivities.csv',index=False)
    # Save complete dispatch for each baseline investment/evaluation result.
    for name,key in [('RP','stochastic'),('EEV','evaluated_average')]:
        result=comparison[key]
        for variable,array in result['dispatch'].items():
            pd.DataFrame(array,index=scenarios['dates']).to_csv(out/f'{name}_{variable}.csv')
    if len(sensitivity):plots(root,comparison,scenarios,settings,capacities,costs,sensitivity)
    result={'status':'optimal and validated','scenario_count':len(weights),'training_day_count':len(train['dates']),'primary_scenarios':'all observed 2022-2023 days; no clustering in the primary solve',
            'holdout_day_count':len(holdout['dates']),'VSS_usd_per_year':comparison['vss'],
            'VSS_fraction_of_EEV':comparison['vss']/comparison['evaluated_average']['annual_total_cost'],
            'EV_objective_usd_per_year':comparison['average_plan']['annual_total_cost'],
            'training':costs.to_dict(orient='index'),'full_day_evaluations':evaluations,
            'holdout_cost_difference_average_minus_stochastic_usd':evaluations['holdout_2024_average']['annual_total_usd']-evaluations['holdout_2024_stochastic']['annual_total_usd'],
            'limitations':['100 MW scaled demand; not a reconstruction of the existing ERCOT fleet',
                           'All 730 training days as equally likely daily scenarios; fixed CST and perfect-foresight daily recourse',
                           'Daily cyclic storage prevents interday/seasonal transfer',
                           '2024 is one held-out weather year, not proof of reliability under all future events',
                           'Reanalysis + reference technologies; no outages, transmission, reserves, ramping or unit commitment',
                           'ATB national costs and study-specific budget/bounds; no tax credits or regional interconnection costs']}
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    evidence=[]
    for folder,pattern in [('energy','*.py'),('config','*.json'),('data','*.json'),('references','*'),('data/processed','*.csv')]:
        for path in sorted((root/folder).glob(pattern)):
            if path.is_file():evidence.append({'path':str(path.relative_to(root)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    for path in sorted((root/'data/raw').glob('*')):
        if path.is_file():evidence.append({'path':str(path.relative_to(root)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    provenance={'completed_utc':datetime.now(timezone.utc).isoformat(),
                'packages':{name:version(name) for name in ['numpy','pandas','cvxpy','highspy','pvlib','scikit-learn']},
                'inputs_and_code':evidence}
    (out/'run_provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    from energy.report import write_report
    write_report(root)
    print(capacities.round(3).to_string());print(costs[['annual_total_usd','annual_unserved_mwh']].round(2).to_string())
    print('Full 730-day training VSS: $',round(comparison['vss'],2),'/year')
    print('Holdout cost difference (average minus stochastic): $',round(result['holdout_cost_difference_average_minus_stochastic_usd'],2))
    return result
