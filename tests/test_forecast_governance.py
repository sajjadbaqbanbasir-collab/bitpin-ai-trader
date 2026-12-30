"""Forecast governance must remain descriptive and non-promoting."""
import copy
import unittest

from bitpin.forecast_governance import (
    GOVERNANCE_MEANING, METRICS, SCHEMA_VERSION, compare_windows, promotion_gate,
)


def record(index, forecast=0.02):
    return {"schema_version": 1, "run_id": "r%d" % index,
            "symbol": "DOGE_USDT", "issued_at": 1000.0 + index * 60,
            "horizon_seconds": 60, "reference_price": 100.0,
            "forecast_return": forecast, "source": {"rule": "fixture"},
            "recorded_at": 2000.0, "execution_mode": "paper_only",
            "order_authorized": False}


def candle(ts, close):
    return {"resolution": "1m", "ts": ts, "open": close, "high": close,
            "low": close, "close": close, "volume": 1}


class ForecastGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.records = [record(i) for i in range(20)]
        self.candles = {"DOGE_USDT": [candle(1020 + i * 60, 101 + i if i < 3 else 90)
                                      for i in range(20)]}

    def test_equal_windows_have_zero_deltas_and_never_promote(self):
        result = compare_windows(self.records, self.candles, 100000, 100001)
        self.assertEqual(result["status"], "compared")
        self.assertEqual(result["deltas"]["hit_rate"], 0)
        self.assertEqual(promotion_gate(result)["status"], "not_promoted")

    def test_later_window_can_report_degradation(self):
        result = compare_windows(self.records, self.candles, 1200, 3000, min_sample=3)
        self.assertEqual(result["status"], "compared")
        self.assertLess(result["deltas"]["hit_rate"], 0)

    def test_insufficient_earlier_window_refuses_comparison(self):
        result = compare_windows(self.records, self.candles, 1100, 100000)
        self.assertEqual(result["status"], "insufficient_sample")
        for metric in ("hit_rate", "median_forward_return", "rank_statistic", "coverage"):
            self.assertEqual(result["deltas"][metric], "unavailable", metric)
        self.assertEqual(promotion_gate(result)["status"], "insufficient_evidence")

    def test_insufficient_later_window_refuses_comparison(self):
        result = compare_windows(self.records, self.candles, 100000, 100001,
                                 min_sample=21)
        self.assertEqual(result["status"], "insufficient_sample")

    def test_metrics_missing_in_one_window_are_not_zero_filled(self):
        result = compare_windows(self.records[:2], self.candles, 100000, 100001,
                                 min_sample=2)
        self.assertEqual(result["deltas"]["rank_statistic"], "unavailable")

    def test_input_records_and_candles_are_not_mutated(self):
        records, candles = copy.deepcopy(self.records), copy.deepcopy(self.candles)
        compare_windows(records, candles, 100000, 100001)
        self.assertEqual(records, self.records)
        self.assertEqual(candles, self.candles)

    def test_outputs_never_expose_forecast_or_eligibility_fields(self):
        result = compare_windows(self.records, self.candles, 100000, 100001)
        for payload in (result, result["earlier"], result["later"], result["deltas"],
                        promotion_gate(result)):
            for forbidden in ("forecast_return", "expected_return", "eligible_for_paper"):
                self.assertNotIn(forbidden, payload)

    def test_gate_rejects_tampered_or_missing_summary(self):
        self.assertEqual(promotion_gate(None)["status"], "insufficient_evidence")
        self.assertEqual(promotion_gate({"status": "compared"})["status"],
                         "insufficient_evidence")

    def test_gate_is_closed_even_for_perfect_calibration_claims(self):
        perfect = {"status": "compared", "execution_mode": "paper_only",
                   "order_authorized": False,
                   "earlier": {"verdict": "descriptive_evidence_only"},
                   "later": {"verdict": "descriptive_evidence_only"},
                   "hit_rate": 1.0, "deltas": {"hit_rate": 0.0}}
        result = promotion_gate(perfect)
        self.assertIn(result["status"], {"not_promoted", "insufficient_evidence"})
        self.assertFalse(result["order_authorized"])

    def test_invalid_time_order_is_rejected(self):
        with self.assertRaises(ValueError):
            compare_windows(self.records, self.candles, 100, 100)

    def test_non_finite_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            compare_windows(self.records, self.candles, float("nan"), 200)

    def test_outputs_pin_paper_only_boundary(self):
        result = compare_windows(self.records, self.candles, 100000, 100001)
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertEqual(promotion_gate(result)["execution_mode"], "paper_only")

    def test_outputs_carry_a_schema_identifier(self):
        result = compare_windows(self.records, self.candles, 100000, 100001)
        self.assertEqual(result["schema_version"], SCHEMA_VERSION)
        self.assertEqual(promotion_gate(result)["schema_version"], SCHEMA_VERSION)
        self.assertEqual(promotion_gate(None)["schema_version"], SCHEMA_VERSION)

    def test_delta_requires_descriptive_evidence_on_both_windows(self):
        # A window that clears min_sample in count but not in verdict must still
        # withhold every numeric delta (the explicit rule behind N43).
        result = compare_windows(self.records, self.candles, 100000, 100001,
                                 min_sample=21)
        self.assertEqual(result["status"], "insufficient_sample")
        for metric in METRICS:
            self.assertEqual(result["deltas"][metric], "unavailable", metric)


if __name__ == "__main__":
    unittest.main()
