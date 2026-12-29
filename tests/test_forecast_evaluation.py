"""Run 5b: resolve journaled forecasts against later public closes.

These tests pin the resolution rule (which candle, which close), the explicit
unresolved statuses (nothing is dropped, nothing becomes a zero), the calibration
metrics with their sample gate, and the guarantee that evaluation is read-only:
it cannot mutate the journal or authorize an order.
"""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scripts.memecoin_research as cli
from bitpin.candle_analysis import _TIMEFRAMES as CANDLE_ANALYSIS_TIMEFRAMES
from bitpin.memecoin_market_data import DEFAULT_CANDLE_TIMEFRAME
from bitpin.forecast_evaluation import (
    DEFAULT_TIMEFRAME, MIN_SAMPLE_FOR_VERDICT, RESOLUTION_RULE, STATUS_HORIZON_PENDING,
    STATUS_HORIZON_SHORTER_THAN_TIMEFRAME, STATUS_INVALID_RECORD, STATUS_MISSING_PRICE,
    STATUS_RESOLVED, STATUS_STALE, TIMEFRAME_SECONDS, VERDICT_DESCRIPTIVE_ONLY,
    VERDICT_INSUFFICIENT_SAMPLE, evaluate_forecasts,
)
from bitpin.research_forecast_journal import JsonlResearchForecastJournal


def _record(symbol="DOGE_USDT", issued_at=1000.0, horizon=900, reference_price=100.0,
            forecast_return=0.04):
    return {
        "schema_version": 1, "run_id": "r1", "symbol": symbol,
        "issued_at": issued_at, "horizon_seconds": horizon,
        "reference_price": reference_price, "forecast_return": forecast_return,
        "source": {"rule": "direction_atr_baseline_v1"},
        "recorded_at": 5000.0, "execution_mode": "paper_only",
        "order_authorized": False,
    }


def _candle(ts, close, resolution="1m"):
    return {"resolution": resolution, "ts": ts, "open": close, "high": close,
            "low": close, "close": close, "volume": 1}


def _minute_series(start, closes, resolution="1m"):
    return [_candle(start + 60 * index, close, resolution=resolution)
            for index, close in enumerate(closes)]


class ResolutionRuleTests(unittest.TestCase):
    def test_bullish_forecast_that_rose_is_a_hit_at_the_covering_close(self):
        # target = 1000 + 900 = 1900; the 1m candle [1860, 1920) contains it.
        candles = {"DOGE_USDT": _minute_series(1860, [104])}
        report = evaluate_forecasts([_record()], candles, 2000.0)
        row = report["records"][0]
        self.assertEqual(row["status"], STATUS_RESOLVED)
        self.assertEqual(row["target_at"], 1900.0)
        self.assertEqual(row["realized_at"], 1860.0)
        self.assertEqual(row["realized_close"], 104.0)
        self.assertAlmostEqual(row["realized_return"], 0.04)
        self.assertTrue(row["hit"])
        self.assertEqual(report["resolution_rule"], RESOLUTION_RULE)

    def test_opposite_direction_is_a_miss(self):
        candles = {"DOGE_USDT": _minute_series(1860, [98])}
        row = evaluate_forecasts([_record()], candles, 2000.0)["records"][0]
        self.assertEqual(row["status"], STATUS_RESOLVED)
        self.assertFalse(row["hit"])

    def test_bearish_forecast_that_fell_is_a_hit(self):
        candles = {"DOGE_USDT": _minute_series(1860, [97])}
        row = evaluate_forecasts(
            [_record(forecast_return=-0.03)], candles, 2000.0)["records"][0]
        self.assertTrue(row["hit"])

    def test_unchanged_price_is_a_miss_not_a_default_hit(self):
        candles = {"DOGE_USDT": _minute_series(1860, [100])}
        row = evaluate_forecasts([_record()], candles, 2000.0)["records"][0]
        self.assertEqual(row["status"], STATUS_RESOLVED)
        self.assertEqual(row["realized_return"], 0.0)
        self.assertFalse(row["hit"])

    def test_only_closed_candles_can_resolve_a_horizon(self):
        # 1900 is inside the last (still forming) candle at evaluated_at=1900.
        candles = {"DOGE_USDT": _minute_series(1800, [100, 101, 102])}
        row = evaluate_forecasts([_record()], candles, 1900.0)["records"][0]
        self.assertEqual(row["status"], STATUS_STALE)

    def test_a_candle_with_the_wrong_resolution_is_never_used(self):
        candles = {"DOGE_USDT": _minute_series(1800, [100, 101, 102, 104],
                                               resolution="5m")}
        report = evaluate_forecasts([_record()], candles, 2000.0)
        self.assertEqual(report["records"][0]["status"], STATUS_MISSING_PRICE)
        self.assertEqual(report["candle_diagnostics"]["DOGE_USDT"]["invalid_row_count"], 4)

    def test_non_positive_and_malformed_closes_are_rejected(self):
        rows = _minute_series(1860, [104])
        rows[-1]["close"] = 0
        rows.append("not a candle")
        report = evaluate_forecasts([_record()], {"DOGE_USDT": rows}, 2000.0)
        self.assertEqual(report["records"][0]["status"], STATUS_MISSING_PRICE)
        self.assertEqual(report["candle_diagnostics"]["DOGE_USDT"]["invalid_row_count"], 2)


