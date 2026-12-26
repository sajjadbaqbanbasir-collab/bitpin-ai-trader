"""Fail-closed, read-only WebSocket sampling for Bitpin public market research."""
import asyncio
from collections import deque
from dataclasses import dataclass
from typing import Any, Tuple

from .market_data_quality import assess_market_events, MarketDataRecoveryGate


@dataclass(frozen=True)
class WebSocketResearchSample:
    symbol: str
    status: str
    initial_book: Any
    latest_book: Any
    trades: Tuple[Any, ...]
    book_stream_status: str
    trades_stream_status: str
    resync_status: str
    events_dropped_by_local_buffer: int
    data_quality: Any = None
    recovery_state: str = "NOT_APPLICABLE"
    execution_mode: str = "paper_only"
    order_authorized: bool = False


class BitpinWebSocketResearchCollector:
    """Collect one bounded sample; SDK reconnects do not prove stream continuity.

    Timestamp values are accepted only as numeric Unix seconds. Millisecond or
    textual timestamps are deliberately left unknown rather than guessed.
    """
    def __init__(self, client, event_sink=None, clock=None, max_buffer=2000,
                 max_event_age_seconds=15.0, warmup_events=3):
        if client is None:
            raise ValueError("a public AsyncBitpin-compatible client is required")
        if isinstance(max_buffer, bool) or not isinstance(max_buffer, int) or not 1 <= max_buffer <= 100000:
            raise ValueError("max_buffer must be an integer from 1 to 100000")
        self.client = client
        self.event_sink = event_sink
        self.max_buffer = max_buffer
        self._events = deque(maxlen=max_buffer)
        self._dropped = 0
        self._sink_failed = False
        self.clock = clock or __import__("time").time
        self.max_event_age_seconds = max_event_age_seconds
        self.recovery = MarketDataRecoveryGate(warmup_events=warmup_events)

    @staticmethod
    def _plain_mapping(value):
        if isinstance(value, dict):
            return value
        try:
            return vars(value)
        except TypeError:
            return {}

    def _quality_event(self, value, received_at, is_trade=False):
        raw = self._plain_mapping(value)
        source_timestamp = raw.get("timestamp")
        # Do not guess milliseconds, parse arbitrary strings, or synthesize IDs.
        if isinstance(source_timestamp, bool) or not isinstance(source_timestamp, (int, float)):
            source_timestamp = None
        event_id = raw.get("event_id")
        trade_id = raw.get("trade_id", raw.get("id")) if is_trade else raw.get("trade_id")
        return {
            "source_timestamp": source_timestamp,
            "received_at": received_at,
            "event_id": event_id if isinstance(event_id, (str, int)) and not isinstance(event_id, bool) else None,
            "trade_id": trade_id if isinstance(trade_id, (str, int)) and not isinstance(trade_id, bool) else None,
        }

    def _record(self, kind, payload):
        if len(self._events) == self.max_buffer:
            self._dropped += 1
        event = {"kind": kind, "payload": payload}
        self._events.append(event)
        if self.event_sink is not None:
            try:
                result = self.event_sink(event)
                if asyncio.iscoroutine(result):
                    result.close()
                    raise TypeError("event_sink must be synchronous and non-blocking")
            except Exception:
                self._sink_failed = True
                return False
        return True

    async def _watch(self, method, symbol, timeout):
        try:
            value = await method(symbol, timeout=timeout)
            return value, "received"
        except Exception as exc:
            return exc, "failed:" + type(exc).__name__

    async def collect_once(self, symbol, timeout=5.0):
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be non-empty text")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("timeout must be positive")

        self._events.clear()
        self._dropped = 0
        # Sink failures are sticky for the collector lifetime: a later successful
        # callback must not erase evidence that an earlier event was lost.
        initial_book = await self.client.fetch_order_book(symbol)
        self._record("rest_initial_order_book", initial_book)

        book_task = asyncio.create_task(self._watch(self.client.watch_order_book, symbol, float(timeout)))
        trades_task = asyncio.create_task(self._watch(self.client.watch_trades, symbol, float(timeout)))
        book_result, book_status = await book_task
        trades_result, trades_status = await trades_task

        resync_status = "not_required"
        latest_book = initial_book
        recovered = False
        if book_status == "received":
            latest_book = book_result
            if not self._record("websocket_order_book_snapshot", book_result):
                resync_status = "event_sink_failed"
        else:
            self.recovery.on_disconnect()
            try:
                latest_book = await self.client.fetch_order_book(symbol)
                self._record("rest_resync_order_book", latest_book)
                resync_status = "success"
                snapshot_event = self._quality_event(latest_book, self.clock())
                snapshot_quality = assess_market_events(
                    [snapshot_event], now=self.clock(),
                    max_age_seconds=self.max_event_age_seconds)
                recovered = self.recovery.on_rest_snapshot(
                    fresh=(snapshot_quality["status"] == "healthy"
                           and snapshot_event["source_timestamp"] is not None),
                    valid=(latest_book is not None))
            except Exception as exc:
                latest_book = None
                resync_status = "failed:" + type(exc).__name__

        trades = tuple(trades_result) if trades_status == "received" else ()
        if trades_status == "received":
            for trade in trades:
                if not self._record("websocket_public_trade", trade):
                    trades_status = "event_sink_failed"
                    break

        now = self.clock()
        quality_events = []
        if book_status == "received":
            quality_events.append(self._quality_event(book_result, now))
        if trades_status == "received":
            quality_events.extend(self._quality_event(trade, now, is_trade=True) for trade in trades)
        quality = assess_market_events(
            quality_events, now=now, max_age_seconds=self.max_event_age_seconds)
        # Without exchange timestamps, received_at alone cannot prove source freshness.
        if quality_events and any(item["source_timestamp"] is None for item in quality_events):
            quality["issues"].append("missing_source_timestamp")
            quality["status"] = "degraded"
        if self._dropped:
            quality["issues"].append("local_buffer_dropped_events")
            quality["status"] = "degraded"
        if self.event_sink is not None and hasattr(self.event_sink, "snapshot"):
            try:
                sink_state = self.event_sink.snapshot()
                if (not sink_state.get("healthy", False)
                        or sink_state.get("failed", False)
                        or sink_state.get("pending", 0) > 0):
                    self._sink_failed = True
            except Exception:
                self._sink_failed = True
        if self._sink_failed:
            quality["issues"].append("event_sink_failed_or_pending")
            quality["status"] = "degraded"

        if self.recovery.snapshot()["state"] == "STREAM_WARMUP" and book_status == "received":
            # Warmup continues across collect_once calls; REST resync alone is insufficient.
            if quality["status"] == "healthy":
                for _ in quality_events:
                    self.recovery.on_stream_event("healthy", quality["continuity"])
            else:
                self.recovery.on_stream_event("degraded", quality["continuity"])
        if self.recovery.snapshot()["state"] == "HEALTHY":
            recovery_state = "HEALTHY"
        elif self.recovery.snapshot()["state"] == "STREAM_WARMUP":
            recovery_state = "STREAM_WARMUP"
        elif book_status == "received":
            recovery_state = "STREAM_OBSERVED_CONTINUITY_UNKNOWN"
        else:
            recovery_state = self.recovery.snapshot()["state"]

        statuses_ok = (
            book_status == "received" and trades_status == "received"
            and resync_status == "not_required" and quality["status"] == "healthy"
            and quality["continuity"] == "unknown" and not self._sink_failed
            and self._dropped == 0
        )
        return WebSocketResearchSample(
            symbol=symbol, status="observed" if statuses_ok else "degraded",
            initial_book=initial_book, latest_book=latest_book, trades=trades,
            book_stream_status=book_status, trades_stream_status=trades_status,
            resync_status=resync_status, events_dropped_by_local_buffer=self._dropped,
            data_quality=quality, recovery_state=recovery_state,
        )
