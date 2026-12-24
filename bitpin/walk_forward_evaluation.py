"""Leakage-aware walk-forward evaluation for OHLCV portfolio strategies.

The fitter receives training observations only. A fitted strategy is then asked
for weights on causal prefixes; each test-bar weight is checked against a
recomputation truncated at that bar. Each fold starts with fresh cash and is
compared with an equal-weight buy-and-hold benchmark using identical execution
assumptions. This is research-only and never routes orders.
"""
import math

from .backtest import Panel, buy_and_hold
from .execution_backtest import simulate_execution_model
from .walk_forward import WalkForwardError, build_walk_forward_splits


class WalkForwardEvaluationError(ValueError):
    """Raised when a fold cannot be evaluated without leakage or ambiguity."""


def _validate_panel(panel):
    if not isinstance(panel, Panel) or len(panel) < 3 or not panel.symbols:
        raise WalkForwardEvaluationError("panel must be a non-empty OHLCV Panel with at least 3 bars")
    previous = None
    for i, timestamp in enumerate(panel.ts):
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
            raise WalkForwardEvaluationError("panel timestamps must be numeric")
        value = float(timestamp)
        if not math.isfinite(value) or (previous is not None and value <= previous):
            raise WalkForwardEvaluationError("panel timestamps must be finite and strictly increasing")
        previous = value
    for symbol in panel.symbols:
        for field in ("open", "high", "low", "close", "volume"):
            values = panel[symbol].get(field)
            if not isinstance(values, (list, tuple)) or len(values) != len(panel):
                raise WalkForwardEvaluationError("invalid %s series for %s" % (field, symbol))
    return True


def _slice_selected(panel, indices):
    ts = [panel.ts[i] for i in indices]
    cols = {
        symbol: {
            field: [panel[symbol][field][i] for i in indices]
            for field in ("open", "high", "low", "close", "volume")
        }
        for symbol in panel.symbols
    }
    return Panel(ts, cols, panel.res)


def _weights_for_prefix(strategy, prefix, symbols):
    weights = strategy.weights(prefix)
    if not isinstance(weights, dict):
        raise WalkForwardEvaluationError("strategy.weights must return a symbol-to-series mapping")
    normalized = {}
    for symbol in symbols:
        series = weights.get(symbol)
        if not isinstance(series, (list, tuple)) or len(series) != len(prefix):
            raise WalkForwardEvaluationError("weights for %s must match the supplied prefix" % symbol)
        clean = []
        for value in series:
            if value is None:
                clean.append(0.0)
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise WalkForwardEvaluationError("target weights must be numeric or None")
            value = float(value)
            if not math.isfinite(value) or value < 0 or value > 1:
                raise WalkForwardEvaluationError("target weights must be finite and in [0, 1]")
            clean.append(value)
        normalized[symbol] = clean
    return normalized


def _check_test_weight_causality(strategy, panel, test_indices, symbols, tolerance):
    """Check each test weight against a strategy run truncated at that test close."""
    full_prefix_end = test_indices[-1] + 1
    full_prefix = panel.slice(0, full_prefix_end)
    full_weights = _weights_for_prefix(strategy, full_prefix, symbols)
    checks = 0
    for index in test_indices:
        truncated = panel.slice(0, index + 1)
        truncated_weights = _weights_for_prefix(strategy, truncated, symbols)
        for symbol in symbols:
            left = full_weights[symbol][index]
            right = truncated_weights[symbol][index]
            if abs(left - right) > tolerance:
                raise WalkForwardEvaluationError(
                    "lookahead detected at index %d for %s" % (index, symbol))
            checks += 1
    return full_weights, checks


def _summarize(result):
    equity = result["equity"]
    if not equity:
        raise WalkForwardEvaluationError("fold produced no equity observations")
    peak = float(result["init"])
    drawdown = 0.0
    for value in equity:
        peak = max(peak, value)
        if peak > 0:
            drawdown = max(drawdown, (peak - value) / peak)
    return {
        "total_return": equity[-1] / float(result["init"]) - 1.0,
        "max_drawdown": drawdown,
        "fees_paid": result["fees"],
        "trade_count": len(result["trades"]),
        "final_equity": equity[-1],
    }


