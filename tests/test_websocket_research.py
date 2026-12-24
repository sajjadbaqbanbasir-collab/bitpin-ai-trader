import unittest

from bitpin.websocket_research import BitpinWebSocketResearchCollector


class FakeAsyncBitpin:
    def __init__(self, book_error=None, resync_error=None, trade_error=None):
        self.book_error = book_error
        self.resync_error = resync_error
        self.trade_error = trade_error
        self.fetches = 0

    async def fetch_order_book(self, symbol):
        self.fetches += 1
        if self.fetches > 1 and self.resync_error:
            raise self.resync_error
        return {"symbol": symbol, "bids": [["10", "2"]], "asks": [["11", "3"]], "timestamp": 1700000000}

    async def watch_order_book(self, symbol, timeout=None):
        if self.book_error:
            raise self.book_error
        return {"symbol": symbol, "bids": [["10.5", "2"]], "asks": [["11", "3"]], "timestamp": 1700000000}

    async def watch_trades(self, symbol, timeout=None):
        if self.trade_error:
            raise self.trade_error
        return [{"id": "t1", "side": "buy", "price": "10.5", "timestamp": 1700000000}]


class WebSocketResearchCollectorTests(unittest.IsolatedAsyncioTestCase):
    async def test_collects_public_snapshots_and_trades_without_execution(self):
        client = FakeAsyncBitpin()
        events = []
        sample = await BitpinWebSocketResearchCollector(
            client, event_sink=events.append, clock=lambda: 1700000000
        ).collect_once("DOGE_USDT")
        self.assertEqual(sample.status, "observed")
        self.assertEqual(sample.book_stream_status, "received")
        self.assertEqual(sample.trades_stream_status, "received")
        self.assertEqual(sample.latest_book["bids"][0][0], "10.5")
        self.assertEqual(len(sample.trades), 1)
        self.assertEqual(len(events), 3)
        self.assertEqual(sample.execution_mode, "paper_only")
        self.assertFalse(sample.order_authorized)
        self.assertEqual(sample.data_quality["status"], "healthy")
        self.assertEqual(sample.data_quality["continuity"], "unknown")
        self.assertEqual(sample.recovery_state, "STREAM_OBSERVED_CONTINUITY_UNKNOWN")

    async def test_book_stream_error_forces_rest_resync_and_degraded_status(self):
        client = FakeAsyncBitpin(book_error=TimeoutError("stream gap"))
        sample = await BitpinWebSocketResearchCollector(client, clock=lambda: 1700000000).collect_once("DOGE_USDT")
        self.assertEqual(sample.status, "degraded")
        self.assertEqual(sample.resync_status, "success")
        self.assertEqual(client.fetches, 2)
        self.assertEqual(sample.latest_book["symbol"], "DOGE_USDT")

    async def test_failed_resync_never_reuses_old_book_as_current(self):
        client = FakeAsyncBitpin(
            book_error=ConnectionError("disconnected"),
            resync_error=OSError("REST unavailable"),
        )
        sample = await BitpinWebSocketResearchCollector(client).collect_once("DOGE_USDT")
        self.assertEqual(sample.status, "degraded")
        self.assertIsNone(sample.latest_book)
        self.assertTrue(sample.resync_status.startswith("failed:"))

    async def test_trade_stream_error_does_not_invent_trades(self):
        client = FakeAsyncBitpin(trade_error=TimeoutError("no update"))
        sample = await BitpinWebSocketResearchCollector(client).collect_once("DOGE_USDT")
        self.assertEqual(sample.status, "degraded")
        self.assertEqual(sample.trades, ())
        self.assertTrue(sample.trades_stream_status.startswith("failed:"))

    async def test_local_event_buffer_is_bounded_and_reports_drops(self):
        client = FakeAsyncBitpin()
        sample = await BitpinWebSocketResearchCollector(
            client, max_buffer=2, clock=lambda: 1700000000
        ).collect_once("DOGE_USDT")
        self.assertEqual(sample.events_dropped_by_local_buffer, 1)
        self.assertEqual(sample.status, "degraded")


    async def test_recovery_warmup_continues_across_collection_cycles(self):
        client = FakeAsyncBitpin(book_error=TimeoutError("reconnect"))
        collector = BitpinWebSocketResearchCollector(
            client, clock=lambda: 1700000000, warmup_events=3)
        first = await collector.collect_once("DOGE_USDT")
        self.assertEqual(first.recovery_state, "STREAM_WARMUP")
        client.book_error = None
        second = await collector.collect_once("DOGE_USDT")
        self.assertEqual(second.recovery_state, "STREAM_WARMUP")
        third = await collector.collect_once("DOGE_USDT")
        self.assertEqual(third.recovery_state, "HEALTHY")
        self.assertFalse(third.order_authorized)

    async def test_async_journal_pending_write_marks_sample_degraded(self):
        class PendingSink:
            def __call__(self, event):
                return True

            def snapshot(self):
                return {"healthy": True, "failed": False, "pending": 1}

        sample = await BitpinWebSocketResearchCollector(
            FakeAsyncBitpin(), event_sink=PendingSink(),
            clock=lambda: 1700000000,
        ).collect_once("DOGE_USDT")
        self.assertEqual(sample.status, "degraded")
        self.assertIn("event_sink_failed_or_pending", sample.data_quality["issues"])
        self.assertFalse(sample.order_authorized)

    async def test_event_sink_failure_remains_degraded_across_cycles(self):
        class IntermittentSink:
            def __init__(self):
                self.calls = 0

            def __call__(self, event):
                self.calls += 1
                if self.calls == 1:
                    raise OSError("journal unavailable")

        sink = IntermittentSink()
        collector = BitpinWebSocketResearchCollector(
            FakeAsyncBitpin(), event_sink=sink, clock=lambda: 1700000000)
        first = await collector.collect_once("DOGE_USDT")
        second = await collector.collect_once("DOGE_USDT")
        self.assertEqual(first.status, "degraded")
        self.assertEqual(second.status, "degraded")
        self.assertIn("event_sink_failed_or_pending", second.data_quality["issues"])

    async def test_invalid_inputs_are_rejected(self):
        collector = BitpinWebSocketResearchCollector(FakeAsyncBitpin())
        with self.assertRaises(ValueError):
            await collector.collect_once("")
        with self.assertRaises(ValueError):
            await collector.collect_once("DOGE_USDT", timeout=0)
        with self.assertRaises(ValueError):
            BitpinWebSocketResearchCollector(FakeAsyncBitpin(), max_buffer=0)


if __name__ == "__main__":
    unittest.main()
