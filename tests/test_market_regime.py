"""Tests for deterministic market regime classification."""
import math
import unittest

from bitpin.market_regime import classify_market_regime


def rows(values):
    return [{"close": value} for value in values]


class MarketRegimeTests(unittest.TestCase):
    def test_bullish_directional_window(self):
        result = classify_market_regime(rows([100 * (1.004 ** i) for i in range(30)]))
        self.assertEqual(result["regime"], "bullish")
        self.assertGreater(result["directional_efficiency"], 0.99)

    def test_bearish_directional_window(self):
        result = classify_market_regime(rows([100 * (0.996 ** i) for i in range(30)]))
        self.assertEqual(result["regime"], "bearish")

    def test_sideways_oscillation_is_range(self):
        result = classify_market_regime(rows([100 + (0.15 if i % 2 else -0.15) for i in range(30)]))
        self.assertEqual(result["regime"], "range")
        self.assertFalse(result["order_authorized"])

    def test_high_dispersion_is_volatile(self):
        closes = [100.0]
        for i in range(1, 30):
            closes.append(closes[-1] * (1.04 if i % 2 else 0.96))
        self.assertEqual(classify_market_regime(rows(closes))["regime"], "volatile")

    def test_close_price_alias(self):
        result = classify_market_regime([{"close_price": 100 + i} for i in range(20)])
        self.assertEqual(result["regime"], "bullish")

    def test_rejects_insufficient_window(self):
        with self.assertRaisesRegex(ValueError, "insufficient"):
            classify_market_regime([100, 101, 102])

    def test_rejects_invalid_closes(self):
        for value in (0, -1, True, float("nan"), float("inf"), None, "bad"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    classify_market_regime([100] * 19 + [value])

    def test_rejects_invalid_thresholds(self):
        with self.assertRaises(ValueError):
            classify_market_regime([100 + i for i in range(20)], trend_efficiency=1.5)
        with self.assertRaises(ValueError):
            classify_market_regime([100 + i for i in range(20)], high_volatility_pct=math.nan)

    def test_result_is_research_only(self):
        result = classify_market_regime([100 + i for i in range(20)])
        self.assertTrue(result["research_only"])
        self.assertFalse(result["order_authorized"])
        self.assertIn("volatility_measure", result)


if __name__ == "__main__":
    unittest.main()
