"""Conservative, non-promoting governance for forecast calibration windows.

This module compares two point-in-time evaluations of the same immutable journal
records. It reports descriptive drift only. It has no strategy, market-eligibility,
broker, order, or portfolio interface.
"""
from bitpin.forecast_evaluation import (
    MIN_SAMPLE_FOR_VERDICT,
    VERDICT_DESCRIPTIVE_ONLY,
    VERDICT_INSUFFICIENT_SAMPLE,
    evaluate_forecasts,
)

SCHEMA_VERSION = 1
METRICS = ("hit_rate", "median_forward_return", "rank_statistic", "coverage")
GOVERNANCE_MEANING = (
    "descriptive forecast drift only; never a profitability claim, trade signal, "
    "paper-eligibility decision, or order authorization"
)


def _finite_epoch(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s must be a finite epoch timestamp" % name)
    import math
    if not math.isfinite(float(value)) or float(value) <= 0:
        raise ValueError("%s must be a positive finite epoch timestamp" % name)
    return float(value)


def _window_summary(report):
    return {
        "verdict": report["verdict"],
        "resolved_count": report["resolved_count"],
        "record_count": report["record_count"],
        "coverage": report["coverage"],
        "hit_rate": report["hit_rate"],
        "median_forward_return": report["median_forward_return"],
        "rank_statistic": report["rank_statistic"],
        "rank_statistic_status": report["rank_statistic_status"],
        "status_counts": dict(report["status_counts"]),
    }


def compare_windows(records, candles_by_symbol, earlier_at, later_at,
                    timeframe="1m", min_sample=MIN_SAMPLE_FOR_VERDICT):
    """Compare calibration evidence available at two evaluation timestamps.

    The earlier and later windows are cumulative point-in-time views of the same
    records and candle history. Metrics absent in either view remain unavailable;
    no missing metric is replaced with zero. A metric delta becomes numeric only
    when *both* windows additionally reach ``descriptive_evidence_only`` (i.e.
    meet ``min_sample``); otherwise every delta stays ``"unavailable"`` and the
    comparison status is ``insufficient_sample``.
    """
    earlier_at = _finite_epoch(earlier_at, "earlier_at")
    later_at = _finite_epoch(later_at, "later_at")
    if later_at <= earlier_at:
        raise ValueError("later_at must be greater than earlier_at")
    earlier = evaluate_forecasts(records, candles_by_symbol, earlier_at,
                                 timeframe=timeframe, min_sample=min_sample)
    later = evaluate_forecasts(records, candles_by_symbol, later_at,
                               timeframe=timeframe, min_sample=min_sample)
    left, right = _window_summary(earlier), _window_summary(later)
    enough = (earlier["verdict"] == VERDICT_DESCRIPTIVE_ONLY
              and later["verdict"] == VERDICT_DESCRIPTIVE_ONLY)
    deltas = {}
    for metric in METRICS:
        a, b = left[metric], right[metric]
        # Never publish partial deltas when either window is below the verdict
        # threshold: doing so turns an explicitly insufficient sample into a
        # misleading numeric comparison.
        deltas[metric] = (b - a) if enough and a is not None and b is not None else "unavailable"
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "compared" if enough else "insufficient_sample",
        "reason": "both_windows_meet_minimum" if enough else "one_or_both_windows_below_minimum",
        "min_sample": min_sample,
        "earlier_at": earlier_at,
        "later_at": later_at,
        "earlier": left,
        "later": right,
        "deltas": deltas,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "meaning": GOVERNANCE_MEANING,
    }


def promotion_gate(summary):
    """Return a closed, non-promoting outcome; calibration never grants eligibility."""
    if not isinstance(summary, dict):
        return {
            "schema_version": SCHEMA_VERSION,
            "status": "insufficient_evidence",
            "reason": "invalid_summary",
            "execution_mode": "paper_only",
            "order_authorized": False,
            "meaning": GOVERNANCE_MEANING,
        }
    valid = (
        summary.get("execution_mode") == "paper_only"
        and summary.get("order_authorized") is False
        and summary.get("status") == "compared"
        and summary.get("earlier", {}).get("verdict") == VERDICT_DESCRIPTIVE_ONLY
        and summary.get("later", {}).get("verdict") == VERDICT_DESCRIPTIVE_ONLY
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "not_promoted" if valid else "insufficient_evidence",
        "reason": "calibration_never_authorizes_promotion" if valid else "missing_or_insufficient_calibration_evidence",
        "execution_mode": "paper_only",
        "order_authorized": False,
        "meaning": GOVERNANCE_MEANING,
    }
