"""Tests for the read-only CLI over the paper-only intent-outcome journal.

Every rate assertion is hand-computed from the rows actually appended through
``IntentOutcomeJournal``, so a regression cannot pass by accident. The refusal
tests pin the property that matters most: an unreadable or corrupt journal yields
a named error and no rate at all, never a rate over the rows that happened to
survive validation.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts import paper_intent_report  # noqa: E402
from scripts.paper_intent_report import (  # noqa: E402
    EXIT_NOT_MEASURED, EXIT_OK, EXIT_REFUSED, STATUS_EMPTY, STATUS_OK,
    STATUS_REFUSED_CORRUPT_JOURNAL, STATUS_REFUSED_UNREADABLE_JOURNAL,
    build_report, render_json, render_text,
)
from bitpin.paper_fill_simulation import (  # noqa: E402
    STATUS_FILLED, STATUS_PARTIAL_FILL, STATUS_REFUSED_STALE_AT_FILL,
)
from bitpin import paper_intent_journal  # noqa: E402
from bitpin.paper_intent_journal import (  # noqa: E402
    MAX_JOURNAL_BYTES, IntentOutcomeJournal,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(ROOT, "scripts", "paper_intent_report.py")
SCRIPT_MODULE_PATH = os.path.join(ROOT, "scripts", "paper_intent_report.py")


def _result(status, symbol="BTC_IRT", decision_at=1000.0):
    return {
        "symbol": symbol, "decision_at": decision_at, "fill_attempt_at": decision_at + 2,
        "status": status, "stages": [{"stage": "latency", "status": "refused"}],
        "execution_mode": "paper_only", "order_authorized": False,
    }


class JournalReportTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "intents.jsonl")

    def _append(self, status, *, recorded_at, symbol="BTC_IRT", decision_at=1000.0):
        outcome = IntentOutcomeJournal(self.path).append(
            _result(status, symbol, decision_at), recorded_at=recorded_at)
        self.assertEqual(outcome["status"], "appended", outcome)
        return outcome["attempt_id"]

    def _three_attempts(self):
        self._append(STATUS_FILLED, recorded_at=2000, symbol="BTC_IRT")
        self._append(STATUS_PARTIAL_FILL, recorded_at=2001, symbol="ETH_USDT")
        self._append(STATUS_REFUSED_STALE_AT_FILL, recorded_at=2002, symbol="SOL_IRT")

    def _run(self, *args):
        return subprocess.run(
            [sys.executable, SCRIPT_PATH, *args], cwd=ROOT, capture_output=True,
            text=True, timeout=120,
        )


class AggregateTests(JournalReportTestCase):
    def test_counts_and_rates_come_from_the_recorded_rows(self):
        self._three_attempts()
        report = build_report(self.path)
        self.assertEqual(report["status"], STATUS_OK)
        self.assertEqual(report["attempted"], 3)
        self.assertEqual(report["filled"], 1)
        self.assertEqual(report["partial_fill"], 1)
        self.assertEqual(report["refused"], 1)
        self.assertEqual(report["refused_by_status"], {STATUS_REFUSED_STALE_AT_FILL: 1})
        self.assertEqual(report["fill_rate"], {
            "value": 2 / 3, "denominator": 3, "unavailable_reason": None})
        self.assertEqual(report["refusal_rate"], {
            "value": 1 / 3, "denominator": 3, "unavailable_reason": None})
        self.assertEqual(report["partial_fill_rate"], {
            "value": 1 / 3, "denominator": 3, "unavailable_reason": None})

    def test_the_report_declares_paper_only_evidence_not_a_trade(self):
        self._three_attempts()
        report = build_report(self.path)
        self.assertEqual(report["basis"], "attempted_intents")
        self.assertIs(report["partial_fill_counts_as_filled"], True)
        self.assertEqual(report["execution_mode"], "paper_only")
        self.assertIs(report["order_authorized"], False)
        self.assertIs(report["profitability_claim"], False)
        self.assertIsNone(report["error"])
        self.assertTrue(report["limitations"])

    def test_partial_fills_count_as_filled_and_are_also_reported_separately(self):
        self._append(STATUS_PARTIAL_FILL, recorded_at=2000)
        report = build_report(self.path)
        self.assertEqual(report["fill_rate"]["value"], 1.0)
        self.assertEqual(report["partial_fill_rate"]["value"], 1.0)
        self.assertEqual(report["refusal_rate"]["value"], 0.0)

    def test_an_existing_journal_with_no_rows_is_unavailable_never_zero(self):
        open(self.path, "wb").close()
        report = build_report(self.path)
        self.assertEqual(report["status"], STATUS_EMPTY)
        self.assertEqual(report["attempted"], 0)
        self.assertEqual(report["refused_by_status"], {})
        for key in ("fill_rate", "refusal_rate", "partial_fill_rate"):
            with self.subTest(rate=key):
                self.assertEqual(report[key], {
                    "value": None, "denominator": 0,
                    "unavailable_reason": "no_attempted_intents"})

    def test_reading_the_same_journal_twice_is_equal_and_does_not_mutate_it(self):
        self._three_attempts()
        before = os.stat(self.path)
        with open(self.path, "rb") as handle:
            content = handle.read()
        first = build_report(self.path)
        second = build_report(self.path)
        after = os.stat(self.path)
        self.assertEqual(first, second)
        self.assertEqual(render_json(first), render_json(second))
        self.assertEqual((before.st_size, before.st_mtime_ns),
                         (after.st_size, after.st_mtime_ns))
        with open(self.path, "rb") as handle:
            self.assertEqual(handle.read(), content)


class RefusalTests(JournalReportTestCase):
    def _assert_refused(self, status, error, report=None):
        report = build_report(self.path) if report is None else report
        self.assertEqual(report["status"], status)
        self.assertEqual(report["error"], error)
        self.assertEqual(report["status_reason"], "journal_refused")
        for key in ("attempted", "filled", "partial_fill", "refused",
                    "refused_by_status"):
            with self.subTest(field=key):
                self.assertIsNone(report[key])
        for key in ("fill_rate", "refusal_rate", "partial_fill_rate"):
            with self.subTest(rate=key):
                self.assertEqual(report[key], {
                    "value": None, "denominator": None,
                    "unavailable_reason": "journal_refused"})
        text = render_text(report)
        self.assertIn("error: " + error, text)
        self.assertNotIn("attempted=", text)

    def test_a_missing_journal_is_unreadable_not_empty(self):
        self._assert_refused(STATUS_REFUSED_UNREADABLE_JOURNAL,
                             "refused_journal_read:FileNotFoundError")

    def test_a_directory_path_is_refused_as_unreadable(self):
        self._assert_refused(STATUS_REFUSED_UNREADABLE_JOURNAL,
                             "refused_journal_path_type",
                             build_report(self.tmp.name))

    def test_an_oversized_journal_is_refused_as_unreadable(self):
        with open(self.path, "wb") as handle:
            handle.truncate(MAX_JOURNAL_BYTES + 1)
        self._assert_refused(STATUS_REFUSED_UNREADABLE_JOURNAL,
                             "refused_journal_size_limit")

    def test_a_truncated_final_line_is_refused_as_corrupt(self):
        self._append(STATUS_FILLED, recorded_at=2000)
        with open(self.path, "ab") as handle:
            handle.write(b'{"schema_version":2,"attempt_id":"x"')
        self._assert_refused(STATUS_REFUSED_CORRUPT_JOURNAL,
                             "refused_journal_truncated_or_oversize")

    def test_a_tampered_row_is_refused_as_corrupt(self):
        self._append(STATUS_FILLED, recorded_at=2000)
        with open(self.path, encoding="utf-8") as handle:
            row = json.loads(handle.read())
        row["symbol"] = "DOGE_USDT"
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
        self._assert_refused(STATUS_REFUSED_CORRUPT_JOURNAL,
                             "refused_journal_hash_mismatch:1")

    def test_a_duplicated_attempt_id_is_refused_as_corrupt(self):
        self._append(STATUS_FILLED, recorded_at=2000)
        with open(self.path, "rb") as handle:
            line = handle.read()
        with open(self.path, "ab") as handle:
            handle.write(line)
        self._assert_refused(STATUS_REFUSED_CORRUPT_JOURNAL,
                             "refused_journal_duplicate_or_invalid_id:2")


class CliTests(JournalReportTestCase):
    def test_json_output_exits_zero_and_reports_rates(self):
        self._three_attempts()
        completed = self._run("--journal", self.path)
        self.assertEqual(completed.returncode, EXIT_OK, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], STATUS_OK)
        self.assertEqual(payload["attempted"], 3)
        self.assertAlmostEqual(payload["fill_rate"]["value"], 2 / 3)
        self.assertIs(payload["order_authorized"], False)
        self.assertIs(payload["profitability_claim"], False)

    def test_json_output_is_byte_identical_across_runs(self):
        self._three_attempts()
        first = self._run("--journal", self.path)
        second = self._run("--journal", self.path)
        self.assertEqual(first.returncode, EXIT_OK, first.stderr)
        self.assertEqual(first.stdout.encode("utf-8"), second.stdout.encode("utf-8"))
        self.assertEqual(first.stdout, render_json(build_report(self.path)) + "\n")

    def test_text_output_names_every_rate_and_the_refusal_breakdown(self):
        self._three_attempts()
        completed = self._run("--journal", self.path, "--format", "text")
        self.assertEqual(completed.returncode, EXIT_OK, completed.stderr)
        self.assertIn("status=ok", completed.stdout)
        self.assertIn("attempted=3 filled=1 partial_fill=1 refused=1", completed.stdout)
        self.assertIn("fill_rate=0.666667 (n=3)", completed.stdout)
        self.assertIn("refusal_rate=0.333333 (n=3)", completed.stdout)
        self.assertIn("partial_fill_rate=0.333333 (n=3)", completed.stdout)
        self.assertIn("refused_by_status: %s=1" % STATUS_REFUSED_STALE_AT_FILL,
                      completed.stdout)
        self.assertIn("limitations:", completed.stdout)

    def test_an_empty_journal_exits_not_measured_and_says_why(self):
        open(self.path, "wb").close()
        completed = self._run("--journal", self.path)
        self.assertEqual(completed.returncode, EXIT_NOT_MEASURED, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], STATUS_EMPTY)
        self.assertIsNone(payload["fill_rate"]["value"])
        self.assertEqual(payload["fill_rate"]["unavailable_reason"],
                         "no_attempted_intents")
        text = self._run("--journal", self.path, "--format", "text")
        self.assertIn("unavailable(no_attempted_intents)", text.stdout)

    def test_a_corrupt_journal_exits_refused_with_a_named_error_and_no_rate(self):
        self._append(STATUS_FILLED, recorded_at=2000)
        with open(self.path, encoding="utf-8") as handle:
            row = json.loads(handle.read())
        row["status"] = STATUS_PARTIAL_FILL
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
        completed = self._run("--journal", self.path)
        self.assertEqual(completed.returncode, EXIT_REFUSED, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], STATUS_REFUSED_CORRUPT_JOURNAL)
        self.assertEqual(payload["error"], "refused_journal_hash_mismatch:1")
        self.assertIsNone(payload["fill_rate"]["value"])
        self.assertIsNone(payload["attempted"])

    def test_a_missing_journal_exits_refused(self):
        completed = self._run("--journal", self.path)
        self.assertEqual(completed.returncode, EXIT_REFUSED, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], STATUS_REFUSED_UNREADABLE_JOURNAL)

    def test_an_unknown_format_is_an_argparse_error(self):
        completed = self._run("--journal", self.path, "--format", "csv")
        self.assertEqual(completed.returncode, 2, completed.stdout)


class ImportIsolationTests(unittest.TestCase):
    ALWAYS_EXCLUDED = (
        "bitpin.broker", "bitpin.runner", "bitpin.notify", "bitpin.paper_first",
        "bitpin.llm", "bitpin.capital", "bitpin.risk", "bitpin.api",
        "bitpin.markets", "bitpin.wallet_context", "bitpin.personal_wallets",
        "bitpin.websocket_research", "bitpin.news", "bitpin.data", "requests",
    )
    STDLIB_ALLOWED = frozenset(("argparse", "json", "os", "sys"))
    PACKAGE_MODULE = "bitpin.paper_intent_journal"

    def _parsed(self):
        with open(SCRIPT_MODULE_PATH, encoding="utf-8") as handle:
            return ast.parse(handle.read())

    def test_the_cli_imports_only_its_allowlisted_dependencies(self):
        absolute, relative = set(), set()
        for node in ast.walk(self._parsed()):
            if isinstance(node, ast.Import):
                absolute.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    relative.add(node.module)
                else:
                    absolute.add(node.module or "")
        self.assertEqual(relative, set())
        self.assertEqual(absolute - {self.PACKAGE_MODULE}, set(self.STDLIB_ALLOWED))

    def test_importing_the_cli_pulls_in_no_execution_or_credential_module(self):
        script = (
            "import sys;"
            "import scripts.paper_intent_report;"
            "print('\\n'.join(sorted(sys.modules)))"
        )
        completed = subprocess.run(
            [sys.executable, "-c", script], cwd=ROOT, capture_output=True,
            text=True, timeout=120,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        loaded = set(completed.stdout.split())
        for module in self.ALWAYS_EXCLUDED:
            with self.subTest(module=module):
                self.assertNotIn(module, loaded)

    def test_the_cli_reads_through_the_journal_module_reader(self):
        # The audit finding was that ``report_from_path`` had no product caller;
        # reusing it here is what makes the journal reachable, so pin the reuse.
        self.assertIs(paper_intent_report.report_from_path,
                      paper_intent_journal.report_from_path)

    def test_the_script_exposes_a_documented_command_line(self):
        self.assertIn("Usage: python scripts/paper_intent_report.py",
                      paper_intent_report.__doc__)
        self.assertEqual(paper_intent_report.EXIT_REFUSED, EXIT_REFUSED)


if __name__ == "__main__":
    unittest.main()
