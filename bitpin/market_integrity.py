"""Heuristic-only market integrity observations for Bitpin public data.

This module does not prove wash trading, spoofing, layering, or manipulation.
It summarizes recent public trade prints and one order-book snapshot. Identity-
level trade linkage and order-book event deltas are not available here.
"""
from collections import Counter
from decimal import Decimal, InvalidOperation
from itertools import islice
import math


def _d(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return out if out.is_finite() else None




def _representable_market_value(value):
    """Whether a finite Decimal is safe for downstream float/Decimal metrics."""
    if value is None or not value.is_finite():
        return False
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError):
        return False
    return math.isfinite(converted) and (value == 0 or converted != 0.0)


def _epoch(value):
    number = _d(value)
    if number is None or number <= 0:
        return None
    try:
        stamp = float(number)
    except (OverflowError, TypeError, ValueError):
        return None
    if not math.isfinite(stamp):
        return None
    if stamp > 100000000000:
        stamp /= 1000.0
    return stamp if math.isfinite(stamp) else None


def _levels(rows, reverse, max_levels=5000):
    """Parse at most max_levels book rows, even for direct callers."""
    out = []
    for row in islice(rows or (), max_levels):
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        price, amount = _d(row[0]), _d(row[1])
        if (price is not None and amount is not None and price > 0 and amount > 0
                and _representable_market_value(price)
                and _representable_market_value(amount)):
            out.append((price, amount))
    out.sort(key=lambda x: x[0], reverse=reverse)
    return out