class UnresolvedStatusTests(unittest.TestCase):
    def test_horizon_that_has_not_elapsed_is_pending(self):
        row = evaluate_forecasts([_record()], {}, 1800.0)["records"][0]
        self.assertEqual(row["status"], STATUS_HORIZON_PENDING)
        self.assertIsNone(row["realized_close"])

    def test_coarse_timeframe_with_short_horizon_is_refused_by_name(self):
        row = evaluate_forecasts([_record(horizon=900)], {}, 5000.0,
                                 timeframe="1h")["records"][0]
        self.assertEqual(row["status"], STATUS_HORIZON_SHORTER_THAN_TIMEFRAME)

    def test_missing_candle_history_is_explicit(self):
        row = evaluate_forecasts([_record()], {}, 5000.0)["records"][0]
        self.assertEqual(row["status"], STATUS_MISSING_PRICE)

    def test_history_that_stops_before_the_target_is_explicit(self):
        candles = {"DOGE_USDT": _minute_series(1000, [100, 101, 102])}
        row = evaluate_forecasts([_record()], candles, 5000.0)["records"][0]
        self.assertEqual(row["status"], STATUS_MISSING_PRICE)

    def test_unusable_stored_record_keeps_a_named_status(self):
        broken = _record()
        broken["reference_price"] = None
        report = evaluate_forecasts([broken, "not a record"], {}, 5000.0)
        self.assertEqual([row["status"] for row in report["records"]],
                         [STATUS_INVALID_RECORD, STATUS_INVALID_RECORD])
        self.assertEqual(report["record_count"], 2)
        self.assertEqual(report["resolved_count"], 0)

    def test_every_record_is_accounted_for_exactly_once(self):
        records = [_record(), _record(issued_at=2000.0), "junk"]
        report = evaluate_forecasts(records, {}, 1950.0)
        self.assertEqual(sum(report["status_counts"].values()), 3)
        self.assertEqual(report["unresolved_count"] + report["resolved_count"], 3)


class MetricTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            _record(symbol="DOGE_USDT", forecast_return=0.04),
            _record(symbol="SHIB_USDT", forecast_return=0.04),
            _record(symbol="PEPE_USDT", forecast_return=-0.02),
        ]
        self.candles = {
            "DOGE_USDT": _minute_series(1860, [104]),
            "SHIB_USDT": _minute_series(1860, [98]),
            "PEPE_USDT": _minute_series(1860, [97]),
        }

    def test_hit_rate_median_and_coverage_are_reported_together(self):
        report = evaluate_forecasts(self.records, self.candles, 2000.0, min_sample=2)
        self.assertEqual(report["resolved_count"], 3)
        self.assertEqual(report["hit_count"], 2)
        self.assertAlmostEqual(report["hit_rate"], 2 / 3)
        self.assertAlmostEqual(report["median_forward_return"], -0.02)
        self.assertAlmostEqual(report["coverage"], 1.0)

    def test_rank_statistic_is_computed_over_issued_and_realized_returns(self):
        report = evaluate_forecasts(self.records, self.candles, 2000.0, min_sample=2)
        self.assertEqual(report["rank_statistic_status"], "computed")
        # tied forecasts share an averaged rank; the pair ordering is preserved
        self.assertAlmostEqual(report["rank_statistic"], 1.5 / (3 ** 0.5), places=9)

    def test_identical_values_cannot_produce_a_rank_statistic(self):
        candles = {"DOGE_USDT": _minute_series(1800, [104] * 5)}
        records = [_record(issued_at=float(1000 + 60 * index)) for index in range(3)]
        report = evaluate_forecasts(records, candles, 5000.0)
        self.assertEqual(report["resolved_count"], 3)
        self.assertIsNone(report["rank_statistic"])
        self.assertEqual(report["rank_statistic_status"], "zero_variance")

    def test_small_sample_refuses_a_verdict(self):
        report = evaluate_forecasts(self.records, self.candles, 2000.0)
        self.assertEqual(report["verdict"], VERDICT_INSUFFICIENT_SAMPLE)
        self.assertEqual(report["min_sample_for_verdict"], MIN_SAMPLE_FOR_VERDICT)

    def test_sufficient_sample_is_still_only_descriptive_evidence(self):
        report = evaluate_forecasts(self.records, self.candles, 2000.0, min_sample=2)
        self.assertEqual(report["verdict"], VERDICT_DESCRIPTIVE_ONLY)
        self.assertIn("not a profitability claim", report["meaning"])
        self.assertEqual(report["execution_mode"], "paper_only")
        self.assertFalse(report["order_authorized"])

    def test_empty_journal_reports_zero_coverage_without_dividing_by_zero(self):
        report = evaluate_forecasts([], {}, 2000.0)
        self.assertEqual(report["record_count"], 0)
        self.assertEqual(report["coverage"], 0.0)
        self.assertIsNone(report["hit_rate"])
        self.assertIsNone(report["median_forward_return"])


