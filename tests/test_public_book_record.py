import json
import io
from contextlib import redirect_stdout
import os
import tempfile
import unittest

from bitpin.market_journal import JsonlMarketJournal
from bitpin.public_book_record import record_public_books
from scripts import paper_fill_sim


class FakeClient:
    def __init__(self, books=None):
        self.books = books or {}
        self.calls = []
    def markets(self):
        return [
            {"symbol": "DOGE_USDT", "tradable": True, "suspended": False},
            {"symbol": "BTC_IRT", "active": True},
            {"symbol": "OFF_USDT", "tradable": False},
        ]
    def orderbook(self, symbol):
        self.calls.append(symbol)
        value = self.books.get(symbol)
        if isinstance(value, Exception):
            raise value
        return value


def book(timestamp=1700000000):
    return {"timestamp": timestamp,
            "bids": [["0.100", "20"], ["0.099", "30"]],
            "asks": [["0.101", "25"], ["0.102", "35"]]}


class PublicBookRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, "books.jsonl")
        self.clock_value = [1700000001.0]
        self.journal = JsonlMarketJournal(
            self.path, clock=lambda: self.clock_value[0])

    def records(self):
        with open(self.path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def test_records_active_book_in_existing_journal_schema(self):
        client = FakeClient({"DOGE_USDT": book()})
        result = record_public_books(
            client, self.journal, ["DOGE_USDT"],
            clock=lambda: self.clock_value[0])
        self.assertEqual(result["recorded_symbols"], ["DOGE_USDT"])
        row = self.records()[0]
        self.assertEqual(row["event_type"], "rest_initial_order_book")
        self.assertEqual(row["source"], "bitpin_public_market")
        self.assertEqual(row["status"], "recorded")
        self.assertGreaterEqual(row["received_at"], row["source_timestamp"])
        self.assertEqual(row["payload"]["bids"][0], ["0.100", "20"])
        self.assertEqual(row["status"], "recorded")

    def test_unknown_inactive_and_duplicate_symbols_are_named(self):
        client = FakeClient({"DOGE_USDT": book()})
        result = record_public_books(
            client, self.journal, ["OFF_USDT", "NOPE_USDT", "DOGE_USDT", "DOGE_USDT"],
            clock=lambda: self.clock_value[0])
        self.assertEqual(result["recorded_count"], 1)
        self.assertEqual([x["status"] for x in result["refusals"]],
                         ["unknown_or_inactive_market", "unknown_or_inactive_market",
                          "duplicate_symbol"])

    def test_bad_books_are_refused_without_aborting_other_symbols(self):
        malformed = book()
        malformed["asks"] = [["bad", "2"]]
        crossed = {"bids": [["2", "1"]], "asks": [["1", "1"]]}
        client = FakeClient({"DOGE_USDT": malformed, "BTC_IRT": book()})
        result = record_public_books(
            client, self.journal, ["DOGE_USDT", "BTC_IRT"],
            clock=lambda: self.clock_value[0])
        self.assertEqual(result["recorded_symbols"], ["BTC_IRT"])
        self.assertEqual(result["refusals"][0]["status"], "malformed_asks")

    def test_future_timestamp_and_crossed_book_are_refused(self):
        client = FakeClient({
            "DOGE_USDT": book(timestamp=1700000100),
            "BTC_IRT": {"bids": [["2", "1"]], "asks": [["1", "1"]]},
        })
        result = record_public_books(
            client, self.journal, ["DOGE_USDT", "BTC_IRT"],
            clock=lambda: self.clock_value[0])
        self.assertEqual(result["recorded_count"], 0)
        self.assertEqual([x["status"] for x in result["refusals"]],
                         ["future_source_timestamp", "crossed_or_locked_book"])
        self.assertFalse(os.path.exists(self.path))

    def test_missing_source_timestamp_is_refused_not_fabricated(self):
        client = FakeClient({"DOGE_USDT": {
            "bids": [["0.1", "2"]], "asks": [["0.11", "2"]]}})
        result = record_public_books(client, self.journal, ["DOGE_USDT"],
                                     clock=lambda: self.clock_value[0])
        self.assertEqual(result["refusals"][0]["status"], "missing_source_timestamp")
        self.assertFalse(os.path.exists(self.path))

    def test_fetch_exception_is_isolated(self):
        client = FakeClient({"DOGE_USDT": RuntimeError("offline"), "BTC_IRT": book()})
        result = record_public_books(
            client, self.journal, ["DOGE_USDT", "BTC_IRT"],
            clock=lambda: self.clock_value[0])
        self.assertEqual(result["recorded_symbols"], ["BTC_IRT"])
        self.assertEqual(result["refusals"][0]["status"],
                         "public_book_fetch_or_journal_failed")

    def test_invalid_depth_and_empty_symbols_refuse(self):
        client = FakeClient()
        for kwargs in ({"depth_levels": 0}, {}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    record_public_books(client, self.journal, [], **kwargs)


    def test_recorder_journal_feeds_paper_fill_simulator_end_to_end(self):
        client = FakeClient({"DOGE_USDT": book()})
        record_public_books(client, self.journal, ["DOGE_USDT"],
                            clock=lambda: self.clock_value[0])
        intents_path = os.path.join(self.temp.name, "intents.jsonl")
        with open(intents_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({
                "symbol": "DOGE_USDT", "notional_quote": "0.5",
                "decision_at": 1700000001.0, "side": "buy",
                "execution_mode": "paper_only", "order_authorized": False,
            }) + "\n")
        output = io.StringIO()
        with redirect_stdout(output):
            code = paper_fill_sim.main([
                "--journal", self.path, "--intents", intents_path,
                "--latency-seconds", "0", "--as-of", "1700000002",
                "--max-snapshot-age-seconds", "10",
            ])
        self.assertEqual(code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["results"][0]["status"], "filled")
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertIs(payload["order_authorized"], False)

    def test_credentials_or_private_fields_are_not_persisted(self):
        raw = book()
        raw["api_key"] = "never-store-this"
        client = FakeClient({"DOGE_USDT": raw})
        record_public_books(client, self.journal, ["DOGE_USDT"],
                            clock=lambda: self.clock_value[0])
        content = open(self.path, encoding="utf-8").read()
        self.assertNotIn("never-store-this", content)
        self.assertNotIn("api_key", content)


if __name__ == "__main__":
    unittest.main()
