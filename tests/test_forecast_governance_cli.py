"""Run 9b: reach forecast governance through the supported research entrypoint.

These tests pin the new ``--governance-journal`` mode: it compares the same
journal at two point-in-time windows, never runs a research scan, never writes,
never authorizes an order, and refuses a corrupt, unreadable, or absent journal
rather than comparing it as empty.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scripts.memecoin_research as cli
from bitpin.forecast_governance import GOVERNANCE_MEANING, SCHEMA_VERSION
from bitpin.research_forecast_journal import JsonlResearchForecastJournal


def _candle(ts, close, resolution="1m"):
    return {"resolution": resolution, "ts": ts, "open": close, "high": close,
            "low": close, "close": close, "volume": 1}


class GovernanceCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.journal_path = os.path.join(self.temp.name, "forecasts.jsonl")

    def _write_records(self, count, symbol="DOGE_USDT"):
        journal = JsonlResearchForecastJournal(self.journal_path, clock=lambda: 5000.0)
        for index in range(count):
            journal.append(
                run_id="r1", symbol=symbol, issued_at=1000.0 + index,
                horizon_seconds=900, reference_price=100.0, forecast_return=0.04,
                source={"rule": "direction_atr_baseline_v1"},
            )
        return journal

    def _client(self, series=None, raises=False, no_read=False):
        client = mock.Mock()
        client.has_credentials = False
        if no_read:
            client.candles = mock.Mock(
                side_effect=AssertionError("no candle read expected"))

        def candles(symbol, timeframe="1m", limit=500):
            if raises:
                raise RuntimeError("public read failed")
            return series if series is not None else [_candle(1860, 104)]

        if not no_read:
            client.candles = candles
        return client

    def _run(self, argv, client=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "create_public_market_client",
                               return_value=client or self._client()), \
                mock.patch.object(cli.time, "time", return_value=3000.0):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def _governance_argv(self, *extra):
        return ["--governance-journal", self.journal_path,
                "--governance-earlier-at", "2000",
                "--governance-later-at", "3000"] + list(extra)

    def test_compared_windows_emit_a_governance_block(self):
        self._write_records(3)
        code, out, err = self._run(self._governance_argv(
            "--min-evaluation-sample", "2"))
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "governed")
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])
        governance = payload["governance"]
        self.assertEqual(governance["schema_version"], SCHEMA_VERSION)
        self.assertEqual(governance["execution_mode"], "paper_only")
        self.assertFalse(governance["order_authorized"])
        self.assertEqual(governance["meaning"], GOVERNANCE_MEANING)
        self.assertEqual(governance["comparison"]["status"], "compared")
        self.assertEqual(governance["comparison"]["earlier"]["verdict"],
                         "descriptive_evidence_only")
        self.assertEqual(governance["promotion_gate"]["status"], "not_promoted")
        self.assertFalse(governance["journal"]["writes_performed"])

    def test_insufficient_sample_window_refuses_numeric_deltas(self):
        self._write_records(3)
        code, out, err = self._run(self._governance_argv())
        self.assertEqual(code, 0, err)
        governance = json.loads(out)["governance"]
        self.assertEqual(governance["comparison"]["status"], "insufficient_sample")
        deltas = governance["comparison"]["deltas"]
        self.assertEqual(set(deltas.values()), {"unavailable"})
        self.assertEqual(governance["promotion_gate"]["status"], "insufficient_evidence")

    def test_governance_runs_no_research_scan(self):
        self._write_records(3)
        with mock.patch.object(cli, "build_report") as build_report:
            code, _, err = self._run(self._governance_argv(
                "--min-evaluation-sample", "2"))
        self.assertEqual(code, 0, err)
        build_report.assert_not_called()

    def test_governance_cannot_alter_screening_or_eligibility_outputs(self):
        self._write_records(3)
        with mock.patch.object(cli, "build_report") as build_report:
            code, out, err = self._run(self._governance_argv(
                "--min-evaluation-sample", "2"))
        build_report.assert_not_called()
        payload = json.loads(out)
        for forbidden in ("eligible_for_paper", "shortlist", "screening",
                          "forecast_return", "expected_return"):
            self.assertNotIn(forbidden, payload)
            self.assertNotIn(forbidden, payload["governance"])
        self.assertFalse(payload["order_authorized"])
        self.assertFalse(payload["governance"]["order_authorized"])

    def test_writes_nothing_and_leaves_the_journal_untouched(self):
        self._write_records(3)
        with open(self.journal_path, "rb") as handle:
            before = handle.read()
        code, _, err = self._run(self._governance_argv(
            "--min-evaluation-sample", "2"))
        self.assertEqual(code, 0, err)
        with open(self.journal_path, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertEqual(sorted(os.listdir(self.temp.name)), ["forecasts.jsonl"])

    def test_absent_journal_file_is_refused_as_journal_missing(self):
        code, out, _ = self._run(self._governance_argv())
        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["status"], "journal_missing")

    def test_empty_existing_journal_compares_as_insufficient_sample(self):
        open(self.journal_path, "w", encoding="utf-8").close()
        code, out, _ = self._run(self._governance_argv(),
                                 client=self._client(no_read=True))
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "governed")
        self.assertEqual(payload["governance"]["comparison"]["status"],
                         "insufficient_sample")
        self.assertEqual(
            payload["governance"]["comparison"]["earlier"]["record_count"], 0)
        self.assertEqual(payload["governance"]["journal"]["symbols_evaluated"], [])

    def test_corrupt_journal_is_refused(self):
        with open(self.journal_path, "w", encoding="utf-8") as handle:
            handle.write("{not json}\n")
        code, out, _ = self._run(self._governance_argv())
        self.assertEqual(code, 4)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "journal_corrupt")
        self.assertEqual(payload["corrupt_lines"], [1])
        self.assertNotIn("governance", payload)

    def test_unreadable_journal_path_is_refused(self):
        missing = os.path.join(self.temp.name, "absent", "forecasts.jsonl")
        code, out, _ = self._run(
            ["--governance-journal", missing, "--governance-earlier-at", "2000",
             "--governance-later-at", "3000"])
        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["status"], "journal_unreadable")

    def test_text_format_reports_the_comparison_and_gate(self):
        self._write_records(3)
        code, out, err = self._run(self._governance_argv(
            "--min-evaluation-sample", "2", "--format", "text"))
        self.assertEqual(code, 0, err)
        self.assertIn("Forecast governance drift", out)
        self.assertIn("comparison=compared", out)
        self.assertIn("promotion_gate=not_promoted", out)

    def test_governance_flags_must_be_given_together(self):
        for argv in (["--governance-journal", self.journal_path],
                     ["--governance-journal", self.journal_path,
                      "--governance-earlier-at", "2000"],
                     ["--governance-earlier-at", "2000", "--governance-later-at", "3000"]):
            with self.subTest(argv=argv):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        cli.main(argv)

    def test_governance_rejects_each_conflicting_option(self):
        conflicting = (
            ["--journal", self.journal_path],
            ["--evaluate-journal", self.journal_path],
            ["--save", os.path.join(self.temp.name, "snap.json")],
            ["--execution-notional", "1000"],
        )
        for extra in conflicting:
            with self.subTest(extra=extra):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        cli.main(self._governance_argv(*extra))

    def test_governance_window_order_is_enforced(self):
        for earlier, later in (("3000", "2000"), ("2000", "2000"),
                               ("-1", "3000"), ("nan", "3000")):
            with self.subTest(earlier=earlier, later=later):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        cli.main(["--governance-journal", self.journal_path,
                                  "--governance-earlier-at", earlier,
                                  "--governance-later-at", later])


if __name__ == "__main__":
    unittest.main()
