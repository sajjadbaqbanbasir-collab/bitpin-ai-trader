"""Offline contract tests for the paper intent-outcome journal."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

from bitpin.paper_fill_simulation import STATUS_FILLED, STATUS_PARTIAL_FILL, STATUS_REFUSED_STALE_AT_FILL
from bitpin.paper_intent_journal import (
    FIELDS, SCHEMA_VERSION, STAGE_SNAPSHOT, STATUS_REFUSED_NO_RECORDED_SNAPSHOT,
    STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD, STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS,
    IntentJournalError, IntentJournalLockError, IntentOutcomeJournal,
    _exclusive_journal_lock, aggregate_intent_outcomes, lock_path,
    read_intent_journal, report_from_path,
)

SNAPSHOT_REFUSALS = (
    STATUS_REFUSED_NO_RECORDED_SNAPSHOT,
    STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS,
    STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD,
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


class SnapshotRefusalVocabularyTests(unittest.TestCase):
    """N98: a missing book, a book-less record and an unusable record differ."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "intents.jsonl")

    def test_each_snapshot_refusal_status_is_accepted_and_attributed(self):
        for status in SNAPSHOT_REFUSALS:
            with self.subTest(status=status):
                path = os.path.join(self.tmp.name, status + ".jsonl")
                journal = IntentOutcomeJournal(path)
                self.assertEqual(
                    journal.append(result(status), recorded_at=2000)["status"], "appended")
                rows = read_intent_journal(path)
                self.assertEqual(rows[0]["status"], status)
                self.assertEqual(rows[0]["refusal_stage"], STAGE_SNAPSHOT)
                report = aggregate_intent_outcomes(rows)
                self.assertEqual(report["refused_by_status"], {status: 1})
                self.assertEqual(report["refusal_rate"]["value"], 1.0)
                self.assertEqual(report["attempted"], 1)

    def test_snapshot_refusals_are_not_collapsed_onto_invalid_snapshot(self):
        journal = IntentOutcomeJournal(self.path)
        ids = {journal.append(result(status), recorded_at=2000)["attempt_id"]
               for status in SNAPSHOT_REFUSALS}
        self.assertEqual(len(ids), 3)
        statuses = {row["status"] for row in read_intent_journal(self.path)}
        self.assertEqual(statuses, set(SNAPSHOT_REFUSALS))
        self.assertNotIn("refused_invalid_snapshot", statuses)

    def test_the_latency_stage_inside_the_result_is_not_echoed_for_a_book_refusal(self):
        IntentOutcomeJournal(self.path).append(
            result(STATUS_REFUSED_NO_RECORDED_SNAPSHOT,
                   stages=[{"stage": "latency", "status": "refused",
                            "detail": "no recorded snapshot exists"}]), recorded_at=2000)
        stored = read_intent_journal(self.path)[0]
        self.assertEqual(stored["refusal_stage"], STAGE_SNAPSHOT)
        self.assertNotEqual(stored["refusal_stage"], "latency")

    def test_an_unknown_refusal_stage_is_refused(self):
        with self.assertRaisesRegex(IntentJournalError, "unknown_refusal_stage"):
            IntentOutcomeJournal(self.path).append(
                result(STATUS_REFUSED_STALE_AT_FILL,
                       stages=[{"stage": "book_depth", "status": "refused"}]))


