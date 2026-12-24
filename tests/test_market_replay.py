import json
import os
import tempfile
import unittest

from bitpin.market_journal import JsonlMarketJournal
from bitpin.market_replay import JournalReplayReader, MultiJournalReplayReader, ReplayError


class MarketReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "market.jsonl")
        self.journal = JsonlMarketJournal(
            self.path, clock=lambda: 1700000000.0)

    def tearDown(self):
        self.temp.cleanup()

    def append_trade(self, trade_id="trade-1", symbol="DOGE_USDT", timestamp=1699999999):
        return self.journal.append({
            "kind": "websocket_public_trade",
            "payload": {
                "symbol": symbol, "id": trade_id, "side": "buy",
                "price": "0.12", "amount": "5", "timestamp": timestamp,
            },
        })

    def test_reads_records_and_deduplicates_public_trade_ids(self):
        self.append_trade("same-trade")
        self.append_trade("same-trade")
        self.append_trade("other-trade")
        result = JournalReplayReader(self.path).read()
        self.assertEqual(result.records_read, 3)
        self.assertEqual(len(result.events), 2)
        self.assertEqual(result.duplicate_trade_records, 1)
        self.assertEqual(result.continuity, "unknown")
        self.assertEqual(result.execution_mode, "paper_only")
        self.assertFalse(result.order_authorized)

    def test_symbol_filter_is_applied_after_validation(self):
        self.append_trade("doge", "DOGE_USDT")
        self.append_trade("pepe", "PEPE_USDT")
        result = JournalReplayReader(self.path, symbol="PEPE_USDT").read()
        self.assertEqual(len(result.events), 1)
        self.assertEqual(result.events[0]["symbol"], "PEPE_USDT")
        self.assertEqual(result.records_read, 2)

    def test_rejects_incomplete_final_line_without_repair(self):
        self.append_trade()
        with open(self.path, "ab") as handle:
            handle.write(b'{"schema_version":1')
        with self.assertRaises(ReplayError):
            JournalReplayReader(self.path).read()
        with open(self.path, "rb") as handle:
            self.assertTrue(handle.read().endswith(b'{"schema_version":1'))

    def test_rejects_duplicate_event_ids(self):
        self.append_trade()
        with open(self.path, "r", encoding="utf-8") as handle:
            row = json.loads(handle.readline())
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        with self.assertRaises(ReplayError):
            JournalReplayReader(self.path).read()

    def test_rejects_untrusted_source_and_bad_schema(self):
        self.append_trade()
        with open(self.path, "r", encoding="utf-8") as handle:
            row = json.loads(handle.readline())
        row["source"] = "untrusted"
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        with self.assertRaises(ReplayError):
            JournalReplayReader(self.path).read()

    def test_rejects_out_of_order_receive_timestamps(self):
        values = iter((1700000002.0, 1700000001.0))
        journal = JsonlMarketJournal(
            self.path, clock=lambda: next(values))
        for trade_id in ("one", "two"):
            journal.append({
                "kind": "websocket_public_trade",
                "payload": {"symbol": "DOGE_USDT", "id": trade_id, "price": "1"},
            })
        with self.assertRaises(ReplayError):
            JournalReplayReader(self.path).read()

    def test_enforces_total_record_limit_even_with_symbol_filter(self):
        self.append_trade("one", "DOGE_USDT")
        self.append_trade("two", "PEPE_USDT")
        with self.assertRaises(ReplayError):
            JournalReplayReader(self.path, max_records=1, symbol="DOGE_USDT").read()


    def test_restart_then_replay_is_repeatable_and_never_authorizes_orders(self):
        first_id = self.append_trade("restart-trade")
        # A new writer instance validates the existing journal before appending.
        restarted = JsonlMarketJournal(
            self.path, clock=lambda: 1700000001.0)
        restarted.append({
            "kind": "websocket_public_trade",
            "payload": {
                "symbol": "DOGE_USDT", "id": "second-trade",
                "side": "sell", "price": "0.11", "amount": "3",
                "timestamp": 1700000000,
            },
        })
        first = JournalReplayReader(self.path).read()
        second = JournalReplayReader(self.path).read()
        self.assertEqual(first.records_read, 2)
        self.assertEqual(
            [event["event_id"] for event in first.events],
            [event["event_id"] for event in second.events],
        )
        self.assertEqual(first.events[0]["event_id"], first_id)
        self.assertEqual(first.continuity, "unknown")
        self.assertEqual(first.execution_mode, "paper_only")
        self.assertFalse(first.order_authorized)


    def test_multifile_replay_requires_explicit_oldest_to_newest_order(self):
        old_path = self.path + ".1"
        old_journal = JsonlMarketJournal(old_path, clock=lambda: 1699999998.0)
        old_journal.append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "older", "price": "1"},
        })
        self.append_trade("newer")
        result = MultiJournalReplayReader([old_path, self.path]).read()
        self.assertEqual(result.records_read, 2)
        self.assertEqual([e["payload"]["id"] for e in result.events],
                         ["older", "newer"])
        self.assertEqual(result.continuity, "unknown")
        self.assertEqual(result.execution_mode, "paper_only")
        self.assertFalse(result.order_authorized)

    def test_multifile_replay_rejects_reverse_chronology(self):
        old_path = self.path + ".1"
        JsonlMarketJournal(old_path, clock=lambda: 1700000001.0).append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "later", "price": "1"},
        })
        self.append_trade("earlier")
        with self.assertRaises(ReplayError):
            MultiJournalReplayReader([old_path, self.path]).read()

    def test_multifile_replay_deduplicates_trade_ids_across_segments(self):
        old_path = self.path + ".1"
        JsonlMarketJournal(old_path, clock=lambda: 1700000000.0).append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "same", "price": "1"},
        })
        self.append_trade("same")
        result = MultiJournalReplayReader([old_path, self.path]).read()
        self.assertEqual(len(result.events), 1)
        self.assertEqual(result.duplicate_trade_records, 1)

    def test_multifile_replay_rejects_duplicate_event_ids_across_segments(self):
        old_path = self.path + ".1"
        self.append_trade("first")
        with open(self.path, "r", encoding="utf-8") as handle:
            row = json.loads(handle.readline())
        with open(old_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        with self.assertRaises(ReplayError):
            MultiJournalReplayReader([old_path, self.path]).read()

    def test_multifile_replay_checks_event_ids_hidden_by_per_file_trade_dedup(self):
        old_path = self.path + ".1"
        old_journal = JsonlMarketJournal(old_path, clock=lambda: 1700000000.0)
        old_journal.append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "repeated-trade", "price": "1"},
        })
        old_journal.append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "repeated-trade", "price": "1"},
        })
        with open(old_path, "r", encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle]
        # The second row is removed from the single-file public result because
        # its trade ID repeats, but its event ID must still be globally checked.
        duplicate_event_id = rows[1]["event_id"]
        rows[1]["received_at"] = 1700000001.0
        with open(old_path, "w", encoding="utf-8") as handle:
            handle.write("".join(json.dumps(row) + "\n" for row in rows))
        self.journal.append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "different-trade", "price": "1"},
        })
        with open(self.path, "r", encoding="utf-8") as handle:
            later = json.loads(handle.readline())
        later["event_id"] = duplicate_event_id
        later["received_at"] = 1700000002.0
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(later) + "\n")
        with self.assertRaises(ReplayError):
            MultiJournalReplayReader([old_path, self.path]).read()

    def test_multifile_replay_rejects_duplicate_paths_and_total_limits(self):
        with self.assertRaises(ValueError):
            MultiJournalReplayReader([self.path, self.path])
        self.append_trade("one")
        other = self.path + ".1"
        JsonlMarketJournal(other, clock=lambda: 1700000000.0).append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "two", "price": "1"},
        })
        with self.assertRaises(ReplayError):
            MultiJournalReplayReader([other, self.path], max_records=1).read()


    def test_replays_real_rotated_journal_segments_oldest_to_newest(self):
        values = iter(float(1700000000 + index) for index in range(20))
        rotated_path = os.path.join(self.temp.name, "rotated.jsonl")
        journal = JsonlMarketJournal(
            rotated_path, max_bytes=1024, max_files=3,
            max_record_bytes=512, clock=lambda: next(values))
        for index in range(12):
            journal.append({
                "kind": "websocket_public_trade",
                "payload": {
                    "symbol": "DOGE_USDT",
                    "id": "rotated-%d" % index,
                    "price": "0.12",
                    "amount": "5",
                },
            })

        # The writer retains at most the current segment and two rotated files.
        paths = [rotated_path + ".2", rotated_path + ".1", rotated_path]
        existing = [path for path in paths if os.path.exists(path)]
        self.assertGreaterEqual(len(existing), 2)
        result = MultiJournalReplayReader(existing).read()
        replayed_ids = [row["payload"]["id"] for row in result.events]
        self.assertEqual(replayed_ids, sorted(
            replayed_ids, key=lambda value: int(value.rsplit("-", 1)[1])))
        self.assertLessEqual(result.records_read, 12)
        self.assertFalse(result.order_authorized)
        self.assertEqual(result.execution_mode, "paper_only")


    def test_multifile_replay_rejects_incomplete_rotated_segment_without_repair(self):
        old_path = self.path + ".1"
        JsonlMarketJournal(old_path, clock=lambda: 1699999999.0).append({
            "kind": "websocket_public_trade",
            "payload": {"symbol": "DOGE_USDT", "id": "older", "price": "1"},
        })
        self.append_trade("newer")
        with open(old_path, "ab") as handle:
            handle.write(b'{"schema_version":1')

        with self.assertRaises(ReplayError):
            MultiJournalReplayReader([old_path, self.path]).read()

        with open(old_path, "rb") as handle:
            self.assertTrue(handle.read().endswith(b'{"schema_version":1'))


if __name__ == "__main__":
    unittest.main()
