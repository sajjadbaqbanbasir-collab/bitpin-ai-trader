"""Deterministic, paper-only research baseline forecast.

This module turns descriptive technical diagnostics that are already present in a
research report into a single, reproducible forecast record. It is a **baseline**:
one fixed rule, not a fitted model, not a profitability estimate, and not a trade
signal. The rule is written down here so an operator can reproduce or audit it.

Baseline rule (``BASELINE_RULE``):

    direction        = technical_opportunity.intraday_direction  (bullish / bearish only)
    magnitude        = volatility_context.timeframes["15m"].atr14_percent / 100
    forecast_return  = sign(direction) * magnitude, clamped to +/- MAX_ABS_FORECAST_RETURN

That is, the baseline predicts "one 15-minute ATR of drift in the direction the
intraday trend already leans". It is deliberately crude: its purpose is to give the
forecast journal a verifiable producer, not to claim predictive edge. Nothing here
reads or authorizes an order, a broker, a wallet, or a network resource.

Refusals are explicit and counted. A refusal is never reported as a zero forecast:
returning ``0.0`` would be indistinguishable from a genuine neutral prediction.
"""
import math
import re
from decimal import Decimal


BASELINE_RULE = "direction_atr_baseline_v1"
DEFAULT_HORIZON_SECONDS = 900
MIN_HORIZON_SECONDS = 1
MAX_HORIZON_SECONDS = 31536000
# A one-ATR move larger than this is not a usable baseline: it is treated as a
# clip, not as a prediction. 50% keeps a unit-free bound that never encodes a
# return claim and cannot be mistaken for a profit target.
MAX_ABS_FORECAST_RETURN = 0.5
ATR_TIMEFRAME = "15m"

_SYMBOL = re.compile(r"^[A-Z0-9]{2,20}_[A-Z0-9]{2,10}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")

# Refusal reasons. Each maps to exactly one failed precondition.
REASON_INVALID_SYMBOL = "invalid_symbol"
REASON_INVALID_HORIZON = "invalid_horizon"
REASON_INVALID_ISSUED_AT = "invalid_issued_at"
REASON_UNKNOWN_REFERENCE_PRICE = "unknown_reference_price"
REASON_NON_POSITIVE_PRICE = "non_positive_price"
REASON_NEUTRAL_DIRECTION = "neutral_direction"
REASON_INSUFFICIENT_TIMEFRAME_COVERAGE = "insufficient_timeframe_coverage"
REASON_UNAVAILABLE_ATR = "unavailable_atr"


