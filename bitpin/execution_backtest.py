"""Conservative OHLCV execution simulator for historical strategy research.

This is deliberately separate from LiveBroker and PaperBroker. It models delayed
signals, bar-volume participation caps, partial fills, taker fees and adverse
slippage/market impact. OHLCV cannot reveal queue position or true intrabar paths;
reports must not be interpreted as exchange-grade fill reconstruction.
"""
import math
from decimal import Decimal

from .backtest import Panel
from .markets import DEFAULT_TAKER_FEE


def simulate_execution_model(panel, weights, start=0, init_equity=1.0,
                             fee=DEFAULT_TAKER_FEE, slippage=0.0005,
                             max_volume_participation=0.05, latency_bars=0,
                             impact_coefficient=0.001, rebalance_threshold=0.02):
    """Simulate target weights with conservative OHLCV-based execution.

    A target decided at close k is eligible at open k+1+latency_bars.
    Per-bar fills are capped at max_volume_participation of that bar's base
    volume. Unfilled quantity remains implicit in the target and is retried
    against later bars while the delayed target remains unchanged.

    Slippage is adverse and equals base slippage plus
    impact_coefficient * sqrt(fill_notional / bar_quote_volume), capped at 10%.
    This is a stress approximation, not a calibrated market-impact model.
    """
    def finite_number(name, value, minimum=None, maximum=None):
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValueError("%s must be a finite number" % name)
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("%s must be a finite number" % name)
        if minimum is not None and value < minimum:
            raise ValueError("%s is below its minimum" % name)
        if maximum is not None and value > maximum:
            raise ValueError("%s is above its maximum" % name)
        return value

    fee = finite_number("fee", fee, 0, 0.5)
    slippage = finite_number("slippage", slippage, 0, 0.1)
    participation = finite_number("max_volume_participation", max_volume_participation, 0, 1)
    impact = finite_number("impact_coefficient", impact_coefficient, 0, 1)
    threshold = finite_number("rebalance_threshold", rebalance_threshold, 0, 1)
    init_equity = finite_number("init_equity", init_equity, 0)
    if isinstance(latency_bars, bool) or not isinstance(latency_bars, int) or latency_bars < 0:
        raise ValueError("latency_bars must be a non-negative integer")
    if not isinstance(start, int) or isinstance(start, bool) or not 0 <= start < len(panel):
        raise ValueError("start must be a valid panel index")

    symbols = [symbol for symbol in panel.symbols if symbol in weights]
    for symbol in symbols:
        if len(weights[symbol]) != len(panel):
            raise ValueError("weights[%s] length does not match panel" % symbol)
        for value in weights[symbol]:
            if value is not None:
                finite_number("target weight", value, 0, 1)

    cash = init_equity
    units = dict((symbol, 0.0) for symbol in symbols)
    equity, trades, exposure = [], [], []
    fees_paid = 0.0
    for i in range(start, len(panel)):
        # Close(k) signal is executed no earlier than open(k+1+latency).
        signal_index = i - 1 - latency_bars
        if signal_index >= start:
            opens = dict((s, panel[s]["open"][i]) for s in symbols)
            eq_open = cash + sum(units[s] * opens[s] for s in symbols if opens[s] is not None)
            if eq_open > 0:
                targets = {}
                for s in symbols:
                    value = weights[s][signal_index]
                    targets[s] = 0.0 if value is None else min(1.0, max(0.0, float(value)))
                total_target = sum(targets.values())
                if total_target > 1.0:
                    targets = dict((s, w / total_target) for s, w in targets.items())
                # Determine sell-before-buy order from the opening portfolio, then
                # recompute equity and each symbol's weight after every fill. Fees,
                # slippage and earlier fills otherwise make later target notionals stale.
                current = dict((s, units[s] * opens[s] / eq_open if opens[s] is not None else 0.0)
                               for s in symbols)
                ordered = sorted(symbols, key=lambda s: targets[s] - current[s])
                for s in ordered:
                    px_open = opens[s]
                    volume = panel[s]["volume"][i]
                    if px_open is None or volume is None or volume <= 0:
                        continue
                    eq_open = cash + sum(
                        units[other] * opens[other] for other in symbols
                        if opens[other] is not None
                    )
                    if not math.isfinite(eq_open) or eq_open <= 0:
                        continue
                    current_weight = units[s] * px_open / eq_open
                    delta = targets[s] - current_weight
                    full_exit = targets[s] == 0 and units[s] > 0
                    if abs(delta) < threshold and not full_exit:
                        continue
                    bar_base_capacity = max(0.0, float(volume) * participation)
                    if bar_base_capacity <= 0:
                        continue
                    if delta < 0:
                        is_partial = False
                        requested_base = units[s] if full_exit else min(units[s], -delta * eq_open / px_open)
                        filled_base = min(requested_base, bar_base_capacity)
                        if filled_base <= 0:
                            continue
                        notional = filled_base * px_open
                        impact_slip = impact * math.sqrt(min(1.0, notional / (float(volume) * px_open)))
                        effective_slippage = min(0.10, slippage + impact_slip)
                        fill_price = px_open * (1.0 - effective_slippage)
                        proceeds = filled_base * fill_price
                        fee_paid = proceeds * fee
                        cash += proceeds - fee_paid
                        units[s] -= filled_base
                        side = "sell"
                    else:
                        requested_quote = min(delta * eq_open, cash)
                        quote_capacity = bar_base_capacity * px_open
                        filled_quote = min(requested_quote, quote_capacity)
                        is_partial = filled_quote + 1e-12 < requested_quote
                        if filled_quote <= 0:
                            continue
                        impact_slip = impact * math.sqrt(min(1.0, filled_quote / (float(volume) * px_open)))
                        effective_slippage = min(0.10, slippage + impact_slip)
                        fill_price = px_open * (1.0 + effective_slippage)
                        fee_paid = filled_quote * fee
                        filled_base = (filled_quote - fee_paid) / fill_price
                        requested_base = requested_quote / px_open
                        cash -= filled_quote
                        units[s] += filled_base
                        side = "buy"
                    fees_paid += fee_paid
                    trades.append({
                        "ts": panel.ts[i], "signal_ts": panel.ts[signal_index], "symbol": s,
                        "side": side, "requested_base": requested_base,
                        "filled_base": filled_base, "fill_price": fill_price,
                        "fee": fee_paid, "slippage_rate": effective_slippage,
                        "partial": is_partial or (side == "sell" and filled_base + 1e-12 < requested_base),
                        "bar_volume": float(volume), "latency_bars": latency_bars,
                    })

        closes = dict((s, panel[s]["close"][i]) for s in symbols)
        position_value = sum(units[s] * closes[s] for s in symbols if closes[s] is not None)
        mark_equity = cash + position_value
        equity.append(mark_equity)
        exposure.append(position_value / mark_equity if mark_equity > 0 else 0.0)

    return {
        "ts": panel.ts[start:], "equity": equity, "trades": trades,
        "fees": fees_paid, "exposure": exposure, "init": init_equity,
        "execution_model": {
            "fee": fee, "base_slippage": slippage,
            "max_volume_participation": participation,
            "latency_bars": latency_bars, "impact_coefficient": impact,
            "fill_source": "OHLCV_bar_volume_approximation",
            "queue_position": "not_modelled", "intrabar_path": "unknown",
        },
    }
