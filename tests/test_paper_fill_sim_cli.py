"""Offline CLI tests for the paper-only staged fill simulation."""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts import paper_fill_sim  # noqa: E402
from scripts.paper_fill_sim import (  # noqa: E402
    EXIT_INTENT_JOURNAL_FAILED, EXIT_INVALID_INPUT, EXIT_LEDGER_FAILED, EXIT_OK,
    SNAPSHOT_MALFORMED_LEVELS, SNAPSHOT_MISSING_LEVELS, SNAPSHOT_NOT_A_MAPPING,
    SNAPSHOT_REFUSAL_STATUSES, SNAPSHOT_UNUSABLE_OBSERVED_AT,
    SNAPSHOT_UNUSABLE_SYMBOL, main,
)
from bitpin.paper_fill_simulation import (  # noqa: E402
    GATE_REFUSAL_STATUSES, REFUSED_STATUSES,
)
from bitpin.paper_intent_journal import (  # noqa: E402
    FIELDS, STAGE_SNAPSHOT, STATUS_REFUSED_NO_RECORDED_SNAPSHOT,
    STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD, STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS,
    _exclusive_journal_lock, aggregate_intent_outcomes, lock_path,
    read_intent_journal,
)


def _snapshot(symbol="DOGE_USDT", observed_at=995.0, mid="100", **overrides):
    snapshot = {
        "symbol": symbol,
        "observed_at": observed_at,
        "mid_price": mid,
        "bid_levels": [["99", "2"], ["98", "4"]],
        "ask_levels": [["100", "2"], ["101", "4"]],
        "depth_levels": 10,
    }
    snapshot.update(overrides)
    return snapshot


def _producer_snapshot(symbol="DOGE_USDT", observed_at=995.0, mid="100", **overrides):
    """Snapshot shaped exactly as the research producer saves it (book stripped)."""
    snapshot = _snapshot(symbol=symbol, observed_at=observed_at, mid=mid, **overrides)
    for key in ("recent_trades", "bid_levels", "ask_levels", "candles_by_timeframe"):
        snapshot.pop(key, None)
    snapshot["execution_mode"] = "paper_only"
    snapshot["order_authorized"] = False
    return snapshot


