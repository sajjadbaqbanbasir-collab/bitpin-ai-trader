import unittest

from bitpin.backtest import Panel
from bitpin.data import Bar
from bitpin.execution_backtest import simulate_execution_model


def make_panel(opens, closes, volumes, symbol="DOGE_USDT"):
    bars = [Bar(i * 60, opens[i], max(opens[i], closes[i]),
                min(opens[i], closes[i]), closes[i], volumes[i])
            for i in range(len(opens))]
    return Panel.from_bars({symbol: bars}, "1")


class ExecutionBacktestTests(unittest.TestCase):
    def test_signal_executes_after_close_and_latency(self):
        panel = make_panel([10, 10, 10, 10], [10, 10, 10, 10], [100] * 4)
        weights = {"DOGE_USDT": [1, 1, 1, 1]}
        immediate = simulate_execution_model(
            panel, weights, fee=0, slippage=0, impact_coefficient=0,
            max_volume_participation=1, rebalance_threshold=0)
        delayed = simulate_execution_model(
            panel, weights, fee=0, slippage=0, impact_coefficient=0,
            max_volume_participation=1, latency_bars=1, rebalance_threshold=0)
        self.assertEqual(immediate["trades"][0]["ts"], 60)
        self.assertEqual(delayed["trades"][0]["ts"], 120)
        self.assertEqual(delayed["trades"][0]["signal_ts"], 0)

    def test_volume_cap_produces_partial_fill_and_retries(self):
        panel = make_panel([10] * 4, [10] * 4, [0.01] * 4)
        result = simulate_execution_model(
            panel, {"DOGE_USDT": [1] * 4}, fee=0, slippage=0,
            impact_coefficient=0, max_volume_participation=0.1,
            rebalance_threshold=0)
        self.assertGreaterEqual(len(result["trades"]), 2)
        self.assertTrue(result["trades"][0]["partial"])
        self.assertAlmostEqual(result["trades"][0]["filled_base"], 0.001)
        self.assertTrue(all(t["filled_base"] <= t["bar_volume"] * 0.1 + 1e-12
                            for t in result["trades"]))

    def test_fees_and_adverse_slippage_reduce_equity(self):
        panel = make_panel([10, 10, 10], [10, 10, 10], [1000] * 3)
        weights = {"DOGE_USDT": [1, 1, 1]}
        free = simulate_execution_model(
            panel, weights, fee=0, slippage=0, impact_coefficient=0,
            max_volume_participation=1, rebalance_threshold=0)
        costly = simulate_execution_model(
            panel, weights, fee=0.01, slippage=0.01, impact_coefficient=0,
            max_volume_participation=1, rebalance_threshold=0)
        self.assertLess(costly["equity"][-1], free["equity"][-1])
        self.assertGreater(costly["fees"], 0)

    def test_rejects_invalid_cost_and_latency_inputs(self):
        panel = make_panel([10, 10], [10, 10], [100, 100])
        weights = {"DOGE_USDT": [1, 1]}
        with self.assertRaises(ValueError):
            simulate_execution_model(panel, weights, fee=float("nan"))
        with self.assertRaises(ValueError):
            simulate_execution_model(panel, weights, latency_bars=-1)
        with self.assertRaises(ValueError):
            simulate_execution_model(panel, weights, max_volume_participation=1.1)

    def test_multi_symbol_targets_recompute_after_fees_and_slippage(self):
        bars_a = [Bar(i * 60, 10, 10, 10, 10, 1000) for i in range(2)]
        bars_b = [Bar(i * 60, 10, 10, 10, 10, 1000) for i in range(2)]
        panel = Panel.from_bars({"AAA_USDT": bars_a, "BBB_USDT": bars_b}, "1")
        result = simulate_execution_model(
            panel, {"AAA_USDT": [0.5] * 2, "BBB_USDT": [0.5] * 2},
            fee=0.01, slippage=0.01, impact_coefficient=0,
            max_volume_participation=1, rebalance_threshold=0)
        buys = [trade for trade in result["trades"] if trade["side"] == "buy"]
        self.assertEqual(len(buys), 2)
        # The second target is sized against equity after the first costly fill,
        # not against the stale pre-trade equity snapshot.
        self.assertLess(buys[1]["requested_base"], buys[0]["requested_base"])

    def test_zero_volume_never_fills(self):
        panel = make_panel([10, 10, 10], [10, 10, 10], [0, 0, 0])
        result = simulate_execution_model(
            panel, {"DOGE_USDT": [1, 1, 1]}, fee=0, slippage=0,
            max_volume_participation=1, rebalance_threshold=0)
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["equity"], [1.0, 1.0, 1.0])


if __name__ == "__main__":
    unittest.main()
