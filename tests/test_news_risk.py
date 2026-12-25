import unittest

from bitpin.memecoin_policy import screen_candidate
from bitpin.news_risk import (
    NewsRiskValidationError, apply_news_risk, evaluate_news_risk,
)


class NewsRiskTests(unittest.TestCase):
    def candidate(self):
        return screen_candidate({
            "symbol": "DOGE_USDT", "observed_at": 990, "spread_bps": 20,
            "quote_volume_24h": 100000, "bid_depth_quote": 10000,
            "ask_depth_quote": 10000, "contract_risk_status": "clear",
        }, {"DOGE_USDT"}, 1000)

    def test_recent_high_impact_news_blocks_paper_eligibility(self):
        risk = evaluate_news_risk([
            {"headline": "Major exchange hacked; withdrawals suspended",
             "published_at": 995}
        ], 1000)
        result = apply_news_risk(self.candidate(), risk)
        self.assertEqual(risk.status, "high")
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("high_impact_news_risk", result.reasons)
        self.assertFalse(result.order_authorized)

    def test_old_and_future_headlines_are_not_treated_as_current(self):
        risk = evaluate_news_risk([
            {"headline": "Exchange hacked", "published_at": 1},
            {"headline": "Exchange hacked", "published_at": 1001},
        ], 1000, max_age_seconds=100)
        self.assertEqual(risk.status, "low")
        self.assertEqual(risk.stale_items, 2)

    def test_unrelated_government_cyberattack_does_not_flag_crypto_protocol_risk(self):
        risk = evaluate_news_risk([
            {"headline": "حمله سایبری احتمالی به وزارت کشور فرانسه",
             "published_at": 999}
        ], 1000)
        self.assertEqual(risk.status, "low")
        self.assertEqual(risk.matched_categories, ())

    def test_crypto_context_cyberattack_still_flags_protocol_risk(self):
        risk = evaluate_news_risk([
            {"headline": "هک قرارداد هوشمند پروتکل رمزارزی",
             "published_at": 999}
        ], 1000)
        self.assertEqual(risk.status, "high")
        self.assertIn("protocol_or_security_incident", risk.matched_categories)

    def test_unrelated_headline_does_not_block_paper(self):
        risk = evaluate_news_risk([
            {"headline": "New developer conference announced", "published_at": 999}
        ], 1000)
        result = apply_news_risk(self.candidate(), risk)
        self.assertEqual(risk.status, "low")
        self.assertTrue(result.eligible_for_paper)
        self.assertFalse(result.order_authorized)

    def test_malformed_news_fails_closed_by_validation(self):
        with self.assertRaises(NewsRiskValidationError):
            evaluate_news_risk([{"headline": "Exchange hacked"}], 1000)

    def test_non_finite_news_timestamps_are_rejected(self):
        for invalid in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(now_ts=invalid):
                with self.assertRaises(NewsRiskValidationError):
                    evaluate_news_risk([], invalid)
            with self.subTest(published_at=invalid):
                with self.assertRaises(NewsRiskValidationError):
                    evaluate_news_risk([{"headline": "Exchange hacked", "published_at": invalid}], 1000)




    def test_existing_newsbrief_contract_is_adapted_and_high_impact_blocks(self):
        from types import SimpleNamespace
        from bitpin.news_risk import evaluate_news_brief, screen_candidate_with_news
        brief = SimpleNamespace(
            ok=True, stale=False, degraded=False, fetched_at=1798070400,
            items=[{"headline": "Major exchange hacked; withdrawals suspended",
                    "time_hint": "2026-12-24"}],
        )
        risk = evaluate_news_brief(brief, 1798070400)
        self.assertEqual(risk.status, "high")
        result = screen_candidate_with_news({
            "symbol": "DOGE_USDT", "observed_at": 990, "spread_bps": 20,
            "quote_volume_24h": 100000, "bid_depth_quote": 10000,
            "ask_depth_quote": 10000, "contract_risk_status": "clear",
        }, {"DOGE_USDT"}, 1798070400, brief)
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("high_impact_news_risk", result.reasons)

    def test_missing_or_stale_news_brief_fails_closed(self):
        from types import SimpleNamespace
        from bitpin.news_risk import evaluate_news_brief, screen_candidate_with_news
        self.assertEqual(evaluate_news_brief(None, 1798070400).risk_score, 100)
        stale = SimpleNamespace(ok=True, stale=True, degraded=False, fetched_at=1798070300,
                                items=[])
        self.assertEqual(evaluate_news_brief(stale, 1798070400).status, "severe")
        result = screen_candidate_with_news({
            "symbol": "DOGE_USDT", "observed_at": 990, "spread_bps": 20,
            "quote_volume_24h": 100000, "bid_depth_quote": 10000,
            "ask_depth_quote": 10000, "contract_risk_status": "clear",
        }, {"DOGE_USDT"}, 1798070400, stale)
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("high_impact_news_risk", result.reasons)


    def test_rss_only_low_risk_never_automatically_clears_candidate(self):
        from types import SimpleNamespace
        from bitpin.news_risk import screen_candidate_with_rss_only_news
        brief = SimpleNamespace(
            ok=True, degraded=True, status="headlines_only", mode="rss_only",
            fetched_at=1000,
            items=[{"headline": "Markets open with mixed trading",
                    "published_at": 995, "source": "Reuters"}],
        )
        result = screen_candidate_with_rss_only_news(
            {"symbol": "DOGE_USDT", "observed_at": 990, "spread_bps": 20,
             "quote_volume_24h": 100000, "bid_depth_quote": 10000,
             "ask_depth_quote": 10000, "contract_risk_status": "clear"},
            {"DOGE_USDT"}, 1000, brief)
        self.assertFalse(result.eligible_for_paper)
        self.assertEqual(result.status, "requires_manual_news_review")
        self.assertIn("rss_only_requires_manual_review", result.reasons)
        self.assertFalse(result.order_authorized)

    def test_rss_only_high_impact_headline_vetoes_candidate(self):
        from types import SimpleNamespace
        from bitpin.news_risk import screen_candidate_with_rss_only_news
        brief = SimpleNamespace(
            ok=True, degraded=True, status="headlines_only", mode="rss_only",
            fetched_at=1000,
            items=[{"headline": "Major exchange hacked; withdrawals suspended",
                    "published_at": 995}],
        )
        result = screen_candidate_with_rss_only_news(
            {"symbol": "DOGE_USDT", "observed_at": 990, "spread_bps": 20,
             "quote_volume_24h": 100000, "bid_depth_quote": 10000,
             "ask_depth_quote": 10000, "contract_risk_status": "clear"},
            {"DOGE_USDT"}, 1000, brief)
        self.assertFalse(result.eligible_for_paper)
        self.assertIn("high_impact_news_risk", result.reasons)

    def test_rss_only_unavailable_fails_closed(self):
        from bitpin.news_risk import evaluate_rss_only_brief
        risk = evaluate_rss_only_brief(None, 1000)
        self.assertEqual(risk.status, "severe")
        self.assertEqual(risk.risk_score, 100)


    def test_newsbrief_and_rss_adapters_reject_non_finite_timestamps(self):
        from types import SimpleNamespace
        from bitpin.news_risk import evaluate_news_brief, evaluate_rss_only_brief
        for invalid in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(adapter="newsbrief", now_ts=invalid):
                with self.assertRaises(NewsRiskValidationError):
                    evaluate_news_brief(None, invalid)
            with self.subTest(adapter="rss", now_ts=invalid):
                with self.assertRaises(NewsRiskValidationError):
                    evaluate_rss_only_brief(None, invalid)
            rss = SimpleNamespace(
                ok=True, degraded=True, status="headlines_only", mode="rss_only",
                fetched_at=invalid,
                items=[{"headline": "Routine market update", "published_at": 995}],
            )
            with self.subTest(adapter="rss", fetched_at=invalid):
                with self.assertRaises(NewsRiskValidationError):
                    evaluate_rss_only_brief(rss, 1000)


if __name__ == "__main__":
    unittest.main()
