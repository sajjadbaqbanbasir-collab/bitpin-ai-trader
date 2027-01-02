"""Deterministic OHLCV market-data shock transformations for research stress tests."""
import math
from .backtest import Panel

class MarketStressError(ValueError):
    """Invalid or ambiguous market stress definition."""

def _integer(name, value, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise MarketStressError("%s must be an integer >= %d" % (name, minimum))
    return value

def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MarketStressError("%s must be finite numeric" % name)
    value = float(value)
    if not math.isfinite(value):
        raise MarketStressError("%s must be finite numeric" % name)
    return value

def apply_market_stress(panel, scenario):
    """Return an isolated stressed Panel and explicit assumptions metadata."""
    if not isinstance(panel, Panel) or len(panel) < 3 or not panel.symbols:
        raise MarketStressError("panel must be a non-empty Panel with at least 3 bars")
    if not isinstance(scenario, dict):
        raise MarketStressError("scenario must be a mapping")
    kind = scenario.get("type")
    allowed_by_type = {
        "price_gap": {"type", "start_index", "multiplier", "duration_bars"},
        "flash_crash": {"type", "start_index", "drop_fraction"},
        "market_halt": {"type", "start_index", "duration_bars"},
        "stale_feed": {"type", "start_index", "duration_bars"},
    }
    if kind not in allowed_by_type:
        raise MarketStressError("unsupported market stress type")
    unknown = set(scenario) - allowed_by_type[kind]
    if unknown:
        raise MarketStressError("unsupported fields: %s" % sorted(unknown))
    start = _integer("start_index", scenario.get("start_index"), 1)
    if start >= len(panel):
        raise MarketStressError("start_index must be inside the panel")
    cols = {s: {f: list(panel[s][f]) for f in
                ("open", "high", "low", "close", "volume")} for s in panel.symbols}

    if kind == "price_gap":
        multiplier = _finite("multiplier", scenario.get("multiplier"))
        if multiplier <= 0 or multiplier == 1:
            raise MarketStressError("multiplier must be positive and different from 1")
        duration = scenario.get("duration_bars")
        end = len(panel) if duration is None else min(
            len(panel), start + _integer("duration_bars", duration, 1))
        for s in panel.symbols:
            for field in ("open", "high", "low", "close"):
                for i in range(start, end):
                    if cols[s][field][i] is not None:
                        cols[s][field][i] = float(cols[s][field][i]) * multiplier
        meta = {"type": kind, "start_index": start, "end_index_exclusive": end,
                "multiplier": multiplier, "repricing": "persistent_within_window"}
    elif kind == "flash_crash":
        drop = _finite("drop_fraction", scenario.get("drop_fraction"))
        if not 0 < drop < 1:
            raise MarketStressError("drop_fraction must be strictly between 0 and 1")
        for s in panel.symbols:
            for field in ("open", "high", "low", "close"):
                if cols[s][field][start] is not None:
                    cols[s][field][start] = float(cols[s][field][start]) * (1 - drop)
        meta = {"type": kind, "start_index": start, "end_index_exclusive": start + 1,
                "drop_fraction": drop, "recovery": "original_next_bar_prices"}
    else:
        duration = _integer("duration_bars", scenario.get("duration_bars"), 1)
        end = min(len(panel), start + duration)
        for s in panel.symbols:
            prior = cols[s]["close"][start - 1]
            if prior is None:
                raise MarketStressError("halt/stale feed requires a prior close")
            mark = float(prior)
            for i in range(start, end):
                for field in ("open", "high", "low", "close"):
                    cols[s][field][i] = mark
                cols[s]["volume"][i] = 0.0
        meta = {"type": kind, "start_index": start, "end_index_exclusive": end,
                "duration_bars": end - start, "marking": "frozen_at_last_known_close",
                "tradable_volume": 0.0}
    return Panel(list(panel.ts), cols, panel.res), meta
