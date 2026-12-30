"""Resolve journaled research-baseline forecasts against later public closes.

This module is the calibration half of the forecast journal: it compares a stored
forecast with the price that the same public market actually printed at the end of
the forecast horizon. Its output is **research evidence**, not a profitability
claim and not an order authorization.

Resolution rule (``RESOLUTION_RULE``):

    target_at        = issued_at + horizon_seconds
    realized_candle  = the closed candle whose interval contains target_at
    realized_return  = (realized_close - reference_price) / reference_price

A candle interval is ``[ts, ts + timeframe_seconds)``. Only candles that are both
closed by ``evaluated_at`` and explicitly labelled with the requested resolution are
used. Nothing is interpolated, extrapolated, or filled from a neighbouring candle;
a record that cannot be resolved keeps an explicit status and is never dropped.

Every unresolved record carries one named reason:

==============================  =============================================
``unresolved_horizon_pending``   the horizon has not elapsed yet
``unresolved_horizon_shorter_than_timeframe``
                                 the requested candle is coarser than the horizon
``unresolved_missing_price``     no closed candle covers ``target_at``
``unresolved_stale``             the covering candle has not closed yet
``unresolved_invalid_record``    the stored record cannot be evaluated
==============================  =============================================

This module is stdlib-only and imports nothing from the package, so it cannot
reach a broker, runner, wallet, notification, or model path.
"""
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import statistics


RESOLUTION_RULE = "journal_close_at_horizon_v1"
DEFAULT_TIMEFRAME = "1m"
MIN_SAMPLE_FOR_VERDICT = 20
MAX_MIN_SAMPLE = 10000
_MAX_CANDLE_ROWS = 2000
_FUTURE_TOLERANCE_SECONDS = 5.0

TIMEFRAME_SECONDS = {
    "1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600,
    "3h": 10800, "4h": 14400, "6h": 21600, "1d": 86400,
}

STATUS_RESOLVED = "resolved"
STATUS_HORIZON_PENDING = "unresolved_horizon_pending"
STATUS_HORIZON_SHORTER_THAN_TIMEFRAME = "unresolved_horizon_shorter_than_timeframe"
STATUS_MISSING_PRICE = "unresolved_missing_price"
STATUS_STALE = "unresolved_stale"
STATUS_INVALID_RECORD = "unresolved_invalid_record"

VERDICT_INSUFFICIENT_SAMPLE = "insufficient_sample"
VERDICT_DESCRIPTIVE_ONLY = "descriptive_evidence_only"

MEANING = (
    "research calibration evidence only; not a profitability claim, "
    "trade signal, or order authorization"
)


