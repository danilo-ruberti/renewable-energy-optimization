"""Continuous two-stage capacity-planning LP for weighted daily scenarios."""
from time import perf_counter

import cvxpy as cp
import numpy as np
import pandas as pd


def solve_capacity_plan(data, settings, fixed_capacity=None):
    """Solve shared capacity choices with scenario-specific hourly dispatch.

    Input arrays have shape (scenarios, hours). Each scenario is a possible
    representative day, repeated `days_per_year` times for annual accounting.
    All examples here use one-hour intervals. Capacities use MW except the
    fifth element, battery energy, which uses MWh.
    """
    demand = np.asarray(data["demand_mw"], dtype=float)
    solar_cf = np.asarray(data["solar_cf"], dtype=float)
    wind_cf = np.asarray(data["wind_cf"], dtype=float)
    probability = np.asarray(data["probability"], dtype=float)
    if demand.ndim != 2 or demand.shape[1] < 1:
        raise ValueError("Demand must be a nonempty scenario-by-hour array")
    scenarios, hours = demand.shape
    if scenarios == 0 or solar_cf.shape != demand.shape or wind_cf.shape != demand.shape:
        raise ValueError("Demand and both capacity-factor arrays must have equal shapes")
    if not all(np.isfinite(a).all() for a in [demand, solar_cf, wind_cf, probability]):
        raise ValueError("Inputs must be finite")
    if np.any(demand < 0) or np.any((solar_cf < 0) | (solar_cf > 1)) or np.any((wind_cf < 0) | (wind_cf > 1)):
        raise ValueError("Demand must be nonnegative and capacity factors must lie in [0, 1]")
    if probability.shape != (scenarios,) or np.any(probability <= 0) or not np.isclose(probability.sum(), 1):
        raise ValueError("Positive scenario probabilities must sum to one")

    # One vector shared by every scenario enforces first-stage nonanticipativity.
    names = ["solar_mw", "wind_mw", "gas_mw", "battery_power_mw", "battery_energy_mwh"]
    capacity = cp.Variable(len(names), nonneg=True, name="capacity")
    solar = cp.Variable(demand.shape, nonneg=True, name="solar")
    wind = cp.Variable(demand.shape, nonneg=True, name="wind")
    gas = cp.Variable(demand.shape, nonneg=True, name="gas")
    charge = cp.Variable(demand.shape, nonneg=True, name="charge")
    discharge = cp.Variable(demand.shape, nonneg=True, name="discharge")
    shed = cp.Variable(demand.shape, nonneg=True, name="unserved")
    soc = cp.Variable((scenarios, hours + 1), nonneg=True, name="soc")

    capex = np.asarray(settings["capex_per_unit"], dtype=float)
    fixed_om = np.asarray(settings["annual_fixed_om_per_unit"], dtype=float)
    capital_recovery_factor = np.asarray(settings["capital_recovery_factor"], dtype=float)
    upper = np.asarray(settings["capacity_upper"], dtype=float)
    annual_capacity_cost = capex * capital_recovery_factor + fixed_om
    eta_charge = settings["eta_charge"]
    eta_discharge = settings["eta_discharge"]
    dt = settings["dt_hours"]
    repeats = settings["days_per_year"]
    initial_soc_fraction = settings["initial_soc_fraction"]

    constraints = [
        capacity <= upper,
        capex @ capacity <= settings["investment_budget"],
        solar <= cp.multiply(solar_cf, capacity[0]),
        wind <= cp.multiply(wind_cf, capacity[1]),
        gas <= capacity[2],
        charge <= capacity[3],
        discharge <= capacity[3],
        soc <= capacity[4],
        shed <= demand,
        solar + wind + gas + discharge - charge + shed == demand,
        soc[:, 1:] == soc[:, :-1] + dt * (eta_charge * charge - discharge / eta_discharge),
        soc[:, 0] == initial_soc_fraction * capacity[4],
        soc[:, -1] == soc[:, 0],
    ]
    if "battery_duration_bounds_hours" in settings:
        minimum, maximum = settings["battery_duration_bounds_hours"]
        constraints += [capacity[4] >= minimum * capacity[3],
                        capacity[4] <= maximum * capacity[3]]
    renewable_target = settings.get("minimum_renewable_share", 0.)
    if not 0 <= renewable_target <= 1:
        raise ValueError("Renewable share must lie in [0, 1]")
    if renewable_target > 0:
        # Renewable share of served energy = 1 - gas / (demand - unserved).
        # With cyclic storage this accounts for storage losses without counting
        # discharge as a second source of renewable generation.
        constraints.append(probability @ cp.sum(gas, axis=1) <=
                           (1-renewable_target) * (probability @ cp.sum(demand-shed, axis=1)))
    if fixed_capacity is not None:
        fixed = np.asarray(fixed_capacity, dtype=float)
        if fixed.shape != (len(names),) or not np.isfinite(fixed).all():
            raise ValueError("Fixed capacity must be a finite length-five vector")
        constraints.append(capacity == fixed)

    # Daily operating dollars become expected annual dollars. Investment is
    # annualized once and lies outside the scenario sum.
    hourly_cost = (
        settings["gas_variable_cost"] * gas
        + settings["value_of_lost_load"] * shed
        + settings["battery_throughput_cost"] * (charge + discharge)
    )
    daily_cost = dt * cp.sum(hourly_cost, axis=1)
    annual_investment = annual_capacity_cost @ capacity
    expected_operation = repeats * (probability @ daily_cost)
    problem = cp.Problem(cp.Minimize(annual_investment + expected_operation), constraints)
    started = perf_counter()
    problem.solve(solver=cp.HIGHS, highs_options={"solver": settings.get("highs_solver", "choose")})
    elapsed = perf_counter() - started
    if problem.status != cp.OPTIMAL:
        raise RuntimeError(f"Solver returned {problem.status}")

    dispatch = {
        "solar": solar.value, "wind": wind.value, "gas": gas.value,
        "charge": charge.value, "discharge": discharge.value,
        "unserved": shed.value, "soc": soc.value,
    }
    curtailment = (
        solar_cf * capacity.value[0] - solar.value
        + wind_cf * capacity.value[1] - wind.value
    )
    annual_unserved = repeats * dt * (probability @ shed.value.sum(axis=1))
    return {
        "capacity": capacity.value.copy(), "capacity_names": names,
        "annual_total_cost": float(problem.value),
        "annual_investment_cost": float(annual_investment.value),
        "annual_operating_cost": float(expected_operation.value),
        "annual_unserved_mwh": float(annual_unserved),
        "annual_curtailment_mwh": float(repeats * dt * (probability @ curtailment.sum(axis=1))),
        "dispatch": dispatch, "curtailment": curtailment,
        "status": problem.status, "wall_seconds": elapsed,
        "scalar_variables": problem.size_metrics.num_scalar_variables,
    }


