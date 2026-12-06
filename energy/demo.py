"""Run the synthetic demonstration and export its tables and figures."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

from energy.model import compare_average_and_stochastic, validate_solution

def display(value):
    print(value.to_string() if hasattr(value, "to_string") else value)

def run_demo(root):
    root = Path(root)
    result_dir = root / "results" / "synthetic_demo"
    figure_dir = root / "figures" / "synthetic_demo"
    result_dir.mkdir(parents=True, exist_ok=True)
    figure_dir.mkdir(parents=True, exist_ok=True)
    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt

    hours = np.arange(24)
    solar_shape = np.maximum(0, np.sin(np.pi * (hours - 6) / 12))
    solar_cf = np.stack([0.88 * solar_shape, 0.5 * solar_shape, 0.18 * solar_shape])
    wind_cf = np.stack([
        0.6 + 0.08 * np.cos(2 * np.pi * hours / 24),
        0.35 + 0.07 * np.cos(2 * np.pi * (hours + 2) / 24),
        0.10 + 0.03 * np.cos(2 * np.pi * (hours - 2) / 24),
    ])
    daily_demand = 40 + 12 * np.exp(-((hours - 19) / 3) ** 2)
    data = {
        "demand_mw": np.stack([daily_demand, daily_demand, 1.12 * daily_demand]),
        "solar_cf": solar_cf,
        "wind_cf": wind_cf,
        "probability": np.array([0.45, 0.35, 0.20]),
    }
    scenario_labels = ["Sunny and windy", "Moderate", "Low renewables, high load"]
    settings = {
        # Order: solar MW, wind MW, gas MW, battery MW, battery MWh.
        "capex_per_unit": np.array([700_000, 1_400_000, 500_000, 200_000, 120_000], dtype=float),
        "capital_recovery_factor": np.full(5, 0.10),
        "annual_fixed_om_per_unit": np.array([10_000, 25_000, 15_000, 3_000, 1_000]),
        "capacity_upper": np.array([200, 200, 100, 100, 600]),
        "investment_budget": 150_000_000,
        "gas_variable_cost": 90.0,
        "value_of_lost_load": 5_000.0,
        "battery_throughput_cost": 1.0,
        "eta_charge": 0.95,
        "eta_discharge": 0.95,
        "initial_soc_fraction": 0.5,
        "dt_hours": 1.0,
        "days_per_year": 365,
    }
    print("Illustrative scenario inputs", data["demand_mw"].shape)
    print("Probabilities", data["probability"])
    print("Represented hours per scenario", settings["days_per_year"] * len(hours))


    comparison = compare_average_and_stochastic(data, settings)
    rp = comparison["stochastic"]
    ev = comparison["average_plan"]
    eev = comparison["evaluated_average"]

    checks = pd.DataFrame({
        "stochastic": validate_solution(rp, data, settings),
        "evaluated_average": validate_solution(eev, data, settings),
    })
    assert np.allclose(eev["capacity"], ev["capacity"], atol=1e-6)
    assert comparison["vss"] >= -0.01
    print("Independent feasibility and objective checks")
    display(checks)

    capacities = pd.DataFrame({
        "stochastic": rp["capacity"],
        "average_weather": ev["capacity"],
    }, index=rp["capacity_names"])
    print("Synthetic example capacity mix")
    display(capacities.round(3))

    summary = pd.DataFrame({
        "stochastic_RP": {
            "annual_investment_usd": rp["annual_investment_cost"],
            "annual_operation_usd": rp["annual_operating_cost"],
            "annual_total_usd": rp["annual_total_cost"],
            "expected_unserved_mwh_per_year": rp["annual_unserved_mwh"],
        },
        "average_plan_evaluated_EEV": {
            "annual_investment_usd": eev["annual_investment_cost"],
            "annual_operation_usd": eev["annual_operating_cost"],
            "annual_total_usd": eev["annual_total_cost"],
            "expected_unserved_mwh_per_year": eev["annual_unserved_mwh"],
        },
    })
    display(summary.round(2))
    print(f"EV objective on averaged inputs: USD {ev['annual_total_cost']:,.2f}/year")
    print(f"VSS under original scenarios: USD {comparison['vss']:,.2f}/year")
    print(f"VSS / EEV: {100 * comparison['vss'] / eev['annual_total_cost']:.2f}%")
    print("Solve status", rp["status"], "scalar variables", rp["scalar_variables"],
          "wall seconds", round(rp["wall_seconds"], 4))


    fig, axes = plt.subplots(1, 2, figsize=(10, 3.5), gridspec_kw={"width_ratios": [3, 1]})
    capacities.iloc[:4].plot.bar(ax=axes[0])
    axes[0].set(ylabel="Installed power (MW)", title="Synthetic example · capacity policies", xlabel="")
    axes[0].tick_params(axis="x", rotation=20)
    capacities.iloc[4:].plot.bar(ax=axes[1], legend=False)
    axes[1].set(ylabel="Stored energy capacity (MWh)", title="Battery energy", xlabel="")
    axes[1].tick_params(axis="x", rotation=0)
    fig.tight_layout()
    fig.savefig(figure_dir / "synthetic_capacity_mix.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(11, 6), sharex=True)
    for column, scenario in enumerate([0, 2]):
        dispatch = rp["dispatch"]
        ax = axes[0, column]
        ax.stackplot(hours, *[dispatch[k][scenario] for k in ["solar", "wind", "gas", "discharge"]],
                     labels=["Solar", "Wind", "Gas", "Battery discharge"], alpha=0.8)
        ax.plot(hours, data["demand_mw"][scenario], color="black", label="Customer demand")
        ax.plot(hours, data["demand_mw"][scenario] + dispatch["charge"][scenario],
                linestyle="--", color="gray", label="Demand + battery charging")
        ax.set(title=scenario_labels[scenario], ylabel="Power (MW)")
        axes[1, column].step(np.arange(25), dispatch["soc"][scenario], where="post")
        axes[1, column].axhline(rp["capacity"][4], linestyle="--", color="gray", label="Energy capacity")
        axes[1, column].set(xlabel="Hour of representative day", ylabel="State of charge (MWh)")
    axes[0, 0].legend(fontsize=7, ncol=2)
    axes[1, 0].legend(fontsize=8)
    fig.suptitle("Synthetic illustration · stochastic capacity plan")
    fig.tight_layout()
    fig.savefig(figure_dir / "synthetic_dispatch.png", dpi=160)
    plt.close(fig)


    sensitivity_rows = []
    for experiment, values in [
        ("battery_cost_multiplier", [0.5, 1.0, 1.5]),
        ("value_of_lost_load", [1_000.0, 5_000.0, 10_000.0]),
    ]:
        for value in values:
            changed = {**settings, "capex_per_unit": settings["capex_per_unit"].copy()}
            if experiment == "battery_cost_multiplier":
                changed["capex_per_unit"][3:] *= value
            else:
                changed["value_of_lost_load"] = value
            run = compare_average_and_stochastic(data, changed)
            validate_solution(run["stochastic"], data, changed)
            validate_solution(run["evaluated_average"], data, changed)
            assert run["vss"] >= -0.01
            sensitivity_rows.append({
                "experiment": experiment,
                "setting": value,
                "RP_usd_per_year": run["stochastic"]["annual_total_cost"],
                "EEV_usd_per_year": run["evaluated_average"]["annual_total_cost"],
                "VSS_usd_per_year": run["vss"],
                "unserved_mwh_per_year": run["stochastic"]["annual_unserved_mwh"],
                "battery_mwh": run["stochastic"]["capacity"][4],
            })
    sensitivity = pd.DataFrame(sensitivity_rows)
    display(sensitivity.round(3))


    from importlib.metadata import version
    import platform

    print("Python", platform.python_version())
    for package in ["numpy", "pandas", "matplotlib", "cvxpy", "highspy"]:
        print(package, version(package))

    capacities.to_csv(result_dir / "synthetic_capacities.csv")
    summary.to_csv(result_dir / "synthetic_costs.csv")
    checks.to_csv(result_dir / "synthetic_validation.csv")
    sensitivity.to_csv(result_dir / "synthetic_sensitivities.csv", index=False)
    print("Synthetic results saved to", result_dir)