def _finite_number(value):
    """Return ``value`` as a finite float, or ``None`` when it is not usable."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        return float(value)
    if not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _direction(technical_analysis):
    if not isinstance(technical_analysis, dict):
        return None
    opportunity = technical_analysis.get("technical_opportunity")
    if not isinstance(opportunity, dict):
        return None
    raw = opportunity.get("intraday_direction")
    return raw if raw in ("bullish", "bearish") else None


def _atr_percent(technical_analysis):
    """Return the 15m ATR percent and its timeframe status, without inventing data."""
    if not isinstance(technical_analysis, dict):
        return None, "unavailable"
    volatility = technical_analysis.get("volatility_context")
    if not isinstance(volatility, dict):
        return None, "unavailable"
    timeframes = volatility.get("timeframes")
    if not isinstance(timeframes, dict):
        return None, "unavailable"
    entry = timeframes.get(ATR_TIMEFRAME)
    if not isinstance(entry, dict):
        return None, "unavailable"
    status = entry.get("status", "unavailable")
    return _finite_number(entry.get("atr14_percent")), status


def _issued_at(report, snapshot):
    """Prefer the observation time already stored in the candidate snapshot."""
    for candidate in (
        snapshot.get("observed_at") if isinstance(snapshot, dict) else None,
        snapshot.get("fetched_at") if isinstance(snapshot, dict) else None,
        getattr(report, "generated_at", None),
    ):
        value = _finite_number(candidate)
        if value is not None and value > 0:
            return value
    return None


def _refusal(symbol, reason, issued_at, horizon_seconds):
    return {
        "status": "not_issued",
        "reason": reason,
        "symbol": symbol if isinstance(symbol, str) else None,
        "issued_at": issued_at,
        "horizon_seconds": horizon_seconds if isinstance(horizon_seconds, int) else None,
        "reference_price": None,
        "forecast_return": None,
        "direction": None,
        "magnitude": None,
        "clamped": False,
        "source": {},
        "execution_mode": "paper_only",
        "order_authorized": False,
    }


def derive_forecast(symbol, technical_analysis, reference_price, issued_at,
                    horizon_seconds, run_id):
    """Apply the documented baseline to one candidate; never guess missing inputs.

    Returns a dict with ``status`` ``issued`` or ``not_issued`` and, on refusal, a
    single named ``reason``. The output is paper-only and never authorizes orders.
    """
    # Validate the run identity first: a malformed run_id can never be journaled,
    # so it is a caller programming error, not a candidate refusal.
    if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
        raise ValueError("run_id must match [A-Za-z0-9_.:-]{1,100}")
    if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
        return _refusal(symbol, REASON_INVALID_SYMBOL, _finite_number(issued_at),
                        horizon_seconds)
    if (type(horizon_seconds) is not int
            or not MIN_HORIZON_SECONDS <= horizon_seconds <= MAX_HORIZON_SECONDS):
        return _refusal(symbol, REASON_INVALID_HORIZON, _finite_number(issued_at),
                        horizon_seconds)

    stamp = _finite_number(issued_at)
    if stamp is None or stamp < 0:
        return _refusal(symbol, REASON_INVALID_ISSUED_AT, None, horizon_seconds)

    price = _finite_number(reference_price)
    if price is None:
        return _refusal(symbol, REASON_UNKNOWN_REFERENCE_PRICE, stamp, horizon_seconds)
    if price <= 0:
        return _refusal(symbol, REASON_NON_POSITIVE_PRICE, stamp, horizon_seconds)

    direction = _direction(technical_analysis)
    if direction is None:
        return _refusal(symbol, REASON_NEUTRAL_DIRECTION, stamp, horizon_seconds)

    atr_percent, atr_status = _atr_percent(technical_analysis)
    if atr_status != "available":
        return _refusal(symbol, REASON_INSUFFICIENT_TIMEFRAME_COVERAGE, stamp,
                        horizon_seconds)
    if atr_percent is None or atr_percent <= 0:
        return _refusal(symbol, REASON_UNAVAILABLE_ATR, stamp, horizon_seconds)

    magnitude = atr_percent / 100.0
    clamped = magnitude > MAX_ABS_FORECAST_RETURN
    if clamped:
        magnitude = MAX_ABS_FORECAST_RETURN
    forecast_return = magnitude if direction == "bullish" else -magnitude

    return {
        "status": "issued",
        "reason": None,
        "symbol": symbol,
        "issued_at": stamp,
        "horizon_seconds": horizon_seconds,
        "reference_price": price,
        "forecast_return": forecast_return,
        "direction": direction,
        "magnitude": magnitude,
        "clamped": clamped,
        "source": {
            "rule": BASELINE_RULE,
            "direction": direction,
            "atr14_percent_15m": atr_percent,
            "magnitude": magnitude,
            "clamped": clamped,
        },
        "execution_mode": "paper_only",
        "order_authorized": False,
    }


def default_run_id(report):
    """Derive a deterministic run identity so an equal report stays idempotent."""
    generated_at = _finite_number(getattr(report, "generated_at", None))
    if generated_at is None or generated_at < 0:
        return "research-0"
    return "research-%d" % int(generated_at)


def derive_report_forecasts(report, horizon_seconds, run_id=None):
    """Derive one forecast per candidate, preserving report order and never mutating it."""
    if run_id is None:
        run_id = default_run_id(report)
    forecasts = []
    for row in getattr(report, "candidates", ()) or ():
        if not isinstance(row, dict):
            continue
        snapshot = row.get("snapshot")
        symbol = row.get("symbol")
        forecasts.append(derive_forecast(
            symbol,
            row.get("technical_analysis"),
            snapshot.get("mid_price") if isinstance(snapshot, dict) else None,
            _issued_at(report, snapshot),
            horizon_seconds,
            run_id,
        ))
    return tuple(forecasts)


def emit_report_forecasts(report, horizon_seconds, journal, run_id=None):
    """Issue every derivable forecast into ``journal`` and report what happened.

    ``journal`` must expose ``append(...)`` compatible with
    :class:`bitpin.research_forecast_journal.JsonlResearchForecastJournal`. The
    journal is injected so this module keeps zero intra-package imports. A failed
    write is counted and surfaced; it never suppresses the research report itself.
    """
    forecasts = derive_report_forecasts(report, horizon_seconds, run_id=run_id)
    effective_run_id = run_id or default_run_id(report)
    summary = {
        "run_id": effective_run_id,
        "horizon_seconds": horizon_seconds,
        "baseline_rule": BASELINE_RULE,
        "forecast_count": len(forecasts),
        "issued_count": 0,
        "not_issued_count": 0,
        "appended_count": 0,
        "duplicate_count": 0,
        "write_error_count": 0,
        "refusal_reason_counts": {},
        "write_errors": [],
        "status": "ok",
        "execution_mode": "paper_only",
        "order_authorized": False,
        "meaning": (
            "research baseline forecast evidence only; not a profit estimate, "
            "trade signal, or order authorization"
        ),
    }
    for forecast in forecasts:
        if forecast["status"] != "issued":
            summary["not_issued_count"] += 1
            reason = forecast["reason"]
            counts = summary["refusal_reason_counts"]
            counts[reason] = counts.get(reason, 0) + 1
            continue
        summary["issued_count"] += 1
        try:
            result = journal.append(
                run_id=effective_run_id,
                symbol=forecast["symbol"],
                issued_at=forecast["issued_at"],
                horizon_seconds=forecast["horizon_seconds"],
                reference_price=forecast["reference_price"],
                forecast_return=forecast["forecast_return"],
                source=forecast["source"],
            )
        except Exception as exc:  # noqa: BLE001 - report every journal failure, never hide it
            summary["write_error_count"] += 1
            summary["status"] = "write_failed"
            summary["write_errors"].append({
                "symbol": forecast["symbol"],
                "error": type(exc).__name__,
            })
            continue
        if result.get("status") == "duplicate":
            summary["duplicate_count"] += 1
        elif result.get("status") == "appended":
            summary["appended_count"] += 1
        else:
            summary["write_error_count"] += 1
            summary["status"] = "write_failed"
            summary["write_errors"].append({
                "symbol": forecast["symbol"],
                "error": "unexpected_journal_status",
            })
    return summary
