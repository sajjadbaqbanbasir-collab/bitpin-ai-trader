"""Fold-level robustness diagnostics for walk-forward evaluation reports.

This module summarizes out-of-sample fold dispersion. It does not tune,
select, or authorize a strategy and must not be used to optimize against test
folds without a separate untouched holdout.
"""
import math
from statistics import median


class WalkForwardRobustnessError(ValueError):
    """Raised when a walk-forward report is incomplete or invalid."""


def _finite_metric(container, key, label):
    try:
        value = container[key]
    except (KeyError, TypeError):
        raise WalkForwardRobustnessError("missing %s.%s" % (label, key))
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WalkForwardRobustnessError("%s.%s must be numeric" % (label, key))
    value = float(value)
    if not math.isfinite(value):
        raise WalkForwardRobustnessError("%s.%s must be finite" % (label, key))
    return value


def summarize_walk_forward_robustness(report):
    """Return descriptive OOS fold stability and relative-performance metrics.

    All folds are reported individually by the evaluator. This function
    deliberately does not pool equity curves or compound independent folds.
    """
    if not isinstance(report, dict) or report.get("status") != "completed":
        raise WalkForwardRobustnessError("a completed walk-forward report is required")
    if report.get("execution_mode") != "historical_simulation_only":
        raise WalkForwardRobustnessError("unexpected execution mode")
    if report.get("order_authorized") is not False:
        raise WalkForwardRobustnessError("report must not authorize orders")
    folds = report.get("folds")
    if not isinstance(folds, list) or not folds:
        raise WalkForwardRobustnessError("report must contain at least one fold")

    rows = []
    for position, fold in enumerate(folds):
        if not isinstance(fold, dict):
            raise WalkForwardRobustnessError("fold %d must be a mapping" % position)
        strategy = fold.get("strategy")
        benchmark = fold.get("buy_and_hold")
        strategy_return = _finite_metric(strategy, "total_return", "strategy")
        benchmark_return = _finite_metric(benchmark, "total_return", "buy_and_hold")
        strategy_dd = _finite_metric(strategy, "max_drawdown", "strategy")
        benchmark_dd = _finite_metric(benchmark, "max_drawdown", "buy_and_hold")
        if not 0 <= strategy_dd <= 1 or not 0 <= benchmark_dd <= 1:
            raise WalkForwardRobustnessError("drawdown must be in [0, 1]")
        rows.append({
            "fold": fold.get("fold", position + 1),
            "strategy_return": strategy_return,
            "benchmark_return": benchmark_return,
            "excess_return": strategy_return - benchmark_return,
            "strategy_max_drawdown": strategy_dd,
            "benchmark_max_drawdown": benchmark_dd,
            "drawdown_difference": strategy_dd - benchmark_dd,
            "beat_benchmark": strategy_return > benchmark_return,
        })

    returns = [row["strategy_return"] for row in rows]
    excess = [row["excess_return"] for row in rows]
    mean_return = sum(returns) / len(returns)
    mean_excess = sum(excess) / len(excess)
    return {
        "status": "descriptive_oos_diagnostics",
        "fold_count": len(rows),
        "folds": rows,
        "strategy_positive_fold_fraction": sum(x > 0 for x in returns) / len(returns),
        "benchmark_win_fraction": sum(row["beat_benchmark"] for row in rows) / len(rows),
        "mean_fold_return": mean_return,
        "median_fold_return": median(returns),
        "population_std_fold_return": math.sqrt(
            sum((x - mean_return) ** 2 for x in returns) / len(returns)),
        "worst_fold_return": min(returns),
        "mean_excess_return": mean_excess,
        "median_excess_return": median(excess),
        "worst_fold_excess_return": min(excess),
        "best_fold_excess_return": max(excess),
        "max_strategy_fold_drawdown": max(row["strategy_max_drawdown"] for row in rows),
        "max_benchmark_fold_drawdown": max(row["benchmark_max_drawdown"] for row in rows),
        "aggregation": "descriptive_equal_weight_across_independent_folds_not_compounded",
        "selection_warning": (
            "Do not select or tune a strategy from these test-fold diagnostics; "
            "retain a separate untouched holdout for final model selection."
        ),
        "execution_mode": "historical_simulation_only",
        "order_authorized": False,
    }
