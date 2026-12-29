"""Deterministic paper-only execution feasibility for one collected book snapshot.

`simulate_round_trip` walks an already-collected snapshot: a taker buy into
`ask_levels` and the simulated exit into `bid_levels`. It is a pure Decimal
function with no fetching, no exchange client, and no broker/runner import, so a
research caller can price a candidate without gaining any execution path.

Liquidity is read only from the visible levels that are actually walked. Base
volume, candle volume, and bounded trade samples are never converted into book
depth, and every unusable input fails closed with a named status instead of an
invented fill.
"""
from decimal import Decimal, InvalidOperation
import math

MODEL_VERSION = "execution_feasibility_v1"

# Mirrors bitpin.markets.DEFAULT_TAKER_FEE. The value is duplicated so this
# module keeps no exchange imports; a test pins the two constants together.
DEFAULT_TAKER_FEE_RATE = Decimal("0.0035")
DEFAULT_MAX_AGE_SECONDS = 120.0
MAX_LEVELS = 5000

STATUS_OK = "ok"
STATUS_NOT_SIMULATED = "not_simulated"
STATUS_INVALID_NOTIONAL = "invalid_notional"
STATUS_INVALID_BOOK = "invalid_book"
STATUS_EMPTY_BOOK = "empty_book"
STATUS_CROSSED_BOOK = "crossed_book"
STATUS_UNKNOWN_PRICE = "unknown_price"
STATUS_STALE_BOOK = "stale_book"
STATUS_INSUFFICIENT_DEPTH = "insufficient_depth"

FAIL_CLOSED_STATUSES = frozenset({
    STATUS_INVALID_NOTIONAL, STATUS_INVALID_BOOK, STATUS_EMPTY_BOOK,
    STATUS_CROSSED_BOOK, STATUS_UNKNOWN_PRICE, STATUS_STALE_BOOK,
    STATUS_INSUFFICIENT_DEPTH,
})

ASSUMPTIONS = (
    "taker entry spends the target quote notional by walking ask_levels from the top",
    "simulated exit sells the filled base by walking bid_levels from the top",
    "the taker fee is charged on both legs at the configured rate",
    "cost bps are relative to the quote actually spent at entry",
    "slippage bps are measured against the snapshot mid_price on each leg",
    "the snapshot book is the complete visible depth available to this simulation",
)

LIMITATIONS = (
    "no latency, queue position, cancellation, or partial-fill uncertainty is modelled",
    "no market impact beyond the visible levels is modelled",
    "liquidity is never inferred from base volume, candle volume, or trade samples",
    "an exit that reuses the same snapshot does not model intervening book changes",
    "a partial fill can mean the snapshot was truncated at depth_levels, "
    "not that the market itself was thin",
    "the result is descriptive paper-only research data, never an order instruction",
)


def parse_notional(value):
    """Return a positive finite Decimal for a str/Decimal notional, else None.

    Floats, ints, and booleans are rejected so binary floating-point error can
    never enter the simulation.
    """
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, str):
        try:
            result = Decimal(value.strip())
        except (InvalidOperation, ValueError):
            return None
    else:
        return None
    if not result.is_finite() or result <= 0:
        return None
    try:
        if float(result) == 0.0:
            return None
    except (OverflowError, ValueError):
        return None
    return result


def _decimal(value):
    """Strict str/Decimal parse; floats and other types are treated as unknown."""
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, str):
        try:
            result = Decimal(value.strip())
        except (InvalidOperation, ValueError):
            return None
    else:
        return None
    return result if result.is_finite() else None


def _representable(value):
    if value is None or not isinstance(value, Decimal) or not value.is_finite():
        return False
    try:
        converted = float(value)
    except (OverflowError, ValueError):
        return False
    return math.isfinite(converted) and (value == 0 or converted != 0.0)


def _text(value):
    return value if isinstance(value, str) and value.strip() else None


def _epoch(value):
    """Epoch parse for adapter-supplied time fields; floats are accepted here."""
    if isinstance(value, bool):
        return None
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    try:
        stamp = float(number)
    except (OverflowError, ValueError):
        return None
    return stamp if math.isfinite(stamp) and stamp > 0 else None


def _levels(rows):
    """Parse one level list into (price, amount) Decimals, or report why not."""
    if not isinstance(rows, (list, tuple)):
        return None, "book side is not a level list"
    if len(rows) > MAX_LEVELS:
        return None, "book side exceeds the level bound"
    parsed = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            return None, "level row is not a price/amount pair"
        price, amount = _decimal(row[0]), _decimal(row[1])
        if price is None or amount is None:
            return None, "level price or amount is not a finite str/Decimal"
        if price <= 0 or amount <= 0:
            return None, "level price or amount is not positive"
        parsed.append((price, amount))
    return parsed, None


def _monotonic(levels, descending):
    prices = [price for price, _ in levels]
    pairs = zip(prices, prices[1:])
    if descending:
        return all(left >= right for left, right in pairs)
    return all(left <= right for left, right in pairs)


