"""Deterministic multi-asset portfolio replay using recorded Bitpin snapshots.

Research-only accounting. Decisions are supplied as historical intents; orders
are simulated against one fresh, previously unused public book snapshot per
symbol and decision. No broker, exchange client, strategy, or live order path.
"""
import math
from decimal import Decimal, InvalidOperation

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
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
        raise PortfolioReplayError("%s must be numeric" % name)
    try:
        decimal_value = Decimal(str(value).strip())
        if not decimal_value.is_finite():
            raise InvalidOperation
        converted = float(decimal_value)
    except (InvalidOperation, OverflowError, TypeError, ValueError):
        raise PortfolioReplayError("%s is invalid" % name)
    if (not math.isfinite(converted)
            or (decimal_value != 0 and converted == 0.0)
            or (minimum is not None and converted < minimum)):
        raise PortfolioReplayError("%s is invalid" % name)
    return converted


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


def build_paper_buy_decisions(report, quote_asset, quote_cash,
                             max_positions=5, allocation_pct=0.10,
                             fee=0.0035):
    """Convert only independently eligible research shortlist rows into paper buy intents.

    This is a pure planning adapter: it does not read credentials, call an exchange,
    or execute orders. Cash is isolated by quote asset (e.g. IRT or USDT). Every
    candidate must pass both the report shortlist and its original screening gate.
    """
    quote = quote_asset.strip().upper() if isinstance(quote_asset, str) else ""
    if not quote or not quote.isalnum():
        raise PortfolioReplayError("quote_asset must be an asset code")
    cash = _finite(quote_cash, "quote_cash", 0.000000000001)
    if isinstance(max_positions, bool) or not isinstance(max_positions, int) or not 1 <= max_positions <= 100:
        raise PortfolioReplayError("max_positions must be an integer between 1 and 100")
    allocation = _finite(allocation_pct, "allocation_pct", 0.000000000001)
    if allocation > 1:
        raise PortfolioReplayError("allocation_pct must not exceed 1")
    fee_rate = _finite(fee, "fee", 0)
    if fee_rate >= 1:
        raise PortfolioReplayError("fee must be below 1")

    def field(value, name, default=None):
        return value.get(name, default) if isinstance(value, dict) else getattr(value, name, default)

    shortlist = field(report, "paper_candidate_shortlist", ())
    candidates = field(report, "candidates", ())
    generated_at = _finite(field(report, "generated_at"), "report generated_at", 0.000001)
    if not isinstance(shortlist, (tuple, list)) or not isinstance(candidates, (tuple, list)):
        raise PortfolioReplayError("report shortlist and candidates must be sequences")
    by_symbol = {}
    for row in candidates:
        symbol = field(row, "symbol")
        if isinstance(symbol, str):
            by_symbol[symbol] = row

    decisions = []
    spent_budget = 0.0
    seen = set()
    for row in shortlist:
        if len(decisions) >= max_positions:
            break
        symbol = field(row, "symbol")
        if (not isinstance(symbol, str) or not symbol.endswith("_" + quote)
                or symbol in seen or field(row, "paper_eligible") is not True
                or field(row, "order_authorized") is not False):
            continue
        candidate = by_symbol.get(symbol)
        if candidate is None:
            continue
        screening = field(candidate, "screening")
        snapshot = field(candidate, "snapshot", {})
        if (field(screening, "eligible_for_paper") is not True
                or field(screening, "order_authorized") is not False
                or field(snapshot, "execution_mode") != "paper_only"
                or field(snapshot, "order_authorized") is not False):
            continue
        ask = _finite(field(snapshot, "best_ask"), "best_ask", 0.000000000001)
        budget = min(cash * allocation, cash - spent_budget)
        if budget <= 0:
            break
        quantity = budget / (ask * (1.0 + fee_rate))
        if not math.isfinite(quantity) or quantity <= 0:
            continue
        decisions.append({
            "decision_received_at": generated_at,
            "symbol": symbol,
            "side": "buy",
            "quantity": quantity,
            "decision_id": "research-paper-%s" % symbol,
            "budget_quote": budget,
            "reference_ask": ask,
            "execution_mode": "paper_only",
            "order_authorized": False,
        })
        spent_budget += budget
        seen.add(symbol)
    return tuple(decisions)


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
    cost_basis = {}
    marks = {}
    consumed_snapshot_at = {}
    equity_curve = []
    fills = []
    rejected = []
    fees_paid = 0.0
    turnover_quote = 0.0
    realized_pnl = 0.0
    realized_pnl_by_symbol = {}
    symbol_activity = {}
    sell_fill_count = 0
    winning_sell_fills = 0
    losing_sell_fills = 0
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
        if mark is None:
            raise PortfolioReplayError("execution snapshot has no usable mid-price")
        signed_slippage_bps = (
            (execution["average_price"] - mark) / mark * 10000.0
            * (1.0 if side == "buy" else -1.0)
        )
        signed_slippage_quote = (
            (execution["average_price"] - mark) * execution["filled_base"]
            * (1.0 if side == "buy" else -1.0)
        )
        adverse_slippage_quote = max(0.0, signed_slippage_quote)
        consumed_snapshot_at[symbol] = execution["book_received_at"]

        fill_accounting = {}
        if side == "buy":
            cash -= execution["net_quote"]
            holdings[symbol] = holdings.get(symbol, 0.0) + execution["filled_base"]
            # Average-cost basis includes acquisition fees (net quote paid).
            cost_basis[symbol] = cost_basis.get(symbol, 0.0) + execution["net_quote"]
            fill_accounting = {
                "acquisition_cost_basis": execution["net_quote"],
                "average_cost_per_base_after_fill": (
                    cost_basis[symbol] / holdings[symbol]
                ),
            }
        else:
            cash += execution["net_quote"]
            previous_inventory = holdings.get(symbol, 0.0)
            previous_basis = cost_basis.get(symbol, 0.0)
            if previous_inventory <= 0:
                raise PortfolioReplayError("sell fill has no matching inventory")
            allocated_basis = previous_basis * (
                execution["filled_base"] / previous_inventory)
            fill_realized_pnl = execution["net_quote"] - allocated_basis
            realized_pnl += fill_realized_pnl
            realized_pnl_by_symbol[symbol] = (
                realized_pnl_by_symbol.get(symbol, 0.0) + fill_realized_pnl
            )
            fill_accounting = {
                "allocated_cost_basis": allocated_basis,
                "realized_pnl": fill_realized_pnl,
                "average_cost_per_base_before_fill": (
                    previous_basis / previous_inventory
                ),
            }
            cost_basis[symbol] = max(0.0, previous_basis - allocated_basis)
            holdings[symbol] = max(
                0.0, previous_inventory - execution["filled_base"])
            if holdings[symbol] <= 1e-12:
                holdings[symbol] = 0.0
                cost_basis[symbol] = 0.0
            sell_fill_count += 1
            if execution["net_quote"] - allocated_basis > 1e-12:
                winning_sell_fills += 1
            elif execution["net_quote"] - allocated_basis < -1e-12:
                losing_sell_fills += 1
        fees_paid += execution["fee_quote"]
        turnover_quote += execution["gross_quote"]
        activity = symbol_activity.setdefault(symbol, {
            "fill_count": 0, "buy_fill_count": 0, "sell_fill_count": 0,
            "fees_paid": 0.0, "turnover_quote": 0.0,
            "gross_buy_quote": 0.0, "gross_sell_quote": 0.0,
            "filled_base_bought": 0.0, "filled_base_sold": 0.0,
            "slippage_quote_weighted_bps": 0.0, "adverse_slippage_quote": 0.0,
        })
        activity["fill_count"] += 1
        activity["buy_fill_count" if side == "buy" else "sell_fill_count"] += 1
        activity["fees_paid"] += execution["fee_quote"]
        activity["turnover_quote"] += execution["gross_quote"]
        activity["gross_buy_quote" if side == "buy" else "gross_sell_quote"] += execution["gross_quote"]
        activity["filled_base_bought" if side == "buy" else "filled_base_sold"] += execution["filled_base"]
        activity["slippage_quote_weighted_bps"] += (
            signed_slippage_bps * execution["gross_quote"]
        )
        activity["adverse_slippage_quote"] += adverse_slippage_quote
        fill = dict(execution)
        fill["reference_mid_price"] = mark
        fill["signed_slippage_bps"] = signed_slippage_bps
        fill["adverse_slippage_quote"] = adverse_slippage_quote
        fill["decision_id"] = decision["decision_id"]
        fill["cash_after"] = cash
        fill["base_inventory_after"] = holdings.get(symbol, 0.0)
        fill.update(fill_accounting)
        fills.append(fill)

        value = portfolio_value()
        equity_curve.append(value)
        peak = max(peak, value)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - value) / peak)

    final_equity = portfolio_value()
    unrealized_pnl = sum(
        marks[symbol] * amount - cost_basis.get(symbol, 0.0)
        for symbol, amount in holdings.items()
        if amount > 0 and symbol in marks
    )
    average_cost_by_symbol = {
        symbol: cost_basis[symbol] / amount
        for symbol, amount in holdings.items()
        if amount > 0 and cost_basis.get(symbol, 0.0) > 0
    }
    win_rate = (
        winning_sell_fills / sell_fill_count if sell_fill_count else None
    )
    # Exposure diagnostics are marked from the same last-observed replay books.
    # They describe portfolio concentration; they do not impose trade limits.
    exposure_by_symbol = {
        symbol: holdings.get(symbol, 0.0) * marks[symbol]
        for symbol in sorted(holdings)
        if holdings.get(symbol, 0.0) > 0 and symbol in marks
    }
    gross_exposure_quote = sum(exposure_by_symbol.values())
    equity_denominator = final_equity if final_equity > 0 else None
    exposure_pct_by_symbol = {
        symbol: value / equity_denominator
        for symbol, value in exposure_by_symbol.items()
    } if equity_denominator is not None else {}
    cash_pct_of_equity = (
        cash / equity_denominator if equity_denominator is not None else None
    )
    invested_pct_of_equity = (
        gross_exposure_quote / equity_denominator
        if equity_denominator is not None else None
    )
    max_symbol_exposure_pct = (
        max(exposure_pct_by_symbol.values())
        if exposure_pct_by_symbol else None
    )
    exposure_hhi = (
        sum(value * value for value in exposure_pct_by_symbol.values())
        if exposure_pct_by_symbol else None
    )
    # Comparable per-symbol accounting, using only marks already observed by
    # this replay. Missing marks remain explicitly unavailable, never zero.
    symbol_performance = {}
    all_symbols = sorted(
        set(holdings) | set(cost_basis) | set(realized_pnl_by_symbol) | set(marks) | set(symbol_activity)
    )
    for symbol in all_symbols:
        inventory = holdings.get(symbol, 0.0)
        basis = cost_basis.get(symbol, 0.0)
        mark = marks.get(symbol)
        market_value = inventory * mark if mark is not None else None
        unrealized = market_value - basis if market_value is not None else None
        realized = realized_pnl_by_symbol.get(symbol, 0.0)
        activity = symbol_activity.get(symbol, {})
        symbol_performance[symbol] = {
            "fill_count": activity.get("fill_count", 0),
            "buy_fill_count": activity.get("buy_fill_count", 0),
            "sell_fill_count": activity.get("sell_fill_count", 0),
            "fees_paid": activity.get("fees_paid", 0.0),
            "turnover_quote": activity.get("turnover_quote", 0.0),
            "gross_buy_quote": activity.get("gross_buy_quote", 0.0),
            "gross_sell_quote": activity.get("gross_sell_quote", 0.0),
            "filled_base_bought": activity.get("filled_base_bought", 0.0),
            "filled_base_sold": activity.get("filled_base_sold", 0.0),
            "average_signed_slippage_bps": (
                activity.get("slippage_quote_weighted_bps", 0.0)
                / activity.get("turnover_quote", 1.0)
                if activity.get("turnover_quote", 0.0) > 0 else None
            ),
            "adverse_slippage_quote": activity.get("adverse_slippage_quote", 0.0),
            "realized_pnl": realized,
            "unrealized_pnl": unrealized,
            "total_pnl": realized + unrealized if unrealized is not None else None,
            "base_inventory": inventory,
            "cost_basis_quote": basis,
            "average_cost_per_base": (
                basis / inventory if inventory > 0 else None
            ),
            "last_observed_mark": mark,
            "marked_market_value_quote": market_value,
            "mark_status": "available" if mark is not None else "unavailable",
            "pnl_status": "complete" if unrealized is not None else "partial",
        }
    # Include initial cash as the first equity observation so drawdown is
    # measured from the true starting peak, including runs with no fills.
    equity_observations = [float(initial_cash)] + list(equity_curve)
    drawdown_curve = []
    running_peak = float(initial_cash)
    max_drawdown_quote = 0.0
    max_drawdown_peak_index = 0
    max_drawdown_trough_index = 0
    for observation_index, equity in enumerate(equity_observations):
        running_peak = max(running_peak, equity)
        drawdown_quote = max(0.0, running_peak - equity)
        drawdown_pct = drawdown_quote / running_peak if running_peak > 0 else 0.0
        drawdown_curve.append({
            "observation_index": observation_index,
            "equity": equity,
            "peak_equity": running_peak,
            "drawdown_quote": drawdown_quote,
            "drawdown_pct": drawdown_pct,
        })
        if drawdown_quote > max_drawdown_quote:
            max_drawdown_quote = drawdown_quote
            max_drawdown_peak_index = max(
                i for i, item in enumerate(drawdown_curve[:observation_index + 1])
                if item["equity"] == running_peak
            )
            max_drawdown_trough_index = observation_index
    max_drawdown = max(
        (item["drawdown_pct"] for item in drawdown_curve), default=0.0
    )
    current_drawdown = drawdown_curve[-1]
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
        "max_drawdown_quote": max_drawdown_quote,
        "max_drawdown_peak_index": max_drawdown_peak_index,
        "max_drawdown_trough_index": max_drawdown_trough_index,
        "current_drawdown_quote": current_drawdown["drawdown_quote"],
        "current_drawdown_pct": current_drawdown["drawdown_pct"],
        "drawdown_curve": drawdown_curve,
        "drawdown_observation_policy": (
            "initial_cash_then_each_decision_mark; intrade_path_not_observed"
        ),
        "fees_paid": fees_paid,
        "turnover_quote": turnover_quote,
        "realized_pnl": realized_pnl,
        "realized_pnl_by_symbol": dict(realized_pnl_by_symbol),
        "symbol_performance": symbol_performance,
        "gross_exposure_quote": gross_exposure_quote,
        "exposure_by_symbol_quote": exposure_by_symbol,
        "exposure_pct_by_symbol": exposure_pct_by_symbol,
        "cash_pct_of_equity": cash_pct_of_equity,
        "invested_pct_of_equity": invested_pct_of_equity,
        "max_symbol_exposure_pct": max_symbol_exposure_pct,
        "exposure_hhi": exposure_hhi,
        "exposure_measurement_policy": (
            "last replay-observed marks; percentages use final marked equity; "
            "no intratrade exposure path"
        ),
        "symbol_performance_policy": (
            "realized_plus_marked_unrealized; last replay-observed mark only; "
            "missing mark yields partial pnl"
        ),
        "unrealized_pnl": unrealized_pnl,
        "total_pnl": final_equity - float(initial_cash),
        "cost_basis_by_symbol": dict(cost_basis),
        "average_cost_by_symbol": average_cost_by_symbol,
        "sell_fill_count": sell_fill_count,
        "winning_sell_fills": winning_sell_fills,
        "losing_sell_fills": losing_sell_fills,
        "win_rate": win_rate,
        "pnl_accounting_method": "average_cost_including_buy_fees",
        "win_rate_unit": "profitable_sell_fills_divided_by_sell_fills",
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

