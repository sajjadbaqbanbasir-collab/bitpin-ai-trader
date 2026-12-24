"""Scenario-based execution and market-data stress tests for walk-forward research."""
from .market_stress import apply_market_stress
from .walk_forward_evaluation import evaluate_walk_forward

class ExecutionStressError(ValueError):
    """Invalid stress suite definition."""

_ALLOWED_OVERRIDES = {
    "fee", "slippage", "max_volume_participation", "latency_bars",
    "impact_coefficient",
}

def run_execution_stress_suite(panel, strategy_fitter, scenarios, **evaluation_kwargs):
    """Run independent OOS evaluations with execution overrides or one market shock."""
    if not isinstance(scenarios, (list, tuple)) or not scenarios:
        raise ExecutionStressError("at least one stress scenario is required")
    names, results = set(), []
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
        unknown = set(scenario) - (_ALLOWED_OVERRIDES | {"name", "market_stress"})
        if unknown:
            raise ExecutionStressError("unsupported scenario overrides: %s" % sorted(unknown))
        options = dict(evaluation_kwargs)
        options.update({k: v for k, v in scenario.items() if k in _ALLOWED_OVERRIDES})
        stressed_panel, market_meta = panel, None
        if "market_stress" in scenario:
            try:
                stressed_panel, market_meta = apply_market_stress(panel, scenario["market_stress"])
            except (TypeError, ValueError) as exc:
                raise ExecutionStressError("invalid market stress: %s" % exc)
        report = evaluate_walk_forward(stressed_panel, strategy_fitter, **options)
        folds = report["folds"]
        strategy_returns = [f["strategy"]["total_return"] for f in folds]
        benchmark_returns = [f["buy_and_hold"]["total_return"] for f in folds]
        excess = [a - b for a, b in zip(strategy_returns, benchmark_returns)]
        results.append({
            "name": name,
            "overrides": {k: scenario[k] for k in scenario if k != "name"},
            "market_stress_applied": market_meta is not None,
            "market_stress": market_meta,
            "fold_count": len(folds),
            "mean_strategy_fold_return": sum(strategy_returns) / len(strategy_returns),
            "worst_strategy_fold_return": min(strategy_returns),
            "mean_excess_fold_return": sum(excess) / len(excess),
            "worst_excess_fold_return": min(excess),
            "max_strategy_fold_drawdown": max(f["strategy"]["max_drawdown"] for f in folds),
            "max_benchmark_fold_drawdown": max(f["buy_and_hold"]["max_drawdown"] for f in folds),
            "total_fees_across_independent_folds": sum(f["strategy"]["fees_paid"] for f in folds),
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
            "Each scenario is independently refit and evaluated; stateful fitters must be deterministic.",
            "Halt/stale-feed windows freeze marks at the prior close and set volume to zero; true halt mechanics and executable prices are unavailable in OHLCV.",
            "Flash-crash recovery uses the original next bar and does not model intrabar path or market microstructure.",
            "Queue position, hidden liquidity and true network latency are not modelled.",
            "Do not select parameters by maximizing test-fold results; retain an untouched chronological holdout.",
        ],
    }
