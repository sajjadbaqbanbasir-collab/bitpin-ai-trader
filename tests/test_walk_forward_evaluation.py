import unittest

from bitpin.backtest import Panel
from bitpin.walk_forward_evaluation import (
    WalkForwardEvaluationError, evaluate_walk_forward,
)


class ConstantStrategy:
    def __init__(self, value=0.5):
        self.value = value

    def weights(self, panel):
        return {"BTC_USDT": [self.value] * len(panel)}


class FutureLeakingStrategy:
    def weights(self, panel):
        # The target at every historical index changes when future rows are added.
        value = 0.8 if len(panel) >= 10 else 0.2
        return {"BTC_USDT": [value] * len(panel)}


def make_panel(size=30):
    ts = [1000 + i * 86400 for i in range(size)]
    close = [100.0 + i for i in range(size)]
    return Panel(ts, {
        "BTC_USDT": {
            "open": [x + 0.1 for x in close],
            "high": [x + 1.0 for x in close],
            "low": [x - 1.0 for x in close],
            "close": close,
            "volume": [1000.0] * size,
        }
    }, "1D")


class WalkForwardEvaluationTests(unittest.TestCase):
    def test_runs_oos_folds_and_equal_weight_benchmark(self):
        seen_training_lengths = []

        def fitter(train_panel, fold):
            seen_training_lengths.append(len(train_panel))
            self.assertLessEqual(train_panel.ts[-1], fold["train_end_ts"])
            self.assertNotIn("test_start_ts", fold)
            self.assertNotIn("test_end_ts", fold)
            self.assertNotIn("test_indices", fold)
            return ConstantStrategy(0.5)

        result = evaluate_walk_forward(
            make_panel(), fitter, train_size=10, test_size=4)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["fold_count"], 5)
        self.assertEqual(seen_training_lengths[0], 10)
        self.assertEqual(result["execution_mode"], "historical_simulation_only")
        self.assertIs(result["order_authorized"], False)
        for fold in result["folds"]:
            self.assertIn("strategy", fold)
            self.assertIn("buy_and_hold", fold)
            self.assertEqual(fold["benchmark_execution_model"]["type"], "equal_weight_buy_and_hold")
            self.assertEqual(fold["benchmark_execution_model"]["volume_caps"], "not_modelled")
            self.assertGreater(fold["causality_checks"], 0)

    def test_fitter_receives_only_selected_training_rows(self):
        def fitter(train_panel, fold):
            self.assertEqual(list(train_panel.ts),
                             [1000 + i * 86400 for i in fold["train_indices"]])
            return ConstantStrategy()
        evaluate_walk_forward(
            make_panel(), fitter, train_size=8, test_size=3,
            purge_bars=2, embargo_bars=1)

    def test_detects_non_prefix_invariant_test_weights(self):
        with self.assertRaises(WalkForwardEvaluationError):
            evaluate_walk_forward(
                make_panel(20), lambda train, fold: FutureLeakingStrategy(),
                train_size=8, test_size=4)

    def test_rejects_missing_strategy(self):
        with self.assertRaises(WalkForwardEvaluationError):
            evaluate_walk_forward(
                make_panel(), lambda train, fold: None,
                train_size=10, test_size=4)

    def test_rejects_test_size_below_two(self):
        with self.assertRaises(WalkForwardEvaluationError):
            evaluate_walk_forward(
                make_panel(), lambda train, fold: ConstantStrategy(),
                train_size=10, test_size=1)

    def test_no_folds_from_insufficient_data(self):
        with self.assertRaises(Exception):
            evaluate_walk_forward(
                make_panel(8), lambda train, fold: ConstantStrategy(),
                train_size=6, test_size=3)


if __name__ == "__main__":
    unittest.main()
