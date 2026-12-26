import os
import tempfile
import unittest
from types import SimpleNamespace

from bitpin.event_execution_replay import (
    SnapshotExecutionError, simulate_snapshot_execution,
    simulate_journal_replay,
)
from bitpin.market_journal import JsonlMarketJournal
from bitpin.market_replay import JournalReplayReader


def snapshot(received=100, source=99, bids=None, asks=None, symbol="DOGE_USDT"):
    return {
        "schema_version": 1,
        "source": "bitpin_public_market",
        "status": "recorded",
        "event_type": "websocket_order_book_snapshot",
        "symbol": symbol,
        "received_at": received,
        "source_timestamp": source,
        "payload": {
            "symbol": symbol,
            "bids": bids or [[9.9, 2], [9.8, 3]],
            "asks": asks or [[10.1, 1], [10.2, 2]],
        },
    }


class EventExecutionReplayTests(unittest.TestCase):
    def test_buy_walks_asks_and_charges_quote_fee(self):
        result = simulate_snapshot_execution(
            [snapshot()], "DOGE_USDT", "buy", 2, 100, fee=0.01)
        self.assertEqual(result["status"], "filled")
        self.assertAlmostEqual(result["gross_quote"], 20.3)
        self.assertAlmostEqual(result["fee_quote"], 0.203)
        self.assertAlmostEqual(result["net_quote"], 20.503)
        self.assertEqual(result["levels_used"], 2)
        self.assertFalse(result["order_authorized"])

    def test_accepts_journal_normalized_mapping_levels(self):
        event = snapshot(
            bids=[{"price": 9.9, "amount": 2}],
            asks=[{"price": 10.1, "quantity": 2}],
        )
        result = simulate_snapshot_execution(
            [event], "DOGE_USDT", "buy", 1, 100, fee=0)
        self.assertEqual(result["status"], "filled")
        self.assertAlmostEqual(result["average_price"], 10.1)

    def test_accepts_decimal_string_levels_from_public_market_journal(self):
        event = snapshot(
            bids=[["9.9", "2"]],
            asks=[["10.1", "2"]],
        )
        result = simulate_snapshot_execution(
            [event], "DOGE_USDT", "buy", 1, 100, fee=0)
        self.assertEqual(result["status"], "filled")
        self.assertAlmostEqual(result["average_price"], 10.1)

    def test_payload_symbol_mismatch_is_rejected(self):
        event = snapshot()
        event["payload"]["symbol"] = "BTC_USDT"
        result = simulate_snapshot_execution(
            [event], "DOGE_USDT", "buy", 1, 100)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["reason"], "payload symbol mismatch")

    def test_sell_walks_bids_and_charges_fee(self):
        result = simulate_snapshot_execution(
            [snapshot()], "DOGE_USDT", "sell", 2, 100, fee=0.01)
        self.assertEqual(result["status"], "filled")
        self.assertAlmostEqual(result["gross_quote"], 19.8)
        self.assertAlmostEqual(result["net_quote"], 19.602)

    def test_insufficient_visible_depth_is_partial_not_fabricated(self):
        result = simulate_snapshot_execution(
            [snapshot(asks=[[10.1, 0.5]])], "DOGE_USDT", "buy", 1, 100)
        self.assertEqual(result["status"], "partial")
        self.assertAlmostEqual(result["filled_base"], 0.5)
        self.assertAlmostEqual(result["remaining_base"], 0.5)

    def test_latency_uses_first_snapshot_after_delay(self):
        first = snapshot(received=102, source=101, asks=[[10, 5]])
        second = snapshot(received=106, source=105, asks=[[11, 5]])
        result = simulate_snapshot_execution(
            [first, second], "DOGE_USDT", "buy", 1, 100,
            latency_seconds=5, max_book_age_seconds=5, fee=0)
        self.assertEqual(result["book_received_at"], 106)
        self.assertAlmostEqual(result["average_price"], 11)

    def test_stale_snapshot_is_rejected(self):
        result = simulate_snapshot_execution(
            [snapshot(received=100, source=90)], "DOGE_USDT", "buy", 1, 100,
            max_book_age_seconds=5)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["reason"], "snapshot is stale")

    def test_future_source_timestamp_is_rejected(self):
        result = simulate_snapshot_execution(
            [snapshot(received=100, source=101)], "DOGE_USDT", "buy", 1, 100)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["reason"], "snapshot source timestamp is in the future")

    def test_crossed_book_is_rejected(self):
        result = simulate_snapshot_execution(
            [snapshot(bids=[[10.2, 1]], asks=[[10.1, 1]])],
            "DOGE_USDT", "buy", 1, 100)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["reason"], "crossed or locked order book")

    def test_no_snapshot_after_latency_is_rejected(self):
        result = simulate_snapshot_execution(
            [snapshot(received=102)], "DOGE_USDT", "buy", 1, 100,
            latency_seconds=5)
        self.assertEqual(result["reason"], "no_book_snapshot_after_latency")

    def test_receive_time_regression_is_rejected(self):
        events = [snapshot(received=102), snapshot(received=101)]
        with self.assertRaises(SnapshotExecutionError):
            simulate_snapshot_execution(
                events, "DOGE_USDT", "buy", 1, 100)

    def test_untrusted_event_is_rejected(self):
        event = snapshot()
        event["source"] = "untrusted"
        result = simulate_snapshot_execution(
            [event], "DOGE_USDT", "buy", 1, 100)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["reason"], "untrusted journal provenance")

    def test_journal_reader_result_replays_snapshot_without_live_access(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "market.jsonl")
            journal = JsonlMarketJournal(path, clock=lambda: 100)
            journal.append({
                "kind": "websocket_order_book_snapshot",
                "payload": {
                    "symbol": "DOGE_USDT",
                    "timestamp": 99,
                    "bids": [{"price": 9.9, "amount": 2}],
                    "asks": [{"price": 10.1, "amount": 2}],
                },
            }, symbol="DOGE_USDT")
            replay = JournalReplayReader(path, symbol="DOGE_USDT").read()
            result = simulate_journal_replay(
                replay, "DOGE_USDT", "buy", 1, 100, fee=0)
            self.assertEqual(result["status"], "filled")
            self.assertEqual(result["execution_mode"], "paper_only")
            self.assertFalse(result["order_authorized"])

    def test_journal_adapter_rejects_live_or_claimed_continuity_result(self):
        replay = SimpleNamespace(
            events=(), symbol="DOGE_USDT", continuity="continuous",
            execution_mode="paper_only", order_authorized=False,
        )
        with self.assertRaises(SnapshotExecutionError):
            simulate_journal_replay(replay, "DOGE_USDT", "buy", 1, 100)

    def test_invalid_inputs_raise(self):
        with self.assertRaises(SnapshotExecutionError):
            simulate_snapshot_execution([], "DOGE_USDT", "hold", 1, 100)
        with self.assertRaises(SnapshotExecutionError):
            simulate_snapshot_execution([], "DOGE_USDT", "buy", 0, 100)


if __name__ == "__main__":
    unittest.main()
