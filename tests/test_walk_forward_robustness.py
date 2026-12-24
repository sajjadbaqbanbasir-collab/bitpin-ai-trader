import unittest

from bitpin.walk_forward_robustness import (
    WalkForwardRobustnessError, summarize_walk_forward_robustness,
)


def sample_report():
    return {
        "status": "completed",
        "execution_mode": "historical_simulation_only",
        "order_authorized": False,
        "folds": [
            {"fold": 1, "strategy": {"total_return": 0.10, "max_drawdown": 0.05},
             "buy_and_hold": {"total_return": 0.08, "max_drawdown": 0.06}},
            {"fold": 2, "strategy": {"total_return": -0.02, "max_drawdown": 0.12},
             "buy_and_hold": {"total_return": 0.01, "max_drawdown": 0.04}},
            {"fold": 3, "strategy": {"total_return": 0.04, "max_drawdown": 0.08},
             "buy_and_hold": {"total_return": 0.03, "max_drawdown": 0.07}},
        ],
    }


class WalkForwardRobustnessTests(unittest.TestCase):
    def test_summarizes_fold_dispersion_and_relative_performance(self):
        result = summarize_walk_forward_robustness(sample_report())
        self.assertEqual(result["fold_count"], 3)
        self.assertAlmostEqual(result["mean_fold_return"], 0.04)
        self.assertAlmostEqual(result["mean_excess_return"], 0.0133333333333)
        self.assertAlmostEqual(result["worst_fold_return"], -0.02)
        self.assertAlmostEqual(result["benchmark_win_fraction"], 2 / 3)
        self.assertAlmostEqual(result["max_strategy_fold_drawdown"], 0.12)
        self.assertEqual(result["aggregation"],
                         "descriptive_equal_weight_across_independent_folds_not_compounded")
        self.assertIs(result["order_authorized"], False)

    def test_rejects_non_completed_report(self):
        report = sample_report()
        report["status"] = "failed"
        with self.assertRaises(WalkForwardRobustnessError):
            summarize_walk_forward_robustness(report)

    def test_rejects_order_authorized_report(self):
        report = sample_report()
        report["order_authorized"] = True
        with self.assertRaises(WalkForwardRobustnessError):
            summarize_walk_forward_robustness(report)

    def test_rejects_missing_folds(self):
        report = sample_report()
        report["folds"] = []
        with self.assertRaises(WalkForwardRobustnessError):
            summarize_walk_forward_robustness(report)

    def test_rejects_non_finite_metric(self):
        report = sample_report()
        report["folds"][0]["strategy"]["total_return"] = float("nan")
        with self.assertRaises(WalkForwardRobustnessError):
            summarize_walk_forward_robustness(report)

    def test_rejects_invalid_drawdown(self):
        report = sample_report()
        report["folds"][0]["strategy"]["max_drawdown"] = 1.2
        with self.assertRaises(WalkForwardRobustnessError):
            summarize_walk_forward_robustness(report)


if __name__ == "__main__":
    unittest.main()
