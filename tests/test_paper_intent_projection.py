"""Tests for the research-report -> paper-intent projection (N97).

The property under test is that a saved research report can drive
``scripts/paper_fill_sim.py --intents`` without hand-authored JSONL, without the
simulator's intent schema being relaxed. Each assertion is derived from a real
report fixture and, for the end-to-end case, from the simulator's actual output.
"""
import ast
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.paper_fill_simulation import (  # noqa: E402
    INTENT_FIELDS, STATUS_REFUSED_UNKNOWN_INTENT_FIELD, gate_intent,
)
from bitpin.paper_intent_projection import (  # noqa: E402
    STATUS_PROJECTED, STATUS_REFUSED_INVALID_BUDGET, STATUS_REFUSED_INVALID_QUOTE_ASSET,
    STATUS_REFUSED_INVALID_REPORT, STATUS_REFUSED_MISSING_GENERATED_AT,
    intents_to_jsonl, project_paper_intents,
)
from scripts import paper_fill_sim, paper_intent_project  # noqa: E402
from scripts.paper_fill_sim import EXIT_OK as SIM_EXIT_OK  # noqa: E402
from scripts.paper_intent_project import (  # noqa: E402
    EXIT_INVALID_INPUT, EXIT_NOTHING_TO_PROJECT, EXIT_OK, EXIT_REFUSED,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE_PATH = os.path.join(ROOT, "bitpin", "paper_intent_projection.py")
SCRIPT_PATH = os.path.join(ROOT, "scripts", "paper_intent_project.py")

FORBIDDEN_MODULES = frozenset({
    "bitpin.api", "bitpin.broker", "bitpin.runner", "bitpin.live_broker",
    "bitpin.llm", "bitpin.notify", "bitpin.wallet_context",
    "bitpin.personal_wallets", "bitpin.panel_web", "bitpin.vpn",
    "http", "http.client", "socket", "ssl", "urllib", "urllib.request",
    "requests", "httpx", "aiohttp", "websocket", "websockets",
})


def _candidate(symbol="AAA_USDT", ask=10, eligible=True, authorized=False,
               snapshot_mode="paper_only"):
    return {
        "symbol": symbol,
        "screening": {"eligible_for_paper": eligible, "order_authorized": authorized},
        "snapshot": {
            "best_ask": ask, "execution_mode": snapshot_mode,
            "order_authorized": authorized,
        },
    }


def _report(shortlist=None, candidates=None, generated_at=1234):
    return {
        "generated_at": generated_at,
        "paper_candidate_shortlist": (
            [{"symbol": "AAA_USDT", "paper_eligible": True, "order_authorized": False}]
            if shortlist is None else shortlist),
        "candidates": [_candidate()] if candidates is None else candidates,
    }


def _snapshot(symbol="AAA_USDT", observed_at=1233.0, mid="10",
              ask_size="500", bid_size="500"):
    return {
        "symbol": symbol, "observed_at": observed_at, "mid_price": mid,
        "bid_levels": [["9.9", bid_size]], "ask_levels": [["10.1", ask_size]],
        "depth_levels": 10,
    }


class ProjectionTests(unittest.TestCase):
    def test_emits_exactly_the_intent_schema(self):
        projection = project_paper_intents(_report(), "USDT", "1000")
        self.assertEqual(projection["status"], STATUS_PROJECTED)
        self.assertEqual(projection["emitted_count"], 1)
        self.assertEqual(len(projection["intents"]), 1)
        intent = projection["intents"][0]
        self.assertEqual(frozenset(intent), INTENT_FIELDS)
        self.assertEqual(intent["symbol"], "AAA_USDT")
        self.assertEqual(intent["side"], "buy")
        self.assertEqual(intent["execution_mode"], "paper_only")
        self.assertIs(intent["order_authorized"], False)
        self.assertIs(projection["order_authorized"], False)
        self.assertIs(projection["profitability_claim"], False)

    def test_notional_is_the_budget_and_never_exceeds_it(self):
        projection = project_paper_intents(
            _report(), "USDT", "1000", allocation_pct=Decimal("0.10"))
        notional = Decimal(projection["intents"][0]["notional_quote"])
        self.assertEqual(notional, Decimal("100"))
        self.assertLessEqual(notional, Decimal("1000"))
        # Truncation, not rounding, so an awkward budget cannot be inflated.
        awkward = project_paper_intents(_report(), "USDT", "33", allocation_pct="0.3333")
        projected = Decimal(awkward["intents"][0]["notional_quote"])
        self.assertLessEqual(projected, Decimal("33") * Decimal("0.3333"))
        self.assertGreater(projected, 0)

    def test_notional_quote_is_a_string_so_the_decimal_gate_accepts_it(self):
        projection = project_paper_intents(_report(), "USDT", "1000")
        self.assertIsInstance(projection["intents"][0]["notional_quote"], str)

    def test_decision_at_is_the_report_timestamp(self):
        first = project_paper_intents(_report(generated_at=1234), "USDT", "1000")
        second = project_paper_intents(_report(generated_at=987654.5), "USDT", "1000")
        self.assertEqual(first["intents"][0]["decision_at"], 1234.0)
        self.assertEqual(second["intents"][0]["decision_at"], 987654.5)
        self.assertEqual(first["decision_at"], 1234.0)

    def test_missing_or_unusable_timestamp_refuses_by_name(self):
        for report in ({}, {"generated_at": None}, {"generated_at": "2026-01-02T00:00:00Z"},
                       {"generated_at": 0}, {"generated_at": -5},
                       {"generated_at": float("nan")}):
            with self.subTest(report=report):
                projection = project_paper_intents(report, "USDT", "1000")
                self.assertEqual(projection["status"], STATUS_REFUSED_MISSING_GENERATED_AT)
                self.assertEqual(projection["intents"], [])
                self.assertEqual(projection["emitted_count"], 0)

    def test_non_positive_or_missing_budget_refuses_by_name(self):
        for budget in ("0", "-1", "abc", "", None, 0, -3):
            with self.subTest(budget=budget):
                projection = project_paper_intents(_report(), "USDT", budget)
                self.assertEqual(projection["status"], STATUS_REFUSED_INVALID_BUDGET)
                self.assertEqual(projection["intents"], [])

    def test_float_budget_is_refused_so_no_binary_error_enters_the_notional(self):
        projection = project_paper_intents(_report(), "USDT", 1000.0)
        self.assertEqual(projection["status"], STATUS_REFUSED_INVALID_BUDGET)
        self.assertEqual(projection["intents"], [])

    def test_invalid_quote_asset_refuses_by_name(self):
        for quote in ("", None, "US DT", "US-T"):
            with self.subTest(quote=quote):
                projection = project_paper_intents(_report(), quote, "1000")
                self.assertEqual(projection["status"], STATUS_REFUSED_INVALID_QUOTE_ASSET)
                self.assertEqual(projection["intents"], [])

    def test_report_outside_the_paper_gate_refuses_by_name(self):
        report = _report(shortlist="not-a-shortlist")
        projection = project_paper_intents(report, "USDT", "1000")
        self.assertEqual(projection["status"], STATUS_REFUSED_INVALID_REPORT)
        self.assertEqual(projection["intents"], [])

    def test_ineligible_or_authorized_rows_are_not_projected(self):
        ineligible = _report(candidates=[_candidate(eligible=False)])
        self.assertEqual(
            project_paper_intents(ineligible, "USDT", "1000")["intents"], [])
        authorized = _report(candidates=[_candidate(authorized=True)])
        self.assertEqual(
            project_paper_intents(authorized, "USDT", "1000")["intents"], [])
        non_paper = _report(candidates=[_candidate(snapshot_mode="live")])
        self.assertEqual(
            project_paper_intents(non_paper, "USDT", "1000")["intents"], [])

    def test_quote_asset_selects_one_cash_pool(self):
        report = _report(
            shortlist=[
                {"symbol": "AAA_USDT", "paper_eligible": True, "order_authorized": False},
                {"symbol": "BBB_IRT", "paper_eligible": True, "order_authorized": False},
            ],
            candidates=[_candidate("AAA_USDT"), _candidate("BBB_IRT", ask=100)])
        usdt = project_paper_intents(report, "USDT", "1000")
        irt = project_paper_intents(report, "IRT", "1000")
        self.assertEqual([row["symbol"] for row in usdt["intents"]], ["AAA_USDT"])
        self.assertEqual([row["symbol"] for row in irt["intents"]], ["BBB_IRT"])

    def test_max_positions_bounds_the_projection(self):
        rows = [{"symbol": "AAA_USDT", "paper_eligible": True, "order_authorized": False},
                {"symbol": "BBB_USDT", "paper_eligible": True, "order_authorized": False}]
        report = _report(shortlist=rows,
                         candidates=[_candidate("AAA_USDT"), _candidate("BBB_USDT")])
        projection = project_paper_intents(report, "USDT", "1000", max_positions=1)
        self.assertEqual(projection["emitted_count"], 1)
        self.assertEqual(projection["intents"][0]["symbol"], "AAA_USDT")

    def test_empty_shortlist_projects_nothing_without_refusing(self):
        projection = project_paper_intents(
            _report(shortlist=[], candidates=[]), "USDT", "1000")
        self.assertEqual(projection["status"], STATUS_PROJECTED)
        self.assertEqual(projection["intents"], [])
        self.assertEqual(projection["emitted_count"], 0)

    def test_projection_is_byte_identical_for_identical_input(self):
        first = intents_to_jsonl(project_paper_intents(_report(), "USDT", "1000")["intents"])
        second = intents_to_jsonl(project_paper_intents(_report(), "USDT", "1000")["intents"])
        self.assertEqual(first, second)
        self.assertTrue(first.endswith("\n"))
        self.assertEqual(len(first.strip().splitlines()), 1)

    def test_projected_intent_passes_the_simulator_gate_unchanged(self):
        projection = project_paper_intents(_report(), "USDT", "1000")
        result, parsed = gate_intent(projection["intents"][0])
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["symbol"], "AAA_USDT")
        self.assertEqual(result["stages"][0]["stage"], "intent")
        self.assertEqual(result["stages"][0]["status"], "passed")
        self.assertEqual(result["target_notional_quote"], Decimal("100.00000000"))

    def test_simulator_still_refuses_an_extra_field(self):
        projection = project_paper_intents(_report(), "USDT", "1000")
        tampered = dict(projection["intents"][0], order_id="not-allowed")
        result, parsed = gate_intent(tampered)
        self.assertIsNone(parsed)
        self.assertEqual(result["status"], STATUS_REFUSED_UNKNOWN_INTENT_FIELD)