def evaluate_walk_forward(panel, strategy_fitter, train_size, test_size,
                           step_size=None, purge_bars=0, embargo_bars=0,
                           init_equity=1.0, fee=0.0035, slippage=0.0005,
                           max_volume_participation=0.05, latency_bars=0,
                           impact_coefficient=0.001, rebalance_threshold=0.02,
                           causality_tolerance=1e-9):
    """Fit on each fold's training rows and evaluate only its OOS test rows.

    strategy_fitter(train_panel, fold_metadata) must return a fitted strategy.
    The fitter never receives test rows. The returned strategy must implement
    weights(panel). Test weights are checked bar-by-bar for prefix causality.
    No hyperparameter search is performed by this evaluator.
    """
    _validate_panel(panel)
    if not callable(strategy_fitter):
        raise WalkForwardEvaluationError("strategy_fitter must be callable")
    if isinstance(test_size, bool) or not isinstance(test_size, int) or test_size < 2:
        raise WalkForwardEvaluationError("test_size must be an integer >= 2 for next-open execution")
    if isinstance(init_equity, bool) or not isinstance(init_equity, (int, float)):
        raise WalkForwardEvaluationError("init_equity must be a positive finite number")
    if not math.isfinite(float(init_equity)) or float(init_equity) <= 0:
        raise WalkForwardEvaluationError("init_equity must be a positive finite number")
    if isinstance(causality_tolerance, bool) or not isinstance(causality_tolerance, (int, float)):
        raise WalkForwardEvaluationError("causality_tolerance must be numeric")
    tolerance = float(causality_tolerance)
    if not math.isfinite(tolerance) or tolerance < 0:
        raise WalkForwardEvaluationError("causality_tolerance must be finite and non-negative")

    folds = build_walk_forward_splits(
        panel.ts, train_size, test_size, step_size, purge_bars, embargo_bars)
    reports = []
    simulation_options = {
        "init_equity": init_equity, "fee": fee, "slippage": slippage,
        "max_volume_participation": max_volume_participation,
        "latency_bars": latency_bars, "impact_coefficient": impact_coefficient,
        "rebalance_threshold": rebalance_threshold,
    }

    for fold in folds:
        train_panel = _slice_selected(panel, fold["train_indices"])
        # Do not expose test indices/timestamps to the fitting callback.
        fit_metadata = {
            "fold": fold["fold"],
            "train_indices": list(fold["train_indices"]),
            "train_start_ts": fold["train_start_ts"],
            "train_end_ts": fold["train_end_ts"],
            "train_observations": len(fold["train_indices"]),
        }
        strategy = strategy_fitter(train_panel, fit_metadata)
        if strategy is None or not callable(getattr(strategy, "weights", None)):
            raise WalkForwardEvaluationError("strategy_fitter must return an object with weights(panel)")
        weights, checks = _check_test_weight_causality(
            strategy, panel, fold["test_indices"], panel.symbols, tolerance)

        test_panel = _slice_selected(panel, fold["test_indices"])
        test_weights = {
            symbol: [weights[symbol][i] for i in fold["test_indices"]]
            for symbol in panel.symbols
        }
        strategy_result = simulate_execution_model(
            test_panel, test_weights, start=0, **simulation_options)

        # True equal-weight buy-and-hold: enter once, then retain units.
        # This benchmark shares fee/slippage assumptions, but intentionally does
        # not claim the strategy simulator's latency/volume-cap execution model.
        _, benchmark_result = buy_and_hold(
            test_panel, panel.symbols, fee=fee, slippage=slippage)
        # Normalize benchmark capital to the same nominal starting equity.
        benchmark_result["equity"] = [value * float(init_equity)
                                      for value in benchmark_result["equity"]]
        benchmark_result["fees"] *= float(init_equity)
        benchmark_result["init"] = float(init_equity)

        reports.append({
            "fold": fold["fold"],
            "train_start_ts": fold["train_start_ts"],
            "train_end_ts": fold["train_end_ts"],
            "test_start_ts": fold["test_start_ts"],
            "test_end_ts": fold["test_end_ts"],
            "train_observations": len(fold["train_indices"]),
            "test_observations": len(fold["test_indices"]),
            "purged_indices": list(fold["purged_indices"]),
            "embargoed_after_test_indices": list(fold["embargoed_after_test_indices"]),
            "causality_checks": checks,
            "strategy": _summarize(strategy_result),
            "buy_and_hold": _summarize(benchmark_result),
            "strategy_execution_model": strategy_result["execution_model"],
            "benchmark_execution_model": {
                "type": "equal_weight_buy_and_hold",
                "fee": float(fee),
                "slippage": float(slippage),
                "volume_caps": "not_modelled",
                "latency": "not_modelled",
            },
        })

    return {
        "status": "completed",
        "folds": reports,
        "fold_count": len(reports),
        "aggregation": "per_fold_only_no_test_fold_tuning",
        "execution_mode": "historical_simulation_only",
        "order_authorized": False,
        "limitations": [
            "The fitter is responsible for using training data only.",
            "Causality checks detect non-prefix-invariant weights but cannot prove all feature engineering is valid.",
            "Each fold starts with fresh cash; capital is not carried between folds.",
            "OHLCV fills approximate execution; queue position and intrabar path are unknown.",
            "The buy-and-hold benchmark enters once at the next open and then retains units; unlike the strategy simulator, its volume caps and latency are not modelled.",
        ],
    }
