"""Run 5a: deterministic research-baseline forecasts and the opt-in journal CLI.

These tests pin three things: the baseline rule (sign, magnitude, clamp, refusals),
the fact that a refusal is never a zero forecast, and that appending forecasts can
never change paper eligibility, order authorization, or the shortlist order.
"""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scripts.memecoin_research as cli
from bitpin.memecoin_research import MemecoinResearchReport
from bitpin.research_forecast import (
    MAX_ABS_FORECAST_RETURN, derive_forecast, derive_report_forecasts,
    emit_report_forecasts,
)
from bitpin.research_forecast_journal import JsonlResearchForecastJournal


def bullish(atr_percent=4.0, status="available"):
    return {
        "technical_opportunity": {"intraday_direction": "bullish"},
        "volatility_context": {
            "timeframes": {"15m": {"status": status, "atr14_percent": atr_percent}}
        },
    }


def bearish(atr_percent=4.0):
    analysis = bullish(atr_percent)
    analysis["technical_opportunity"]["intraday_direction"] = "bearish"
    return analysis


def mixed(atr_percent=4.0):
    analysis = bullish(atr_percent)
    analysis["technical_opportunity"]["intraday_direction"] = "mixed"
    return analysis


def _report(candidates):
    return MemecoinResearchReport(
        generated_at=1000.0,
        status="completed_with_candidates",
        active_symbols=tuple(row["symbol"] for row in candidates),
        scanned_symbols=tuple(row["symbol"] for row in candidates),
        candidates=tuple(candidates),
        errors=(),
        news_status="headlines_only",
        screened_count=len(candidates),
        eligible_for_paper_count=sum(
            1 for row in candidates if row["screening"]["eligible_for_paper"]
        ),
        rejected_count=sum(
            1 for row in candidates if not row["screening"]["eligible_for_paper"]
        ),
        paper_candidate_shortlist=tuple(
            {"symbol": row["symbol"], "paper_eligible": True}
            for row in candidates if row["screening"]["eligible_for_paper"]
        ),
    )


def _candidate(symbol="DOGE_USDT", analysis=None, price=Decimal("0.25"),
               observed_at=900.0, eligible=True, reasons=()):
    return {
        "symbol": symbol,
        "snapshot": {"symbol": symbol, "mid_price": price,
                     "observed_at": observed_at, "execution_mode": "paper_only",
                     "order_authorized": False},
        "technical_analysis": analysis if analysis is not None else bullish(),
        "screening": {
            "eligible_for_paper": eligible,
            "order_authorized": False,
            "reasons": list(reasons),
            "score": 55,
        },
    }


class BaselineRuleTests(unittest.TestCase):
    def test_bullish_sign_and_atr_magnitude(self):
        forecast = derive_forecast(
            "DOGE_USDT", bullish(atr_percent=4.0), 0.25, 900.0, 900, "r1")
        self.assertEqual(forecast["status"], "issued")
        self.assertEqual(forecast["direction"], "bullish")
        self.assertAlmostEqual(forecast["forecast_return"], 0.04)
        self.assertFalse(forecast["clamped"])
        self.assertEqual(forecast["source"]["rule"], "direction_atr_baseline_v1")

    def test_bearish_sign_is_negative(self):
        forecast = derive_forecast(
            "DOGE_USDT", bearish(atr_percent=2.5), 0.25, 900.0, 900, "r1")
        self.assertAlmostEqual(forecast["forecast_return"], -0.025)

    def test_magnitude_is_clamped_to_the_documented_bound(self):
        forecast = derive_forecast(
            "DOGE_USDT", bullish(atr_percent=80.0), 0.25, 900.0, 900, "r1")
        self.assertTrue(forecast["clamped"])
        self.assertAlmostEqual(forecast["forecast_return"], MAX_ABS_FORECAST_RETURN)

    def test_equal_input_is_deterministic(self):
        first = derive_forecast("DOGE_USDT", bullish(), Decimal("0.25"), 900.0, 900, "r1")
        second = derive_forecast("DOGE_USDT", bullish(), Decimal("0.25"), 900.0, 900, "r1")
        self.assertEqual(first, second)


class RefusalTests(unittest.TestCase):
    def assert_refused(self, forecast, reason):
        self.assertEqual(forecast["status"], "not_issued")
        self.assertEqual(forecast["reason"], reason)
        # A refusal is never a zero forecast.
        self.assertIsNone(forecast["forecast_return"])

    def test_neutral_direction_refused(self):
        self.assert_refused(derive_forecast(
            "DOGE_USDT", mixed(), 0.25, 900.0, 900, "r1"), "neutral_direction")

    def test_unavailable_atr_refused(self):
        self.assert_refused(derive_forecast(
            "DOGE_USDT", bullish(atr_percent=None), 0.25, 900.0, 900, "r1"),
            "unavailable_atr")

    def test_insufficient_timeframe_coverage_refused(self):
        self.assert_refused(derive_forecast(
            "DOGE_USDT", bullish(status="unavailable"), 0.25, 900.0, 900, "r1"),
            "insufficient_timeframe_coverage")

    def test_unknown_reference_price_refused(self):
        self.assert_refused(derive_forecast(
            "DOGE_USDT", bullish(), None, 900.0, 900, "r1"),
            "unknown_reference_price")

    def test_non_positive_price_refused(self):
        self.assert_refused(derive_forecast(
            "DOGE_USDT", bullish(), 0, 900.0, 900, "r1"), "non_positive_price")

    def test_invalid_horizon_refused(self):
        self.assert_refused(derive_forecast(
            "DOGE_USDT", bullish(), 0.25, 900.0, 0, "r1"), "invalid_horizon")

    def test_invalid_symbol_refused(self):
        self.assert_refused(derive_forecast(
            "dogecoin", bullish(), 0.25, 900.0, 900, "r1"), "invalid_symbol")

    def test_malformed_run_id_is_a_caller_error(self):
        with self.assertRaises(ValueError):
            derive_forecast("DOGE_USDT", bullish(), 0.25, 900.0, 900, "bad run id")


class EmitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, "forecasts.jsonl")
        self.journal = JsonlResearchForecastJournal(self.path, clock=lambda: 1000.0)

    def test_issued_forecasts_are_appended_and_refusals_counted(self):
        report = _report([_candidate(), _candidate(symbol="SHIB_USDT", analysis=mixed())])
        summary = emit_report_forecasts(report, 900, self.journal)
        self.assertEqual(summary["status"], "ok")
        self.assertEqual(summary["issued_count"], 1)
        self.assertEqual(summary["appended_count"], 1)
        self.assertEqual(summary["refusal_reason_counts"], {"neutral_direction": 1})
        records = self.journal.inspect()["records"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["symbol"], "DOGE_USDT")
        self.assertIs(records[0]["order_authorized"], False)

    def test_write_failure_is_surfaced_without_crashing(self):
        class BrokenJournal:
            def append(self, **kwargs):
                raise RuntimeError("disk full")

        report = _report([_candidate()])
        summary = emit_report_forecasts(report, 900, BrokenJournal())
        self.assertEqual(summary["status"], "write_failed")
        self.assertEqual(summary["write_error_count"], 1)
        self.assertEqual(summary["write_errors"][0]["error"], "RuntimeError")

    def test_emission_never_mutates_the_report(self):
        report = _report([_candidate()])
        before = copy.deepcopy(report)
        emit_report_forecasts(report, 900, self.journal)
        self.assertEqual(report, before)

    def test_derive_report_forecasts_preserves_candidate_order(self):
        report = _report([_candidate("DOGE_USDT"), _candidate("SHIB_USDT")])
        forecasts = derive_report_forecasts(report, 900)
        self.assertEqual([f["symbol"] for f in forecasts], ["DOGE_USDT", "SHIB_USDT"])


class JournalCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.journal_path = os.path.join(self.temp.name, "forecasts.jsonl")
        self.report = _report([
            _candidate("DOGE_USDT"),
            _candidate("SHIB_USDT", analysis=mixed(), eligible=False,
                       reasons=("neutral_direction",)),
        ])

    def _run(self, argv):
        stream_provider = SimpleNamespace(
            selected_symbols=("DOGE_USDT",), selection_diagnostics=())
        patches = [
            mock.patch.object(cli, "create_public_market_client", return_value=object()),
            mock.patch.object(cli, "RSSOnlyResearcher", return_value=object()),
            mock.patch.object(cli, "collect_public_trade_stream", return_value=stream_provider),
            mock.patch.object(cli, "collect_public_rest_poll",
                              return_value=SimpleNamespace(diagnostics={"ok": 1})),
            mock.patch.object(cli, "build_report", return_value=self.report),
        ]
        out, err = io.StringIO(), io.StringIO()
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_no_journal_flag_creates_no_file_and_keeps_payload_stable(self):
        first_code, first_out, _ = self._run(["--format", "json"])
        second_code, second_out, _ = self._run(["--format", "json"])
        self.assertEqual(first_code, 0)
        self.assertEqual(first_out, second_out)  # byte-identical for equal input
        self.assertNotIn("forecast_journal", json.loads(first_out))
        self.assertFalse(os.path.exists(self.journal_path))

    def test_journal_flag_appends_and_is_idempotent_on_retry(self):
        code, out, err = self._run(["--journal", self.journal_path])
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["forecast_journal"]["appended_count"], 1)
        retry_code, retry_out, _ = self._run(["--journal", self.journal_path])
        self.assertEqual(retry_code, 0)
        self.assertEqual(json.loads(retry_out)["forecast_journal"]["duplicate_count"], 1)
        self.assertEqual(len(JsonlResearchForecastJournal(self.journal_path).inspect()["records"]), 1)

    def test_write_failure_exits_nonzero_but_still_prints_the_report(self):
        missing = os.path.join(self.temp.name, "absent-dir", "forecasts.jsonl")
        code, out, err = self._run(["--journal", missing])
        self.assertEqual(code, 3)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "completed_with_candidates")
        self.assertEqual(payload["forecast_journal"]["status"], "write_failed")
        self.assertIn("forecast journal error", err)
        self.assertFalse(os.path.exists(missing))

    def test_journal_writing_cannot_change_eligibility_or_shortlist(self):
        _, without, _ = self._run([])
        _, with_journal, _ = self._run(["--journal", self.journal_path])
        base, journaled = json.loads(without), json.loads(with_journal)
        self.assertEqual(base["eligible_for_paper_count"], journaled["eligible_for_paper_count"])
        self.assertEqual(base["order_authorized"], journaled["order_authorized"])
        self.assertEqual(base["paper_candidate_shortlist"], journaled["paper_candidate_shortlist"])
        self.assertEqual(
            [row["screening"] for row in base["candidates"]],
            [row["screening"] for row in journaled["candidates"]],
        )

    def test_horizon_without_journal_is_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                # parse error path exits before any network or journal work
                cli.main(["--forecast-horizon-seconds", "600"])


if __name__ == "__main__":
    unittest.main()
