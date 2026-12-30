"""Conservative OHLCV validation and multi-timeframe technical observations.

Indicators are descriptive features, not trading signals or order authorization.
Only fully closed candles with valid source timestamps are analyzed.
"""
from decimal import Decimal, InvalidOperation
import hashlib
import math
from types import MappingProxyType


_TIMEFRAMES = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800,
               "1h": 3600, "3h": 10800, "4h": 14400, "6h": 21600,
               "1d": 86400, "1w": 604800, "1M": 2592000}
_ANALYSIS_TIMEFRAMES = ("1m", "5m", "15m", "1h", "4h", "1d")
_INTRADAY_TIMEFRAMES = ("1m", "5m", "15m")
_HIGHER_TIMEFRAMES = ("1h", "4h", "1d")

# Single source of truth for the intraday scoring weights. Declaration order is
# part of the identity: the emitted block, the derived weight_set_id and the
# score all read from this one immutable mapping, so they cannot drift.
_TREND_WEIGHTS = MappingProxyType({"1m": 1, "5m": 2, "15m": 3})
WEIGHT_SCHEMA_VERSION = 1


def _weight_set_id(weights):
    """Deterministic id of a weight map, sensitive to both key order and values."""
    canonical = ";".join(f"{key}={weights[key]}" for key in weights)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"trend-weights-{digest[:16]}"


TREND_WEIGHT_SET_ID = _weight_set_id(_TREND_WEIGHTS)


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


