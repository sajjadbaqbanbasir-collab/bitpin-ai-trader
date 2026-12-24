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


if __name__ == "__main__":
    unittest.main()
