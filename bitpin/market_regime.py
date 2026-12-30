"""Deterministic, dependency-free market regime classification.

Consumes ordered CLOSED candles (oldest first). Research only; never authorizes orders.
"""
from math import isfinite, log
from statistics import pstdev
from typing import Mapping


def _close_value(candle):
    value = candle.get("close", candle.get("close_price")) if isinstance(candle, Mapping) else candle
    if isinstance(value, bool):
        raise ValueError("candle close must be a finite positive number")
    try:
        close = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("candle close must be a finite positive number")
    if not isfinite(close) or close <= 0:
        raise ValueError("candle close must be a finite positive number")
    return close


def classify_market_regime(
    candles, *, min_bars=20, trend_move_pct=4.0, trend_efficiency=0.35,
    range_band_pct=1.5, range_efficiency=0.25, high_volatility_pct=2.0,
):
    """Classify a closed-candle window as bullish, bearish, range, volatile or mixed.

    volatility_pct is population standard deviation of per-candle log returns
    in percent (not annualized). Compare only windows with the same interval.
    Caller must supply chronological candles and exclude the forming candle.
    Invalid observations fail closed; they are never silently discarded.
    """
    if isinstance(min_bars, bool) or not isinstance(min_bars, int) or min_bars < 3:
        raise ValueError("min_bars must be an integer >= 3")
    thresholds = (trend_move_pct, trend_efficiency, range_band_pct,
                  range_efficiency, high_volatility_pct)
    for value in thresholds:
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not isfinite(float(value)) or value < 0):
            raise ValueError("classification thresholds must be finite non-negative numbers")
    if trend_efficiency > 1 or range_efficiency > 1:
        raise ValueError("efficiency thresholds must be between 0 and 1")
    try:
        rows = list(candles)
    except TypeError:
        raise ValueError("candles must be an ordered iterable")
    if len(rows) < min_bars:
        raise ValueError("insufficient candles: need at least %d" % min_bars)

    closes = [_close_value(row) for row in rows]
    returns = [log(current / previous) for previous, current in zip(closes, closes[1:])]
    path_length = sum(abs(value) for value in returns)
    net_log_return = log(closes[-1] / closes[0])
    efficiency = abs(net_log_return) / path_length if path_length else 0.0
    net_change_pct = (closes[-1] / closes[0] - 1.0) * 100.0
    volatility_pct = pstdev(returns) * 100.0 if len(returns) > 1 else 0.0

    if volatility_pct >= high_volatility_pct:
        regime, reason = "volatile", "per-candle return dispersion exceeds threshold"
    elif net_change_pct >= trend_move_pct and efficiency >= trend_efficiency:
        regime, reason = "bullish", "positive net move with directional efficiency"
    elif net_change_pct <= -trend_move_pct and efficiency >= trend_efficiency:
        regime, reason = "bearish", "negative net move with directional efficiency"
    elif abs(net_change_pct) <= range_band_pct and efficiency <= range_efficiency:
        regime, reason = "range", "small net move with low directional efficiency"
    else:
        regime, reason = "mixed", "no configured regime threshold was met"

    return {
        "regime": regime, "bars": len(closes), "net_change_pct": net_change_pct,
        "directional_efficiency": efficiency, "volatility_pct": volatility_pct,
        "volatility_measure": "population_stddev_of_per_candle_log_returns_pct",
        "reason": reason, "research_only": True, "order_authorized": False,
    }
