"""Scenario-based execution stress tests for walk-forward research reports.

Every scenario reruns walk-forward fitting and OOS evaluation independently.
This module is descriptive only and never connects to a broker or order API.
"""
import math

from .walk_forward_evaluation import evaluate_walk_forward


class ExecutionStressError(ValueError):
    """Raised when a stress suite definition is invalid."""


_ALLOWED_OVERRIDES = {
    "fee", "slippage", "max_volume_participation",
    "latency_bars", "impact_coefficient",
}


def run_execution_stress_suite(panel, strategy_fitter, scenarios, **evaluation_kwargs):
    """Run independent walk-forward evaluations for named execution scenarios.

    Each scenario is a mapping with a unique non-empty name and optional
    overrides for fee, slippage, volume participation, latency bars and impact.
    All other walk-forward settings are shared. No scenario is selected as a
    recommendation and no fold results are compounded.
    """
    if not isinstance(scenarios, (list, tuple)) or not scenarios:
        raise ExecutionStressError("at least one stress scenario is required")
    names = set()
    results = []
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            raise ExecutionStressError("scenario %d must be a mapping" % index)
        name = scenario.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ExecutionStressError("scenario %d requires a non-empty name" % index)
        name = name.strip()
        if name in names:
            raise ExecutionStressError("scenario names must be unique")
        names.add(name)
        unknown = set(scenario) - (_ALLOWED_OVERRIDES | {"name"})
        if unknown:
            raise ExecutionStressError("unsupported scenario overrides: %s" % sorted(unknown))
        options = dict(evaluation_kwargs)
        options.update({key: value for key, value in scenario.items() if key != "name"})
        report = evaluate_walk_forward(panel, strategy_fitter, **options)
        folds = report["folds"]
        strategy_returns = [fold["strategy"]["total_return"] for fold in folds]
        benchmark_returns = [fold["buy_and_hold"]["total_return"] for fold in folds]
        excess = [a - b for a, b in zip(strategy_returns, benchmark_returns)]
        results.append({
            "name": name,
            "overrides": {key: scenario[key] for key in scenario if key != "name"},
            "fold_count": len(folds),
            "mean_strategy_fold_return": sum(strategy_returns) / len(strategy_returns),
            "worst_strategy_fold_return": min(strategy_returns),
            "mean_excess_fold_return": sum(excess) / len(excess),
            "worst_excess_fold_return": min(excess),
            "max_strategy_fold_drawdown": max(fold["strategy"]["max_drawdown"] for fold in folds),
            "max_benchmark_fold_drawdown": max(fold["buy_and_hold"]["max_drawdown"] for fold in folds),
            "total_fees_across_independent_folds": sum(fold["strategy"]["fees_paid"] for fold in folds),
            "folds": folds,
        })
    return {
        "status": "completed_descriptive_stress_suite",
        "scenario_count": len(results),
        "scenarios": results,
        "aggregation": "per_scenario_per_fold_only_not_compounded",
        "execution_mode": "historical_simulation_only",
        "order_authorized": False,
        "limitations": [
            "Each scenario is independently refit and evaluated; stateful fitters must be deterministic for comparable results.",
            "Scenario comparisons do not model live queue position, hidden liquidity, exchange outages or true network latency.",
            "OHLCV volume caps and impact remain approximations; event-level book replay is a separate model.",
            "Do not choose parameters by maximizing these test-fold results; retain an untouched chronological holdout.",
        ],
    }
