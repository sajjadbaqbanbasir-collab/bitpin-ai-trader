import unittest
from decimal import Decimal

from bitpin.memecoin_policy import (
    CandidateValidationError,
    ScreeningConfig,
    screen_candidate,
)


class MemecoinScreeningTests(unittest.TestCase):
    def candidate(self, **overrides):
        data = {
            "symbol": "DOGE_USDT",
            "observed_at": 990,
            "spread_bps": "25",
            "quote_volume_24h": "100000",
            "bid_depth_quote": "10000",
            "ask_depth_quote": "10000",
            "contract_risk_status": "clear",
        }
        data.update(overrides)
        return data

    def test_eligible_candidate_is_only_eligible_for_paper_review(self):
        result = screen_candidate(self.candidate(), {"DOGE_USDT"}, 1000)
        self.assertTrue(result.eligible_for_paper)
        self.assertEqual(result.status, "eligible_for_paper_review")
        self.assertEqual(result.execution_mode, "paper_only")
        self.assertFalse(result.order_authorized)
        self.assertEqual(result.score, 100)

    def test_unlisted_market_is_rejected_even_if_other_fields_are_good(self):
        result = screen_candidate(self.candidate(), {"BTC_USDT"}, 1000)
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("not_an_active_bitpin_market", result.reasons)
        self.assertEqual(result.score, 0)

    def test_stale_and_future_data_fail_closed(self):
        stale = screen_candidate(self.candidate(observed_at=800), {"DOGE_USDT"}, 1000)
        self.assertIn("stale_market_data", stale.reasons)
        future = screen_candidate(self.candidate(observed_at=1001), {"DOGE_USDT"}, 1000)
        self.assertIn("timestamp_in_future", future.reasons)

    def test_unknown_or_flagged_contract_risk_is_not_accepted(self):
        for status, expected in (("unknown", "contract_risk_unknown"),
                                 ("unavailable", "contract_risk_unknown"),
                                 ("flagged", "contract_risk_flagged")):
            result = screen_candidate(self.candidate(contract_risk_status=status),
                                      {"DOGE_USDT"}, 1000)
            self.assertFalse(result.eligible_for_paper)
            self.assertIn(expected, result.reasons)

    def test_zero_24h_quote_turnover_is_rejected_even_with_zero_configured_minimum(self):
        result = screen_candidate(self.candidate(quote_volume_24h="0"),
                                  {"DOGE_USDT"}, 1000)
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("insufficient_24h_quote_volume", result.reasons)
        self.assertLess(result.score, 100)

    def test_market_quality_limits_are_enforced(self):
        cfg = ScreeningConfig(max_spread_bps=Decimal("50"),
                              min_quote_volume_24h=Decimal("1000"),
                              min_bid_depth_quote=Decimal("500"),
                              min_ask_depth_quote=Decimal("500"))
        result = screen_candidate(
            self.candidate(spread_bps=75, quote_volume_24h=10,
                           bid_depth_quote=1, ask_depth_quote=1),
            {"DOGE_USDT"}, 1000, cfg)
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("spread_too_wide", result.reasons)
        self.assertIn("insufficient_24h_quote_volume", result.reasons)
        self.assertIn("insufficient_bid_depth", result.reasons)
        self.assertIn("insufficient_ask_depth", result.reasons)

    def test_bad_numeric_input_is_rejected(self):
        for bad in (None, True, "NaN", "Infinity", -1, "bad"):
            with self.subTest(bad=bad):
                with self.assertRaises(CandidateValidationError):
                    screen_candidate(self.candidate(spread_bps=bad),
                                     {"DOGE_USDT"}, 1000)

    def test_unknown_contract_risk_cannot_be_relaxed_by_configuration(self):
        # The former override is no longer a supported configuration option.
        with self.assertRaises(TypeError):
            ScreeningConfig(reject_unknown_contract_risk=False)
        result = screen_candidate(self.candidate(contract_risk_status="unknown"),
                                  {"DOGE_USDT"}, 1000)
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("contract_risk_unknown", result.reasons)
        self.assertFalse(result.order_authorized)

    def test_invalid_candidate_shape_fails_closed_or_raises(self):
        with self.assertRaises(CandidateValidationError):
            screen_candidate({"symbol": "../DOGE"}, {"DOGE_USDT"}, 1000)
        with self.assertRaises(CandidateValidationError):
            screen_candidate([], {"DOGE_USDT"}, 1000)

    def test_extreme_finite_decimal_values_outside_float_range_are_rejected(self):
        for field, value in (("observed_at", "1e10000"),
                             ("spread_bps", "1e10000"),
                             ("quote_volume_24h", "1e10000"),
                             ("bid_depth_quote", "1e-10000")):
            with self.subTest(field=field, value=value):
                with self.assertRaises(CandidateValidationError):
                    screen_candidate(self.candidate(**{field: value}),
                                     {"DOGE_USDT"}, 1000)


if __name__ == "__main__":
    unittest.main()
