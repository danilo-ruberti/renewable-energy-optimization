"""Small analytical and invariant checks for the LP used in the historical study."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from energy.model import solve_capacity_plan, validate_solution


def main():
    data={'demand_mw':np.full((1,24),10.),'solar_cf':np.zeros((1,24)),
          'wind_cf':np.zeros((1,24)),'probability':np.ones(1)}
    settings={'capex_per_unit':[1000.]*5,'annual_fixed_om_per_unit':[0.]*5,
              'capital_recovery_factor':[.1]*5,'capacity_upper':[0,0,20,0,0],
              'investment_budget':100000.,'gas_variable_cost':2.,'value_of_lost_load':1000.,
              'battery_throughput_cost':1.,'eta_charge':.9,'eta_discharge':.9,
              'initial_soc_fraction':.5,'dt_hours':1.,'days_per_year':365.}
    result=solve_capacity_plan(data,settings);validate_solution(result,data,settings)
    # Hand result: 10 MW gas investment at $100/MW-year + 87600 MWh at $2.
    expected=1000+10*24*365*2
    assert np.isclose(result['annual_total_cost'],expected)
    assert np.allclose(result['capacity'],[0,0,10,0,0])
    shortage=solve_capacity_plan(data,settings,fixed_capacity=np.zeros(5))
    assert np.isclose(shortage['annual_unserved_mwh'],87600)
    assert np.isclose(shortage['annual_total_cost'],87600*1000)
    # A mandatory renewable fraction with only gas forces zero served demand.
    target=solve_capacity_plan(data,{**settings,'minimum_renewable_share':.5})
    assert np.isclose(target['annual_unserved_mwh'],87600)
    print('PASS: hand-computed gas-only optimum, fixed zero-capacity shortage cost, renewable constraint.')

if __name__=='__main__':main()
