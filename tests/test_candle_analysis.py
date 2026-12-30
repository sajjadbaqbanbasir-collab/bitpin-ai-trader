import unittest

from bitpin.candle_analysis import (
    _TREND_WEIGHTS,
    TREND_WEIGHT_SET_ID,
    WEIGHT_SCHEMA_VERSION,
    _weight_set_id,
    analyze_multi_timeframe_candles,
)


# Keys of technical_opportunity before Run 10 added the weight-set version fields.
_PRE_RUN10_OPPORTUNITY_KEYS = {
    "score",
    "data_coverage_pct",
    "confidence_pct",
    "weighting",
    "trend_components",
    "weighted_trend_total",
    "available_trend_weight",
    "intraday_direction",
    "meaning",
}


class CandleAnalysisTests(unittest.TestCase):
    NOW = 1790000000.0

    def candles(self, timeframe, count=60, trend=1.0):
        seconds = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}[timeframe]
        rows = []
        for index in range(count):
            close = 100.0 + index * trend
            rows.append({
                "ts": self.NOW - (count - index) * seconds,
                "resolution": timeframe,
                "open": close - 0.25, "high": close + 1,
                "low": close - 1, "close": close, "volume": 10 + index,
            })
        return rows

    def test_multi_timeframe_ema_rsi_atr_and_trend_features(self):
        data = {tf: self.candles(tf) for tf in ("1m", "5m", "15m", "1h", "4h", "1d")}
        result = analyze_multi_timeframe_candles(data, self.NOW)
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["trend_alignment"], "aligned")
        for timeframe in ("1m", "5m", "1h", "4h", "1d"):
            item = result["timeframes"][timeframe]
            self.assertEqual(item["status"], "available")
            self.assertEqual(item["trend"], "bullish")
            self.assertEqual(item["expected_interval_seconds"], {"1m": 60, "5m": 300, "1h": 3600, "4h": 14400, "1d": 86400}[timeframe])
            self.assertIsNotNone(item["first_candle_timestamp"])
            self.assertIsNotNone(item["latest_candle_timestamp"])
            self.assertEqual(item["median_observed_interval_seconds"], item["expected_interval_seconds"])
            self.assertEqual(item["max_observed_interval_seconds"], item["expected_interval_seconds"])
            self.assertIsNotNone(item["ema20"])
            self.assertIsNotNone(item["ema50"])
            self.assertIsNotNone(item["rsi14"])
            self.assertIsNotNone(item["atr14_percent"])
        self.assertIsNotNone(result["technical_opportunity"]["score"])
        self.assertEqual(result["technical_opportunity"]["data_coverage_pct"], 100)
        self.assertEqual(result["technical_opportunity"]["confidence_pct"], 100)
        opportunity = result["technical_opportunity"]
        self.assertEqual(opportunity["weighted_trend_total"], 6)
        self.assertEqual(opportunity["available_trend_weight"], 6)
        self.assertEqual(opportunity["intraday_direction"], "bullish")
        self.assertEqual(
            opportunity["trend_components"]["1m"]["weighted_contribution"], 1
        )
        self.assertEqual(
            opportunity["trend_components"]["5m"]["weighted_contribution"], 2
        )
        self.assertEqual(
            opportunity["trend_components"]["15m"]["weighted_contribution"], 3
        )
        self.assertEqual(
            opportunity["trend_components"]["1h"]["weighted_contribution"], None
        )
        self.assertIsNone(opportunity["trend_components"]["1h"]["weight"])
        self.assertEqual(
            opportunity["trend_components"]["1h"]["role"],
            "higher_timeframe_context_only",
        )
        self.assertFalse(result["order_authorized"])

    def test_four_hour_and_daily_context_do_not_change_intraday_score(self):
        data = {
            "1m": self.candles("1m", trend=1.0),
            "5m": self.candles("5m", trend=1.0),
            "15m": self.candles("15m", trend=1.0),
            "1h": self.candles("1h", trend=1.0),
            "4h": self.candles("4h", trend=-1.0),
            "1d": self.candles("1d", trend=-1.0),
        }
        result = analyze_multi_timeframe_candles(data, self.NOW)
        contexts = result["higher_timeframe_contexts"]
        self.assertEqual(contexts["4h"]["status"], "available")
        self.assertEqual(contexts["4h"]["trend"], "bearish")
        self.assertEqual(contexts["1d"]["status"], "available")
        self.assertEqual(contexts["1d"]["trend"], "bearish")
        intraday = analyze_multi_timeframe_candles(
            {key: value for key, value in data.items() if key not in ("1h", "4h", "1d")},
            self.NOW,
        )
        self.assertEqual(
            result["technical_opportunity"]["score"],
            intraday["technical_opportunity"]["score"],
        )
        self.assertEqual(result["technical_opportunity"]["data_coverage_pct"], 100)
        self.assertFalse(result["order_authorized"])

    def test_hourly_context_reports_confirmation_without_changing_intraday_score(self):
        data = {
            "1m": self.candles("1m", trend=1.0),
            "5m": self.candles("5m", trend=1.0),
            "15m": self.candles("15m", trend=1.0),
            "1h": self.candles("1h", trend=-1.0),
        }
        result = analyze_multi_timeframe_candles(data, self.NOW)
        context = result["higher_timeframe_context"]
        self.assertEqual(context["timeframe"], "1h")
        self.assertEqual(context["status"], "available")
        self.assertEqual(context["trend"], "bearish")
        self.assertFalse(context["confirms_intraday_direction"])
        intraday_only = analyze_multi_timeframe_candles(
            {key: value for key, value in data.items() if key != "1h"},
            self.NOW,
        )
        self.assertEqual(
            result["technical_opportunity"]["score"],
            intraday_only["technical_opportunity"]["score"],
        )
        self.assertFalse(result["order_authorized"])

    def test_momentum_and_volatility_context_are_reported_per_timeframe(self):
        data = {tf: self.candles(tf, trend=1.0)
                for tf in ("1m", "5m", "15m", "1h", "4h", "1d")}
        result = analyze_multi_timeframe_candles(data, self.NOW)
        momentum = result["momentum_context"]
        volatility = result["volatility_context"]
        self.assertEqual(momentum["alignment"], "positive")
        for timeframe in ("1m", "5m", "15m", "1h", "4h", "1d"):
            self.assertEqual(momentum["timeframes"][timeframe]["state"], "overbought_range")
            self.assertEqual(volatility["timeframes"][timeframe]["status"], "available")
            self.assertGreater(volatility["timeframes"][timeframe]["atr14_percent"], 0)
        self.assertEqual(
            result["technical_opportunity"]["score"],
            analyze_multi_timeframe_candles(
                {key: value for key, value in data.items() if key != "1h"},
                self.NOW,
            )["technical_opportunity"]["score"],
        )
        self.assertFalse(result["order_authorized"])

    def test_missing_candle_data_marks_momentum_and_volatility_unavailable(self):
        result = analyze_multi_timeframe_candles({}, self.NOW)
        self.assertEqual(result["momentum_context"]["alignment"], "mixed_or_incomplete")
        self.assertEqual(result["momentum_context"]["timeframes"]["1m"]["state"], "unavailable")
        self.assertEqual(result["volatility_context"]["timeframes"]["1h"]["status"], "unavailable")

    def test_missing_timeframe_is_explicitly_unavailable(self):
        result = analyze_multi_timeframe_candles(
            {"1m": self.candles("1m")}, self.NOW
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["timeframes"]["5m"]["status"], "unavailable")
        self.assertEqual(result["trend_alignment"], "mixed_or_incomplete")

    def test_partial_candle_is_not_used_and_old_data_is_stale(self):
        rows = self.candles("1m")
        rows.append({
            "ts": self.NOW, "resolution": "1m", "open": 200, "high": 201,
            "low": 199, "close": 200, "volume": 1,
        })
        result = analyze_multi_timeframe_candles(
            {tf: rows if tf == "1m" else self.candles(tf)
             for tf in ("1m", "5m", "1h")}, self.NOW
        )
        self.assertEqual(result["timeframes"]["1m"]["closed_candle_count"], 60)
        old = self.candles("1m")
        old = [{**row, "ts": row["ts"] - 1000} for row in old]
        stale = analyze_multi_timeframe_candles(
            {"1m": old}, self.NOW
        )
        self.assertEqual(stale["timeframes"]["1m"]["status"], "stale")

    def test_invalid_ohlc_and_duplicate_timestamps_are_reported(self):
        rows = self.candles("1m")
        rows.append(dict(rows[-1]))
        rows.append({"ts": self.NOW - 60, "resolution": "1m", "open": 10, "high": 5,
                     "low": 7, "close": 8, "volume": 1})
        result = analyze_multi_timeframe_candles({"1m": rows}, self.NOW)
        item = result["timeframes"]["1m"]
        self.assertEqual(item["duplicate_timestamp_count"], 1)
        self.assertEqual(item["invalid_count"], 1)

    def test_large_candle_gaps_mark_timeframe_unusable(self):
        rows = self.candles("1m")
        rows = [row for index, row in enumerate(rows)
                if index % 4 == 0 or index == len(rows) - 1]
        result = analyze_multi_timeframe_candles({"1m": rows}, self.NOW)
        item = result["timeframes"]["1m"]
        self.assertEqual(item["status"], "gappy")
        self.assertIn("excessive_candle_gaps", item["quality_flags"])
        self.assertGreater(item["gap_count"], 2)
        self.assertEqual(result["status"], "unavailable")

    def test_missing_resolution_fails_closed(self):
        rows = self.candles("1m")
        for row in rows:
            row.pop("resolution")
        result = analyze_multi_timeframe_candles({"1m": rows}, self.NOW)
        item = result["timeframes"]["1m"]
        self.assertEqual(item["status"], "resolution_unverified")
        self.assertIn("candle_resolution_unverified", item["quality_flags"])
        self.assertEqual(item["resolution_missing_count"], 60)
        self.assertEqual(item["closed_candle_count"], 0)
        self.assertEqual(result["status"], "unavailable")

    def test_mismatched_resolution_fails_closed(self):
        rows = self.candles("1m")
        for row in rows:
            row["resolution"] = "5m"
        result = analyze_multi_timeframe_candles({"1m": rows}, self.NOW)
        item = result["timeframes"]["1m"]
        self.assertEqual(item["status"], "resolution_unverified")
        self.assertEqual(item["resolution_mismatch_count"], 60)
        self.assertEqual(item["closed_candle_count"], 0)
        self.assertEqual(result["status"], "unavailable")
    def test_invalid_clock_is_rejected(self):
        for value in (True, 0, -1, float("nan"), float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze_multi_timeframe_candles({}, value)

    def test_trend_weights_constant_is_single_immutable_definition(self):
        self.assertEqual(dict(_TREND_WEIGHTS), {"1m": 1, "5m": 2, "15m": 3})
        self.assertEqual(list(_TREND_WEIGHTS), ["1m", "5m", "15m"])
        with self.assertRaises(TypeError):
            _TREND_WEIGHTS["1m"] = 2

    def test_weight_set_fields_are_consistent_with_module_constant(self):
        data = {tf: self.candles(tf) for tf in ("1m", "5m", "15m")}
        opportunity = analyze_multi_timeframe_candles(data, self.NOW)["technical_opportunity"]
        self.assertEqual(opportunity["weighting"], dict(_TREND_WEIGHTS))
        self.assertEqual(list(opportunity["weighting"]), ["1m", "5m", "15m"])
        self.assertEqual(opportunity["weight_set_id"], TREND_WEIGHT_SET_ID)
        self.assertEqual(opportunity["weight_set_id"], _weight_set_id(_TREND_WEIGHTS))
        self.assertEqual(opportunity["weight_schema_version"], WEIGHT_SCHEMA_VERSION)
        self.assertEqual(opportunity["weight_schema_version"], 1)

    def test_weight_set_id_changes_when_map_is_mutated(self):
        self.assertNotEqual(TREND_WEIGHT_SET_ID, _weight_set_id({"1m": 1, "5m": 2, "15m": 4}))
        # Reordering the same keys/values must also change the id.
        self.assertNotEqual(TREND_WEIGHT_SET_ID, _weight_set_id({"15m": 3, "5m": 2, "1m": 1}))

    def test_weight_set_id_is_stable_across_calls_and_fixtures(self):
        full = {tf: self.candles(tf) for tf in ("1m", "5m", "15m", "1h", "4h", "1d")}
        first = analyze_multi_timeframe_candles(full, self.NOW)["technical_opportunity"]
        second = analyze_multi_timeframe_candles(full, self.NOW)["technical_opportunity"]
        partial = analyze_multi_timeframe_candles(
            {"1m": self.candles("1m"), "5m": self.candles("5m", trend=-1.0)}, self.NOW
        )["technical_opportunity"]
        empty = analyze_multi_timeframe_candles({}, self.NOW)["technical_opportunity"]
        self.assertEqual(first["weight_set_id"], second["weight_set_id"])
        self.assertEqual(first["weight_set_id"], partial["weight_set_id"])
        self.assertEqual(first["weight_set_id"], empty["weight_set_id"])
        self.assertEqual(first["weight_schema_version"], empty["weight_schema_version"])

    def test_only_weight_version_keys_are_added(self):
        data = {tf: self.candles(tf) for tf in ("1m", "5m", "15m")}
        opportunity = analyze_multi_timeframe_candles(data, self.NOW)["technical_opportunity"]
        self.assertTrue(_PRE_RUN10_OPPORTUNITY_KEYS.issubset(opportunity))
        self.assertEqual(
            set(opportunity) - _PRE_RUN10_OPPORTUNITY_KEYS,
            {"weight_set_id", "weight_schema_version"},
        )

    def test_weight_schema_does_not_change_order_authorized_semantics(self):
        data = {tf: self.candles(tf) for tf in ("1m", "5m", "15m", "1h", "4h", "1d")}
        for fixture in (data, {"1m": self.candles("1m")}, {}):
            with self.subTest(fixture_count=len(fixture)):
                result = analyze_multi_timeframe_candles(fixture, self.NOW)
                self.assertFalse(result["order_authorized"])
                self.assertEqual(result["execution_mode"], "paper_only")
                self.assertIn("weight_set_id", result["technical_opportunity"])

    def test_extremely_large_clock_is_rejected_without_overflow(self):
        with self.assertRaises(ValueError):
            analyze_multi_timeframe_candles({}, 10 ** 10000)

    def test_extremely_large_finite_decimal_candle_values_fail_closed(self):
        rows = self.candles("1m")
        rows[-1]["close"] = "1e10000"
        result = analyze_multi_timeframe_candles({"1m": rows}, self.NOW)
        item = result["timeframes"]["1m"]
        self.assertEqual(item["status"], "invalid_numeric_range")
        self.assertIn("candle_numeric_out_of_range", item["quality_flags"])
        self.assertEqual(item["closed_candle_count"], 0)


if __name__ == "__main__":
    unittest.main()