class ImportIsolationTests(unittest.TestCase):
    def _imported_names(self, path):
        with open(path, "r", encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), filename=path)
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    base = "bitpin." + base
                    names.add(base)
                    names.update("%s.%s" % (base, alias.name) for alias in node.names)
                else:
                    names.add(base)
                    names.update("%s.%s" % (base, alias.name) for alias in node.names)
        return names

    def test_module_and_script_import_no_execution_or_network_path(self):
        for path in (MODULE_PATH, SCRIPT_PATH):
            with self.subTest(path=os.path.basename(path)):
                imported, forbidden = self._imported_names(path), FORBIDDEN_MODULES
                self.assertEqual(sorted(imported & forbidden), [])

    def test_module_does_not_touch_the_filesystem_or_open_sockets(self):
        with open(MODULE_PATH, "r", encoding="utf-8") as handle:
            source = handle.read()
        for token in ("open(", "os.replace", "socket", "requests.", "urlopen"):
            self.assertNotIn(token, source)


class _CliBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def _write_report(self, payload, name="report.json"):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        return path

    def _write_jsonl(self, name, records):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")
        return path

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = paper_intent_project.main(argv)
        return code, out.getvalue(), err.getvalue()


class CliTests(_CliBase):
    def test_writes_intents_file_and_exits_ok(self):
        report = self._write_report(_report())
        out = os.path.join(self.dir, "intents.jsonl")
        code, stdout, stderr = self._run(
            ["--report", report, "--quote-asset", "USDT",
             "--budget-quote", "1000", "--out", out])
        self.assertEqual((code, stderr), (EXIT_OK, ""))
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], STATUS_PROJECTED)
        self.assertEqual(payload["emitted_count"], 1)
        with open(out, "r", encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(frozenset(rows[0]), INTENT_FIELDS)

    def test_refusal_writes_no_file_and_leaves_no_temporary(self):
        report = self._write_report({"paper_candidate_shortlist": [], "candidates": []})
        out = os.path.join(self.dir, "intents.jsonl")
        code, stdout, _ = self._run(
            ["--report", report, "--quote-asset", "USDT",
             "--budget-quote", "0", "--out", out])
        self.assertEqual(code, EXIT_REFUSED)
        self.assertEqual(json.loads(stdout)["status"], STATUS_REFUSED_INVALID_BUDGET)
        self.assertEqual(sorted(os.listdir(self.dir)), ["report.json"])

    def test_nothing_to_project_exits_4_and_writes_empty_file(self):
        report = self._write_report(_report(shortlist=[], candidates=[]))
        out = os.path.join(self.dir, "intents.jsonl")
        code, _, _ = self._run(
            ["--report", report, "--quote-asset", "USDT",
             "--budget-quote", "1000", "--out", out])
        self.assertEqual(code, EXIT_NOTHING_TO_PROJECT)
        self.assertEqual(os.path.getsize(out), 0)

    def test_text_format_reports_the_paper_boundary(self):
        report = self._write_report(_report())
        code, stdout, _ = self._run(
            ["--report", report, "--quote-asset", "USDT",
             "--budget-quote", "1000", "--format", "text"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("status=projected", stdout)
        self.assertIn("execution_mode=paper_only order_authorized=False", stdout)
        self.assertIn("intent: AAA_USDT notional_quote=100.00000000", stdout)

    def test_unreadable_or_malformed_report_is_invalid_input(self):
        malformed = os.path.join(self.dir, "bad.json")
        with open(malformed, "w", encoding="utf-8") as handle:
            handle.write("not json")
        array = self._write_report([1, 2], name="array.json")
        for path in (os.path.join(self.dir, "missing.json"), malformed, array):
            with self.subTest(path=os.path.basename(path)):
                code, stdout, stderr = self._run(
                    ["--report", path, "--quote-asset", "USDT", "--budget-quote", "1000"])
                self.assertEqual(code, EXIT_INVALID_INPUT)
                self.assertEqual(stdout, "")
                self.assertIn("invalid input", stderr)

    def test_allocation_above_one_is_rejected_by_the_parser(self):
        report = self._write_report(_report())
        with self.assertRaises(SystemExit) as raised:
            self._run(["--report", report, "--quote-asset", "USDT",
                       "--budget-quote", "1000", "--allocation-pct", "1.5"])
        self.assertEqual(raised.exception.code, 2)

    def test_end_to_end_projection_feeds_the_paper_fill_simulator(self):
        report = self._write_report(_report())
        intents = os.path.join(self.dir, "intents.jsonl")
        code, _, _ = self._run(
            ["--report", report, "--quote-asset", "USDT",
             "--budget-quote", "1000", "--out", intents])
        self.assertEqual(code, EXIT_OK)

        snapshots = self._write_jsonl("snapshots.jsonl", [_snapshot()])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            sim_code = paper_fill_sim.main(
                ["--snapshots", snapshots, "--intents", intents,
                 "--latency-seconds", "0", "--max-snapshot-age-seconds", "10"])
        self.assertEqual(sim_code, SIM_EXIT_OK, err.getvalue())
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(payload["summary"]["intents"], 1)
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["summary"]["refused"], 0)
        result = payload["results"][0]
        self.assertEqual(result["status"], "filled")
        self.assertEqual(result["stages"][0]["stage"], "intent")
        self.assertEqual(result["stages"][0]["status"], "passed")
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertIs(result["order_authorized"], False)

    def test_end_to_end_thin_book_yields_partial_fill_not_an_inflated_fill(self):
        report = self._write_report(_report())
        intents = os.path.join(self.dir, "intents.jsonl")
        self._run(["--report", report, "--quote-asset", "USDT",
                   "--budget-quote", "1000", "--out", intents])

        snapshots = self._write_jsonl("thin.jsonl", [_snapshot(ask_size="5", bid_size="5")])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            sim_code = paper_fill_sim.main(
                ["--snapshots", snapshots, "--intents", intents,
                 "--latency-seconds", "0", "--max-snapshot-age-seconds", "10"])
        self.assertEqual(sim_code, SIM_EXIT_OK, err.getvalue())
        result = json.loads(out.getvalue())["results"][0]
        self.assertEqual(result["status"], "partial_fill")
        self.assertIs(result["partial_fill"], True)
        self.assertLessEqual(Decimal(result["spent_quote"]), Decimal("100"))


if __name__ == "__main__":
    unittest.main()