def compare_average_and_stochastic(data, settings):
    """Evaluate both investment policies under the same original scenarios."""
    stochastic = solve_capacity_plan(data, settings)
    p = np.asarray(data["probability"])
    mean_data = {
        key: np.average(data[key], weights=p, axis=0, keepdims=True)
        for key in ["demand_mw", "solar_cf", "wind_cf"]
    }
    mean_data["probability"] = np.array([1.0])
    average_plan = solve_capacity_plan(mean_data, settings)
    evaluated_average = solve_capacity_plan(
        data, settings, fixed_capacity=average_plan["capacity"]
    )
    vss = evaluated_average["annual_total_cost"] - stochastic["annual_total_cost"]
    return {
        "stochastic": stochastic, "average_plan": average_plan,
        "evaluated_average": evaluated_average, "vss": float(vss),
    }


def validate_solution(result, data, settings, tolerance=1e-5):
    """Recompute feasibility and costs from returned values."""
    d = result["dispatch"]
    c = result["capacity"]
    demand = np.asarray(data["demand_mw"])
    p = np.asarray(data["probability"])
    capex = np.asarray(settings["capex_per_unit"])
    crf = np.asarray(settings["capital_recovery_factor"])
    fixed_om = np.asarray(settings["annual_fixed_om_per_unit"])
    dt = settings["dt_hours"]
    balance = d["solar"] + d["wind"] + d["gas"] + d["discharge"] - d["charge"] + d["unserved"]
    soc_next = d["soc"][:, :-1] + dt * (
        settings["eta_charge"] * d["charge"] - d["discharge"] / settings["eta_discharge"]
    )
    assert np.max(np.abs(balance - demand)) < tolerance
    assert np.max(np.abs(d["soc"][:, 1:] - soc_next)) < tolerance
    assert np.max(np.abs(d["soc"][:, -1] - d["soc"][:, 0])) < tolerance
    assert np.max(np.abs(d["soc"][:, 0] - settings["initial_soc_fraction"] * c[4])) < tolerance
    assert np.all(c >= -tolerance) and np.all(c <= np.asarray(settings["capacity_upper"]) + tolerance)
    assert capex @ c <= settings["investment_budget"] + tolerance
    assert all(np.min(v) >= -tolerance for v in d.values())
    assert np.all(d["solar"] <= np.asarray(data["solar_cf"]) * c[0] + tolerance)
    assert np.all(d["wind"] <= np.asarray(data["wind_cf"]) * c[1] + tolerance)
    assert np.all(d["gas"] <= c[2] + tolerance)
    assert np.all(d["charge"] <= c[3] + tolerance)
    assert np.all(d["discharge"] <= c[3] + tolerance)
    assert np.all(d["soc"] <= c[4] + tolerance)
    assert np.all(d["unserved"] <= demand + tolerance)
    if "battery_duration_bounds_hours" in settings:
        lo, hi = settings["battery_duration_bounds_hours"]
        assert c[4] >= lo*c[3] - tolerance and c[4] <= hi*c[3] + tolerance
    served = p @ (demand - d["unserved"]).sum(axis=1)
    gas_energy = p @ d["gas"].sum(axis=1)
    assert gas_energy <= (1-settings.get("minimum_renewable_share",0.))*served + tolerance
    investment = (capex * crf + fixed_om) @ c
    operating_daily = dt * (
        settings["gas_variable_cost"] * d["gas"].sum(axis=1)
        + settings["value_of_lost_load"] * d["unserved"].sum(axis=1)
        + settings["battery_throughput_cost"] * (d["charge"] + d["discharge"]).sum(axis=1)
    )
    recomputed = investment + settings["days_per_year"] * (p @ operating_daily)
    assert np.isclose(result["annual_total_cost"], recomputed, rtol=1e-8, atol=1e-3)
    return pd.Series({
        "balance_residual_mw": np.max(np.abs(balance - demand)),
        "soc_residual_mwh": np.max(np.abs(d["soc"][:, 1:] - soc_next)),
        "simultaneous_charge_discharge_mw": np.max(np.minimum(d["charge"], d["discharge"])),
        "cost_recomputed_usd_per_year": recomputed,
    })