class AttemptIdentityTests(unittest.TestCase):
    """N94: one logical attempt must keep one identity across repeated runs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "intents.jsonl")

    def test_recorded_at_is_metadata_and_not_attempt_identity(self):
        journal = IntentOutcomeJournal(self.path)
        first = journal.append(result(STATUS_FILLED), recorded_at=2000)
        second = journal.append(result(STATUS_FILLED), recorded_at=9999)
        self.assertEqual(first["attempt_id"], second["attempt_id"])
        self.assertEqual((first["status"], second["status"]), ("appended", "duplicate"))
        self.assertEqual(first["recorded_at"], 2000.0)

    def test_repeated_append_of_one_attempt_does_not_inflate_the_denominator(self):
        journal = IntentOutcomeJournal(self.path)
        for stamp in (2000, 2001, 2002):
            journal.append(result(STATUS_REFUSED_STALE_AT_FILL), recorded_at=stamp)
        self.assertEqual(len(read_intent_journal(self.path)), 1)
        report = report_from_path(self.path)
        self.assertEqual((report["attempted"], report["refused"]), (1, 1))

    def test_duplicate_append_leaves_the_stored_row_untouched(self):
        journal = IntentOutcomeJournal(self.path)
        journal.append(result(STATUS_FILLED), recorded_at=2000)
        with open(self.path, "rb") as handle:
            before = handle.read()
        outcome = journal.append(result(STATUS_FILLED), recorded_at=5000)
        self.assertEqual(outcome["status"], "duplicate")
        with open(self.path, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertEqual(read_intent_journal(self.path)[0]["recorded_at"], 2000.0)

    def test_a_fresh_journal_instance_dedupes_against_the_file_on_disk(self):
        IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)
        outcome = IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)
        self.assertEqual(outcome["status"], "duplicate")
        self.assertEqual(len(read_intent_journal(self.path)), 1)

    def test_a_different_outcome_for_the_same_intent_is_a_distinct_attempt(self):
        journal = IntentOutcomeJournal(self.path)
        filled = journal.append(result(STATUS_FILLED), recorded_at=2000)
        refused = journal.append(result(STATUS_REFUSED_STALE_AT_FILL), recorded_at=2000)
        self.assertNotEqual(filled["attempt_id"], refused["attempt_id"])
        self.assertEqual(len(read_intent_journal(self.path)), 2)

    def test_rows_keep_the_current_schema_version_and_older_rows_stay_readable(self):
        row = IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)
        self.assertEqual(read_intent_journal(self.path)[0]["schema_version"], SCHEMA_VERSION)
        stored = dict(read_intent_journal(self.path)[0], schema_version=1)
        stored.pop("content_sha256")
        stored["content_sha256"] = hashlib.sha256(
            json.dumps(stored, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True).encode("utf-8")).hexdigest()
        self.assertEqual(set(stored), FIELDS)
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(stored, sort_keys=True) + "\n")
        self.assertEqual(report_from_path(self.path)["attempted"], 1)
        self.assertEqual(row["attempt_id"], stored["attempt_id"])

    def test_append_refuses_an_existing_journal_it_cannot_read(self):
        with open(self.path, "ab") as handle:
            handle.write(b'{"broken":')
        with open(self.path, "rb") as handle:
            before = handle.read()
        with self.assertRaisesRegex(IntentJournalError, "refused_journal"):
            IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)
        with open(self.path, "rb") as handle:
            self.assertEqual(handle.read(), before)


_CONTENDER = r'''
import json, os, sys, time
sys.path.insert(0, sys.argv[5])
from bitpin.paper_intent_journal import IntentOutcomeJournal

journal = IntentOutcomeJournal(sys.argv[1])
# Preload the ids first, then wait: this is the stale-cache window a long-running
# loop hits when a second run appends between its load and its write.
journal.known_attempt_ids()
open(sys.argv[2], "w").close()
deadline = time.monotonic() + 30
while not os.path.exists(sys.argv[3]):
    if time.monotonic() > deadline:
        sys.exit("the start marker never appeared")
    time.sleep(0.005)
try:
    status = journal.append(json.loads(sys.argv[6]), recorded_at=2000)["status"]
except Exception as exc:
    status = "%s: %s" % (type(exc).__name__, exc)
with open(sys.argv[4], "w") as handle:
    handle.write(status)
'''


class ConcurrentWriterSafetyTests(unittest.TestCase):
    """N101: the duplicate check and the append must be atomic across writers."""

    def setUp(self):
        self.repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "intents.jsonl")

    def _wait_for(self, marker, process):
        deadline = time.monotonic() + 30
        while not os.path.exists(marker):
            if process.poll() is not None:
                self.fail("a contender exited before it preloaded the journal")
            if time.monotonic() > deadline:
                self.fail("a contender never preloaded the journal")
            time.sleep(0.005)

    def _contend(self, payloads):
        """Run one real process per payload; all preload before any of them writes."""
        start = os.path.join(self.tmp.name, "start")
        processes, outputs = [], []
        try:
            for index, payload in enumerate(payloads):
                ready = os.path.join(self.tmp.name, "ready-%d" % index)
                out = os.path.join(self.tmp.name, "out-%d" % index)
                outputs.append(out)
                processes.append(subprocess.Popen(
                    [sys.executable, "-c", _CONTENDER, self.path, ready, start,
                     out, self.repo, json.dumps(payload)], cwd=self.repo))
                self._wait_for(ready, processes[-1])
            open(start, "w").close()
            for process in processes:
                self.assertEqual(process.wait(timeout=60), 0)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=10)
        statuses = []
        for out in outputs:
            with open(out, encoding="utf-8") as handle:
                statuses.append(handle.read())
        return statuses

    def test_two_writers_that_both_preload_cannot_double_an_attempt(self):
        statuses = self._contend([result(STATUS_FILLED), result(STATUS_FILLED)])
        self.assertEqual(sorted(statuses), ["appended", "duplicate"])
        with open(self.path, "rb") as handle:
            self.assertEqual(handle.read().count(b"\n"), 1)
        self.assertEqual(report_from_path(self.path)["attempted"], 1)

    def test_concurrent_writers_appending_distinct_attempts_keep_every_row(self):
        payloads = [result(STATUS_FILLED, "BTC_IRT"),
                    result(STATUS_FILLED, "ETH_USDT"),
                    result(STATUS_PARTIAL_FILL, "SOL_IRT"),
                    result(STATUS_REFUSED_STALE_AT_FILL, "DOGE_USDT")]
        statuses = self._contend(payloads)
        self.assertEqual(statuses, ["appended"] * len(payloads))
        report = report_from_path(self.path)
        self.assertEqual(report["attempted"], len(payloads))
        self.assertEqual(len(read_intent_journal(self.path)), len(payloads))

    def test_a_preloaded_journal_is_revalidated_before_it_writes(self):
        stale = IntentOutcomeJournal(self.path)
        self.assertEqual(stale.known_attempt_ids(), frozenset())
        IntentOutcomeJournal(self.path).append(
            result(STATUS_FILLED), recorded_at=2000)
        outcome = stale.append(result(STATUS_FILLED), recorded_at=2001)
        self.assertEqual(outcome["status"], "duplicate")
        self.assertEqual(report_from_path(self.path)["attempted"], 1)

    def test_a_live_writer_holding_the_lock_is_reported_not_stolen(self):
        with _exclusive_journal_lock(self.path, 5):
            journal = IntentOutcomeJournal(self.path, lock_timeout=0.2)
            with self.assertRaisesRegex(IntentJournalLockError,
                                        "refused_journal_lock_timeout"):
                journal.append(result(STATUS_FILLED), recorded_at=2000)
            self.assertFalse(os.path.exists(self.path),
                             "a refused writer must not write a row")
        released = IntentOutcomeJournal(self.path, lock_timeout=5)
        self.assertEqual(released.append(result(STATUS_FILLED), recorded_at=2000)["status"],
                         "appended")

    def test_a_lock_file_left_by_a_crashed_writer_never_blocks_an_append(self):
        with open(lock_path(self.path), "wb") as handle:
            handle.write(b"left by a writer that died")
        journal = IntentOutcomeJournal(self.path, lock_timeout=1.0)
        self.assertEqual(journal.append(result(STATUS_FILLED), recorded_at=2000)["status"],
                         "appended")
        self.assertEqual(report_from_path(self.path)["attempted"], 1)

    def test_the_lock_file_is_never_deleted_so_writers_share_one_inode(self):
        journal = IntentOutcomeJournal(self.path)
        journal.append(result(STATUS_FILLED), recorded_at=2000)
        first = os.stat(lock_path(self.path)).st_ino
        journal.append(result(STATUS_PARTIAL_FILL, "ETH_USDT"), recorded_at=2001)
        self.assertEqual(os.stat(lock_path(self.path)).st_ino, first)
        self.assertEqual(os.stat(lock_path(self.path)).st_mode & 0o777, 0o600)

    def test_a_symlinked_lock_file_is_refused_rather_than_followed(self):
        target = os.path.join(self.tmp.name, "target")
        with open(target, "wb") as handle:
            handle.write(b"not a lock")
        try:
            os.symlink(target, lock_path(self.path))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("this platform cannot create symlinks")
        with self.assertRaisesRegex(IntentJournalError, "refused_journal_open"):
            IntentOutcomeJournal(self.path).append(result(STATUS_FILLED), recorded_at=2000)


if __name__ == "__main__":
    unittest.main()