def simulate_research_report_portfolio_replay(
        report, events, quote_asset, quote_cash, max_positions=5,
        allocation_pct=0.10, latency_seconds=0,
        max_book_age_seconds=5, fee=0.0035):
    """Build paper intents from a research report and replay them on recorded books.

    Only the requested quote-asset shortlist is converted to decisions. The replay
    still requires a later, fresh, unused recorded book snapshot for each fill.
    This function is accounting simulation only and never contacts an exchange.
    """
    decisions = build_paper_buy_decisions(
        report, quote_asset, quote_cash,
        max_positions=max_positions,
        allocation_pct=allocation_pct,
        fee=fee,
    )
    result = simulate_portfolio_replay(
        events, decisions, quote_cash,
        latency_seconds=latency_seconds,
        max_book_age_seconds=max_book_age_seconds,
        fee=fee,
    )
    result["paper_decisions"] = list(decisions)
    result["quote_asset"] = quote_asset.strip().upper()
    result["execution_mode"] = "paper_only"
    result["order_authorized"] = False
    return result



def build_portfolio_replay_report(replay_result):
    """Build a compact, presentation-ready summary from a completed paper replay.

    The report is derived only from replay output. It does not infer missing marks,
    convert unknown values to zero, or authorize exchange execution.
    """
    if not isinstance(replay_result, dict):
        raise PortfolioReplayError("replay_result must be a mapping")
    if (replay_result.get("status") != "completed"
            or replay_result.get("execution_mode") != "paper_only"
            or replay_result.get("order_authorized") is not False):
        raise PortfolioReplayError("report requires a completed paper-only replay")
    symbols = replay_result.get("symbol_performance", {})
    if not isinstance(symbols, dict):
        raise PortfolioReplayError("symbol_performance must be a mapping")
    symbol_rows = []
    for symbol in sorted(symbols):
        row = symbols[symbol]
        if not isinstance(symbol, str) or not isinstance(row, dict):
            raise PortfolioReplayError("malformed symbol performance row")
        symbol_rows.append({
            "symbol": symbol,
            "realized_pnl": row.get("realized_pnl"),
            "unrealized_pnl": row.get("unrealized_pnl"),
            "total_pnl": row.get("total_pnl"),
            "base_inventory": row.get("base_inventory"),
            "average_cost_per_base": row.get("average_cost_per_base"),
            "last_observed_mark": row.get("last_observed_mark"),
            "mark_status": row.get("mark_status", "unavailable"),
            "pnl_status": row.get("pnl_status", "partial"),
            "fill_count": row.get("fill_count", 0),
            "fees_paid": row.get("fees_paid", 0.0),
            "turnover_quote": row.get("turnover_quote", 0.0),
            "average_signed_slippage_bps": row.get("average_signed_slippage_bps"),
            "adverse_slippage_quote": row.get("adverse_slippage_quote", 0.0),
        })
    fills = replay_result.get("fills", ())
    if not isinstance(fills, (list, tuple)):
        raise PortfolioReplayError("fills must be a sequence")
    fill_rows = []
    fill_fields = (
        "decision_id", "symbol", "side", "filled_base", "average_price",
        "gross_quote", "fee_quote", "net_quote", "book_received_at",
        "reference_mid_price", "signed_slippage_bps", "adverse_slippage_quote",
        "acquisition_cost_basis", "allocated_cost_basis", "realized_pnl",
        "cash_after", "base_inventory_after",
    )
    for fill in fills:
        if not isinstance(fill, dict):
            raise PortfolioReplayError("malformed fill row")
        fill_rows.append({key: fill.get(key) for key in fill_fields})
    warnings = [
        "Replay is a historical accounting simulation, not a live trading result.",
        "Queue position and order-book continuity are not modelled.",
        "Drawdown observations do not include the intratrade price path.",
    ]
    if any(row["pnl_status"] != "complete" for row in symbol_rows):
        warnings.append("At least one symbol has incomplete marked PnL because a usable mark is missing.")
    return {
        "schema_version": 1,
        "status": "completed",
        "execution_mode": "paper_only",
        "order_authorized": False,
        "quote_asset": replay_result.get("quote_asset"),
        "initial_cash": replay_result.get("initial_cash"),
        "final_equity": replay_result.get("final_equity"),
        "total_return": replay_result.get("total_return"),
        "total_pnl": replay_result.get("total_pnl"),
        "realized_pnl": replay_result.get("realized_pnl"),
        "unrealized_pnl": replay_result.get("unrealized_pnl"),
        "fees_paid": replay_result.get("fees_paid"),
        "turnover_quote": replay_result.get("turnover_quote"),
        "win_rate": replay_result.get("win_rate"),
        "sell_fill_count": replay_result.get("sell_fill_count", 0),
        "max_drawdown": replay_result.get("max_drawdown"),
        "max_drawdown_quote": replay_result.get("max_drawdown_quote"),
        "current_drawdown_pct": replay_result.get("current_drawdown_pct"),
        "cash_pct_of_equity": replay_result.get("cash_pct_of_equity"),
        "invested_pct_of_equity": replay_result.get("invested_pct_of_equity"),
        "max_symbol_exposure_pct": replay_result.get("max_symbol_exposure_pct"),
        "exposure_hhi": replay_result.get("exposure_hhi"),
        "rejected_decision_count": len(replay_result.get("rejected_decisions", ())),
        "symbol_rows": symbol_rows,
        "fill_rows": fill_rows,
        "warnings": warnings,
    }