def _book_extent(snapshot):
    """Visible book extent behind a result, computed without raising.

    The recorded extent is the depth this model could actually see, so a later
    reader can re-verify which levels produced a VWAP. `depth_levels` is the
    adapter's per-side truncation bound, kept beside the counts so a partial
    fill is never mistaken for proven market thinness.
    """
    if not isinstance(snapshot, dict):
        return {"best_bid": None, "best_ask": None, "bid_level_count": None,
                "ask_level_count": None, "depth_levels": None}

    def top_of_side(key):
        rows = snapshot.get(key)
        if not isinstance(rows, (list, tuple)):
            return None, None
        top = None
        for row in rows:
            if isinstance(row, (list, tuple)) and len(row) >= 2:
                top = _decimal(row[0])
                break
        return top, len(rows)

    best_bid, bid_count = top_of_side("bid_levels")
    best_ask, ask_count = top_of_side("ask_levels")
    depth = snapshot.get("depth_levels")
    if isinstance(depth, bool) or not isinstance(depth, int) or depth < 1:
        depth = None
    return {"best_bid": best_bid, "best_ask": best_ask,
            "bid_level_count": bid_count, "ask_level_count": ask_count,
            "depth_levels": depth}


def _base_result(status, reason, snapshot, notional, mid, fee_rate, max_age):
    result = {
        "model_version": MODEL_VERSION,
        "status": status,
        "reason": reason,
        "symbol": _text(snapshot.get("symbol")) if isinstance(snapshot, dict) else None,
        "target_notional_quote": notional,
        "mid_price": mid,
        "observation_age_seconds": None,
        "max_age_seconds": Decimal(str(max_age)),
        "taker_fee_rate": fee_rate,
        "filled_base": None,
        "spent_quote": None,
        "entry_vwap": None,
        "entry_slippage_bps": None,
        "entry_fee_quote": None,
        "exit_sold_base": None,
        "received_quote": None,
        "exit_vwap": None,
        "exit_slippage_bps": None,
        "exit_fee_quote": None,
        "unfilled_notional_quote": None,
        "unfilled_base": None,
        "partial_fill": False,
        "entry_levels_consumed": 0,
        "exit_levels_consumed": 0,
        "modeled_taker_fee_quote": None,
        "net_quote": None,
        "total_round_trip_cost_bps": None,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "assumptions": ASSUMPTIONS,
        "limitations": LIMITATIONS,
    }
    result.update(_book_extent(snapshot))
    return result


def not_simulated_feasibility():
    """Result for a research report generated without a configured notional."""
    return _base_result(
        STATUS_NOT_SIMULATED,
        "no target notional configured; execution was not simulated",
        {}, None, None, DEFAULT_TAKER_FEE_RATE, DEFAULT_MAX_AGE_SECONDS,
    )


