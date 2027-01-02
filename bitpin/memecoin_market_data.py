"""Read-only Bitpin market snapshots for memecoin research.

Only public markets(), tickers(), orderbook(), and optional matches() client methods are called.
The optional matches() method captures a bounded sample of recent public trades when
the installed client exposes it; missing support is reported as unavailable.
"""
from decimal import Decimal, InvalidOperation
from itertools import islice
import math
import time

from .markets import parse_book, parse_symbol


class MarketDataUnavailable(RuntimeError):
    """Public market data is missing or unusable."""


_QUOTE_VOLUME_KEYS = ("quote_volume_24h",)
_TIME_KEYS = ("timestamp", "updated_at", "time")
_MAX_ORDER_BOOK_LEVELS = 5000
_MAX_MARKET_ROWS = 10000
_MAX_TICKER_AGE_SECONDS = 300.0
_RESEARCH_TIMEFRAMES = ("1m", "5m", "15m", "1h", "4h", "1d")
DEFAULT_CANDLE_TIMEFRAME = "1m"
# Mirrors BitpinClient.candles: no caller may widen the public request bound.
_MAX_CANDLE_LIMIT = 500


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return out if out.is_finite() else None


def _clock_epoch(value):
    """Convert an injected clock value to a positive finite epoch safely."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def _epoch(value):
    n = _number(value)
    if n is None or n <= 0:
        return None
    try:
        n = float(n)
    except (OverflowError, TypeError, ValueError):
        return None
    # Reject both overflow and positive Decimal values that underflow to 0.0.
    if not math.isfinite(n) or n <= 0:
        return None
    if n > 100000000000:
        n /= 1000.0
    return n if math.isfinite(n) and n > 0 else None


def _representable(value):
    """Require Decimal values and derived quote amounts to survive float consumers."""
    if value is None or not value.is_finite():
        return False
    try:
        converted = float(value)
    except (OverflowError, TypeError, ValueError):
        return False
    return math.isfinite(converted) and (value == 0 or converted != 0.0)




def _market_rows(rows, label):
    if not isinstance(rows, (list, tuple)):
        raise MarketDataUnavailable("%s response is not a row list" % label)
    if len(rows) > _MAX_MARKET_ROWS:
        raise MarketDataUnavailable("%s response exceeds the safety row limit" % label)
    return rows


class BitpinReadOnlyMarketData:
    """Read active IRT/USDT markets and bounded public order-book snapshots."""

    def __init__(self, client, clock=time.time, depth_levels=10,
                 trade_stream_provider=None, trade_stream_timeout=3.0,
                 trade_rest_poll_provider=None):
        if client is None:
            raise ValueError("a BitpinClient-compatible public client is required")
        if isinstance(depth_levels, bool) or not isinstance(depth_levels, int) or not 1 <= depth_levels <= 50:
            raise ValueError("depth_levels must be an integer from 1 to 50")
        if isinstance(trade_stream_timeout, bool) or not isinstance(trade_stream_timeout, (int, float)) or not 0.1 <= trade_stream_timeout <= 60:
            raise ValueError("trade_stream_timeout must be between 0.1 and 60 seconds")
        self.client, self.clock, self.depth_levels = client, clock, depth_levels
        self.trade_stream_provider = trade_stream_provider
        self.trade_stream_timeout = float(trade_stream_timeout)
        self.trade_rest_poll_provider = trade_rest_poll_provider

    @staticmethod
    def _normalize_stream_trades(rows):
        """Convert official Bitpin SDK Trade rows back to the public matches shape."""
        out = []
        for row in rows if isinstance(rows, (list, tuple)) else ():
            if not isinstance(row, dict):
                continue
            info = row.get("info")
            if isinstance(info, dict) and all(k in info for k in ("price", "base_amount", "side", "time")):
                out.append(dict(info))
                if len(out) >= 500:
                    break
                continue
            stamp = row.get("timestamp")
            if stamp is None:
                continue
            out.append({
                "id": row.get("id"), "price": row.get("price"),
                "base_amount": row.get("amount"), "quote_amount": row.get("cost"),
                "side": row.get("side"), "time": stamp,
            })
            if len(out) >= 500:
                break
        return tuple(out)

    @staticmethod
    def _merge_trade_rows(rest_rows, stream_rows, limit=500):
        """Merge REST and stream prints without duplicating identified trades."""
        merged, seen = [], set()
        # Bound work per provider and avoid materializing untrusted responses.
        for rows in (rest_rows, stream_rows):
            for row in islice(rows or (), limit):
                if not isinstance(row, dict):
                    continue
                ident = row.get("id")
                key = ("id", str(ident)) if ident not in (None, "") else (
                    "row", str(row.get("time", row.get("timestamp"))), str(row.get("price")),
                    str(row.get("base_amount")), str(row.get("side")))
                if key in seen:
                    continue
                seen.add(key)
                merged.append(row)
        return tuple(merged[-limit:])

    def active_symbols(self):
        rows = _market_rows(self.client.markets(), "markets")
        active = []
        for row in rows:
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

    def public_candles(self, symbol, timeframe=DEFAULT_CANDLE_TIMEFRAME, limit=500):
        """Read bounded public OHLCV candles for one market.

        This is the same unauthenticated ``candles()`` read the snapshot path uses;
        it exposes no order, account, or authenticated surface.
        """
        if not isinstance(symbol, str):
            raise ValueError("symbol must be text")
        symbol = symbol.strip().upper()
        try:
            parse_symbol(symbol)
        except ValueError:
            raise ValueError("invalid Bitpin market symbol")
        if timeframe not in _RESEARCH_TIMEFRAMES:
            raise ValueError("unsupported research candle timeframe")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_CANDLE_LIMIT:
            raise ValueError("candle limit must be an integer from 1 to %d" % _MAX_CANDLE_LIMIT)
        method = getattr(self.client, "candles", None)
        if not callable(method):
            raise MarketDataUnavailable("public candle read is not configured")
        try:
            rows = method(symbol, timeframe=timeframe, limit=limit)
        except Exception as exc:
            raise MarketDataUnavailable("public candle read failed: %s" % type(exc).__name__)
        if isinstance(rows, dict):
            rows = rows.get("results", rows.get("candles", ()))
        if not isinstance(rows, (list, tuple)):
            raise MarketDataUnavailable("public candle response is invalid")
        return tuple(rows[:limit])

    def candidate_snapshot(self, symbol):
        if not isinstance(symbol, str):
            raise ValueError("symbol must be text")
        symbol = symbol.strip().upper()
        try:
            base, quote = parse_symbol(symbol)
        except ValueError:
            raise ValueError("invalid Bitpin market symbol")
        fetch_started_at = _clock_epoch(self.clock())
        if fetch_started_at is None:
            raise ValueError("clock must return a positive finite epoch timestamp")

        market_rows = _market_rows(self.client.markets(), "markets")
        market = next((r for r in market_rows
                       if isinstance(r, dict) and str(r.get("symbol", "")).upper() == symbol), None)
        if market is None:
            raise MarketDataUnavailable("symbol is not present in Bitpin market catalogue")
        if market.get("tradable", market.get("active", False)) is not True or market.get("suspended", False) is True:
            raise MarketDataUnavailable("Bitpin market is inactive or suspended")

        ticker_rows = _market_rows(self.client.tickers(), "tickers")
        ticker = next((r for r in ticker_rows
                       if isinstance(r, dict) and str(r.get("symbol", "")).upper() == symbol), None)
        if ticker is None:
            raise MarketDataUnavailable("ticker is missing for Bitpin market")

        raw_book = self.client.orderbook(symbol)
        if not isinstance(raw_book, dict):
            raise MarketDataUnavailable("order book response is invalid")
        for side_name in ("bids", "asks"):
            levels = raw_book.get(side_name, ())
            if not isinstance(levels, (list, tuple)) or len(levels) > _MAX_ORDER_BOOK_LEVELS:
                raise MarketDataUnavailable("order book level count is invalid or exceeds the safety bound")
        book = parse_book(raw_book)
        if not book["bids"] or not book["asks"]:
            raise MarketDataUnavailable("order book has no usable two-sided liquidity")
        bid, ask = book["bids"][0][0], book["asks"][0][0]
        if ask < bid:
            raise MarketDataUnavailable("crossed order book rejected")
        mid = (bid + ask) / Decimal(2)
        if mid <= 0:
            raise MarketDataUnavailable("invalid order-book midpoint")

        selected_bids = book["bids"][:self.depth_levels]
        selected_asks = book["asks"][:self.depth_levels]
        for price, amount in selected_bids + selected_asks:
            if not _representable(price) or not _representable(amount):
                raise MarketDataUnavailable("order-book level is outside the supported numeric range")
            if not _representable(price * amount):
                raise MarketDataUnavailable("order-book quote depth is outside the supported numeric range")
        bid_depth = sum((p * amount for p, amount in selected_bids), Decimal(0))
        ask_depth = sum((p * amount for p, amount in selected_asks), Decimal(0))
        if not _representable(bid_depth) or not _representable(ask_depth):
            raise MarketDataUnavailable("aggregated order-book depth is outside the supported numeric range")
        quote_volume = None
        for key in _QUOTE_VOLUME_KEYS:
            if key in ticker:
                quote_volume = _number(ticker.get(key))
                break
        if quote_volume is not None and (quote_volume < 0 or not _representable(quote_volume)):
            # An out-of-range volume is unknown, never a usable liquidity signal.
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
        rest_match_count = len(matches)
        rest_poll_status, rest_poll_trades = "not_configured", ()
        rest_poll_new_count = 0
        if callable(self.trade_rest_poll_provider):
            selected_poll_symbol = getattr(self.trade_rest_poll_provider, "selected_symbol", None)
            if selected_poll_symbol and str(selected_poll_symbol).strip().upper() != symbol:
                rest_poll_status = "not_selected"
            else:
                try:
                    polled = self.trade_rest_poll_provider(symbol)
                    if isinstance(polled, dict):
                        polled = polled.get("results", polled.get("matches", ()))
                    rest_poll_trades = tuple(islice(polled, 500)) if isinstance(polled, (list, tuple)) else ()
                    baseline_unique = self._merge_trade_rows((), matches)
                    combined_unique = self._merge_trade_rows(baseline_unique, rest_poll_trades)
                    rest_poll_new_count = max(0, len(combined_unique) - len(baseline_unique))
                    rest_poll_status = (
                        "new_trades" if rest_poll_new_count else
                        "no_new_trades" if rest_poll_trades else "empty"
                    )
                    matches = self._merge_trade_rows(matches, rest_poll_trades)
                except Exception:
                    rest_poll_status, rest_poll_trades = "unavailable", ()
                    rest_poll_new_count = 0
        websocket_status, websocket_trades = "not_configured", ()
        if callable(self.trade_stream_provider):
            try:
                streamed = self.trade_stream_provider(symbol, timeout=self.trade_stream_timeout)
                websocket_trades = self._normalize_stream_trades(streamed)
                websocket_status = "available" if websocket_trades else "empty"
                matches = self._merge_trade_rows(matches, websocket_trades)
                matches_status = "available" if matches else "empty"
            except Exception as exc:
                websocket_status = ("timeout" if "timeout" in type(exc).__name__.lower()
                                    or type(exc).__name__ == "RequestTimeout" else "unavailable")
        candles_by_timeframe, candle_status = {}, {}
        candle_method = getattr(self.client, "candles", None)
        if callable(candle_method):
            for timeframe in _RESEARCH_TIMEFRAMES:
                try:
                    raw_candles = candle_method(symbol, timeframe=timeframe, limit=120)
                    if isinstance(raw_candles, dict):
                        raw_candles = raw_candles.get("results", raw_candles.get("candles", ()))
                    if isinstance(raw_candles, (list, tuple)):
                        candles_by_timeframe[timeframe] = tuple(raw_candles[:120])
                        candle_status[timeframe] = "available" if raw_candles else "empty"
                    else:
                        candle_status[timeframe] = "invalid_response"
                except Exception as exc:
                    candle_status[timeframe] = "unavailable:" + type(exc).__name__
        else:
            candle_status = {timeframe: "not_configured" for timeframe in _RESEARCH_TIMEFRAMES}

        stream_diagnostics = getattr(self.trade_stream_provider, "diagnostics", {})
        stream_detail = stream_diagnostics.get(symbol, {}) if isinstance(stream_diagnostics, dict) else {}
        websocket_error = (str(stream_detail.get("error", ""))[:200]
                           if isinstance(stream_detail, dict) else "")

        fetched_at = _clock_epoch(self.clock())
        if fetched_at is None or fetched_at < fetch_started_at:
            raise ValueError("clock must return a positive finite non-decreasing epoch timestamp")
        if source_ts is not None and source_ts > fetched_at:
            raise MarketDataUnavailable("ticker timestamp is in the future")
        ticker_age_seconds = fetched_at - source_ts if source_ts is not None else None
        if ticker_age_seconds is None or ticker_age_seconds > _MAX_TICKER_AGE_SECONDS:
            # The order book is freshly fetched, but stale/untimestamped turnover
            # cannot qualify a market for liquidity screening.
            quote_volume = None

        spread_bps = ((ask - bid) / mid) * Decimal(10000)
        if not _representable(mid) or not _representable(spread_bps):
            raise MarketDataUnavailable("derived order-book price metric is outside the supported numeric range")

        return {
            "symbol": symbol, "base": base, "quote": quote,
            "observed_at": fetched_at,
            "fetched_at": fetched_at,
            "timestamp_kind": "local_fetch_time",
            "ticker_observed_at": source_ts,
            "ticker_age_seconds": ticker_age_seconds,
            "spread_bps": spread_bps,
            "quote_volume_24h": quote_volume,
            "bid_depth_quote": bid_depth, "ask_depth_quote": ask_depth,
            "best_bid": bid, "best_ask": ask, "mid_price": mid,
            "bid_levels": tuple((str(p), str(q)) for p, q in book["bids"][:self.depth_levels]),
            "ask_levels": tuple((str(p), str(q)) for p, q in book["asks"][:self.depth_levels]),
            "recent_trades": matches, "matches_status": matches_status,
            "candles_by_timeframe": candles_by_timeframe,
            "candle_fetch_status": candle_status,
            "matches_rest_count": rest_match_count,
            "matches_rest_poll_count": len(rest_poll_trades),
            "matches_rest_poll_new_count": rest_poll_new_count,
            "matches_rest_poll_status": rest_poll_status,
            "matches_websocket_count": len(websocket_trades),
            "matches_websocket_status": websocket_status,
            "matches_websocket_error": websocket_error,
            "depth_levels": self.depth_levels,
            "volume_status": "available" if quote_volume is not None else "unknown",
            "source": ("bitpin_public_rest+websocket" if websocket_trades
                       else "bitpin_public_rest+rest_poll" if rest_poll_new_count
                       else "bitpin_public_rest"),
            "execution_mode": "paper_only", "order_authorized": False,
        }
