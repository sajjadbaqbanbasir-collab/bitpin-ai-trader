"""Tests for the leakage-free out-of-sample evaluation of the regime classifier."""
import math
import unittest

from bitpin.market_regime_evaluation import (
    DECISION_BLOCKED, DECISION_NO_DISCRIMINATION, DECISION_OWNER_REVIEW, REGIMES,
    evaluate_regime_out_of_sample,
)

WINDOW = 20
HORIZON = 5
FLAT = 0.0
UP = 0.002


def aligned(entries, window=WINDOW, horizon=HORIZON, step=0.005, base=100.0):
    """Candles where each entry is one label window: leading segment, trend, flat tail.

    The leading ``horizon`` bars of a window are also the outcome bars of the window
    before it, so ``lead`` is exactly the forward drift the previous window is scored
    on. The trend segment fixes the window's own regime.
    """
    assert window == horizon + 15, "fixture assumes a 15-bar trend segment"
    closes, price = [], base
    for trend, lead in entries:
        for _ in range(horizon):
            price *= 1.0 + lead
            closes.append(price)
        for _ in range(window - 2 * horizon):
            price *= (1.0 + step) if trend == "up" else (1.0 - step)
            closes.append(price)
        for _ in range(horizon):
            closes.append(price)
    return closes


def candles(closes, start=1700000000.0, interval=300.0):
    return [{"ts": start + index * interval, "close": value}
            for index, value in enumerate(closes)]


def alternating(lead=FLAT, repeats=4):
    """Up/down label windows whose forward drift is ``lead`` for up windows."""
    return aligned([("up", lead), ("down", FLAT)] * repeats)


class NoLookaheadTests(unittest.TestCase):
    def test_label_ignores_bars_after_its_window(self):
        closes = aligned([("up", FLAT), ("up", FLAT)])
        baseline = evaluate_regime_out_of_sample(candles(closes),
                                                window=WINDOW, horizon=HORIZON)
        shocked = list(closes)
        for index in range(WINDOW, WINDOW + HORIZON):
            shocked[index] *= 1.5
        variant = evaluate_regime_out_of_sample(candles(shocked),
                                                window=WINDOW, horizon=HORIZON)
        self.assertEqual(baseline["observations"][0]["regime"],
                         variant["observations"][0]["regime"])
        self.assertNotEqual(baseline["observations"][0]["forward_return_pct"],
                            variant["observations"][0]["forward_return_pct"])

    def test_outcome_ignores_bars_inside_the_window(self):
        closes = aligned([("up", FLAT), ("up", FLAT)])
        baseline = evaluate_regime_out_of_sample(candles(closes),
                                                window=WINDOW, horizon=HORIZON)
        shocked = list(closes)
        shocked[5] *= 1.02
        variant = evaluate_regime_out_of_sample(candles(shocked),
                                                window=WINDOW, horizon=HORIZON)
        self.assertEqual(baseline["observations"][0]["forward_return_pct"],
                         variant["observations"][0]["forward_return_pct"])

    def test_forward_return_spans_exactly_the_horizon_after_the_window(self):
        closes = aligned([("up", FLAT), ("up", FLAT)])
        result = evaluate_regime_out_of_sample(candles(closes),
                                               window=WINDOW, horizon=HORIZON)
        observation = result["observations"][0]
        expected = (closes[WINDOW + HORIZON - 1] / closes[WINDOW - 1] - 1.0) * 100.0
        self.assertAlmostEqual(observation["forward_return_pct"], expected, places=9)
        self.assertAlmostEqual(observation["window_end_ts"],
                               1700000000.0 + (WINDOW - 1) * 300.0)
        self.assertAlmostEqual(observation["outcome_end_ts"],
                               1700000000.0 + (WINDOW + HORIZON - 1) * 300.0)

    def test_window_without_a_full_horizon_is_dropped_and_counted(self):
        closes = aligned([("up", FLAT), ("down", FLAT), ("up", FLAT)])
        result = evaluate_regime_out_of_sample(candles(closes),
                                               window=WINDOW, horizon=HORIZON)
        self.assertEqual(result["coverage"]["windows_evaluated"], 2)
        self.assertEqual(result["coverage"]["windows_dropped_incomplete_horizon"], 1)
        self.assertEqual(len(result["observations"]), 2)


class DeterminismTests(unittest.TestCase):
    def test_repeated_calls_return_identical_output(self):
        rows = candles(alternating(repeats=3))
        first = evaluate_regime_out_of_sample(rows, window=WINDOW, horizon=HORIZON)
        second = evaluate_regime_out_of_sample(rows, window=WINDOW, horizon=HORIZON)
        self.assertEqual(first, second)