def simulate_round_trip(snapshot, notional_quote, now_ts,
                        max_age_seconds=DEFAULT_MAX_AGE_SECONDS,
                        taker_fee_rate=DEFAULT_TAKER_FEE_RATE):
    """Simulate one taker buy and its immediate exit on a collected snapshot.

    `now_ts`, `max_age_seconds`, and `taker_fee_rate` are caller configuration and
    raise ValueError when malformed. Every problem with the book or notional is
    reported as a named fail-closed status instead of an estimated fill.
    """
    now = _epoch(now_ts)
    if now is None:
        raise ValueError("now_ts must be a positive finite epoch timestamp")
    try:
        max_age = float(max_age_seconds)
    except (OverflowError, TypeError, ValueError):
        max_age = math.nan
    if (isinstance(max_age_seconds, bool) or not math.isfinite(max_age)
            or max_age <= 0):
        raise ValueError("max_age_seconds must be a positive finite duration")
    fee_rate = _decimal(taker_fee_rate)
    if fee_rate is None or fee_rate < 0 or fee_rate >= 1:
        raise ValueError("taker_fee_rate must be a finite Decimal/str in [0, 1)")

    def failed(status, reason, notional=None, mid=None):
        return _base_result(status, reason, snapshot, notional, mid, fee_rate, max_age)

    notional = parse_notional(notional_quote)
    if notional is None:
        return failed(STATUS_INVALID_NOTIONAL,
                      "notional must be a positive finite str/Decimal value")
    if not isinstance(snapshot, dict):
        return failed(STATUS_INVALID_BOOK, "snapshot must be a mapping", notional)

    ask_levels, ask_error = _levels(snapshot.get("ask_levels"))
    if ask_levels is None:
        return failed(STATUS_INVALID_BOOK, ask_error, notional)
    bid_levels, bid_error = _levels(snapshot.get("bid_levels"))
    if bid_levels is None:
        return failed(STATUS_INVALID_BOOK, bid_error, notional)
    if not ask_levels or not bid_levels:
        return failed(STATUS_EMPTY_BOOK,
                      "one or both book sides carry no usable levels", notional)
    if not _monotonic(ask_levels, descending=False) or not _monotonic(
            bid_levels, descending=True):
        return failed(STATUS_INVALID_BOOK,
                      "book levels are not ordered by price", notional)

    best_bid, best_ask = bid_levels[0][0], ask_levels[0][0]
    if best_bid > best_ask:
        return failed(STATUS_CROSSED_BOOK,
                      "best bid is above best ask", notional)

    mid = _decimal(snapshot.get("mid_price"))
    if mid is None or mid <= 0 or not _representable(mid):
        return failed(STATUS_UNKNOWN_PRICE,
                      "snapshot mid_price is missing or not a positive finite str/Decimal",
                      notional)

    observed_at = _epoch(snapshot.get("observed_at"))
    if observed_at is None:
        return failed(STATUS_STALE_BOOK,
                      "observation timestamp is missing or unusable", notional, mid)
    age = now - observed_at
    if age < 0 or age > max_age:
        return failed(STATUS_STALE_BOOK,
                      "observation is future-dated or older than the freshness bound",
                      notional, mid)

    try:
        filled_base, spent_quote, unfilled_notional, entry_levels = _walk_asks(
            ask_levels, notional)
        received_quote, unfilled_base, exit_levels = _walk_bids(
            bid_levels, filled_base)
        if filled_base <= 0 or spent_quote <= 0:
            return failed(STATUS_INSUFFICIENT_DEPTH,
                          "no ask level could be filled", notional, mid)
        if received_quote <= 0:
            return failed(STATUS_INSUFFICIENT_DEPTH,
                          "no bid level could be filled", notional, mid)
        entry_vwap = spent_quote / filled_base
        exit_vwap = received_quote / (filled_base - unfilled_base)
        entry_slippage_bps = (entry_vwap - mid) / mid * Decimal(10000)
        exit_slippage_bps = (mid - exit_vwap) / mid * Decimal(10000)
        entry_fee_quote = spent_quote * fee_rate
        exit_fee_quote = received_quote * fee_rate
        total_fee_quote = entry_fee_quote + exit_fee_quote
        net_quote = received_quote - exit_fee_quote - spent_quote - entry_fee_quote
        cost_bps = (-net_quote) / spent_quote * Decimal(10000)
    except (InvalidOperation, ZeroDivisionError, OverflowError):
        return failed(STATUS_INVALID_BOOK,
                      "derived values left the supported Decimal range",
                      notional, mid)

    derived = (filled_base, spent_quote, received_quote, entry_vwap, exit_vwap,
               entry_slippage_bps, exit_slippage_bps, entry_fee_quote,
               exit_fee_quote, total_fee_quote, net_quote, cost_bps,
               unfilled_notional, unfilled_base)
    if not all(_representable(value) for value in derived):
        return failed(STATUS_INVALID_BOOK,
                      "derived values are not representable", notional, mid)

    partial = unfilled_notional > 0 or unfilled_base > 0
    result = _base_result(
        STATUS_INSUFFICIENT_DEPTH if partial else STATUS_OK,
        ("visible depth cannot fill the target notional or the full exit"
         if partial else "target notional filled and exited inside visible depth"),
        snapshot, notional, mid, fee_rate, max_age,
    )
    result.update({
        "observation_age_seconds": Decimal(str(round(age, 6))),
        "filled_base": filled_base,
        "spent_quote": spent_quote,
        "entry_vwap": entry_vwap,
        "entry_slippage_bps": entry_slippage_bps,
        "entry_fee_quote": entry_fee_quote,
        "exit_sold_base": filled_base - unfilled_base,
        "received_quote": received_quote,
        "exit_vwap": exit_vwap,
        "exit_slippage_bps": exit_slippage_bps,
        "exit_fee_quote": exit_fee_quote,
        "unfilled_notional_quote": unfilled_notional,
        "unfilled_base": unfilled_base,
        "partial_fill": partial,
        "entry_levels_consumed": entry_levels,
        "exit_levels_consumed": exit_levels,
        "modeled_taker_fee_quote": total_fee_quote,
        "net_quote": net_quote,
        "total_round_trip_cost_bps": cost_bps,
    })
    return result


def _walk_asks(levels, notional):
    """Spend at most `notional` quote by walking asks from the top."""
    remaining = notional
    base = Decimal(0)
    quote = Decimal(0)
    consumed = 0
    for price, amount in levels:
        if remaining <= 0:
            break
        level_quote = price * amount
        if level_quote <= remaining:
            take_quote, take_base = level_quote, amount
        else:
            take_quote, take_base = remaining, remaining / price
        base += take_base
        quote += take_quote
        remaining -= take_quote
        consumed += 1
    return base, quote, remaining, consumed


def _walk_bids(levels, base_amount):
    """Sell `base_amount` by walking bids from the top."""
    remaining = base_amount
    quote = Decimal(0)
    consumed = 0
    for price, amount in levels:
        if remaining <= 0:
            break
        take_base = amount if amount <= remaining else remaining
        quote += take_base * price
        remaining -= take_base
        consumed += 1
    return quote, remaining, consumed