class ReadOnlyTests(unittest.TestCase):
    def test_evaluation_does_not_mutate_the_records_it_reads(self):
        records = [_record(), _record(symbol="SHIB_USDT")]
        before = copy.deepcopy(records)
        report = evaluate_forecasts(records, {}, 5000.0)
        self.assertEqual(records, before)
        self.assertEqual(report["journal_fingerprint"],
                         evaluate_forecasts(before, {}, 5000.0)["journal_fingerprint"])

    def test_no_result_row_carries_eligibility_or_order_fields(self):
        report = evaluate_forecasts([_record()], {}, 5000.0)
        for row in report["records"]:
            self.assertNotIn("eligible_for_paper", row)
            self.assertFalse(row["order_authorized"])
            self.assertEqual(row["execution_mode"], "paper_only")

    def test_invalid_arguments_fail_closed(self):
        for kwargs in ({"evaluated_at": 0}, {"evaluated_at": None}):
            with self.subTest(**{k: str(v) for k, v in kwargs.items()}):
                with self.assertRaises(ValueError):
                    evaluate_forecasts([], {}, **kwargs)
        with self.assertRaises(ValueError):
            evaluate_forecasts([], {}, 2000.0, timeframe="7m")
        with self.assertRaises(ValueError):
            evaluate_forecasts([], {}, 2000.0, min_sample=0)
        with self.assertRaises(ValueError):
            evaluate_forecasts([], [], 2000.0)

    def test_timeframe_map_matches_the_candle_analyzer(self):
        for timeframe, seconds in TIMEFRAME_SECONDS.items():
            self.assertEqual(CANDLE_ANALYSIS_TIMEFRAMES[timeframe], seconds)

    def test_reader_and_evaluator_agree_on_the_default_candle_timeframe(self):
        self.assertEqual(DEFAULT_CANDLE_TIMEFRAME, DEFAULT_TIMEFRAME)


class EvaluationCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.journal_path = os.path.join(self.temp.name, "forecasts.jsonl")
        self.now = 2000.0

    def _write_journal(self, rows):
        journal = JsonlResearchForecastJournal(self.journal_path, clock=lambda: 5000.0)
        for symbol, pattern in rows:
            journal.append(
                run_id="r1", symbol=symbol, issued_at=1000.0, horizon_seconds=900,
                reference_price=100.0,
                forecast_return=0.04 if pattern == "up" else -0.03,
                source={"rule": "direction_atr_baseline_v1"},
            )
        return journal

    def _client(self, series=None, raises=False):
        client = mock.Mock()
        client.has_credentials = False

        def candles(symbol, timeframe="1m", limit=500):
            if raises:
                raise RuntimeError("public read failed")
            return series or _minute_series(1860, [104])

        client.candles = candles
        return client

    def _run(self, argv, client=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "create_public_market_client",
                               return_value=client or self._client()), \
                mock.patch.object(cli.time, "time", return_value=self.now):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_evaluation_resolves_a_journal_and_writes_nothing(self):
        self._write_journal([("DOGE_USDT", "up")])
        with open(self.journal_path, "rb") as handle:
            before = handle.read()
        code, out, err = self._run(["--evaluate-journal", self.journal_path])
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "evaluated")
        self.assertEqual(payload["resolved_count"], 1)
        self.assertEqual(payload["hit_count"], 1)
        self.assertFalse(payload["order_authorized"])
        self.assertFalse(payload["journal"]["writes_performed"])
        with open(self.journal_path, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertEqual(sorted(os.listdir(self.temp.name)), ["forecasts.jsonl"])

    def test_evaluation_runs_no_research_scan(self):
        self._write_journal([("DOGE_USDT", "up")])
        with mock.patch.object(cli, "build_report") as build_report:
            code, _, err = self._run(["--evaluate-journal", self.journal_path])
        self.assertEqual(code, 0, err)
        build_report.assert_not_called()

    def test_unresolved_forecast_is_reported_in_the_cli_payload(self):
        self._write_journal([("DOGE_USDT", "up")])
        code, out, _ = self._run(["--evaluate-journal", self.journal_path],
                                 client=self._client(raises=True))
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["resolved_count"], 0)
        self.assertEqual(payload["status_counts"], {STATUS_MISSING_PRICE: 1})
        self.assertEqual(payload["journal"]["candle_read_errors"],
                         {"DOGE_USDT": "MarketDataUnavailable"})
        self.assertEqual(payload["verdict"], VERDICT_INSUFFICIENT_SAMPLE)

    def test_symbol_cap_is_explicit_and_bounds_public_reads(self):
        self._write_journal([("DOGE_USDT", "up"), ("SHIB_USDT", "up"),
                             ("PEPE_USDT", "down")])
        client = self._client()
        calls = []
        original = client.candles
        client.candles = lambda symbol, **kwargs: (calls.append(symbol), original(symbol, **kwargs))[1]
        code, out, _ = self._run(
            ["--evaluate-journal", self.journal_path, "--evaluation-max-symbols", "1"],
            client=client)
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(calls), 1)
        self.assertEqual(payload["journal"]["symbols_evaluated"], ["DOGE_USDT"])
        self.assertEqual(payload["journal"]["symbols_skipped_due_to_limit"], 2)

    def test_corrupt_journal_is_refused_instead_of_partially_evaluated(self):
        with open(self.journal_path, "w", encoding="utf-8") as handle:
            handle.write("{not json}\n")
        code, out, _ = self._run(["--evaluate-journal", self.journal_path])
        self.assertEqual(code, 4)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "journal_corrupt")
        self.assertEqual(payload["corrupt_lines"], [1])
        self.assertNotIn("status_counts", payload)

    def test_unreadable_journal_path_exits_with_the_journal_code(self):
        missing = os.path.join(self.temp.name, "absent", "forecasts.jsonl")
        code, out, _ = self._run(["--evaluate-journal", missing])
        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out)["status"], "journal_unreadable")

    def test_empty_journal_is_evaluated_without_any_candle_read(self):
        open(self.journal_path, "w", encoding="utf-8").close()
        client = mock.Mock()
        client.has_credentials = False
        client.candles = mock.Mock(side_effect=AssertionError("no read expected"))
        code, out, _ = self._run(["--evaluate-journal", self.journal_path], client=client)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["record_count"], 0)
        client.candles.assert_not_called()

    def test_text_format_reports_the_verdict_and_coverage(self):
        self._write_journal([("DOGE_USDT", "up")])
        code, out, _ = self._run(
            ["--evaluate-journal", self.journal_path, "--format", "text"])
        self.assertEqual(code, 0)
        self.assertIn("Forecast calibration (research evidence only", out)
        self.assertIn("verdict=insufficient_sample", out)
        self.assertIn("coverage=1.0000", out)

    def test_evaluation_mode_rejects_combined_write_flags(self):
        for extra in (["--journal", self.journal_path],
                      ["--execution-notional", "1000"]):
            with self.subTest(extra=extra):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        cli.main(["--evaluate-journal", self.journal_path] + extra)

    def test_evaluation_window_bounds_are_enforced(self):
        for flag, value in (("--evaluation-candle-limit", "0"),
                            ("--evaluation-candle-limit", "501"),
                            ("--evaluation-max-symbols", "0"),
                            ("--evaluation-max-symbols", "101"),
                            ("--min-evaluation-sample", "0"),
                            ("--min-evaluation-sample", "10001")):
            with self.subTest(flag=flag, value=value):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        cli.main(["--evaluate-journal", self.journal_path, flag, value])


if __name__ == "__main__":
    unittest.main()