def _intent(symbol="DOGE_USDT", notional="150", decision_at=1000.0, **overrides):
    intent = {
        "symbol": symbol,
        "notional_quote": notional,
        "decision_at": decision_at,
        "side": "buy",
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    intent.update(overrides)
    return intent


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def _write_jsonl(self, name, records):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")
        return path

    def _write_json(self, name, payload):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        return path

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()


class ReportTests(_Base):
    def test_report_fills_and_summarizes_paper_only(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, stderr = self._run(
            ["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])
        self.assertEqual(payload["inputs"]["snapshots_loaded"], 1)
        self.assertEqual(payload["summary"]["intents"], 1)
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["summary"]["refused"], 0)
        result = payload["results"][0]
        self.assertEqual(result["status"], "filled")
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["fill_attempt_at"], 1002.0)
        self.assertEqual([stage["stage"] for stage in result["stages"]],
                         ["intent", "latency", "participation", "cost_model"])
        self.assertIn("not a profit estimate", payload["meaning"])

    def test_no_ledger_flag_creates_no_file(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["ledger"]["status"], "not_configured")
        self.assertFalse(payload["ledger"]["enabled"])
        self.assertEqual(sorted(os.listdir(self.dir)), ["intents.jsonl", "snap.jsonl"])

    def test_ledger_appends_then_reports_duplicates(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        ledger = os.path.join(self.dir, "fills.jsonl")
        first_code, first_stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--ledger", ledger])
        second_code, second_stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--ledger", ledger])
        self.assertEqual(first_code, EXIT_OK)
        self.assertEqual(second_code, EXIT_OK)
        self.assertEqual(json.loads(first_stdout)["ledger"]["appended"], 1)
        self.assertEqual(json.loads(second_stdout)["ledger"]["duplicates"], 1)
        self.assertEqual(json.loads(second_stdout)["ledger"]["appended"], 0)
        with open(ledger, encoding="utf-8") as handle:
            lines = [line for line in handle.read().splitlines() if line]
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertEqual(record["execution_mode"], "paper_only")
        self.assertFalse(record["order_authorized"])
        self.assertEqual(record["status"], "filled")

    def test_text_format_renders_a_short_summary(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--format", "text"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("paper-only staged fill simulation", stdout)
        self.assertIn("orders authorized: False", stdout)
        self.assertIn("not a profit estimate", stdout)


class SafetyTests(_Base):
    def test_future_snapshot_is_never_selected(self):
        snapshots = self._write_jsonl(
            "snap.jsonl", [_snapshot(observed_at=1005.0)])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(decision_at=1000.0)])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["summary"]["filled"], 0)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 1)
        result = payload["results"][0]
        self.assertEqual(result["status"], "refused_no_recorded_snapshot")
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_newest_snapshot_at_or_before_the_decision_is_used(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            _snapshot(observed_at=990.0),
            _snapshot(observed_at=998.0),
            _snapshot(observed_at=1005.0),
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent(decision_at=1000.0)])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--latency-seconds", "0"])
        self.assertEqual(code, EXIT_OK)
        result = json.loads(stdout)["results"][0]
        self.assertEqual(result["snapshot_observed_at"], 998.0)

    def test_live_intent_is_refused_and_not_journaled(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(execution_mode="live")])
        ledger = os.path.join(self.dir, "fills.jsonl")
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--ledger", ledger])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["results"][0]["status"], "refused_non_paper_intent")
        self.assertEqual(payload["ledger"]["appended"], 0)
        self.assertFalse(os.path.exists(ledger))

    def test_unusable_snapshot_records_are_counted_not_hidden(self):
        path = os.path.join(self.dir, "snap.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(_snapshot()) + "\n")
            handle.write(json.dumps({"symbol": "PEPE_USDT"}) + "\n")
            handle.write(json.dumps(["not", "a", "record"]) + "\n")
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", path, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["snapshots_loaded"], 3)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 2)
        self.assertEqual(payload["inputs"]["snapshot_symbols"], ["DOGE_USDT"])
        self.assertEqual(len(payload["inputs"]["snapshot_refusals"]),
                         payload["inputs"]["invalid_snapshot_records"])
        self.assertEqual([refusal["status"] for refusal in
                          payload["inputs"]["snapshot_refusals"]],
                         [SNAPSHOT_UNUSABLE_OBSERVED_AT, SNAPSHOT_NOT_A_MAPPING])

    def test_ledger_failure_returns_three_and_still_prints_the_report(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        ledger = os.path.join(self.dir, "missing", "fills.jsonl")
        code, stdout, stderr = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--ledger", ledger])
        self.assertEqual(code, EXIT_LEDGER_FAILED)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(payload["ledger"]["status"], "write_failed")
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertIn("ledger error", stderr)


class SnapshotUsabilityTests(_Base):
    """A record that cannot price a fill must never shadow one that can."""

    def test_level_less_newer_record_does_not_shadow_a_usable_book(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            _snapshot(observed_at=995.0),
            _producer_snapshot(observed_at=996.0),
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--latency-seconds", "0"])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 1)
        self.assertEqual(payload["inputs"]["snapshot_refusals"], [
            {"line": 2, "symbol": "DOGE_USDT", "status": "refused_snapshot_missing_levels"},
        ])
        self.assertNotIn("report_snapshots_without_levels", payload["inputs"])
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["no_usable_book"], 0)
        result = payload["results"][0]
        self.assertEqual(result["status"], "filled")
        self.assertEqual(result["snapshot_observed_at"], 995.0)
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_refused_record_older_than_a_usable_one_still_fills(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            _producer_snapshot(observed_at=995.0),
            _snapshot(observed_at=996.0),
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--latency-seconds", "0"])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 1)
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["results"][0]["snapshot_observed_at"], 996.0)

    def test_malformed_levels_are_named_and_never_indexed(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            _snapshot(observed_at=995.0),
            _snapshot(observed_at=996.0, ask_levels=[["100"]]),
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--latency-seconds", "0"])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 1)
        self.assertEqual(payload["inputs"]["snapshot_refusals"], [
            {"line": 2, "symbol": "DOGE_USDT", "status": "refused_snapshot_malformed_levels"},
        ])
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["results"][0]["snapshot_observed_at"], 995.0)

    def test_book_less_source_names_the_refusal_instead_of_no_snapshot(self):
        snapshots = self._write_jsonl("snap.jsonl", [_producer_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["summary"]["filled"], 0)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["no_usable_book"], 1)
        result = payload["results"][0]
        self.assertEqual(result["status"], "refused_snapshot_without_levels")
        self.assertIn("--journal", result["reason"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_text_format_reports_snapshot_refusals_and_the_report_gap(self):
        report = self._write_json("report.json", {
            "candidates": [{"snapshot": _producer_snapshot()}],
        })
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--report", report, "--intents", intents, "--format", "text"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Snapshot refusals: 1", stdout)
        self.assertIn("Report snapshots without levels: 1", stdout)
        self.assertIn("--journal", stdout)
        self.assertIn("orders authorized: False", stdout)


class InputTests(_Base):
    def test_saved_research_report_is_accepted_but_cannot_fill(self):
        # The producer strips the book, so a saved report can never price a fill.
        report = self._write_json("report.json", {
            "status": "completed_with_candidates",
            "execution_mode": "paper_only",
            "order_authorized": False,
            "candidates": [
                {"snapshot": _producer_snapshot()},
                {"snapshot": _producer_snapshot(symbol="PEPE_USDT", observed_at=999.0)},
                {"no_snapshot": True},
            ],
        })
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--report", report, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["snapshots_loaded"], 2)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 2)
        self.assertEqual(payload["inputs"]["report_snapshots_without_levels"], 2)
        self.assertEqual(payload["inputs"]["snapshot_symbols"], [])
        self.assertEqual(payload["inputs"]["snapshot_refusals"], [
            {"line": 1, "symbol": "DOGE_USDT", "status": "refused_snapshot_missing_levels"},
            {"line": 2, "symbol": "PEPE_USDT", "status": "refused_snapshot_missing_levels"},
        ])
        self.assertEqual(payload["summary"]["filled"], 0)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["no_usable_book"], 1)
        self.assertEqual(payload["summary"]["status_counts"],
                         {"refused_snapshot_without_levels": 1})
        result = payload["results"][0]
        self.assertEqual(result["status"], "refused_snapshot_without_levels")
        self.assertIn("--journal", result["reason"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_report_that_carries_a_book_still_fills(self):
        report = self._write_json("report.json", {
            "status": "completed_with_candidates",
            "candidates": [{"snapshot": _snapshot()}],
        })
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--report", report, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 0)
        self.assertEqual(payload["inputs"]["snapshot_refusals"], [])
        self.assertEqual(payload["inputs"]["report_snapshots_without_levels"], 0)
        self.assertEqual(payload["results"][0]["status"], "filled")

    def test_missing_input_files_exit_two_with_a_safe_payload(self):
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--snapshots", os.path.join(self.dir, "absent.jsonl"),
             "--intents", intents])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "invalid_input")
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])

    def test_malformed_json_line_exits_two(self):
        path = os.path.join(self.dir, "snap.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not json}\n")
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", path, "--intents", intents])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("invalid JSON on line 1", json.loads(stdout)["error"])

    def test_missing_snapshot_source_exits_two(self):
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--intents", intents])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("snapshot source", json.loads(stdout)["error"])

    def test_intent_count_bound_is_enforced(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(), _intent(decision_at=1001.0)])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--max-intents", "1"])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("bound", json.loads(stdout)["error"])

    def test_latency_out_of_range_exits_two(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents,
             "--latency-seconds", "600"])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("latency", json.loads(stdout)["error"])

    def test_intents_keep_file_order_and_every_intent_is_reported(self):
        snapshots = self._write_jsonl(
            "snap.jsonl", [_snapshot(), _snapshot(symbol="PEPE_USDT", observed_at=999.0)])
        intents = self._write_jsonl("intents.jsonl", [
            _intent(symbol="PEPE_USDT", notional="20"),
            _intent(symbol="DOGE_USDT", notional="150"),
        ])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--latency-seconds", "0"])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual([row["symbol"] for row in payload["results"]],
                         ["PEPE_USDT", "DOGE_USDT"])
        self.assertEqual(payload["summary"]["intents"], 2)

    def test_simulation_defaults_are_declared_in_the_payload(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["config"]["latency_seconds"], 2.0)
        self.assertEqual(payload["config"]["queue_ahead_ratio"], "0.5")
        self.assertEqual(payload["model_version"], paper_fill_sim.MODEL_VERSION)
        self.assertEqual(len(payload["assumptions"]), 7)
        self.assertEqual(len(payload["limitations"]), 6)
        self.assertEqual(payload["summary"]["simulated_spent_quote"],
                         str(Decimal("150.0")))


