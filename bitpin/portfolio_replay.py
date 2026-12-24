"""Deterministic multi-asset portfolio replay using recorded Bitpin snapshots.

Research-only accounting. Decisions are supplied as historical intents; orders
are simulated against one fresh, previously unused public book snapshot per
symbol and decision. No broker, exchange client, strategy, or live order path.
"""
import math

from .event_execution_replay import (
    SnapshotExecutionError, simulate_snapshot_execution,
)


class PortfolioReplayError(ValueError):
    """Raised when portfolio replay inputs are invalid or unsafe."""


_BOOK_TYPES = frozenset((
    "rest_initial_order_book", "websocket_order_book_snapshot",
    "rest_resync_order_book",
))


def _finite(value, name, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PortfolioReplayError("%s must be numeric" % name)
    value = float(value)
    if not math.isfinite(value) or (minimum is not None and value < minimum):
        raise PortfolioReplayError("%s is invalid" % name)
    return value


def _mid_price(event):
    payload = event.get("payload", {})
    bids, asks = payload.get("bids"), payload.get("asks")
    if not isinstance(bids, (list, tuple)) or not bids:
        return None
    if not isinstance(asks, (list, tuple)) or not asks:
        return None
    def level_price(level):
        if isinstance(level, dict):
            return _finite(level.get("price"), "mark price", 0.000000000001)
        if isinstance(level, (list, tuple)) and len(level) >= 2:
            return _finite(level[0], "mark price", 0.000000000001)
        raise PortfolioReplayError("malformed mark level")
    bid, ask = level_price(bids[0]), level_price(asks[0])
    if bid >= ask:
        raise PortfolioReplayError("cannot mark from crossed or locked book")
    return (bid + ask) / 2.0


def simulate_portfolio_replay(events, decisions, initial_cash,
                              latency_seconds=0, max_book_age_seconds=5,
                              fee=0.0035):
    """Replay ordered buy/sell intents against non-reused recorded snapshots.

    Decision shape: {decision_received_at, symbol, side, quantity, decision_id?}
    Cash is quote currency. Long-only accounting is enforced; no borrowing,
    shorting, margin, or cash overdraft. Every accepted execution consumes its
    selected snapshot for that symbol. Marks use only snapshots already observed
    by the replay, never later market data.
    """
    cash = _finite(initial_cash, "initial_cash", 0.000000000001)
    latency = _finite(latency_seconds, "latency_seconds", 0)
    max_age = _finite(max_book_age_seconds, "max_book_age_seconds", 0)
    fee_rate = _finite(fee, "fee", 0)
    if fee_rate >= 1:
        raise PortfolioReplayError("fee must be below 1")
    if not isinstance(events, (list, tuple)):
        raise PortfolioReplayError("events must be a validated sequence")
    if not isinstance(decisions, (list, tuple)):
        raise PortfolioReplayError("decisions must be a sequence")

    by_symbol = {}
    last_event_time = None
    for event in events:
        if not isinstance(event, dict):
            raise PortfolioReplayError("malformed market event")
        received = _finite(event.get("received_at"), "event received_at", 0.000001)
        if last_event_time is not None and received < last_event_time:
            raise PortfolioReplayError("market event receive timestamps moved backwards")
        last_event_time = received
        symbol = event.get("symbol")
        if not isinstance(symbol, str) or not symbol:
            raise PortfolioReplayError("market event symbol is invalid")
        by_symbol.setdefault(symbol, []).append(event)

    normalized = []
    previous_decision = None
    for index, decision in enumerate(decisions):
        if not isinstance(decision, dict):
            raise PortfolioReplayError("decision must be a mapping")
        when = _finite(decision.get("decision_received_at"),
                       "decision_received_at", 0.000001)
        if previous_decision is not None and when < previous_decision:
            raise PortfolioReplayError("decisions are not chronological")
        previous_decision = when
        symbol = decision.get("symbol")
        side = decision.get("side")
        quantity = _finite(decision.get("quantity"), "quantity", 0.000000000001)
        if not isinstance(symbol, str) or not symbol or side not in ("buy", "sell"):
            raise PortfolioReplayError("decision symbol or side is invalid")
        normalized.append({
            "decision_received_at": when, "symbol": symbol,
            "side": side, "quantity": quantity,
            "decision_id": decision.get("decision_id", str(index)),
        })

    holdings = {}
    marks = {}
    consumed_snapshot_at = {}
    equity_curve = []
    fills = []
    rejected = []
    fees_paid = 0.0
    peak = cash
    max_drawdown = 0.0

    def portfolio_value():
        return cash + sum(amount * marks[symbol]
                          for symbol, amount in holdings.items()
                          if amount > 0 and symbol in marks)

    for decision in normalized:
        symbol = decision["symbol"]
        side = decision["side"]
        requested = decision["quantity"]
        if side == "sell":
            available = holdings.get(symbol, 0.0)
            if available <= 1e-12:
                rejected.append({
                    "decision_id": decision["decision_id"],
                    "symbol": symbol, "reason": "insufficient_base_inventory",
                })
                equity_curve.append(portfolio_value())
                continue
            requested = min(requested, available)

        symbol_events = by_symbol.get(symbol, [])
        last_used = consumed_snapshot_at.get(symbol)
        eligible_events = []
        for event in symbol_events:
            if event.get("event_type") not in _BOOK_TYPES:
                continue
            received = _finite(event.get("received_at"), "snapshot received_at", 0.000001)
            if last_used is None or received > last_used:
                eligible_events.append(event)

        try:
            execution = simulate_snapshot_execution(
                eligible_events, symbol, side, requested,
                decision["decision_received_at"],
                latency_seconds=latency,
                max_book_age_seconds=max_age, fee=fee_rate,
            )
        except SnapshotExecutionError as exc:
            rejected.append({
                "decision_id": decision["decision_id"],
                "symbol": symbol, "reason": str(exc),
            })
            equity_curve.append(portfolio_value())
            continue

        if execution["status"] not in ("filled", "partial"):
            rejected.append({
                "decision_id": decision["decision_id"],
                "symbol": symbol, "reason": execution.get("reason") or execution["status"],
            })
            equity_curve.append(portfolio_value())
            continue

        if side == "buy" and execution["net_quote"] > cash + 1e-9:
            rejected.append({
                "decision_id": decision["decision_id"],
                "symbol": symbol, "reason": "insufficient_quote_cash",
                "required_quote": execution["net_quote"], "available_quote": cash,
            })
            equity_curve.append(portfolio_value())
            continue

        # Find the exact snapshot used; only its mid-price becomes a new mark.
        chosen = None
        for event in eligible_events:
            if (event.get("event_type") in _BOOK_TYPES
                    and float(event["received_at"]) == execution["book_received_at"]):
                chosen = event
                break
        if chosen is None:
            raise PortfolioReplayError("execution snapshot provenance was lost")
        mark = _mid_price(chosen)
        if mark is not None:
            marks[symbol] = mark
        consumed_snapshot_at[symbol] = execution["book_received_at"]

        if side == "buy":
            cash -= execution["net_quote"]
            holdings[symbol] = holdings.get(symbol, 0.0) + execution["filled_base"]
        else:
            cash += execution["net_quote"]
            holdings[symbol] = max(
                0.0, holdings.get(symbol, 0.0) - execution["filled_base"])
        fees_paid += execution["fee_quote"]
        fill = dict(execution)
        fill["decision_id"] = decision["decision_id"]
        fill["cash_after"] = cash
        fill["base_inventory_after"] = holdings.get(symbol, 0.0)
        fills.append(fill)

        value = portfolio_value()
        equity_curve.append(value)
        peak = max(peak, value)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - value) / peak)

    final_equity = portfolio_value()
    return {
        "status": "completed",
        "initial_cash": _finite(initial_cash, "initial_cash", 0.000000000001),
        "cash": cash,
        "holdings": dict(holdings),
        "marks": dict(marks),
        "equity_curve": equity_curve,
        "final_equity": final_equity,
        "total_return": final_equity / float(initial_cash) - 1.0,
        "max_drawdown": max_drawdown,
        "fees_paid": fees_paid,
        "fills": fills,
        "rejected_decisions": rejected,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "marking_policy": "last_snapshot_used_by_replay_only",
        "queue_position": "not_modelled",
        "book_continuity": "unknown",
    }



def simulate_portfolio_journal_replay(replay_result, decisions, initial_cash,
                                      latency_seconds=0,
                                      max_book_age_seconds=5, fee=0.0035):
    """Run portfolio replay only from a validated JournalReplayReader result."""
    required = ("events", "continuity", "execution_mode", "order_authorized")
    if any(not hasattr(replay_result, name) for name in required):
        raise PortfolioReplayError("invalid journal replay result")
    if replay_result.continuity != "unknown":
        raise PortfolioReplayError("journal continuity must remain unknown")
    if (replay_result.execution_mode != "paper_only"
            or replay_result.order_authorized is not False):
        raise PortfolioReplayError("journal replay is not paper-only")
    if not isinstance(replay_result.events, (tuple, list)):
        raise PortfolioReplayError("journal replay events must be a sequence")
    return simulate_portfolio_replay(
        replay_result.events, decisions, initial_cash,
        latency_seconds=latency_seconds,
        max_book_age_seconds=max_book_age_seconds, fee=fee,
    )