def portfolio_replay_report_to_csv(report):
    """Serialize a presentation report as spreadsheet-safe, deterministic CSV.

    Summary, per-symbol, and per-fill records share one rectangular schema.
    Missing values remain empty cells; they are never replaced with zero.
    Text cells that could be interpreted as spreadsheet formulas are escaped.
    """
    import csv
    import io

    if not isinstance(report, dict):
        raise PortfolioReplayError("report must be a mapping")
    if (report.get("schema_version") != 1
            or report.get("status") != "completed"
            or report.get("execution_mode") != "paper_only"
            or report.get("order_authorized") is not False):
        raise PortfolioReplayError("CSV export requires a completed paper-only report")

    rows = []
    summary = {
        key: value for key, value in report.items()
        if key not in ("symbol_rows", "fill_rows", "warnings")
        and not isinstance(value, (dict, list, tuple))
    }
    rows.append({"record_type": "summary", **summary})
    for key in ("symbol_rows", "fill_rows"):
        values = report.get(key, ())
        if not isinstance(values, (list, tuple)):
            raise PortfolioReplayError("%s must be a sequence" % key)
        for value in values:
            if not isinstance(value, dict):
                raise PortfolioReplayError("malformed %s record" % key)
            rows.append({
                "record_type": "symbol" if key == "symbol_rows" else "fill",
                **value,
            })

    preferred = (
        "record_type", "schema_version", "status", "execution_mode",
        "order_authorized", "quote_asset", "symbol", "decision_id", "side",
        "initial_cash", "final_equity", "total_return", "total_pnl",
        "realized_pnl", "unrealized_pnl", "fees_paid", "turnover_quote",
        "win_rate", "sell_fill_count", "max_drawdown", "max_drawdown_quote",
        "current_drawdown_pct", "cash_pct_of_equity",
        "invested_pct_of_equity", "max_symbol_exposure_pct", "exposure_hhi",
        "rejected_decision_count", "filled_base", "average_price",
        "gross_quote", "fee_quote", "net_quote", "book_received_at",
        "reference_mid_price", "signed_slippage_bps",
        "adverse_slippage_quote", "base_inventory", "average_cost_per_base",
        "last_observed_mark", "mark_status", "pnl_status", "fill_count",
        "average_signed_slippage_bps", "acquisition_cost_basis",
        "allocated_cost_basis", "cash_after", "base_inventory_after",
    )
    all_keys = {key for row in rows for key in row}
    fieldnames = [key for key in preferred if key in all_keys]
    fieldnames.extend(sorted(all_keys.difference(fieldnames)))
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output, fieldnames=fieldnames, extrasaction="ignore",
        lineterminator="\n",
    )
    writer.writeheader()
    for row in rows:
        safe = {}
        for key, value in row.items():
            if isinstance(value, str):
                stripped = value.lstrip()
                if (value.startswith(("\t", "\r"))
                        or (stripped and stripped[0] in "=+-@")):
                    value = "'" + value
            safe[key] = value
        writer.writerow(safe)
    return output.getvalue()


