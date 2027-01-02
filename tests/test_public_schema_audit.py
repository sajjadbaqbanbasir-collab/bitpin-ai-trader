import unittest
from unittest.mock import patch

from scripts import bitpin_public_schema_audit as audit


class CandleResolutionAuditTests(unittest.TestCase):
    def test_reports_requested_and_returned_resolution_and_cadence(self):
        payload = [
            {"ts": 999880, "time": 999940000, "resolution": "1m",
             "open": 1, "high": 2, "low": 1, "close": 2, "volume": 3},
            {"ts": 999940, "time": 1000000000, "resolution": "1m",
             "open": 2, "high": 3, "low": 2, "close": 3, "volume": 4},
        ]
        with patch.object(audit, "get_json", return_value=payload) as get_json:
            result = audit.candle_resolution_report("DOGE_USDT", "1m", 1000000, limit=2)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["requested_resolution"], "1m")
        self.assertEqual(result["returned_resolution_counts"], {"1m": 2})
        self.assertEqual(result["median_observed_interval_seconds"], 60)
        self.assertEqual(result["median_cadence_ratio"], 1)
        self.assertEqual(result["gap_count_over_1_5x"], 0)
        self.assertEqual(get_json.call_args.args[0], "/api/v1/mkt/candles/")
        self.assertEqual(get_json.call_args.args[1]["res"], "1m")

    def test_missing_resolution_is_reported_not_assumed(self):
        payload = [{"ts": 999940, "open": 1, "high": 2, "low": 1,
                    "close": 2, "volume": 3}]
        with patch.object(audit, "get_json", return_value=payload):
            result = audit.candle_resolution_report("DOGE_USDT", "1m", 1000000, limit=1)
        self.assertEqual(result["returned_resolution_counts"], {"missing": 1})
        self.assertIsNone(result["median_observed_interval_seconds"])



class CandidateMetadataAuditTests(unittest.TestCase):
    def test_currency_rows_match_candidate_code_without_emitting_raw_values(self):
        payload = [
            {"currency": "DOGE", "name": "Dogecoin", "tradable": True, "precision": "8"},
            {"currency": "BTC", "name": "Bitcoin", "tradable": True},
        ]
        result = audit.endpoint_report(
            "/api/v1/mkt/currencies/", candidate_fields=("currency",),
            safe_fields=("currency", "name", "tradable"), payload=payload
        )
        self.assertEqual(len(result["candidate_items"]), 1)
        self.assertEqual(result["candidate_items"][0]["candidate_bases"], ["DOGE"])
        self.assertIn("currency", result["candidate_items"][0]["keys"])
        self.assertEqual(
            result["candidate_items"][0]["public_metadata"],
            {"currency": "DOGE", "name": "Dogecoin", "tradable": True},
        )
        self.assertNotIn("precision", result["candidate_items"][0]["public_metadata"])

    def test_network_rows_match_code_and_emit_only_safe_fields(self):
        payload = [
            {"code": "DOGE", "title": "Dogecoin network", "can_deposit": True,
             "can_withdraw": True, "address_pattern": "private-pattern"},
            {"code": "BTC", "title": "Bitcoin network", "can_deposit": True,
             "can_withdraw": True, "address_pattern": "private-pattern"},
        ]
        result = audit.endpoint_report(
            "/api/v1/mkt/networks/", candidate_fields=("code",),
            safe_fields=("code", "title", "can_deposit", "can_withdraw"), payload=payload
        )
        self.assertEqual(len(result["candidate_items"]), 1)
        self.assertEqual(result["candidate_items"][0]["candidate_bases"], ["DOGE"])
        self.assertEqual(
            result["candidate_items"][0]["public_metadata"],
            {"code": "DOGE", "title": "Dogecoin network", "can_deposit": True,
             "can_withdraw": True},
        )
        self.assertNotIn("address_pattern", result["candidate_items"][0]["public_metadata"])


    def test_market_rows_match_base_asset_and_emit_market_status(self):
        payload = [
            {"base": "DOGE", "quote": "USDT", "symbol": "DOGE_USDT",
             "tradable": True, "suspended": False, "fee": "unneeded"},
            {"base": "BTC", "quote": "USDT", "symbol": "BTC_USDT",
             "tradable": True, "suspended": False},
        ]
        result = audit.endpoint_report(
            "/api/v1/mkt/markets/", candidate_fields=("base",),
            safe_fields=("base", "quote", "symbol", "tradable", "suspended"),
            payload=payload
        )
        self.assertEqual(len(result["candidate_items"]), 1)
        self.assertEqual(
            result["candidate_items"][0]["public_metadata"],
            {"base": "DOGE", "quote": "USDT", "symbol": "DOGE_USDT",
             "tradable": True, "suspended": False},
        )
        self.assertNotIn("fee", result["candidate_items"][0]["public_metadata"])

if __name__ == "__main__":
    unittest.main()
