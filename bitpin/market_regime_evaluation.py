"""Leakage-free out-of-sample evaluation of the five-state market regime classifier.

A label window is classified from its own closed bars only. The realized outcome is
the forward return measured strictly after that window, so a label can never see the
return it is scored against. Label windows are adjacent and never overlap; because the
outcome horizon reaches past the next window start, adjacent outcome horizons can
overlap, so the observations are descriptive rather than independent.

This module answers one question only: does the regime label carry any observable
out-of-sample separation in forward returns? It never fits the classifier thresholds,
never performs a significance test, and never authorizes wiring, orders, or promotion.
"""
import math
from statistics import mean, median
from typing import Mapping

from .market_regime import classify_market_regime

REGIMES = ("bearish", "bullish", "mixed", "range", "volatile")

DECISION_BLOCKED = "blocked_insufficient_sample"
DECISION_NO_DISCRIMINATION = "no_observed_discrimination"
DECISION_OWNER_REVIEW = "observed_discrimination_requires_owner_review"

LIMITATIONS = (
    "regime statistics are descriptive; no significance test or confidence interval is computed",
    "label windows are adjacent, so their outcome horizons may overlap and the "
    "observations are not statistically independent",
    "the classifier thresholds are not fitted here; this is not a hyperparameter search",
    "a single recorded series cannot generalise to other symbols, intervals, or venues",
    "the decision field reports an observation only; it never authorises wiring, promotion, or orders",
)


def _positive_int(name, value, minimum):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError("%s must be an integer >= %d" % (name, minimum))
    return value


def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s must be finite numeric" % name)
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("%s must be finite numeric" % name)
    return value


def _timestamp(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("candle ts must be finite numeric")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("candle ts must be finite numeric")
    return value


def _close(record):
    value = record.get("close", record.get("close_price"))
    if isinstance(value, bool):
        raise ValueError("candle close must be a finite positive number")
    try:
        close = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("candle close must be a finite positive number")
    if not math.isfinite(close) or close <= 0:
        raise ValueError("candle close must be a finite positive number")
    return close


def evaluate_regime_out_of_sample(
    candles, *, window=20, horizon=5, min_samples=5, min_regimes=2,
    discrimination_threshold_pct=0.0, **classifier_options
):
    """Score each closed label window against the return that follows it.

    ``window`` bars are classified, then the forward return is taken from the last
    bar of that window to ``horizon`` bars later. A trailing window without a full
    horizon is counted and dropped, never truncated. Invalid observations fail closed.
    """
    window = _positive_int("window", window, 3)
    horizon = _positive_int("horizon", horizon, 1)
    min_samples = _positive_int("min_samples", min_samples, 1)
    min_regimes = _positive_int("min_regimes", min_regimes, 2)
    threshold = _finite("discrimination_threshold_pct", discrimination_threshold_pct)
    if threshold < 0:
        raise ValueError("discrimination_threshold_pct must be non-negative")

    try:
        rows = list(candles)
    except TypeError:
        raise ValueError("candles must be an ordered iterable")
    if len(rows) < window + horizon:
        raise ValueError(
            "insufficient candles: need at least %d for one window and its horizon"
            % (window + horizon))

    closes, stamps, previous = [], [], None
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("each candle must be a mapping with ts and close")
        stamp = _timestamp(row.get("ts"))
        if previous is not None and stamp <= previous:
            raise ValueError("candle timestamps must be strictly increasing")
        previous = stamp
        stamps.append(stamp)
        closes.append(_close(row))

    observations, dropped = [], 0
    start = 0
    while start + window <= len(closes):
        end = start + window
        exit_index = end + horizon - 1
        if exit_index >= len(closes):
            dropped += 1
            start += window
            continue
        label = classify_market_regime(rows[start:end], **classifier_options)
        entry_price, exit_price = closes[end - 1], closes[exit_index]
        observations.append({
            "window_start_ts": stamps[start],
            "window_end_ts": stamps[end - 1],
            "outcome_end_ts": stamps[exit_index],
            "regime": label["regime"],
            "forward_return_pct": (exit_price / entry_price - 1.0) * 100.0,
        })
        start += window

    returns = [item["forward_return_pct"] for item in observations]
    baseline = mean(returns) if returns else None
    per_regime = {}
    for item in observations:
        per_regime.setdefault(item["regime"], []).append(item["forward_return_pct"])

    regime_summary = []
    for name in REGIMES:
        values = per_regime.get(name, [])
        sufficient = len(values) >= min_samples
        regime_summary.append({
            "regime": name,
            "windows": len(values),
            "sample_sufficient": sufficient,
            "mean_forward_return_pct": mean(values) if values else None,
            "median_forward_return_pct": median(values) if values else None,
            "positive_rate": (
                sum(1 for value in values if value > 0) / len(values) if values else None
            ),
            "lift_vs_baseline_pct": (mean(values) - baseline) if sufficient else None,
        })

    sufficient_regimes = [row for row in regime_summary if row["sample_sufficient"]]
    if len(observations) < min_samples or len(sufficient_regimes) < min_regimes:
        decision = DECISION_BLOCKED
    else:
        spread = (max(row["mean_forward_return_pct"] for row in sufficient_regimes)
                  - min(row["mean_forward_return_pct"] for row in sufficient_regimes))
        decision = (DECISION_NO_DISCRIMINATION if spread <= threshold
                    else DECISION_OWNER_REVIEW)

    return {
        "status": "evaluated",
        "wiring_decision": decision,
        "promotion_authorized": False,
        "research_only": True,
        "order_authorized": False,
        "config": {
            "window": window, "horizon": horizon, "min_samples": min_samples,
            "min_regimes": min_regimes,
            "discrimination_threshold_pct": threshold,
        },
        "coverage": {
            "candles": len(closes),
            "windows_evaluated": len(observations),
            "windows_dropped_incomplete_horizon": dropped,
        },
        "baseline": {
            "windows": len(observations),
            "mean_forward_return_pct": baseline,
            "positive_rate": (
                sum(1 for value in returns if value > 0) / len(returns) if returns else None
            ),
        },
        "regimes": regime_summary,
        "observations": observations,
        "limitations": list(LIMITATIONS),
    }
