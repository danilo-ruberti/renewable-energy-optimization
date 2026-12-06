"""Write a plain-language results snapshot directly from the latest saved numbers."""
import json
import pandas as pd


def write_report(root):
    out=root/'results/ercot'
    s=json.loads((out/'summary.json').read_text())
    c=pd.read_csv(out/'capacities.csv',index_col=0)
    sensitivity=pd.read_csv(out/'sensitivities.csv')
    rp=s['training']['training_RP']; eev=s['training']['training_EEV']
    evaluations=s['full_day_evaluations']
    hold=evaluations['holdout_2024_stochastic']; avg=evaluations['holdout_2024_average']; gas=evaluations['holdout_2024_gas_only']
    reduced=json.loads((out/'scenario_compression_check.json').read_text())
    text=f'''# Historical ERCOT study: results and interpretation

This report is generated from the saved run, not manually entered result estimates. The case is a hypothetical portfolio with a 100 MW training peak, historical demand/weather, national technology benchmarks and a simplified daily LP. Currency is real 2023 USD. It does not reconstruct the existing ERCOT system. Complete methods, sources and assumptions are in `Historical_Methods.md` and `config/ercot_assumptions.json`.

## Baseline capacity and cost

The stochastic optimum on all **730 observed training days (2022–2023)** builds **{c.loc['solar_mw','stochastic_RP']:.2f} MW solar**, **{c.loc['wind_mw','stochastic_RP']:.2f} MW wind**, **{c.loc['gas_mw','stochastic_RP']:.2f} MW gas**, and **{c.loc['battery_power_mw','stochastic_RP']:.2f} MW / {c.loc['battery_energy_mwh','stochastic_RP']:.2f} MWh battery**.

Annual training cost is **${rp['annual_total_usd']/1e6:.3f} million**. Expected unserved energy is **{rp['annual_unserved_mwh']:.2f} MWh/year**, or **{rp['unserved_fraction']*100:.5f}%** of demand. Renewable share of served training energy is **{rp['renewable_share_of_served_energy']*100:.2f}%**. The model allows shortages at a penalty; optimal does not mean perfectly reliable.

Under the baseline costs, a gas-heavy portfolio is economically preferred and battery capacity is zero. This is a conditional result rather than evidence that one technology is universally preferable.

## Average-day comparator and VSS

The EV plan builds {c.loc['solar_mw','average_EV']:.2f} MW solar, {c.loc['wind_mw','average_EV']:.2f} MW wind and only {c.loc['gas_mw','average_EV']:.2f} MW backup gas. Fixing **all five** EV capacities and evaluating dispatch on the same original 730 days gives EEV **${eev['annual_total_usd']/1e6:.3f} million/year** and **{eev['annual_unserved_mwh']:,.2f} MWh/year** unserved.

**VSS = EEV − RP = ${s['VSS_usd_per_year']/1e6:.3f} million/year**, or **{s['VSS_fraction_of_EEV']*100:.2f}% of EEV**. This large number is primarily driven by shortage penalties: average-day planning hides peaks and low-renewable conditions and buys too little backup. It measures the value of retaining variability relative to this particular comparator. It is not a measured market saving or the economic benefit of renewables relative to conventional supply.

## Holdout and a stronger benchmark

On all **366 days of 2024**, the stochastic plan costs **${hold['annual_total_usd']/1e6:.3f} million** with **{hold['annual_unserved_mwh']:.2f} MWh** unserved (**{hold['unserved_fraction']*100:.5f}%** of demand). The EV plan costs **${avg['annual_total_usd']/1e6:.3f} million** with **{avg['annual_unserved_mwh']:,.2f} MWh** unserved. Their holdout cost difference is an out-of-sample comparison, not VSS.

The gas-only benchmark builds **100 MW**, based on the maximum training demand, without using the 2024 peak. It costs **${gas['annual_total_usd']/1e6:.3f} million** in 2024 and leaves **{gas['annual_unserved_mwh']:.3f} MWh** unserved. Stochastic minus gas-only holdout cost is **${hold['annual_total_usd']-gas['annual_total_usd']:,.0f}**: positive means gas-only is cheaper. In this run the gas-only benchmark is slightly cheaper, so the stochastic portfolio does not beat every policy out of sample.

The stochastic plan's training advantage over gas-only is **${evaluations['all_training_days_gas_only']['annual_total_usd']-rp['annual_total_usd']:,.0f}/year**. One held-out year does not establish future reliability or a robust economic advantage over gas-only.

## Why use all training days?

The optional {reduced['representative_day_count']}-day set reports RP cost ${reduced['representative_RP_usd_per_year']/1e6:.3f} million/year, but its chosen capacities cost ${reduced['representative_policy_full_training_cost_usd']/1e6:.3f} million/year when evaluated on all training days. That is **{reduced['policy_cost_gap_fraction']*100:.2f}% above** the complete-data optimum. Similar compressed objectives need not imply similar investments. The primary solve therefore retains every training day.

## Sensitivities

The complete training model is reoptimized for battery capital cost (0.5×, 1×, 1.5×), renewable share (40%, 60%, 80%), VOLL ($5,000 and $20,000/MWh) and gas fuel ($4 and $6/MMBtu). Battery fixed O&M remains unchanged in the capital-cost sweep. Source columns include shortages and renewable share; inspect them alongside cost.
'''
    rows=sensitivity[(sensitivity.experiment=='renewable_share')&(sensitivity.setting==.8)]
    if len(rows):
        r=rows.iloc[0]
        text+=f"\nAt the 80% target, RP selects **{r.battery_power_mw:.2f} MW / {r.battery_energy_mwh:.2f} MWh** battery and costs **${r.RP_usd_per_year/1e6:.3f} million/year**, with {r.RP_unserved_mwh:.2f} MWh/year unserved. Targets measure renewable share of served energy and do not guarantee zero shortages.\n"
    text+='''
## Defensible conclusion

Average-day planning can severely understate backup needs. The preferred renewable and storage investment depends on fuel prices, policy targets and the weather sample. The baseline study supports that modeling conclusion; it does not establish a general investment recommendation or prove renewables always reduce costs.

Daily cyclic storage prevents interday and seasonal transfers. Dispatch has perfect foresight within each day. The model omits forced outages, transmission, reserves, commitment and ramping. Resource conversion uses reanalysis and reference technology proxies. Investment costs, budget, lifetimes and reliability valuation need team review.

## Deliverables and remaining work

The source notebook is `notebooks/ERCOT_Historical_Study.ipynb`; its executed copy and HTML reading copy are in `results/`. Tables, daily evaluations, dispatch, checks and provenance are in `results/ercot/`. Figures are in `figures/ercot/`. The run records source/code hashes and package versions.

Remaining course work: review the formulation and conclusions together, create/rehearse the 15-minute PowerPoint, decide the speaking split, and review the final package against the instructor guidance. Include the data sources, requirements and GenAI reference already documented in the notebook. Nothing was submitted.
'''
    (root/'docs').mkdir(parents=True, exist_ok=True)
    (root/'docs/Historical_Results.md').write_text(text)