def analyze_market_integrity(trades, bids, asks, now_ts, max_age_seconds=300,
                             max_trades=500):
    """Return bounded, non-authoritative trade/book diagnostics.

    Trades use Bitpin's public matches shape: price, base_amount, quote_amount,
    side, time and optional id. Missing/invalid/stale prints are not fabricated.
    """
    now = _epoch(now_ts)
    if now is None:
        raise ValueError("now_ts must be a positive finite epoch timestamp")
    try:
        max_age_value = float(max_age_seconds)
    except (OverflowError, TypeError, ValueError):
        max_age_value = math.nan
    if (isinstance(max_age_seconds, bool)
            or not isinstance(max_age_seconds, (int, float))
            or not math.isfinite(max_age_value)
            or max_age_value <= 0):
        raise ValueError("max_age_seconds must be a positive finite number")
    if isinstance(max_trades, bool) or not isinstance(max_trades, int) or not 1 <= max_trades <= 2000:
        raise ValueError("max_trades must be an integer from 1 to 2000")

    # Accept streaming iterables without materializing an unbounded response.
    try:
        raw = list(islice(iter(trades), max_trades))
    except TypeError:
        raw = []
    valid, stale_count, invalid_count, future_count = [], 0, 0, 0
    for row in raw:
        if not isinstance(row, dict):
            invalid_count += 1
            continue
        price, base = _d(row.get("price")), _d(row.get("base_amount"))
        quote = _d(row.get("quote_amount"))
        side = str(row.get("side", "")).strip().lower()
        stamp = _epoch(row.get("time", row.get("timestamp")))
        if (price is None or base is None or price <= 0 or base <= 0
                or not _representable_market_value(price)
                or not _representable_market_value(base)
                or side not in ("buy", "sell") or stamp is None):
            invalid_count += 1
            continue
        if stamp > now + 5:
            future_count += 1
            continue
        if now - stamp > max_age_seconds:
            stale_count += 1
            continue
        if quote is None or quote <= 0:
            quote = price * base
        if not _representable_market_value(quote):
            invalid_count += 1
            continue
        valid.append({"id": str(row.get("id") or ""), "price": price, "base": base,
                      "quote": quote, "side": side, "time": stamp})

    valid.sort(key=lambda x: x["time"])
    buys = sum((x["quote"] for x in valid if x["side"] == "buy"), Decimal(0))
    sells = sum((x["quote"] for x in valid if x["side"] == "sell"), Decimal(0))
    total = buys + sells
    largest = max((x["quote"] for x in valid), default=Decimal(0))
    sample_window_seconds = (valid[-1]["time"] - valid[0]["time"]) if len(valid) >= 2 else 0.0
    duplicate_ids = len([ident for ident, n in Counter(x["id"] for x in valid if x["id"]).items() if n > 1])
    fingerprints = Counter((x["price"], x["base"], x["side"]) for x in valid)
    repeated_rows = sum(n for n in fingerprints.values() if n >= 3)
    repeated_ratio = (Decimal(repeated_rows) / Decimal(len(valid))) if valid else None

    bid_rows, ask_rows = _levels(bids, True), _levels(asks, False)
    bid_depth = sum((p * q for p, q in bid_rows), Decimal(0))
    ask_depth = sum((p * q for p, q in ask_rows), Decimal(0))
    book_total = bid_depth + ask_depth
    book_imbalance = ((bid_depth - ask_depth) / book_total) if book_total > 0 else None
    bid_top_share = ((bid_rows[0][0] * bid_rows[0][1] / bid_depth) if bid_depth > 0 else None)
    ask_top_share = ((ask_rows[0][0] * ask_rows[0][1] / ask_depth) if ask_depth > 0 else None)
    buy_share = (buys / total) if total > 0 else None
    largest_share = (largest / total) if total > 0 else None

    flags = []
    if len(valid) < 5:
        status = "insufficient_recent_trade_data"
    else:
        status = "observation_only"
        if buy_share is not None and (buy_share >= Decimal("0.90") or buy_share <= Decimal("0.10")):
            flags.append("extreme_buy_sell_imbalance")
        if largest_share is not None and largest_share >= Decimal("0.35"):
            flags.append("single_print_dominates_recent_volume")
        if repeated_ratio is not None and repeated_ratio >= Decimal("0.40"):
            flags.append("repeated_identical_print_pattern")
        if bid_top_share is not None and bid_top_share >= Decimal("0.80"):
            flags.append("bid_depth_concentrated_at_top_level")
        if ask_top_share is not None and ask_top_share >= Decimal("0.80"):
            flags.append("ask_depth_concentrated_at_top_level")
        if duplicate_ids:
            flags.append("duplicate_trade_ids")
        if flags:
            status = "review_required"

    return {
        "status": status,
        # Keep the strict analysis freshness threshold explicit in reports.
        # Symbol ranking uses a wider 15-minute window only to prioritize reads.
        "max_age_seconds": max_age_seconds,
        "flags": tuple(flags),
        "trade_count": len(valid),
        # This is only the turnover represented by the bounded recent-print sample.
        # It is never a substitute for complete 24-hour quote turnover.
        "sampled_quote_turnover": total,
        "sample_window_seconds": sample_window_seconds,
        "sample_coverage_status": ("bounded_recent_sample" if len(valid) >= 5 else "insufficient_sample"),
        "sample_is_complete_24h_window": False,
        "raw_trade_count": len(raw),
        "stale_trade_count": stale_count,
        "invalid_trade_count": invalid_count,
        "future_trade_count": future_count,
        "duplicate_id_groups": duplicate_ids,
        "buy_quote_volume": buys,
        "sell_quote_volume": sells,
        "buy_volume_share": buy_share,
        "largest_trade_volume_share": largest_share,
        "repeated_print_ratio": repeated_ratio,
        "bid_depth_quote": bid_depth,
        "ask_depth_quote": ask_depth,
        "book_imbalance": book_imbalance,
        "bid_top_level_share": bid_top_share,
        "ask_top_level_share": ask_top_share,
        "limitations": (
            "Heuristics are alerts for review, not proof of manipulation.",
            "Public trade prints do not expose beneficial trader identities.",
            "A single order-book snapshot cannot establish spoofing or layering.",
            "No trade recommendation or order authorization is produced.",
        ),
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
