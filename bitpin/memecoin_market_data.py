"""Read-only Bitpin market snapshots for memecoin research.

Only public markets(), tickers(), orderbook(), and optional matches() client methods are called.\nThe optional matches() method captures a bounded sample of recent public trades when\nthe installed client exposes it; missing support is reported as unavailable.
"""
from decimal import Decimal, InvalidOperation
import math
import time

from .markets import parse_book, parse_symbol


class MarketDataUnavailable(RuntimeError):
    """Public market data is missing or unusable."""


_QUOTE_VOLUME_KEYS = ("quote_volume_24h", "quoteVolume24h", "quote_volume", "quoteVolume", "volume_24h_quote", "volumeQuote", "volume_quote")
_TIME_KEYS = ("timestamp", "updated_at", "time")


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return out if out.is_finite() else None


def _epoch(value):
    n = _number(value)
    if n is None or n <= 0:
        return None
    n = float(n)
    if n > 100000000000:
        n /= 1000.0
    return n if math.isfinite(n) else None


class BitpinReadOnlyMarketData:
    """Read active IRT/USDT markets and bounded public order-book snapshots."""

    def __init__(self, client, clock=time.time, depth_levels=10):
        if client is None:
            raise ValueError("a BitpinClient-compatible public client is required")
        if isinstance(depth_levels, bool) or not isinstance(depth_levels, int) or not 1 <= depth_levels <= 50:
            raise ValueError("depth_levels must be an integer from 1 to 50")
        self.client, self.clock, self.depth_levels = client, clock, depth_levels

    def active_symbols(self):
        rows = self.client.markets()
        active = []
        for row in rows or []:
            if not isinstance(row, dict) or not isinstance(row.get("symbol"), str):
                continue
            try:
                base, quote = parse_symbol(row["symbol"].upper())
            except ValueError:
                continue
            tradable = row.get("tradable", row.get("active", False))
            if tradable is True and row.get("suspended", False) is not True and quote in ("IRT", "USDT"):
                active.append("%s_%s" % (base, quote))
        return tuple(sorted(set(active)))

    def candidate_snapshot(self, symbol):
        if not isinstance(symbol, str):
            raise ValueError("symbol must be text")
        symbol = symbol.strip().upper()
        try:
            base, quote = parse_symbol(symbol)
        except ValueError:
            raise ValueError("invalid Bitpin market symbol")
        fetch_started_at = float(self.clock())
        if not math.isfinite(fetch_started_at) or fetch_started_at <= 0:
            raise ValueError("clock must return a positive finite epoch timestamp")

        market_rows = self.client.markets()
        market = next((r for r in market_rows or []
                       if isinstance(r, dict) and str(r.get("symbol", "")).upper() == symbol), None)
        if market is None:
            raise MarketDataUnavailable("symbol is not present in Bitpin market catalogue")
        if market.get("tradable", market.get("active", False)) is not True or market.get("suspended", False) is True:
            raise MarketDataUnavailable("Bitpin market is inactive or suspended")

        ticker_rows = self.client.tickers()
        ticker = next((r for r in ticker_rows or []
                       if isinstance(r, dict) and str(r.get("symbol", "")).upper() == symbol), None)
        if ticker is None:
            raise MarketDataUnavailable("ticker is missing for Bitpin market")

        book = parse_book(self.client.orderbook(symbol))
        if not book["bids"] or not book["asks"]:
            raise MarketDataUnavailable("order book has no usable two-sided liquidity")
        bid, ask = book["bids"][0][0], book["asks"][0][0]
        if ask < bid:
            raise MarketDataUnavailable("crossed order book rejected")
        mid = (bid + ask) / Decimal(2)
        if mid <= 0:
            raise MarketDataUnavailable("invalid order-book midpoint")

        bid_depth = sum((p * amount for p, amount in book["bids"][:self.depth_levels]), Decimal(0))
        ask_depth = sum((p * amount for p, amount in book["asks"][:self.depth_levels]), Decimal(0))
        quote_volume = None
        for key in _QUOTE_VOLUME_KEYS:
            if key in ticker:
                quote_volume = _number(ticker.get(key))
                break
        if quote_volume is not None and quote_volume < 0:
            quote_volume = None

        source_ts = None
        for key in _TIME_KEYS:
            source_ts = _epoch(ticker.get(key))
            if source_ts is not None:
                break

        matches, matches_status = (), "unavailable"
        matches_method = getattr(self.client, "matches", None)
        if callable(matches_method):
            try:
                raw_matches = matches_method(symbol)
                if isinstance(raw_matches, dict):
                    raw_matches = raw_matches.get("results", raw_matches.get("matches", ()))
                if isinstance(raw_matches, (list, tuple)):
                    matches = tuple(raw_matches[:500])
                    matches_status = "available" if matches else "empty"
            except Exception:
                matches, matches_status = (), "unavailable"

        fetched_at = float(self.clock())
        if not math.isfinite(fetched_at) or fetched_at < fetch_started_at:
            raise ValueError("clock must return a finite non-decreasing epoch timestamp")

        return {
            "symbol": symbol, "base": base, "quote": quote,
            # The order book is fetched now; ticker timestamp is separately
            # retained because it may represent the last trade, not book freshness.
            "observed_at": fetched_at,
            "fetched_at": fetched_at,
            "timestamp_kind": "local_fetch_time",
            "ticker_observed_at": source_ts,
            "ticker_age_seconds": (max(0.0, fetched_at - source_ts) if source_ts is not None else None),
            "spread_bps": ((ask - bid) / mid) * Decimal(10000),
            "quote_volume_24h": quote_volume,
            "bid_depth_quote": bid_depth, "ask_depth_quote": ask_depth,
            "best_bid": bid, "best_ask": ask, "mid_price": mid,
            "bid_levels": tuple((str(p), str(q)) for p, q in book["bids"][:self.depth_levels]),
            "ask_levels": tuple((str(p), str(q)) for p, q in book["asks"][:self.depth_levels]),
            "recent_trades": matches, "matches_status": matches_status,
            "depth_levels": self.depth_levels,
            "volume_status": "available" if quote_volume is not None else "unknown",
            "source": "bitpin_public_rest",
            "execution_mode": "paper_only", "order_authorized": False,
        }