class DecisionTests(unittest.TestCase):
    def test_insufficient_sample_blocks_wiring(self):
        result = evaluate_regime_out_of_sample(candles(alternating(repeats=1)),
                                               window=WINDOW, horizon=HORIZON,
                                               min_samples=5)
        self.assertEqual(result["wiring_decision"], DECISION_BLOCKED)
        self.assertFalse(result["promotion_authorized"])

    def test_single_sufficient_regime_blocks_wiring(self):
        result = evaluate_regime_out_of_sample(
            candles(aligned([("up", FLAT)] * 6)), window=WINDOW, horizon=HORIZON,
            min_samples=3, min_regimes=2)
        self.assertEqual(result["wiring_decision"], DECISION_BLOCKED)

    def test_equal_forward_returns_show_no_discrimination(self):
        result = evaluate_regime_out_of_sample(
            candles(alternating()), window=WINDOW, horizon=HORIZON,
            min_samples=3, min_regimes=2)
        self.assertEqual(result["wiring_decision"], DECISION_NO_DISCRIMINATION)
        self.assertFalse(result["promotion_authorized"])

    def test_separated_forward_returns_require_owner_review(self):
        result = evaluate_regime_out_of_sample(
            candles(alternating(lead=UP)), window=WINDOW, horizon=HORIZON,
            min_samples=3, min_regimes=2)
        self.assertEqual(result["wiring_decision"], DECISION_OWNER_REVIEW)
        self.assertFalse(result["promotion_authorized"])
        self.assertTrue(result["research_only"])
        self.assertFalse(result["order_authorized"])

    def test_threshold_absorbs_a_small_spread(self):
        result = evaluate_regime_out_of_sample(
            candles(alternating(lead=0.0005)), window=WINDOW, horizon=HORIZON,
            min_samples=3, min_regimes=2, discrimination_threshold_pct=50.0)
        self.assertEqual(result["wiring_decision"], DECISION_NO_DISCRIMINATION)

    def test_every_regime_is_reported_in_a_fixed_order(self):
        result = evaluate_regime_out_of_sample(candles(alternating(repeats=2)),
                                               window=WINDOW, horizon=HORIZON)
        self.assertEqual(tuple(row["regime"] for row in result["regimes"]), REGIMES)

    def test_regime_without_windows_is_not_sufficient(self):
        result = evaluate_regime_out_of_sample(candles(alternating(repeats=2)),
                                               window=WINDOW, horizon=HORIZON)
        for row in result["regimes"]:
            if row["windows"] == 0:
                self.assertFalse(row["sample_sufficient"])
                self.assertIsNone(row["mean_forward_return_pct"])
                self.assertIsNone(row["lift_vs_baseline_pct"])

    def test_output_is_research_only_and_never_authorizes(self):
        result = evaluate_regime_out_of_sample(candles(alternating(repeats=2)),
                                               window=WINDOW, horizon=HORIZON)
        self.assertTrue(result["research_only"])
        self.assertFalse(result["order_authorized"])
        self.assertFalse(result["promotion_authorized"])
        self.assertEqual(result["status"], "evaluated")
        self.assertTrue(result["limitations"])


class ValidationTests(unittest.TestCase):
    def test_rejects_too_few_candles(self):
        with self.assertRaisesRegex(ValueError, "insufficient candles"):
            evaluate_regime_out_of_sample(candles([100.0] * (WINDOW + HORIZON - 1)),
                                          window=WINDOW, horizon=HORIZON)

    def test_rejects_invalid_parameters(self):
        rows = candles(alternating(repeats=1))
        cases = [
            {"window": 2}, {"window": True}, {"horizon": 0}, {"horizon": 1.5},
            {"min_samples": 0}, {"min_regimes": 1}, {"min_regimes": True},
            {"discrimination_threshold_pct": -1.0},
            {"discrimination_threshold_pct": math.nan},
        ]
        for case in cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    evaluate_regime_out_of_sample(rows, **case)

    def test_rejects_non_mapping_records(self):
        rows = candles(alternating(repeats=1))
        rows[3] = 100.0
        with self.assertRaisesRegex(ValueError, "mapping"):
            evaluate_regime_out_of_sample(rows, window=WINDOW, horizon=HORIZON)

    def test_rejects_missing_or_invalid_timestamps(self):
        for record in ({"close": 100.0}, {"ts": "bad", "close": 100.0},
                       {"ts": True, "close": 100.0}, {"ts": math.inf, "close": 100.0}):
            with self.subTest(record=record):
                broken = candles(alternating(repeats=1))
                broken[2] = record
                with self.assertRaises(ValueError):
                    evaluate_regime_out_of_sample(broken, window=WINDOW, horizon=HORIZON)

    def test_rejects_non_increasing_timestamps(self):
        rows = candles(alternating(repeats=1))
        rows[4]["ts"] = rows[3]["ts"]
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            evaluate_regime_out_of_sample(rows, window=WINDOW, horizon=HORIZON)

    def test_rejects_invalid_closes_everywhere_including_a_dropped_tail(self):
        total = len(alternating(repeats=1))
        for index in (0, WINDOW, total - 1):
            for value in (0, -1, True, math.nan, math.inf, None, "bad"):
                with self.subTest(index=index, value=value):
                    rows = candles(alternating(repeats=1))
                    rows[index]["close"] = value
                    with self.assertRaises(ValueError):
                        evaluate_regime_out_of_sample(rows, window=WINDOW, horizon=HORIZON)

    def test_accepts_the_close_price_alias(self):
        rows = candles(alternating(repeats=1))
        for row in rows:
            row["close_price"] = row.pop("close")
        result = evaluate_regime_out_of_sample(rows, window=WINDOW, horizon=HORIZON)
        self.assertEqual(result["coverage"]["windows_evaluated"], 1)


if __name__ == "__main__":
    unittest.main()
