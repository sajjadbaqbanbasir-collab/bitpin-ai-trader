import unittest

from bitpin.backtest import Panel
from bitpin.execution_stress import ExecutionStressError, run_execution_stress_suite


class ConstantStrategy:
    def weights(self, panel):
        return {"BTC_USDT": [1.0] * len(panel)}


def make_panel(size=24):
    close = [100.0 + i * 0.2 for i in range(size)]
    return Panel(
        [1000 + i * 86400 for i in range(size)],
        {"BTC_USDT": {
            "open": [value for value in close],
            "high": [value + 0.5 for value in close],
            "low": [value - 0.5 for value in close],
            "close": close,
            "volume": [10000.0] * size,
        }},
        "1D",
    )


class ExecutionStressTests(unittest.TestCase):
    def test_runs_baseline_and_adverse_scenarios(self):
        result = run_execution_stress_suite(
            make_panel(), lambda train, fold: ConstantStrategy(),
            [
                {"name": "baseline"},
                {"name": "high_cost", "fee": 0.02, "slippage": 0.02},
                {"name": "low_liquidity", "max_volume_participation": 0.0000001},
                {"name": "delayed", "latency_bars": 2},
            ],
            train_size=8, test_size=4, fee=0, slippage=0,
            impact_coefficient=0, max_volume_participation=1,
            rebalance_threshold=0,
        )
        self.assertEqual(result["scenario_count"], 4)
        self.assertEqual(result["status"], "completed_descriptive_stress_suite")
        self.assertIs(result["order_authorized"], False)
        by_name = {item["name"]: item for item in result["scenarios"]}
        self.assertLess(
            by_name["high_cost"]["mean_strategy_fold_return"],
            by_name["baseline"]["mean_strategy_fold_return"],
        )
        self.assertGreaterEqual(by_name["low_liquidity"]["fold_count"], 1)
        self.assertLess(
            by_name["low_liquidity"]["mean_strategy_fold_return"],
            by_name["baseline"]["mean_strategy_fold_return"],
        )
        self.assertEqual(by_name["delayed"]["overrides"]["latency_bars"], 2)

    def test_rejects_empty_or_invalid_scenarios(self):
        with self.assertRaises(ExecutionStressError):
            run_execution_stress_suite(make_panel(), lambda t, f: ConstantStrategy(), [])
        with self.assertRaises(ExecutionStressError):
            run_execution_stress_suite(
                make_panel(), lambda t, f: ConstantStrategy(),
                [{"name": "bad", "market_order": True}],
                train_size=8, test_size=4)
        with self.assertRaises(ExecutionStressError):
            run_execution_stress_suite(
                make_panel(), lambda t, f: ConstantStrategy(),
                [{"name": "same"}, {"name": "same"}],
                train_size=8, test_size=4)

    def test_invalid_execution_override_fails_closed(self):
        with self.assertRaises(ValueError):
            run_execution_stress_suite(
                make_panel(), lambda t, f: ConstantStrategy(),
                [{"name": "invalid_fee", "fee": float("nan")}],
                train_size=8, test_size=4)


if __name__ == "__main__":
    unittest.main()