def run_portfolio_replay_stress_suite(events, decisions, initial_cash, scenarios,
                                     latency_seconds=0, max_book_age_seconds=5,
                                     fee=0.0035):
    """Compare independent paper replays under explicit execution-cost scenarios."""
    if not isinstance(scenarios, (list, tuple)) or not scenarios:
        raise PortfolioReplayError("at least one stress scenario is required")
    names, results = set(), []
    allowed = {"name", "fee", "latency_seconds", "max_book_age_seconds"}
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            raise PortfolioReplayError("scenario %d must be a mapping" % index)
        name = scenario.get("name")
        if not isinstance(name, str) or not name.strip():
            raise PortfolioReplayError("scenario %d requires a non-empty name" % index)
        name = name.strip()
        if name in names:
            raise PortfolioReplayError("scenario names must be unique")
        names.add(name)
        unknown = set(scenario) - allowed
        if unknown:
            raise PortfolioReplayError("unsupported scenario overrides: %s" % sorted(unknown))
        options = {
            "fee": scenario.get("fee", fee),
            "latency_seconds": scenario.get("latency_seconds", latency_seconds),
            "max_book_age_seconds": scenario.get("max_book_age_seconds", max_book_age_seconds),
        }
        replay = simulate_portfolio_replay(
            events, decisions, initial_cash,
            latency_seconds=options["latency_seconds"],
            max_book_age_seconds=options["max_book_age_seconds"], fee=options["fee"],
        )
        report = build_portfolio_replay_report(replay)
        results.append({
            "name": name, "overrides": options,
            "final_equity": report["final_equity"],
            "total_return": report["total_return"], "total_pnl": report["total_pnl"],
            "fees_paid": report["fees_paid"], "max_drawdown": report["max_drawdown"],
            "fill_count": len(report["fill_rows"]),
            "rejected_decision_count": report["rejected_decision_count"],
            "report": report,
        })
    return {
        "status": "completed_paper_replay_stress_suite",
        "scenario_count": len(results), "scenarios": results,
        "aggregation": "independent_replays_from_identical_initial_state; not compounded",
        "execution_mode": "paper_only", "order_authorized": False,
        "limitations": [
            "Sensitivity analysis only; scenarios are not probability-weighted forecasts.",
            "All scenarios reuse the same recorded events and decisions; missing history is not repaired.",
            "Queue position, book continuity, hidden liquidity and intratrade price paths are not modelled.",
            "Do not select parameters using the same sample used for final performance claims.",
        ],
    }


def run_research_report_portfolio_stress_suite(
        report, events, quote_asset, quote_cash, scenarios,
        max_positions=5, allocation_pct=0.10, latency_seconds=0,
        max_book_age_seconds=5, fee=0.0035):
    """Stress-test a research shortlist using fixed, report-derived paper intents.

    Candidate selection and sizing happen once from the supplied research report.
    The exact same decisions are replayed in every cost/latency scenario so that
    scenario comparisons isolate execution assumptions rather than changing the
    strategy inputs. No exchange client, credentials, or order endpoint is used.
    """
    decisions = build_paper_buy_decisions(
        report, quote_asset, quote_cash,
        max_positions=max_positions, allocation_pct=allocation_pct, fee=fee,
    )
    result = run_portfolio_replay_stress_suite(
        events, decisions, quote_cash, scenarios,
        latency_seconds=latency_seconds,
        max_book_age_seconds=max_book_age_seconds, fee=fee,
    )
    result["quote_asset"] = quote_asset.strip().upper()
    result["paper_decisions"] = list(decisions)
    result["decision_policy"] = (
        "single research-report shortlist and sizing pass; identical paper "
        "decisions reused across independent execution scenarios"
    )
    return result