def _ema(values, period):
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1.0)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def _rsi(values, period=14):
    if len(values) <= period:
        return None
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        avg_gain = ((period - 1) * avg_gain + gain) / period
        avg_loss = ((period - 1) * avg_loss + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def _analyze_one(rows, timeframe, now):
    seconds = _TIMEFRAMES[timeframe]
    raw = list(rows) if isinstance(rows, (list, tuple)) else []
    valid, invalid = [], 0
    resolution_missing, resolution_mismatch = 0, 0
    numeric_range_invalid = False
    for row in raw[:500]:
        if not isinstance(row, dict):
            invalid += 1
            continue
        returned_resolution = row.get("resolution")
        if returned_resolution in (None, ""):
            resolution_missing += 1
            invalid += 1
            continue
        if str(returned_resolution) != timeframe:
            resolution_mismatch += 1
            invalid += 1
            continue
        stamp = _timestamp(row)
        values = {key: _decimal(row.get(key)) for key in ("open", "high", "low", "close", "volume")}
        if stamp is None or any(value is None for value in values.values()):
            invalid += 1
            continue
        # Reject finite Decimals that cannot be represented safely by the
        # float-based indicator calculations. Do this before OHLC comparisons:
        # otherwise an overflowing close may be silently discarded as malformed
        # OHLC while the remaining candles make the timeframe look available.
        try:
            numeric_values = [float(value) for value in values.values()]
        except (OverflowError, TypeError, ValueError):
            numeric_range_invalid = True
            break
        if not all(math.isfinite(value) for value in numeric_values):
            numeric_range_invalid = True
            break
        if (any(values[key] <= 0 for key in ("open", "high", "low", "close"))
                or values["volume"] < 0
                or values["high"] < max(values["open"], values["close"], values["low"])
                or values["low"] > min(values["open"], values["close"], values["high"])):
            invalid += 1
            continue
        if stamp > now + 5:
            invalid += 1
            continue
        if stamp + seconds > now:
            continue
        valid.append((stamp, values))
    if numeric_range_invalid:
        return {
            "status": "invalid_numeric_range", "timeframe": timeframe,
            "raw_count": len(raw), "closed_candle_count": 0,
            "invalid_count": invalid + 1,
            "duplicate_timestamp_count": 0,
            "resolution_missing_count": resolution_missing,
            "resolution_mismatch_count": resolution_mismatch,
            "quality_flags": ["candle_numeric_out_of_range"],
            "latest_candle_age_seconds": None,
        }
    valid.sort(key=lambda item: item[0])
    unique, seen = [], set()
    duplicate_count = 0
    for item in valid:
        if item[0] in seen:
            duplicate_count += 1
            continue
        seen.add(item[0])
        unique.append(item)
    valid = unique
    if not valid:
        resolution_unverified = bool(resolution_missing or resolution_mismatch)
        return {"status": "resolution_unverified" if resolution_unverified else "insufficient_data",
                "timeframe": timeframe, "raw_count": len(raw), "closed_candle_count": 0,
                "invalid_count": invalid, "duplicate_timestamp_count": duplicate_count,
                "resolution_missing_count": resolution_missing,
                "resolution_mismatch_count": resolution_mismatch,
                "quality_flags": ["candle_resolution_unverified"] if resolution_unverified else [],
                "latest_candle_age_seconds": None}
    stamps = [item[0] for item in valid]
    try:
        closes = [float(item[1]["close"]) for item in valid]
        highs = [float(item[1]["high"]) for item in valid]
        lows = [float(item[1]["low"]) for item in valid]
        volumes = [float(item[1]["volume"]) for item in valid]
    except (OverflowError, TypeError, ValueError):
        return {
            "status": "invalid_numeric_range", "timeframe": timeframe,
            "raw_count": len(raw), "closed_candle_count": 0,
            "invalid_count": invalid + len(valid),
            "duplicate_timestamp_count": duplicate_count,
            "resolution_missing_count": resolution_missing,
            "resolution_mismatch_count": resolution_mismatch,
            "quality_flags": ["candle_numeric_out_of_range"],
            "latest_candle_age_seconds": None,
        }
    if not all(math.isfinite(value) for values in (closes, highs, lows, volumes) for value in values):
        return {
            "status": "invalid_numeric_range", "timeframe": timeframe,
            "raw_count": len(raw), "closed_candle_count": 0,
            "invalid_count": invalid + len(valid),
            "duplicate_timestamp_count": duplicate_count,
            "resolution_missing_count": resolution_missing,
            "resolution_mismatch_count": resolution_mismatch,
            "quality_flags": ["candle_numeric_out_of_range"],
            "latest_candle_age_seconds": None,
        }
    latest_age = now - stamps[-1]
    intervals = [right - left for left, right in zip(stamps, stamps[1:])]
    gaps = sum(1 for interval in intervals if interval > seconds * 1.5)
    sorted_intervals = sorted(intervals)
    median_interval = (sorted_intervals[len(sorted_intervals) // 2]
                       if sorted_intervals else None)
    max_interval = max(intervals, default=None)
    gap_limit = max(2, int(len(valid) * 0.05))
    quality_flags = []
    if resolution_missing or resolution_mismatch:
        quality_flags.append("candle_resolution_unverified")
    if latest_age > seconds * 2:
        quality_flags.append("latest_closed_candle_stale")
    if gaps > gap_limit:
        quality_flags.append("excessive_candle_gaps")
    if len(valid) < 50:
        quality_flags.append("insufficient_history")
    status = ("resolution_unverified" if "candle_resolution_unverified" in quality_flags else
              "stale" if "latest_closed_candle_stale" in quality_flags else
              "gappy" if "excessive_candle_gaps" in quality_flags else
              "insufficient_history" if "insufficient_history" in quality_flags else "available")
    ema20, ema50 = _ema(closes, 20), _ema(closes, 50)
    rsi14 = _rsi(closes, 14)
    atr14 = None
    if len(valid) > 14:
        true_ranges = []
        for index in range(1, len(valid)):
            true_ranges.append(max(
                highs[index] - lows[index],
                abs(highs[index] - closes[index - 1]),
                abs(lows[index] - closes[index - 1]),
            ))
        atr14 = sum(true_ranges[-14:]) / 14
    trend = "unknown"
    if ema20 is not None and ema50 is not None:
        trend = ("bullish" if closes[-1] > ema20 > ema50 else
                 "bearish" if closes[-1] < ema20 < ema50 else "mixed")
    return {
        "status": status, "timeframe": timeframe,
        "raw_count": len(raw), "closed_candle_count": len(valid),
        "invalid_count": invalid, "duplicate_timestamp_count": duplicate_count,
        "resolution_missing_count": resolution_missing,
        "resolution_mismatch_count": resolution_mismatch,
        "quality_flags": quality_flags, "gap_count": gaps, "latest_candle_age_seconds": latest_age,
        # Cadence diagnostics distinguish sparse exchange activity from a timestamp /
        # response-window problem without inventing candles or changing eligibility.
        "first_candle_timestamp": stamps[0], "latest_candle_timestamp": stamps[-1],
        "expected_interval_seconds": seconds, "median_observed_interval_seconds": median_interval,
        "max_observed_interval_seconds": max_interval,
        "median_cadence_ratio": (median_interval / seconds) if median_interval is not None else None,
        "last_close": closes[-1], "ema20": ema20, "ema50": ema50,
        "rsi14": rsi14, "atr14": atr14,
        "atr14_percent": (atr14 / closes[-1] * 100.0) if atr14 is not None and closes[-1] > 0 else None,
        "trend": trend, "volume_last": volumes[-1],
        "volume_mean_20": sum(volumes[-20:]) / min(20, len(volumes)),
        "volume_semantics": "raw_exchange_candle_volume_unit_unverified",
    }


def analyze_multi_timeframe_candles(candles_by_timeframe, now):
    """Analyze supported timeframe snapshots; missing feeds remain explicitly unknown."""
    if isinstance(now, bool) or not isinstance(now, (int, float)) or now <= 0:
        raise ValueError("now must be a positive finite Unix timestamp")
    try:
        now_value = float(now)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("now must be a positive finite Unix timestamp")
    if not math.isfinite(now_value):
        raise ValueError("now must be a positive finite Unix timestamp")
    if not isinstance(candles_by_timeframe, dict):
        raise ValueError("candles_by_timeframe must be a mapping")
    results = {}
    for timeframe in _ANALYSIS_TIMEFRAMES:
        rows = candles_by_timeframe.get(timeframe)
        results[timeframe] = _analyze_one(rows, timeframe, now_value) if rows is not None else {
            "status": "unavailable", "timeframe": timeframe,
            "raw_count": 0, "closed_candle_count": 0,
            "invalid_count": 0, "latest_candle_age_seconds": None,
        }
    core = _INTRADAY_TIMEFRAMES
    usable = [results[key] for key in core if results[key]["status"] == "available"]
    trends = [row["trend"] for row in usable if row["trend"] != "unknown"]
    aligned = len(usable) == len(core) and len(trends) == len(core) and len(set(trends)) == 1
    weights = _TREND_WEIGHTS
    weighted_trend = sum(
        weights[key] * (1 if results[key]["trend"] == "bullish" else
                        -1 if results[key]["trend"] == "bearish" else 0)
        for key in core if results[key]["status"] == "available"
    )
    available_weight = sum(weights[key] for key in core if results[key]["status"] == "available")
    technical_score = (round(50 + 30 * weighted_trend / available_weight)
                       if available_weight else None)
    # Keep hourly context separate from the intraday score.
    intraday_direction = ("bullish" if weighted_trend > 0 else
                          "bearish" if weighted_trend < 0 else "mixed")
    hourly = results["1h"]
    hourly_trend = hourly.get("trend", "unknown")
    hourly_confirms = (
        hourly_trend == intraday_direction
        if hourly.get("status") == "available"
        and hourly_trend in ("bullish", "bearish")
        and intraday_direction in ("bullish", "bearish")
        else None
    )
    momentum_by_timeframe = {}
    volatility_by_timeframe = {}
    momentum_directions = []
    for timeframe, details in results.items():
        rsi = details.get("rsi14") if details.get("status") == "available" else None
        if rsi is None or not math.isfinite(rsi):
            momentum_state = "unavailable"
        elif rsi >= 70:
            momentum_state = "overbought_range"
        elif rsi <= 30:
            momentum_state = "oversold_range"
        elif rsi > 50:
            momentum_state = "positive"
        elif rsi < 50:
            momentum_state = "negative"
        else:
            momentum_state = "neutral"
        momentum_by_timeframe[timeframe] = {
            "rsi14": rsi,
            "state": momentum_state,
        }
        if momentum_state in ("positive", "overbought_range"):
            momentum_directions.append("positive")
        elif momentum_state in ("negative", "oversold_range"):
            momentum_directions.append("negative")
        atr_pct = details.get("atr14_percent") if details.get("status") == "available" else None
        volatility_by_timeframe[timeframe] = {
            "atr14_percent": atr_pct if atr_pct is not None and math.isfinite(atr_pct) else None,
            "status": "available" if atr_pct is not None and math.isfinite(atr_pct) else "unavailable",
        }
    momentum_alignment = (
        "positive" if momentum_directions and all(x == "positive" for x in momentum_directions)
        else "negative" if momentum_directions and all(x == "negative" for x in momentum_directions)
        else "mixed_or_incomplete"
    )
    return {
        "status": "available" if len(usable) == len(core) else "partial" if usable else "unavailable",
        "timeframes": results,
        "trend_alignment": "aligned" if aligned else "mixed_or_incomplete",
        "technical_opportunity": {
            "score": technical_score,
            # This is data coverage, not confidence in a future return or trend outcome.
            "data_coverage_pct": round(100 * len(usable) / len(core)),
            "confidence_pct": round(100 * len(usable) / len(core)),  # legacy alias; use data_coverage_pct
            "weighting": dict(_TREND_WEIGHTS),
            "weight_set_id": TREND_WEIGHT_SET_ID,
            "weight_schema_version": WEIGHT_SCHEMA_VERSION,
            "trend_components": {
                timeframe: {
                    "status": results[timeframe]["status"],
                    "trend": results[timeframe].get("trend", "unknown"),
                    "role": "intraday_score_component" if timeframe in core else "higher_timeframe_context_only",
                    "weight": weights.get(timeframe),
                    "weighted_contribution": (
                        weights[timeframe] * (1 if results[timeframe].get("trend") == "bullish"
                                               else -1 if results[timeframe].get("trend") == "bearish"
                                               else 0)
                        if timeframe in core and results[timeframe]["status"] == "available"
                        else None
                    ),
                }
                for timeframe in _ANALYSIS_TIMEFRAMES
            },
            "weighted_trend_total": weighted_trend,
            "available_trend_weight": available_weight,
            "intraday_direction": intraday_direction,
            "meaning": "heuristic trend-consistency ranking only; not a return probability or trade signal",
        },
        "higher_timeframe_context": {
            "timeframe": "1h",
            "status": hourly.get("status", "unavailable"),
            "trend": hourly_trend,
            "confirms_intraday_direction": hourly_confirms,
            "rsi14": hourly.get("rsi14"),
            "atr14_percent": hourly.get("atr14_percent"),
            "meaning": "hourly context only; does not alter intraday score or paper eligibility",
        },
        "higher_timeframe_contexts": {
            timeframe: {
                "status": results[timeframe].get("status", "unavailable"),
                "trend": results[timeframe].get("trend", "unknown"),
                "rsi14": results[timeframe].get("rsi14"),
                "atr14_percent": results[timeframe].get("atr14_percent"),
                "meaning": "context only; does not alter the intraday score or paper eligibility",
            }
            for timeframe in _HIGHER_TIMEFRAMES
        },
        "momentum_context": {
            "timeframes": momentum_by_timeframe,
            "alignment": momentum_alignment,
            "meaning": "RSI14 descriptive ranges; not a buy/sell signal",
        },
        "volatility_context": {
            "timeframes": volatility_by_timeframe,
            "meaning": "ATR14 as percent of close; descriptive volatility, no universal risk threshold assumed",
        },
        "interpretation": "descriptive_technical_features_not_a_trade_signal",
        "execution_mode": "paper_only", "order_authorized": False,
    }