class SnapshotRefusalAttributionTests(_Base):
    """Run 16 (N76): every dropped record is named, never only the book ones."""

    def _mixed(self):
        return self._write_jsonl("snap.jsonl", [
            _snapshot(),
            ["not", "a", "record"],
            {"observed_at": 990.0},
            {"symbol": 12345, "observed_at": 991.0},
            {"symbol": "PEPE_USDT", "observed_at": "not-a-time",
             "bid_levels": [["1", "1"]], "ask_levels": [["2", "1"]]},
            _snapshot(symbol="BONK_USDT", observed_at=993.0, ask_levels=[]),
            _snapshot(symbol="WIF_USDT", observed_at=993.0, ask_levels=[["100"]]),
        ])

    def test_every_dropped_record_is_named_once_across_all_five_statuses(self):
        snapshots = self._mixed()
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        refusals = payload["inputs"]["snapshot_refusals"]
        self.assertEqual(payload["inputs"]["snapshots_loaded"], 7)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 6)
        self.assertEqual(len(refusals), 6)
        self.assertEqual([refusal["line"] for refusal in refusals], [2, 3, 4, 5, 6, 7])
        self.assertEqual({refusal["status"] for refusal in refusals},
                         SNAPSHOT_REFUSAL_STATUSES)
        for refusal in refusals:
            self.assertEqual(sorted(refusal), ["line", "status", "symbol"])
        self.assertEqual(payload["inputs"]["snapshot_symbols"], ["DOGE_USDT"])
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])

    def test_not_a_mapping_record_is_named_without_a_symbol(self):
        path = os.path.join(self.dir, "snap.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(_snapshot()) + "\n")
            handle.write(json.dumps("not a record") + "\n")
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", path, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["snapshot_refusals"], [
            {"line": 2, "symbol": None, "status": SNAPSHOT_NOT_A_MAPPING},
        ])
        self.assertEqual(payload["summary"]["filled"], 1)

    def test_unusable_symbol_is_named_and_its_value_is_not_echoed(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            {"symbol": 12345, "observed_at": 995.0,
             "bid_levels": [["99", "2"]], "ask_levels": [["100", "2"]]},
            {"symbol": "", "observed_at": 996.0},
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["snapshot_refusals"], [
            {"line": 1, "symbol": None, "status": SNAPSHOT_UNUSABLE_SYMBOL},
            {"line": 2, "symbol": None, "status": SNAPSHOT_UNUSABLE_SYMBOL},
        ])
        self.assertNotIn("12345", stdout)

    def test_unusable_observed_at_record_is_named(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            {"symbol": "PEPE_USDT", "observed_at": None},
            {"symbol": "BONK_USDT", "observed_at": -1.0},
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["snapshot_refusals"], [
            {"line": 1, "symbol": "PEPE_USDT", "status": SNAPSHOT_UNUSABLE_OBSERVED_AT},
            {"line": 2, "symbol": "BONK_USDT", "status": SNAPSHOT_UNUSABLE_OBSERVED_AT},
        ])

    def test_record_with_unusable_timestamp_is_not_reported_as_missing(self):
        # N76 end to end: a record exists for the symbol, so the refusal must not
        # claim that no recorded snapshot exists.
        snapshots = self._write_jsonl("snap.jsonl", [
            {"symbol": "PEPE_USDT", "observed_at": "not-a-time",
             "bid_levels": [["1", "1"]], "ask_levels": [["2", "1"]]},
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent(symbol="PEPE_USDT")])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        result = payload["results"][0]
        self.assertEqual(result["status"], "refused_snapshot_unusable_record")
        self.assertIn("could not be used", result["reason"])
        self.assertIsNone(result["filled_base"])
        self.assertIsNone(result["spent_quote"])
        self.assertIsNone(result["snapshot_observed_at"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertEqual(payload["summary"]["no_usable_record"], 1)
        self.assertEqual(payload["summary"]["no_usable_book"], 0)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["status_counts"],
                         {"refused_snapshot_unusable_record": 1})

    def test_symbol_without_any_record_keeps_the_missing_snapshot_status(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            {"symbol": "PEPE_USDT", "observed_at": "not-a-time"},
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent(symbol="WIF_USDT")])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["results"][0]["status"],
                         "refused_no_recorded_snapshot")
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 1)
        self.assertEqual(payload["summary"]["no_usable_record"], 0)

    def test_unusable_book_keeps_precedence_over_an_unusable_record(self):
        snapshots = self._write_jsonl("snap.jsonl", [
            _producer_snapshot(observed_at=995.0),
            {"symbol": "DOGE_USDT", "observed_at": "not-a-time"},
        ])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        result = payload["results"][0]
        self.assertEqual(result["status"], "refused_snapshot_without_levels")
        self.assertIn("--journal", result["reason"])
        self.assertEqual(payload["summary"]["no_usable_book"], 1)
        self.assertEqual(payload["summary"]["no_usable_record"], 0)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 2)
        self.assertEqual(len(payload["inputs"]["snapshot_refusals"]), 2)

    def test_report_route_names_identity_drops_and_counts_only_book_less_candidates(self):
        report = self._write_json("report.json", {
            "candidates": [
                {"snapshot": _producer_snapshot()},
                {"snapshot": {"symbol": "PEPE_USDT", "observed_at": "not-a-time"}},
                {"no_snapshot": True},
            ],
        })
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run(["--report", report, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 2)
        self.assertEqual(len(payload["inputs"]["snapshot_refusals"]), 2)
        self.assertEqual(payload["inputs"]["report_snapshots_without_levels"], 1)
        self.assertEqual(payload["summary"]["no_usable_book"], 1)
        self.assertEqual(payload["summary"]["no_usable_record"], 0)

    def test_closed_status_set_has_five_members(self):
        self.assertEqual(SNAPSHOT_REFUSAL_STATUSES, frozenset((
            SNAPSHOT_MISSING_LEVELS, SNAPSHOT_MALFORMED_LEVELS,
            SNAPSHOT_NOT_A_MAPPING, SNAPSHOT_UNUSABLE_SYMBOL,
            SNAPSHOT_UNUSABLE_OBSERVED_AT,
        )))


class IntentGateOrderingTests(_Base):
    """Run 17 (N78): the intent gate answers before any recorded-book question."""

    def _unusable_source(self):
        # One read record that cannot be indexed, and no record for DOGE_USDT.
        return self._write_jsonl("snap.jsonl", [
            {"symbol": "", "observed_at": 995.0, "mid_price": "100",
             "bid_levels": [["99", "2"]], "ask_levels": [["100", "2"]]},
        ])

    def _journal_record(self, symbol="DOGE_USDT", received_at=1000.0):
        return {
            "schema_version": 1,
            "event_id": "0f4b4b6e-1d5b-4a5c-9f5f-000000000017",
            "source": "bitpin_public_market",
            "event_type": "websocket_order_book_snapshot",
            "symbol": symbol,
            "received_at": received_at,
            "source_timestamp": received_at - 0.5,
            "payload": {"symbol": symbol, "bids": [["99", "2"], ["98", "4"]],
                        "asks": [["100", "2"], ["101", "4"]],
                        "timestamp": received_at - 0.5},
            "status": "recorded",
        }

    def _gate_status(self, intent_record, gate_refused=True):
        intents = os.path.join(self.dir, "intents.jsonl")
        with open(intents, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(intent_record) + "\n")
        code, stdout, _ = self._run(
            ["--snapshots", self._unusable_source(), "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        result = payload["results"][0]
        self.assertEqual([stage["stage"] for stage in result["stages"]],
                         ["intent", "latency", "participation", "cost_model"])
        self.assertEqual(result["stages"][0]["status"],
                         "refused" if gate_refused else "passed")
        self.assertEqual([stage["status"] for stage in result["stages"][1:]],
                         ["not_reached"] * 3 if gate_refused
                         else ["refused", "not_reached", "not_reached"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertIsNone(result["spent_quote"])
        return result["status"], payload

    def test_live_intent_is_named_even_without_a_usable_snapshot(self):
        status, payload = self._gate_status(_intent(execution_mode="live"))
        self.assertEqual(status, "refused_non_paper_intent")
        self.assertEqual(payload["summary"]["intent_gate_refusals"], 1)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["no_usable_book"], 0)

    def test_order_authorized_intent_is_named_even_without_a_usable_snapshot(self):
        status, _ = self._gate_status(_intent(order_authorized=True))
        self.assertEqual(status, "refused_non_paper_intent")

    def test_unknown_intent_field_is_named_even_without_a_usable_snapshot(self):
        status, _ = self._gate_status(_intent(api_key="SECRET-VALUE"))
        self.assertEqual(status, "refused_unknown_intent_field")

    def test_non_mapping_intent_is_named_even_without_a_usable_snapshot(self):
        status, _ = self._gate_status(["not", "an", "intent"])
        self.assertEqual(status, "refused_invalid_intent")

    def test_negative_notional_is_named_even_without_a_usable_snapshot(self):
        status, _ = self._gate_status(_intent(notional="-5"))
        self.assertEqual(status, "refused_invalid_intent")

    def test_unreadable_decision_at_is_refused_as_an_invalid_intent(self):
        # Previously this intent could only ever be reported as a missing
        # snapshot, even when a usable snapshot existed.
        status, _ = self._gate_status(_intent(decision_at="not-a-time"))
        self.assertEqual(status, "refused_invalid_intent")
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(decision_at="not-a-time")])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(stdout)["results"][0]["status"],
                         "refused_invalid_intent")

    def test_valid_intent_without_any_record_keeps_the_missing_snapshot_status(self):
        status, payload = self._gate_status(
            _intent(symbol="WIF_USDT"), gate_refused=False)
        self.assertEqual(status, "refused_no_recorded_snapshot")
        self.assertEqual(payload["summary"]["intent_gate_refusals"], 0)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 1)
        result = payload["results"][0]
        self.assertEqual(result["symbol"], "WIF_USDT")
        self.assertEqual(result["fill_attempt_at"], 1002.0)
        self.assertEqual(result["stages"][0]["status"], "passed")

    def test_unknown_field_value_is_never_echoed(self):
        status, payload = self._gate_status(
            _intent(token="SECRET-VALUE", password="SECRET-VALUE"))
        self.assertEqual(status, "refused_unknown_intent_field")
        rendered = json.dumps(payload)
        self.assertNotIn("SECRET-VALUE", rendered)
        self.assertIn("password", payload["results"][0]["reason"])
        self.assertIn("token", payload["results"][0]["reason"])

    def test_live_intent_never_reaches_the_ledger(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(execution_mode="live")])
        ledger = os.path.join(self.dir, "fills.jsonl")
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--ledger", ledger])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["results"][0]["status"],
                         "refused_non_paper_intent")
        self.assertEqual(payload["ledger"]["appended"], 0)
        self.assertFalse(os.path.exists(ledger))

    def test_journal_route_answers_the_intent_gate_first(self):
        journal = self._write_jsonl(
            "journal.jsonl", [self._journal_record(received_at=1000.0)])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(execution_mode="live")])
        code, stdout, _ = self._run(
            ["--journal", journal, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        # The record is too old to adapt, so no snapshot is indexed at all.
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 0)
        self.assertEqual(payload["results"][0]["status"],
                         "refused_non_paper_intent")
        self.assertEqual(payload["summary"]["intent_gate_refusals"], 1)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)

    def test_report_route_answers_the_intent_gate_first(self):
        report = self._write_json("report.json", {
            "candidates": [{"snapshot": _producer_snapshot()}],
        })
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(api_key="SECRET-VALUE")])
        code, stdout, _ = self._run(["--report", report, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["report_snapshots_without_levels"], 1)
        self.assertEqual(payload["results"][0]["status"],
                         "refused_unknown_intent_field")
        self.assertEqual(payload["summary"]["no_usable_book"], 0)
        self.assertNotIn("SECRET-VALUE", stdout)

    def test_text_format_prints_the_gate_counter(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(execution_mode="live"), _intent()])
        code, stdout, _ = self._run(
            ["--snapshots", snapshots, "--intents", intents, "--format", "text"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Intent gate refusals: 1", stdout)
        self.assertIn("orders authorized: False", stdout)

    def test_gate_refusal_set_names_the_three_intent_statuses(self):
        self.assertEqual(GATE_REFUSAL_STATUSES, frozenset((
            "refused_non_paper_intent", "refused_unknown_intent_field",
            "refused_invalid_intent",
        )))
        self.assertTrue(GATE_REFUSAL_STATUSES.issubset(REFUSED_STATUSES))


class IntentJournalCliTests(_Base):
    """N92: the intent-outcome journal is reachable from the paper CLI."""

    FLAGLESS_JSON_SHA256 = (
        "679cd4e6ce41b95f27cc341b16078a7967fa18e26b59eddb33cc3f80a78255b7")
    FLAGLESS_TEXT_SHA256 = (
        "e94f7b133c4e7956728fd09a2fccdd358cf772776d0164ae42e62ca65d0b0afe")

    def _snapshot_refusal_cases(self):
        """One fixture per simulator status the journal must accept verbatim."""
        return (
            (STATUS_REFUSED_NO_RECORDED_SNAPSHOT,
             [_snapshot(observed_at=1005.0)], _intent(decision_at=1000.0)),
            (STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS,
             [_producer_snapshot()], _intent()),
            (STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD,
             [{"symbol": "DOGE_USDT", "observed_at": "not-a-time",
               "bid_levels": [["99", "1"]], "ask_levels": [["100", "1"]]}],
             _intent()),
        )

    def test_each_snapshot_refusal_reaches_the_journal_with_its_own_status(self):
        for status, snapshots, intent in self._snapshot_refusal_cases():
            with self.subTest(status=status):
                case_dir = tempfile.mkdtemp(dir=self.dir)
                snapshots_path = os.path.join(case_dir, "snap.jsonl")
                with open(snapshots_path, "w", encoding="utf-8") as handle:
                    for record in snapshots:
                        handle.write(json.dumps(record) + "\n")
                intents = os.path.join(case_dir, "intents.jsonl")
                with open(intents, "w", encoding="utf-8") as handle:
                    handle.write(json.dumps(intent) + "\n")
                journal = os.path.join(case_dir, "intent-journal.jsonl")
                code, stdout, _ = self._run([
                    "--snapshots", snapshots_path, "--intents", intents,
                    "--intent-journal", journal])
                self.assertEqual(code, EXIT_OK)
                payload = json.loads(stdout)
                block = payload["intent_journal"]
                self.assertEqual(
                    (block["status"], block["appended"], block["duplicates"],
                     block["not_journalable"], block["write_errors"]),
                    ("ok", 1, 0, 0, []))
                self.assertEqual(block["execution_mode"], "paper_only")
                self.assertFalse(block["order_authorized"])
                self.assertEqual(payload["results"][0]["status"], status)
                rows = read_intent_journal(journal)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["status"], status)
                self.assertEqual(rows[0]["refusal_stage"], STAGE_SNAPSHOT)
                self.assertEqual(rows[0]["execution_mode"], "paper_only")
                self.assertFalse(rows[0]["order_authorized"])
                report = aggregate_intent_outcomes(rows)
                self.assertEqual(report["refused_by_status"], {status: 1})
                self.assertEqual(report["attempted"], 1)

    def test_fill_and_refusal_share_one_attempted_population(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [
            _intent(decision_at=1000.0),
            _intent(symbol="PEPE_USDT", decision_at=1000.0),
        ])
        journal = os.path.join(self.dir, "intent-journal.jsonl")
        code, stdout, _ = self._run([
            "--snapshots", snapshots, "--intents", intents,
            "--intent-journal", journal])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(stdout)["intent_journal"]["appended"], 2)
        report = aggregate_intent_outcomes(read_intent_journal(journal))
        self.assertEqual((report["attempted"], report["filled"], report["refused"]),
                         (2, 1, 1))
        self.assertEqual(report["fill_rate"]["value"], 0.5)
        self.assertEqual(report["refusal_rate"]["value"], 0.5)
        self.assertEqual(report["refused_by_status"],
                         {STATUS_REFUSED_NO_RECORDED_SNAPSHOT: 1})

    def test_replaying_the_same_inputs_appends_nothing_and_keeps_the_denominator(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        journal = os.path.join(self.dir, "intent-journal.jsonl")
        argv = ["--snapshots", snapshots, "--intents", intents,
                "--intent-journal", journal]
        first_code, first_stdout, _ = self._run(argv)
        with open(journal, "rb") as handle:
            before = handle.read()
        second_code, second_stdout, _ = self._run(argv)
        self.assertEqual((first_code, second_code), (EXIT_OK, EXIT_OK))
        self.assertEqual(json.loads(first_stdout)["intent_journal"]["appended"], 1)
        self.assertEqual(
            (json.loads(second_stdout)["intent_journal"]["appended"],
             json.loads(second_stdout)["intent_journal"]["duplicates"]), (0, 1))
        with open(journal, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertEqual(aggregate_intent_outcomes(
            read_intent_journal(journal))["attempted"], 1)

    def test_every_journaled_row_carries_exactly_the_journal_fields(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [
            _intent(), _intent(symbol="PEPE_USDT")])
        journal = os.path.join(self.dir, "intent-journal.jsonl")
        self._run(["--snapshots", snapshots, "--intents", intents,
                   "--intent-journal", journal])
        for row in read_intent_journal(journal):
            self.assertEqual(set(row), FIELDS)
            for leaked in ("reason", "filled_base", "snapshot_observed_at",
                           "stages"):
                self.assertNotIn(leaked, row)

    def test_the_projection_never_relaxes_the_paper_only_gate(self):
        write_errors = []
        summary = paper_fill_sim._append_to_intent_journal(
            os.path.join(self.dir, "intent-journal.jsonl"),
            [{"symbol": "DOGE_USDT", "decision_at": 1000.0,
              "fill_attempt_at": 1002.0, "status": "filled",
              "stages": [], "execution_mode": "live", "order_authorized": True}],
            write_errors)
        self.assertEqual(summary["appended"], 0)
        self.assertEqual([error["error"] for error in write_errors],
                         ["refused_intent_non_paper"])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "intent-journal.jsonl")))

    def test_a_live_intent_is_counted_as_not_journalable_and_writes_no_file(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl(
            "intents.jsonl", [_intent(execution_mode="live")])
        journal = os.path.join(self.dir, "intent-journal.jsonl")
        code, stdout, _ = self._run([
            "--snapshots", snapshots, "--intents", intents,
            "--intent-journal", journal])
        self.assertEqual(code, EXIT_OK)
        block = json.loads(stdout)["intent_journal"]
        self.assertEqual((block["status"], block["appended"],
                          block["not_journalable"]), ("ok", 0, 1))
        self.assertFalse(os.path.exists(journal))

    def test_an_unreadable_journal_destination_fails_closed(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, stderr = self._run([
            "--snapshots", snapshots, "--intents", intents,
            "--intent-journal", self.dir])
        self.assertEqual(code, EXIT_INTENT_JOURNAL_FAILED)
        self.assertNotEqual(code, EXIT_INVALID_INPUT)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(payload["summary"]["filled"], 1)
        self.assertEqual(payload["intent_journal"]["status"], "write_failed")
        self.assertEqual(payload["intent_journal"]["error"],
                         "refused_journal_path_type")
        self.assertEqual(payload["intent_journal"]["appended"], 0)
        self.assertIn("intent journal error", stderr)

    def test_a_failed_append_is_named_and_never_silently_dropped(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, stderr = self._run([
            "--snapshots", snapshots, "--intents", intents,
            "--intent-journal", os.path.join(self.dir, "missing", "journal.jsonl")])
        self.assertEqual(code, EXIT_INTENT_JOURNAL_FAILED)
        payload = json.loads(stdout)
        self.assertEqual(payload["intent_journal"]["status"], "partial_write_failure")
        self.assertEqual([error["error"] for error in
                          payload["intent_journal"]["write_errors"]],
                         ["refused_journal_open:FileNotFoundError"])
        self.assertIn("intent journal error", stderr)

    def test_a_concurrent_writer_holding_the_journal_lock_fails_the_run_closed(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        journal = os.path.join(self.dir, "journal.jsonl")
        with _exclusive_journal_lock(journal, 5):
            code, stdout, stderr = self._run([
                "--snapshots", snapshots, "--intents", intents,
                "--intent-journal", journal, "--journal-lock-timeout", "0.2"])
        self.assertEqual(code, EXIT_INTENT_JOURNAL_FAILED)
        block = json.loads(stdout)["intent_journal"]
        self.assertEqual(block["status"], "write_failed")
        self.assertEqual(block["error"], "refused_journal_lock_timeout:"
                                         + lock_path(journal))
        self.assertEqual((block["appended"], block["write_errors"]), (0, []))
        self.assertIn("intent journal error", stderr)
        self.assertFalse(os.path.exists(journal))

    def test_a_journal_lock_timeout_outside_the_allowed_range_is_invalid_input(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        for value in ("0", "0.01", "61", "-1"):
            with self.subTest(value=value):
                code, stdout, _ = self._run([
                    "--snapshots", snapshots, "--intents", intents,
                    "--intent-journal", os.path.join(self.dir, "journal.jsonl"),
                    "--journal-lock-timeout", value])
                self.assertEqual(code, EXIT_INVALID_INPUT)
                self.assertEqual(json.loads(stdout)["status"], "invalid_input")

    def test_text_format_names_the_intent_journal_block(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        code, stdout, _ = self._run([
            "--snapshots", snapshots, "--intents", intents,
            "--intent-journal", os.path.join(self.dir, "journal.jsonl"),
            "--format", "text"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Intent journal: ok (appended 1, duplicates 0, "
                      "not journalable 0)", stdout)

    def test_flagless_output_is_byte_identical_to_the_recorded_baseline(self):
        snapshots = self._write_jsonl("snap.jsonl", [_snapshot()])
        intents = self._write_jsonl("intents.jsonl", [_intent()])
        for extra_args, expected in (([], self.FLAGLESS_JSON_SHA256),
                                     (["--format", "text"], self.FLAGLESS_TEXT_SHA256)):
            with self.subTest(expected=expected):
                code, stdout, stderr = self._run(
                    ["--snapshots", snapshots, "--intents", intents] + extra_args)
                self.assertEqual((code, stderr), (EXIT_OK, ""))
                self.assertEqual(
                    hashlib.sha256(stdout.encode("utf-8")).hexdigest(), expected)
                self.assertNotIn("intent_journal", stdout)
        self.assertEqual(sorted(os.listdir(self.dir)),
                         ["intents.jsonl", "snap.jsonl"])


if __name__ == "__main__":
    unittest.main()