def _finite_number(value):
    """Return ``value`` as a finite float, or ``None`` when it is not usable."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        try:
            return float(value)
        except (OverflowError, ValueError):
            return None
    if not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() else None


def _timestamp(row):
    value = (row.get("ts") if row.get("ts") not in (None, "") else row.get("time")) if isinstance(row, dict) else None
    if isinstance(value, bool) or value is None:
        return None
    try:
        stamp = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    if not math.isfinite(stamp) or stamp <= 0:
        return None
    if stamp > 100000000000:
        stamp /= 1000.0
    return stamp if math.isfinite(stamp) else None


def _fingerprint(records):
    """Stable digest of the evaluated records, so a caller can prove they were not changed."""
    try:
        canonical = json.dumps(records, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=True, default=str)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _record_fields(record):
    """Extract the fields resolution needs, or ``None`` when the record is unusable."""
    if not isinstance(record, dict):
        return None
    symbol = record.get("symbol")
    issued_at = _finite_number(record.get("issued_at"))
    reference_price = _finite_number(record.get("reference_price"))
    forecast_return = _finite_number(record.get("forecast_return"))
    horizon = record.get("horizon_seconds")
    if not isinstance(symbol, str) or not symbol:
        return None
    if issued_at is None or issued_at < 0:
        return None
    if reference_price is None or reference_price <= 0:
        return None
    if forecast_return is None:
        return None
    if type(horizon) is not int or horizon < 1:
        return None
    return symbol, issued_at, reference_price, forecast_return, horizon


def _closed_candles(rows, timeframe, evaluated_at):
    """Return ``(closed, forming_start, invalid_rows)`` for one symbol."""
    seconds = TIMEFRAME_SECONDS[timeframe]
    closed, forming_start, invalid = [], None, 0
    if not isinstance(rows, (list, tuple)):
        return (), None, 0
    for row in rows[:_MAX_CANDLE_ROWS]:
        if not isinstance(row, dict):
            invalid += 1
            continue
        returned_resolution = row.get("resolution")
        if returned_resolution in (None, "") or str(returned_resolution) != timeframe:
            invalid += 1
            continue
        stamp = _timestamp(row)
        close = _decimal(row.get("close"))
        if stamp is None or close is None or close <= 0:
            invalid += 1
            continue
        if stamp > evaluated_at + _FUTURE_TOLERANCE_SECONDS:
            invalid += 1
            continue
        if stamp + seconds > evaluated_at:
            if forming_start is None or stamp > forming_start:
                forming_start = stamp
            continue
        closed.append((stamp, float(close)))
    closed.sort()
    return tuple(closed), forming_start, invalid


def _covers(stamp, seconds, target_at):
    return stamp <= target_at < stamp + seconds


def _spearman(forecasts, realized):
    """Tie-aware Spearman rank correlation, or ``(None, reason)`` when undefined."""
    count = len(forecasts)
    if count < 3:
        return None, "insufficient_sample"

    def ranks(values):
        order = sorted(range(len(values)), key=lambda index: values[index])
        out = [0.0] * len(values)
        position = 0
        while position < len(order):
            end = position
            while end + 1 < len(order) and values[order[end + 1]] == values[order[position]]:
                end += 1
            average = (position + end) / 2.0 + 1.0
            for index in range(position, end + 1):
                out[order[index]] = average
            position = end + 1
        return out

    x_ranks, y_ranks = ranks(forecasts), ranks(realized)
    mean_x = sum(x_ranks) / count
    mean_y = sum(y_ranks) / count
    covariance = sum((x - mean_x) * (y - mean_y) for x, y in zip(x_ranks, y_ranks))
    variance_x = sum((x - mean_x) ** 2 for x in x_ranks)
    variance_y = sum((y - mean_y) ** 2 for y in y_ranks)
    if variance_x <= 0 or variance_y <= 0:
        return None, "zero_variance"
    return covariance / math.sqrt(variance_x * variance_y), "computed"


def _result(record, status, target_at=None, detail=None):
    fields = _record_fields(record)
    out = {
        "status": status,
        "symbol": fields[0] if fields else (record.get("symbol")
                                            if isinstance(record, dict) else None),
        "issued_at": fields[1] if fields else None,
        "horizon_seconds": fields[4] if fields else None,
        "target_at": target_at,
        "reference_price": fields[2] if fields else None,
        "forecast_return": fields[3] if fields else None,
        "realized_at": None,
        "realized_close": None,
        "realized_return": None,
        "hit": None,
        "detail": detail,
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    return out


def evaluate_forecasts(records, candles_by_symbol, evaluated_at,
                       timeframe=DEFAULT_TIMEFRAME, min_sample=MIN_SAMPLE_FOR_VERDICT):
    """Resolve each stored forecast against public closes observed by ``evaluated_at``.

    ``records`` are journal records exactly as ``inspect()`` returned them; this
    function only reads them. ``candles_by_symbol`` maps a symbol to public OHLCV
    rows in ``timeframe``. Nothing is written, fetched, or authorized here.
    """
    evaluated_at = _finite_number(evaluated_at)
    if evaluated_at is None or evaluated_at <= 0:
        raise ValueError("evaluated_at must be a positive finite epoch timestamp")
    if timeframe not in TIMEFRAME_SECONDS:
        raise ValueError("unsupported evaluation timeframe")
    if type(min_sample) is not int or not 1 <= min_sample <= MAX_MIN_SAMPLE:
        raise ValueError("min_sample is outside its allowed range")
    if not isinstance(candles_by_symbol, dict):
        raise ValueError("candles_by_symbol must be a mapping")
    items = tuple(records) if isinstance(records, (list, tuple)) else ()

    fingerprint = _fingerprint(items)
    seconds = TIMEFRAME_SECONDS[timeframe]
    status_counts, candle_diagnostics = {}, {}
    resolved_forecasts, resolved_realized = [], []
    results = []

    for record in items:
        fields = _record_fields(record)
        if fields is None:
            status_counts[STATUS_INVALID_RECORD] = status_counts.get(STATUS_INVALID_RECORD, 0) + 1
            results.append(_result(record, STATUS_INVALID_RECORD, detail="invalid_stored_record"))
            continue
        symbol, issued_at, reference_price, forecast_return, horizon = fields
        target_at = issued_at + horizon

        if target_at > evaluated_at:
            status_counts[STATUS_HORIZON_PENDING] = status_counts.get(STATUS_HORIZON_PENDING, 0) + 1
            results.append(_result(record, STATUS_HORIZON_PENDING, target_at))
            continue
        if horizon < seconds:
            status_counts[STATUS_HORIZON_SHORTER_THAN_TIMEFRAME] = (
                status_counts.get(STATUS_HORIZON_SHORTER_THAN_TIMEFRAME, 0) + 1)
            results.append(_result(record, STATUS_HORIZON_SHORTER_THAN_TIMEFRAME, target_at))
            continue

        closed, forming_start, invalid_rows = _closed_candles(
            candles_by_symbol.get(symbol), timeframe, evaluated_at)
        diagnostics = candle_diagnostics.setdefault(symbol, {
            "closed_candle_count": len(closed),
            "invalid_row_count": 0,
            "newest_closed_at": closed[-1][0] if closed else None,
            "forming_candle_start": forming_start,
        })
        diagnostics["invalid_row_count"] += invalid_rows

        covering = next(((stamp, close) for stamp, close in closed
                         if _covers(stamp, seconds, target_at)), None)
        if covering is not None:
            realized_at, realized_close = covering
            realized_return = (realized_close - reference_price) / reference_price
            hit = ((forecast_return > 0 and realized_return > 0)
                   or (forecast_return < 0 and realized_return < 0))
            status_counts[STATUS_RESOLVED] = status_counts.get(STATUS_RESOLVED, 0) + 1
            detail = _result(record, STATUS_RESOLVED, target_at)
            detail.update({
                "realized_at": realized_at,
                "realized_close": realized_close,
                "realized_return": realized_return,
                "hit": hit,
            })
            resolved_forecasts.append(forecast_return)
            resolved_realized.append(realized_return)
            results.append(detail)
            continue

        if forming_start is not None and _covers(forming_start, seconds, target_at):
            status = STATUS_STALE
        else:
            status = STATUS_MISSING_PRICE
        status_counts[status] = status_counts.get(status, 0) + 1
        results.append(_result(record, status, target_at))

    resolved_count = status_counts.get(STATUS_RESOLVED, 0)
    total = len(items)
    hit_count = sum(1 for row in results if row["status"] == STATUS_RESOLVED and row["hit"])
    rank_statistic, rank_status = _spearman(resolved_forecasts, resolved_realized)
    verdict = (VERDICT_INSUFFICIENT_SAMPLE if resolved_count < min_sample
               else VERDICT_DESCRIPTIVE_ONLY)

    return {
        "schema_version": 1,
        "resolution_rule": RESOLUTION_RULE,
        "timeframe": timeframe,
        "timeframe_seconds": seconds,
        "evaluated_at": evaluated_at,
        "record_count": total,
        "resolved_count": resolved_count,
        "unresolved_count": total - resolved_count,
        "coverage": (resolved_count / total) if total else 0.0,
        "status_counts": status_counts,
        "hit_count": hit_count,
        "hit_rate": (hit_count / resolved_count) if resolved_count else None,
        "median_forward_return": (statistics.median(resolved_realized)
                                  if resolved_realized else None),
        "rank_statistic": rank_statistic,
        "rank_statistic_status": rank_status,
        "min_sample_for_verdict": min_sample,
        "verdict": verdict,
        "verdict_reason": (
            "resolved forecasts: %d; minimum for a verdict: %d" % (resolved_count, min_sample)
        ),
        "candle_diagnostics": candle_diagnostics,
        "journal_fingerprint": fingerprint,
        "records": results,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "meaning": MEANING,
    }
