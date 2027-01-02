import json
import os
import tempfile
import unittest

from bitpin.research_forecast_journal import (
    ForecastJournalError, JsonlResearchForecastJournal,
)


class ResearchForecastJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, "forecasts.jsonl")
        self.journal = JsonlResearchForecastJournal(
            self.path, clock=lambda: 1000.0
        )

    def add_one(self, **overrides):
        values = dict(
            run_id="run-1", symbol="DOGE_USDT", issued_at=900.0,
            horizon_seconds=3600, reference_price=0.25,
            forecast_return=0.04, source={"provider": "bitpin_public",
                                         "snapshot_id": "snap-1"},
        )
        values.update(overrides)
        return self.journal.append(**values)

    def test_append_is_paper_only_and_has_provenance(self):
        result = self.add_one()
        self.assertEqual(result["status"], "appended")
        self.assertEqual(result["record"]["source"]["provider"], "bitpin_public")
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertIs(result["order_authorized"], False)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_same_idempotency_key_and_payload_is_duplicate(self):
        self.add_one()
        duplicate = self.add_one()
        self.assertEqual(duplicate["status"], "duplicate")
        self.assertEqual(len(self.journal.inspect()["records"]), 1)

    def test_same_idempotency_key_with_different_payload_is_rejected(self):
        self.add_one()
        with self.assertRaises(ForecastJournalError):
            self.add_one(forecast_return=0.05)

    def test_retry_with_later_recorded_at_is_idempotent(self):
        ticks = iter((1000.0, 1005.0))
        journal = JsonlResearchForecastJournal(self.path, clock=lambda: next(ticks))
        first = journal.append(
            run_id="run-1", symbol="DOGE_USDT", issued_at=900.0,
            horizon_seconds=3600, reference_price=0.25,
            forecast_return=0.04, source={"provider": "bitpin_public"},
        )
        retry = journal.append(
            run_id="run-1", symbol="DOGE_USDT", issued_at=900.0,
            horizon_seconds=3600, reference_price=0.25,
            forecast_return=0.04, source={"provider": "bitpin_public"},
        )
        self.assertEqual(first["status"], "appended")
        self.assertEqual(retry["status"], "duplicate")
        self.assertEqual(retry["record"]["recorded_at"], 1000.0)
        self.assertEqual(len(journal.inspect()["records"]), 1)

    def test_deterministic_record_for_equal_input(self):
        first = self.add_one()
        other_path = os.path.join(self.temp.name, "other.jsonl")
        other = JsonlResearchForecastJournal(other_path, clock=lambda: 1000.0)
        result = other.append(
            run_id="run-1", symbol="DOGE_USDT", issued_at=900.0,
            horizon_seconds=3600, reference_price=0.25,
            forecast_return=0.04, source={"provider": "bitpin_public",
                                         "snapshot_id": "snap-1"},
        )
        self.assertEqual(first["record"], result["record"])

    def test_invalid_or_non_finite_inputs_fail_closed(self):
        for value in (True, float("nan"), float("inf"), -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.add_one(issued_at=value)
        for symbol in ("DOGE/USDT", "../DOGE_USDT", "doge_usdt", ""):
            with self.subTest(symbol=symbol):
                with self.assertRaises(ForecastJournalError):
                    self.add_one(symbol=symbol)

    def test_sensitive_provenance_is_rejected(self):
        with self.assertRaises(ValueError):
            self.add_one(source={"api_key": "must-not-persist"})

    def test_truncated_final_line_is_reported_and_append_refused(self):
        self.add_one()
        with open(self.path, "ab") as stream:
            stream.write(b'{"schema_version":1')
        state = self.journal.inspect()
        self.assertTrue(state["truncated_final_line"])
        self.assertEqual(state["status"], "corrupt")
        self.assertEqual(len(state["records"]), 1,
                         "valid complete records before a truncated tail must be preserved")
        with self.assertRaises(ForecastJournalError):
            self.add_one(symbol="PEPE_USDT", issued_at=901.0)

    def test_malformed_complete_line_is_reported_and_append_refused(self):
        with open(self.path, "wb") as stream:
            stream.write(b"{not-json}\n")
        state = self.journal.inspect()
        self.assertEqual(state["corrupt_lines"], [1])
        self.assertEqual(state["status"], "corrupt")
        with self.assertRaises(ForecastJournalError):
            self.add_one()

    def test_existing_record_is_json_and_never_authorizes_orders(self):
        self.add_one()
        with open(self.path, encoding="utf-8") as stream:
            record = json.loads(stream.readline())
        self.assertEqual(record["execution_mode"], "paper_only")
        self.assertIs(record["order_authorized"], False)


if __name__ == "__main__":
    unittest.main()
