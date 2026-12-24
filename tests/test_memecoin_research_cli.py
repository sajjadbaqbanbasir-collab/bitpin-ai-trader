import os
import sys
import unittest
from decimal import Decimal
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.memecoin_research import build_report, _PublicMarketClient, MEMECOIN_BASES


class PublicOnlyClient:
    def __init__(self):
        self.calls = []
    def markets(self):
        self.calls.append("markets")
        return [{"symbol": "DOGE_USDT", "tradable": True},
                {"symbol": "BTC_IRT", "tradable": True}]
    def tickers(self):
        self.calls.append("tickers")
        return [{"symbol": "DOGE_USDT", "quote_volume_24h": "250000"}]
    def orderbook(self, symbol):
        self.calls.append(("orderbook", symbol))
        return {"bids": [["0.1", "1000"]], "asks": [["0.101", "1000"]]}
    def matches(self, symbol):
        self.calls.append(("matches", symbol))
        return []


class QuietRSS:
    def research(self, now=None):
        from types import SimpleNamespace
        return SimpleNamespace(
            ok=True, degraded=True, status="headlines_only", mode="rss_only",
            fetched_at=now,
            items=({"headline": "Markets trade steadily", "published_at": now - 1},)
        )


class MemecoinResearchCLITests(unittest.TestCase):
    def test_public_facade_exposes_no_order_or_account_methods(self):
        class Underlying:
            has_credentials = False
            def markets(self): return []
            def tickers(self): return []
            def orderbook(self, symbol): return {}
            def matches(self, symbol): return []
            def place_order(self, *args, **kwargs):
                raise AssertionError("order method must not be exposed")

        facade = _PublicMarketClient(Underlying())
        self.assertEqual(facade.markets(), [])
        self.assertEqual(facade.tickers(), [])
        self.assertFalse(hasattr(facade, "place_order"))
        self.assertFalse(hasattr(facade, "wallets"))
        self.assertFalse(hasattr(facade, "authenticate"))

    def test_public_facade_rejects_credentialed_client(self):
        class Credentialed:
            has_credentials = True
        with self.assertRaises(ValueError):
            _PublicMarketClient(Credentialed())

    def test_build_report_uses_public_market_methods_only_and_never_authorizes_orders(self):
        client = PublicOnlyClient()
        report = build_report(client, QuietRSS(), now=1000)
        self.assertEqual(report.scanned_symbols, ("DOGE_USDT",))
        self.assertEqual(report.execution_mode, "paper_only")
        self.assertFalse(report.order_authorized)
        self.assertTrue(all(call in ("markets", "tickers") or
                            call[0] in ("orderbook", "matches")
                            for call in client.calls))

    def test_default_candidate_universe_is_curated_meme_assets(self):
        self.assertIn("DOGE", MEMECOIN_BASES)
        self.assertIn("PEPE", MEMECOIN_BASES)
        self.assertNotIn("BTC", MEMECOIN_BASES)

    def test_unknown_contract_risk_stays_blocked_in_read_only_report(self):
        report = build_report(PublicOnlyClient(), QuietRSS(), now=1000)
        row = report.candidates[0]
        self.assertEqual(row["contract_risk_status"], "unknown")
        self.assertFalse(row["screening"].eligible_for_paper)
        self.assertFalse(row["screening"].order_authorized)


if __name__ == "__main__":
    unittest.main()
