"""Offline contract tests for the paper intent-outcome journal."""
import json
import os
import tempfile
import unittest

from bitpin.paper_fill_simulation import STATUS_FILLED, STATUS_PARTIAL_FILL, STATUS_REFUSED_STALE_AT_FILL
from bitpin.paper_intent_journal import (
    IntentJournalError, IntentOutcomeJournal, aggregate_intent_outcomes,
    read_intent_journal, report_from_path,
)


def result(status, symbol="BTC_IRT", **extra):
    row = {
        "symbol": symbol, "decision_at": 1000.0, "fill_attempt_at": 1002.0,
        "status": status, "stages": [{"stage": "latency", "status": "refused"}],
        "execution_mode": "paper_only", "order_authorized": False,
    }
    row.update(extra)
    return row


class IntentOutcomeJournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "intents.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_records_fill_partial_and_refusal(self):
        journal = IntentOutcomeJournal(self.path)
        journal.append(result(STATUS_FILLED), recorded_at=2000)
        journal.append(result(STATUS_PARTIAL_FILL, "ETH_USDT"), recorded_at=2001)
        journal.append(result(STATUS_REFUSED_STALE_AT_FILL, "SOL_IRT"), recorded_at=2002)
        report = report_from_path(self.path)
        self.assertEqual((report["attempted"], report["filled"],
                          report["partial_fill"], report["refused"]), (3, 1, 1, 1))
        self.assertEqual(report["fill_rate"]["value"], 2 / 3)
        self.assertEqual(report["refusal_rate"]["value"], 1 / 3)
        self.assertEqual(report["basis"], "attempted_intents")
        self.assertFalse(report["order_authorized"])
        self.assertFalse(report["profitability_claim"])

    def test_zero_denominator_is_unavailable_not_zero(self):
        report = aggregate_intent_outcomes([])
        self.assertIsNone(report["fill_rate"]["value"])
        self.assertEqual(report["fill_rate"]["unavailable_reason"], "no_attempted_intents")

    def test_refuses_non_paper_or_authorized_intent(self):
        for extra, code in (({"execution_mode": "live"}, "refused_intent_non_paper"),
                            ({"order_authorized": True}, "refused_intent_order_authorized")):
            with self.subTest(extra=extra), self.assertRaisesRegex(IntentJournalError, code):
                IntentOutcomeJournal(self.path).append(result(STATUS_FILLED, **extra))

    def test_refuses_unknown_fields_and_status(self):
        with self.assertRaisesRegex(IntentJournalError, "unknown_field"):
            IntentOutcomeJournal(self.path).append(result(STATUS_FILLED, password="x"))
        with self.assertRaisesRegex(IntentJournalError, "unknown_status"):
            IntentOutcomeJournal(self.path).append(result("maybe_filled"))

    def test_deterministic_attempt_id_and_bytes(self):
        first = _row = IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)
        data = open(self.path, "rb").read()
        second_path = os.path.join(self.tmp.name, "second.jsonl")
        second = IntentOutcomeJournal(second_path).append(result(STATUS_FILLED), recorded_at=2000)
        self.assertEqual(first, second)
        self.assertEqual(data, open(second_path, "rb").read())

    def test_refuses_truncated_final_line_without_partial_report(self):
        IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)
        with open(self.path, "ab") as handle:
            handle.write(b'{"partial":')
        with self.assertRaisesRegex(IntentJournalError, "truncated"):
            report_from_path(self.path)

    def test_refuses_tampered_content(self):
        IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)
        row = json.loads(open(self.path, encoding="utf-8").read())
        row["status"] = STATUS_REFUSED_STALE_AT_FILL
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        with self.assertRaisesRegex(IntentJournalError, "hash_mismatch"):
            report_from_path(self.path)

    def test_refuses_duplicate_attempt_id(self):
        journal = IntentOutcomeJournal(self.path)
        journal.append(result(STATUS_FILLED), recorded_at=2000)
        with open(self.path, "rb") as handle:
            line = handle.read()
        with open(self.path, "ab") as handle:
            handle.write(line)
        with self.assertRaisesRegex(IntentJournalError, "duplicate_or_invalid_id"):
            report_from_path(self.path)

    def test_refuses_unknown_status_during_aggregation(self):
        with self.assertRaisesRegex(IntentJournalError, "unknown_status"):
            aggregate_intent_outcomes([{"status": "unknown"}])

    def test_partial_fill_is_counted_in_fill_rate_and_separately(self):
        report = aggregate_intent_outcomes([{"status": STATUS_PARTIAL_FILL}])
        self.assertEqual(report["fill_rate"]["value"], 1.0)
        self.assertEqual(report["partial_fill_rate"]["value"], 1.0)
        self.assertTrue(report["partial_fill_counts_as_filled"])

    def test_empty_file_is_a_valid_zero_attempt_journal(self):
        open(self.path, "wb").close()
        report = report_from_path(self.path)
        self.assertEqual(report["attempted"], 0)
        self.assertIsNone(report["refusal_rate"]["value"])

    def test_journal_is_append_only_and_read_does_not_mutate(self):
        journal = IntentOutcomeJournal(self.path)
        journal.append(result(STATUS_FILLED), recorded_at=2000)
        before = open(self.path, "rb").read()
        read_intent_journal(self.path)
        self.assertEqual(open(self.path, "rb").read(), before)


if __name__ == "__main__":
    unittest.main()
