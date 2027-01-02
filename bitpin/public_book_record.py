"""Record bounded public Bitpin order books into the paper market journal.

This module is deliberately small and injected: it performs no network access,
constructs no exchange client, and has no broker or order capability.
"""
import math
import re
import time
from decimal import Decimal, InvalidOperation

from .market_journal import make_journal_sink

_SYMBOL = re.compile(r"^[A-Z0-9]{2,20}_(?:IRT|USDT)$")


class PublicBookRecordError(ValueError):
    """Invalid recorder configuration or unsafe public book."""


def _stamp(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def _level(row):
    if isinstance(row, dict):
        price = row.get("price")
        amount = row.get("amount", row.get("quantity", row.get("volume")))
    elif isinstance(row, (list, tuple)) and len(row) >= 2:
        price, amount = row[0], row[1]
    else:
        return None
    try:
        p, q = Decimal(str(price)), Decimal(str(amount))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not p.is_finite() or not q.is_finite() or p <= 0 or q <= 0:
        return None
    return p, q


def _book_payload(raw, symbol, depth_levels, now):
    if not isinstance(raw, dict):
        raise PublicBookRecordError("invalid_order_book")
    sides = {}
    for name in ("bids", "asks"):
        rows = raw.get(name)
        if not isinstance(rows, (list, tuple)) or not rows or len(rows) > 1000:
            raise PublicBookRecordError("missing_or_invalid_" + name)
        parsed = [_level(row) for row in rows[:depth_levels]]
        if any(level is None for level in parsed):
            raise PublicBookRecordError("malformed_" + name)
        prices = [level[0] for level in parsed]
        if name == "bids" and any(a < b for a, b in zip(prices, prices[1:])):
            raise PublicBookRecordError("unsorted_bids")
        if name == "asks" and any(a > b for a, b in zip(prices, prices[1:])):
            raise PublicBookRecordError("unsorted_asks")
        sides[name] = parsed
    if sides["bids"][0][0] >= sides["asks"][0][0]:
        raise PublicBookRecordError("crossed_or_locked_book")
    source_time = None
    for key in ("timestamp", "time", "ts"):
        if key in raw:
            source_time = _stamp(raw[key])
            break
    if source_time is None:
        raise PublicBookRecordError("missing_source_timestamp")
    if source_time > now:
        raise PublicBookRecordError("future_source_timestamp")
    payload = {
        "symbol": symbol,
        "bids": [[str(p), str(q)] for p, q in sides["bids"]],
        "asks": [[str(p), str(q)] for p, q in sides["asks"]],
    }
    if source_time is not None:
        payload["timestamp"] = source_time
    return payload


def record_public_books(client, journal, symbols, depth_levels=20, max_symbols=100,
                        clock=None):
    """Record each active IRT/USDT book independently; failed symbols are isolated."""
    if client is None or journal is None:
        raise PublicBookRecordError("client and journal are required")
    if isinstance(depth_levels, bool) or not isinstance(depth_levels, int) or not 1 <= depth_levels <= 50:
        raise PublicBookRecordError("depth_levels must be between 1 and 50")
    if isinstance(max_symbols, bool) or not isinstance(max_symbols, int) or not 1 <= max_symbols <= 500:
        raise PublicBookRecordError("max_symbols must be between 1 and 500")
    if not isinstance(symbols, (list, tuple)) or not symbols:
        raise PublicBookRecordError("at least one symbol is required")
    if len(symbols) > max_symbols:
        raise PublicBookRecordError("symbol count exceeds max_symbols")
    now_fn = clock or time.time
    market_rows = client.markets()
    if isinstance(market_rows, dict):
        market_rows = market_rows.get("results", market_rows.get("markets", ()))
    if not isinstance(market_rows, (list, tuple)):
        raise PublicBookRecordError("invalid_market_catalogue")
    active = {}
    for row in market_rows:
        if not isinstance(row, dict):
            continue
        symbol = row.get("symbol")
        if not isinstance(symbol, str):
            continue
        symbol = symbol.strip().upper()
        if (_SYMBOL.fullmatch(symbol)
                and row.get("tradable", row.get("active", False)) is True
                and row.get("suspended", False) is not True):
            active[symbol] = row
    records, refusals, seen = [], [], set()
    for raw_symbol in symbols:
        symbol = raw_symbol.strip().upper() if isinstance(raw_symbol, str) else ""
        if not _SYMBOL.fullmatch(symbol):
            refusals.append({"symbol": None, "status": "invalid_symbol"})
            continue
        if symbol in seen:
            refusals.append({"symbol": symbol, "status": "duplicate_symbol"})
            continue
        seen.add(symbol)
        if symbol not in active:
            refusals.append({"symbol": symbol, "status": "unknown_or_inactive_market"})
            continue
        try:
            before = _stamp(now_fn())
            if before is None:
                raise PublicBookRecordError("invalid_clock")
            raw = client.orderbook(symbol)
            payload = _book_payload(raw, symbol, depth_levels, before)
            # JsonlMarketJournal stamps receipt time using its own injected clock.
            # Reject backwards clocks before handing it an event.
            after = _stamp(now_fn())
            if after is None or after < before:
                raise PublicBookRecordError("non_monotonic_clock")
            sink = make_journal_sink(journal, symbol)
            sink({"kind": "rest_initial_order_book", "payload": payload})
            records.append(symbol)
        except Exception as exc:
            code = str(exc) if isinstance(exc, PublicBookRecordError) else "public_book_fetch_or_journal_failed"
            refusals.append({"symbol": symbol, "status": code[:80]})
    return {
        "status": "recorded" if records else "no_records",
        "recorded_symbols": records,
        "refusals": refusals,
        "recorded_count": len(records),
        "refused_count": len(refusals),
        "execution_mode": "paper_only",
        "order_authorized": False,
        "profitability_claim": False,
    }
