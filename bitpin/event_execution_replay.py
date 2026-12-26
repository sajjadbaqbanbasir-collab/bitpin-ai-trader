"""Conservative event-time execution estimate from recorded Bitpin book snapshots.

This is a research-only one-snapshot depth walk. It does not reconstruct book
deltas, queue position, cancellations, hidden liquidity, or subsequent fills.
"""
import math
from datetime import datetime
from decimal import Decimal, InvalidOperation


class SnapshotExecutionError(ValueError):
    """Raised when the supplied replay inputs are invalid or unsafe."""


def _number(value, name, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
        raise SnapshotExecutionError("%s must be numeric" % name)
    try:
        decimal_value = Decimal(str(value).strip())
        if not decimal_value.is_finite():
            raise InvalidOperation
        converted = float(decimal_value)
    except (InvalidOperation, OverflowError, TypeError, ValueError):
        raise SnapshotExecutionError("%s is invalid" % name)
    if (not math.isfinite(converted)
            or (decimal_value != 0 and converted == 0.0)
            or (minimum is not None and converted < minimum)):
        raise SnapshotExecutionError("%s is invalid" % name)
    return converted


def _timestamp(value, name):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        stamp = float(value)
        if stamp > 100000000000:
            stamp /= 1000.0
        return _number(stamp, name, 0.000001)
    if isinstance(value, str) and value:
        text = value.strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("timezone missing")
            return parsed.timestamp()
        except (ValueError, OverflowError):
            raise SnapshotExecutionError("%s must be epoch seconds/ms or timezone-aware ISO-8601" % name)
    raise SnapshotExecutionError("%s is missing or invalid" % name)


def _levels(rows, side):
    if not isinstance(rows, (list, tuple)) or not rows:
        raise SnapshotExecutionError("%s side is empty or malformed" % side)
    result = []
    previous = None
    for row in rows:
        if isinstance(row, dict):
            price_value = row.get("price")
            amount_value = row.get("amount", row.get("quantity", row.get("volume")))
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            price_value, amount_value = row[0], row[1]
        else:
            raise SnapshotExecutionError("%s level is malformed" % side)
        price = _number(price_value, "level price", 0.000000000001)
        amount = _number(amount_value, "level amount", 0.000000000001)
        if previous is not None:
            if side == "bids" and price > previous:
                raise SnapshotExecutionError("bid levels are not descending")
            if side == "asks" and price < previous:
                raise SnapshotExecutionError("ask levels are not ascending")
        previous = price
        result.append((price, amount))
    return result


def _validated_snapshot(event, symbol, max_age_seconds):
    if not isinstance(event, dict):
        raise SnapshotExecutionError("event must be a mapping")
    if event.get("schema_version") != 1 or event.get("source") != "bitpin_public_market":
        raise SnapshotExecutionError("untrusted journal provenance")
    if event.get("status") != "recorded":
        raise SnapshotExecutionError("event is not recorded")
    if event.get("event_type") not in (
        "rest_initial_order_book", "websocket_order_book_snapshot",
        "rest_resync_order_book",
    ):
        raise SnapshotExecutionError("unsupported event type")
    if event.get("symbol") != symbol:
        raise SnapshotExecutionError("symbol mismatch")
    received = _timestamp(event.get("received_at"), "received_at")
    source = _timestamp(event.get("source_timestamp"), "source_timestamp")
    age = received - source
    if age < 0:
        raise SnapshotExecutionError("snapshot source timestamp is in the future")
    if age > max_age_seconds:
        raise SnapshotExecutionError("snapshot is stale")
    payload = event.get("payload")
    if not isinstance(payload, dict):
        raise SnapshotExecutionError("snapshot payload is missing")
    if payload.get("symbol") not in (None, symbol):
        raise SnapshotExecutionError("payload symbol mismatch")
    bids = _levels(payload.get("bids"), "bids")
    asks = _levels(payload.get("asks"), "asks")
    if bids[0][0] >= asks[0][0]:
        raise SnapshotExecutionError("crossed or locked order book")
    return received, source, bids, asks


def simulate_snapshot_execution(events, symbol, side, quantity,
                                decision_received_at, latency_seconds=0,
                                max_book_age_seconds=5, fee=0.0035):
    """Walk the first eligible fresh snapshot after decision time plus latency.

    quantity is base-asset quantity. Buy walks asks; sell walks bids. The returned
    fill is limited to visible depth in that single snapshot. No queue or retry
    assumptions are made. All inputs are historical/read-only journal events.
    """
    if side not in ("buy", "sell"):
        raise SnapshotExecutionError("side must be buy or sell")
    quantity = _number(quantity, "quantity", 0.000000000001)
    decision = _timestamp(decision_received_at, "decision_received_at")
    latency = _number(latency_seconds, "latency_seconds", 0)
    max_age = _number(max_book_age_seconds, "max_book_age_seconds", 0)
    fee_rate = _number(fee, "fee", 0)
    if fee_rate >= 1:
        raise SnapshotExecutionError("fee must be below 1")

    eligible = decision + latency
    previous_received = None
    chosen = None
    # Validate the complete input sequence before selecting a snapshot. Stopping
    # at the first eligible book would hide a later receive-time regression.
    for event in events:
        if not isinstance(event, dict):
            raise SnapshotExecutionError("event list contains a malformed item")
        received = _timestamp(event.get("received_at"), "received_at")
        if previous_received is not None and received < previous_received:
            raise SnapshotExecutionError("event receive timestamps moved backwards")
        previous_received = received
        if chosen is None and event.get("event_type") in (
            "rest_initial_order_book", "websocket_order_book_snapshot",
            "rest_resync_order_book",
        ) and received >= eligible:
            chosen = event
    if chosen is None:
        return {
            "status": "rejected", "reason": "no_book_snapshot_after_latency",
            "symbol": symbol, "side": side, "requested_base": quantity,
            "filled_base": 0.0, "remaining_base": quantity,
            "execution_mode": "paper_only", "order_authorized": False,
        }

    try:
        received, source, bids, asks = _validated_snapshot(chosen, symbol, max_age)
    except SnapshotExecutionError as exc:
        return {
            "status": "rejected", "reason": str(exc),
            "symbol": symbol, "side": side, "requested_base": quantity,
            "filled_base": 0.0, "remaining_base": quantity,
            "execution_mode": "paper_only", "order_authorized": False,
        }

    levels = asks if side == "buy" else bids
    remaining = quantity
    filled = quote = 0.0
    levels_used = 0
    for price, available in levels:
        if remaining <= 0:
            break
        take = min(remaining, available)
        filled += take
        quote += take * price
        remaining -= take
        levels_used += 1
    gross_quote = quote
    fee_quote = gross_quote * fee_rate
    average = gross_quote / filled if filled > 0 else None
    return {
        "status": "filled" if remaining <= 1e-12 else ("partial" if filled > 0 else "rejected"),
        "reason": None if remaining <= 1e-12 else "visible_snapshot_depth_insufficient",
        "symbol": symbol, "side": side,
        "requested_base": quantity, "filled_base": filled,
        "remaining_base": max(0.0, remaining),
        "average_price": average, "gross_quote": gross_quote,
        "fee_quote": fee_quote,
        "net_quote": gross_quote + fee_quote if side == "buy" else gross_quote - fee_quote,
        "levels_used": levels_used,
        "book_received_at": received, "book_source_timestamp": source,
        "latency_seconds": latency, "book_age_seconds": received - source,
        "fill_source": "single_recorded_order_book_snapshot",
        "queue_position": "not_modelled", "book_continuity": "unknown",
        "execution_mode": "paper_only", "order_authorized": False,
    }



def simulate_journal_replay(replay_result, symbol, side, quantity,
                            decision_received_at, latency_seconds=0,
                            max_book_age_seconds=5, fee=0.0035):
    """Execute a conservative estimate from a validated JournalReplayReader result.

    The adapter accepts only the reader's read-only ReplayResult contract. It
    does not open files, call brokers, or place orders.
    """
    required = ("events", "symbol", "continuity", "execution_mode",
                "order_authorized")
    if any(not hasattr(replay_result, name) for name in required):
        raise SnapshotExecutionError("invalid journal replay result")
    if replay_result.symbol not in (None, symbol):
        raise SnapshotExecutionError("replay result symbol mismatch")
    if replay_result.continuity != "unknown":
        raise SnapshotExecutionError("replay continuity must remain unknown")
    if replay_result.execution_mode != "paper_only" or replay_result.order_authorized is not False:
        raise SnapshotExecutionError("journal replay is not paper-only")
    if not isinstance(replay_result.events, (tuple, list)):
        raise SnapshotExecutionError("journal replay events must be a sequence")
    return simulate_snapshot_execution(
        replay_result.events, symbol, side, quantity, decision_received_at,
        latency_seconds=latency_seconds,
        max_book_age_seconds=max_book_age_seconds, fee=fee,
    )
