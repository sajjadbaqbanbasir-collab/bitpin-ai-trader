"""Fail-closed, read-only WebSocket sampling for Bitpin public market research.

The SDK owns Centrifugo reconnects. This adapter treats each order-book publication
as a complete snapshot (never as a delta), refreshes REST state after stream errors,
and marks the sample degraded whenever continuity cannot be established. It does
not place, cancel, or modify orders.
"""
import asyncio
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable, Optional, Tuple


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
    execution_mode: str = "paper_only"
    order_authorized: bool = False


class BitpinWebSocketResearchCollector:
    """Collect one bounded public-data sample using an injected AsyncBitpin client.

    `event_sink` is an optional append-only persistence callback. The local deque
    is deliberately bounded. A callback failure degrades the sample; it never
    blocks or authorizes execution. The SDK's internal queue-drop warning is not
    exposed as a programmatic counter, so stream continuity is never claimed.
    """

    def __init__(self, client, event_sink=None, clock=None, max_buffer=2000):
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

        initial_book = await self.client.fetch_order_book(symbol)
        self._record("rest_initial_order_book", initial_book)

        book_task = asyncio.create_task(
            self._watch(self.client.watch_order_book, symbol, float(timeout)))
        trades_task = asyncio.create_task(
            self._watch(self.client.watch_trades, symbol, float(timeout)))
        book_result, book_status = await book_task
        trades_result, trades_status = await trades_task

        resync_status = "not_required"
        latest_book = initial_book
        if book_status == "received":
            latest_book = book_result
            if not self._record("websocket_order_book_snapshot", book_result):
                resync_status = "event_sink_failed"
        else:
            # Timeout/reconnect/error means continuity is unknown. Never apply
            # an uncertain stream message to an old book; fetch a fresh snapshot.
            try:
                latest_book = await self.client.fetch_order_book(symbol)
                self._record("rest_resync_order_book", latest_book)
                resync_status = "success"
            except Exception as exc:
                latest_book = None
                resync_status = "failed:" + type(exc).__name__

        trades = tuple(trades_result) if trades_status == "received" else ()
        if trades_status == "received":
            for trade in trades:
                if not self._record("websocket_public_trade", trade):
                    trades_status = "event_sink_failed"
                    break

        statuses_ok = (
            book_status == "received"
            and trades_status == "received"
            and resync_status == "not_required"
            and not self._sink_failed
            and self._dropped == 0
        )
        return WebSocketResearchSample(
            symbol=symbol,
            status="observed" if statuses_ok else "degraded",
            initial_book=initial_book,
            latest_book=latest_book,
            trades=trades,
            book_stream_status=book_status,
            trades_stream_status=trades_status,
            resync_status=resync_status,
            events_dropped_by_local_buffer=self._dropped,
        )
