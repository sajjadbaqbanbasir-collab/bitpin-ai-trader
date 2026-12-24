import unittest
from bitpin.backtest import Panel
from bitpin.execution_stress import ExecutionStressError, run_execution_stress_suite
from bitpin.market_stress import MarketStressError, apply_market_stress

class ConstantStrategy:
    def weights(self, panel):
        return {"BTC_USDT": [1.0] * len(panel)}

def make_panel(size=24):
    close = [100.0 + i * 0.2 for i in range(size)]
    return Panel([1000 + i * 86400 for i in range(size)], {"BTC_USDT": {
        "open": list(close), "high": [v + 0.5 for v in close],
        "low": [v - 0.5 for v in close], "close": list(close),
        "volume": [10000.0] * size}}, "1D")

class ExecutionStressTests(unittest.TestCase):
    def test_runs_baseline_and_adverse_scenarios(self):
        result = run_execution_stress_suite(
            make_panel(), lambda train, fold: ConstantStrategy(),
            [{"name": "baseline"}, {"name": "high_cost", "fee": 0.02, "slippage": 0.02},
             {"name": "low_liquidity", "max_volume_participation": 0.0000001},
             {"name": "delayed", "latency_bars": 2}],
            train_size=8, test_size=4, fee=0, slippage=0,
            impact_coefficient=0, max_volume_participation=1, rebalance_threshold=0)
        self.assertEqual(result["scenario_count"], 4)
        self.assertIs(result["order_authorized"], False)
        by_name = {x["name"]: x for x in result["scenarios"]}
        self.assertLess(by_name["high_cost"]["mean_strategy_fold_return"],
                        by_name["baseline"]["mean_strategy_fold_return"])
        self.assertLess(by_name["low_liquidity"]["mean_strategy_fold_return"],
                        by_name["baseline"]["mean_strategy_fold_return"])
        self.assertEqual(by_name["delayed"]["overrides"]["latency_bars"], 2)

    def test_rejects_empty_unknown_duplicate_and_nonfinite(self):
        with self.assertRaises(ExecutionStressError):
            run_execution_stress_suite(make_panel(), lambda t, f: ConstantStrategy(), [])
        with self.assertRaises(ExecutionStressError):
            run_execution_stress_suite(make_panel(), lambda t, f: ConstantStrategy(),
                [{"name": "bad", "market_order": True}], train_size=8, test_size=4)
        with self.assertRaises(ExecutionStressError):
            run_execution_stress_suite(make_panel(), lambda t, f: ConstantStrategy(),
                [{"name": "same"}, {"name": "same"}], train_size=8, test_size=4)
        with self.assertRaises(ValueError):
            run_execution_stress_suite(make_panel(), lambda t, f: ConstantStrategy(),
                [{"name": "badfee", "fee": float("nan")}], train_size=8, test_size=4)

class MarketStressTests(unittest.TestCase):
    def test_price_gap_is_persistent_and_source_is_immutable(self):
        panel = make_panel()
        stressed, meta = apply_market_stress(panel, {"type": "price_gap",
            "start_index": 10, "multiplier": 0.7})
        self.assertAlmostEqual(stressed["BTC_USDT"]["close"][10], panel["BTC_USDT"]["close"][10] * 0.7)
        self.assertAlmostEqual(stressed["BTC_USDT"]["close"][11], panel["BTC_USDT"]["close"][11] * 0.7)
        self.assertEqual(panel["BTC_USDT"]["close"][10], 102.0)
        self.assertEqual(meta["repricing"], "persistent_within_window")

    def test_flash_crash_is_one_bar(self):
        panel = make_panel()
        stressed, meta = apply_market_stress(panel, {"type": "flash_crash",
            "start_index": 10, "drop_fraction": 0.4})
        self.assertAlmostEqual(stressed["BTC_USDT"]["close"][10], panel["BTC_USDT"]["close"][10] * 0.6)
        self.assertEqual(stressed["BTC_USDT"]["close"][11], panel["BTC_USDT"]["close"][11])
        self.assertEqual(meta["end_index_exclusive"], 11)

    def test_halt_and_feed_outage_freeze_marks_and_zero_volume(self):
        panel = make_panel()
        for kind in ("market_halt", "stale_feed"):
            stressed, meta = apply_market_stress(panel, {"type": kind,
                "start_index": 10, "duration_bars": 3})
            self.assertEqual(stressed["BTC_USDT"]["close"][10:13],
                             [panel["BTC_USDT"]["close"][9]] * 3)
            self.assertEqual(stressed["BTC_USDT"]["volume"][10:13], [0.0] * 3)
            self.assertEqual(meta["tradable_volume"], 0.0)

    def test_rejects_invalid_definitions(self):
        panel = make_panel()
        invalid = [
            {"type": "unknown", "start_index": 4},
            {"type": "price_gap", "start_index": 4, "multiplier": 0},
            {"type": "flash_crash", "start_index": 4, "drop_fraction": 1},
            {"type": "market_halt", "start_index": 4, "duration_bars": 0},
            {"type": "stale_feed", "start_index": 4, "duration_bars": 2, "extra": 1},
            {"type": "price_gap", "start_index": True, "multiplier": 0.5}]
        for item in invalid:
            with self.subTest(item=item):
                with self.assertRaises(MarketStressError):
                    apply_market_stress(panel, item)

    def test_market_shocks_integrate_with_walk_forward(self):
        result = run_execution_stress_suite(make_panel(), lambda t, f: ConstantStrategy(),
            [{"name": "gap", "market_stress": {"type": "price_gap",
              "start_index": 12, "multiplier": 0.6}},
             {"name": "crash", "market_stress": {"type": "flash_crash",
              "start_index": 12, "drop_fraction": 0.5}},
             {"name": "halt", "market_stress": {"type": "market_halt",
              "start_index": 12, "duration_bars": 2}},
             {"name": "outage", "market_stress": {"type": "stale_feed",
              "start_index": 12, "duration_bars": 2}}],
            train_size=8, test_size=4, fee=0, slippage=0,
            impact_coefficient=0, max_volume_participation=1, rebalance_threshold=0)
        self.assertEqual(result["scenario_count"], 4)
        self.assertIs(result["order_authorized"], False)
        for item in result["scenarios"]:
            self.assertTrue(item["market_stress_applied"])
            self.assertIsNotNone(item["market_stress"])
            self.assertGreaterEqual(item["fold_count"], 1)

    def test_invalid_market_stress_fails_closed(self):
        with self.assertRaises(ExecutionStressError):
            run_execution_stress_suite(make_panel(), lambda t, f: ConstantStrategy(),
                [{"name": "bad", "market_stress": {"type": "flash_crash",
                  "start_index": 8, "drop_fraction": 2}}], train_size=8, test_size=4)

if __name__ == "__main__":
    unittest.main()
