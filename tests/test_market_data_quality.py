import unittest
from bitpin.market_data_quality import assess_market_events, MarketDataRecoveryGate


class MarketDataQualityTests(unittest.TestCase):
    def test_fresh_events_without_sequence_are_healthy_but_continuity_unknown(self):
        result = assess_market_events([
            {"source_timestamp": 100, "received_at": 101},
            {"source_timestamp": 102, "received_at": 103}], now=104)
        self.assertEqual(result["status"], "healthy")
        self.assertEqual(result["continuity"], "unknown")
        self.assertFalse(result["order_authorized"])

    def test_detects_stale_future_and_timestamp_regression(self):
        result = assess_market_events([
            {"source_timestamp": 80, "received_at": 101},
            {"source_timestamp": 105, "received_at": 100}], now=102,
            max_age_seconds=10, future_skew_seconds=1)
        self.assertIn("stale_source_timestamp:0", result["issues"])
        self.assertIn("future_source_timestamp:1", result["issues"])
        self.assertIn("regressed_received_at:1", result["issues"])
        self.assertEqual(result["status"], "degraded")

    def test_detects_duplicate_ids(self):
        result = assess_market_events([
            {"event_id": "e1", "trade_id": 7},
            {"event_id": "e1", "trade_id": 7}], now=10)
        self.assertIn("duplicate_event_id:1", result["issues"])
        self.assertIn("duplicate_trade_id:1", result["issues"])

    def test_sequence_gap_only_when_ids_are_present(self):
        good = assess_market_events([{"sequence_id": 4}, {"sequence_id": 5}], now=10)
        gap = assess_market_events([{"sequence_id": 4}, {"sequence_id": 7}], now=10)
        self.assertEqual(good["continuity"], "verified_consecutive")
        self.assertEqual(gap["continuity"], "broken")
        self.assertIn("sequence_gap:1", gap["issues"])

    def test_missing_sequence_id_prevents_inference_across_gap(self):
        result = assess_market_events([
            {"sequence_id": 4}, {}, {"sequence_id": 7}], now=10)
        self.assertEqual(result["continuity"], "unknown")
        self.assertNotIn("sequence_gap:2", result["issues"])

    def test_empty_events_unavailable(self):
        self.assertEqual(assess_market_events([], now=10)["status"], "unavailable")

    def test_recovery_requires_fresh_rest_snapshot_and_warmup(self):
        gate = MarketDataRecoveryGate(warmup_events=2)
        gate.on_disconnect()
        self.assertFalse(gate.on_rest_snapshot(fresh=False, valid=True))
        self.assertTrue(gate.on_rest_snapshot(fresh=True, valid=True))
        self.assertEqual(gate.on_stream_event("healthy", "unknown")["state"], "STREAM_WARMUP")
        state = gate.on_stream_event("healthy", "unknown")
        self.assertEqual(state["state"], "HEALTHY")
        self.assertFalse(state["order_authorized"])
        still_healthy = gate.on_stream_event("healthy", "unknown")
        self.assertEqual(still_healthy["state"], "HEALTHY")

    def test_bad_event_resets_recovery(self):
        gate = MarketDataRecoveryGate()
        gate.on_disconnect()
        gate.on_rest_snapshot(fresh=True, valid=True)
        state = gate.on_stream_event("degraded", "broken")
        self.assertEqual(state["state"], "RESYNC_REQUIRED")

    def test_invalid_values_rejected(self):
        with self.assertRaises(ValueError):
            assess_market_events([{"received_at": float("nan")}], now=10)
        with self.assertRaises(ValueError):
            assess_market_events([{"sequence_id": True}], now=10)


if __name__ == "__main__":
    unittest.main()
