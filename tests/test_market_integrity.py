import unittest
from decimal import Decimal

from bitpin.market_integrity import analyze_market_integrity


def trade(i, side="buy", price="10", amount="1", stamp=990, ident=None):
    return {"id": ident or str(i), "price": price, "base_amount": amount,
            "quote_amount": str(Decimal(price) * Decimal(amount)),
            "side": side, "time": stamp}


class MarketIntegrityTests(unittest.TestCase):
    def test_balanced_recent_prints_are_observation_only(self):
        rows = [trade(0, "buy", price="10", stamp=990),
                trade(1, "sell", price="10", stamp=991),
                trade(2, "buy", price="10.01", stamp=992),
                trade(3, "sell", price="10.01", stamp=993),
                trade(4, "buy", price="10.02", stamp=994),
                trade(5, "sell", price="10.02", stamp=995)]
        result = analyze_market_integrity(rows, [["9.9", "10"], ["9.8", "10"]],
                                          [["10.1", "10"], ["10.2", "10"]], 1000)
        self.assertEqual(result["status"], "observation_only")
        self.assertEqual(result["max_age_seconds"], 300)
        self.assertEqual(result["trade_count"], 6)
        self.assertEqual(result["sampled_quote_turnover"], Decimal("60.06"))
        self.assertEqual(result["sample_window_seconds"], 5)
        self.assertEqual(result["sample_coverage_status"], "bounded_recent_sample")
        self.assertFalse(result["sample_is_complete_24h_window"])
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["execution_mode"], "paper_only")

    def test_extreme_one_sided_flow_requires_review_not_manipulation_verdict(self):
        rows = [trade(i, "buy", stamp=990 + i) for i in range(6)]
        result = analyze_market_integrity(rows, [], [], 1000)
        self.assertEqual(result["status"], "review_required")
        self.assertIn("extreme_buy_sell_imbalance", result["flags"])
        self.assertTrue(any("not proof" in x for x in result["limitations"]))

    def test_repeated_identical_prints_are_only_a_heuristic(self):
        rows = [trade(i, "sell", price="2", amount="5", stamp=990 + i) for i in range(4)]
        rows += [trade(9, "buy", price="2.1", amount="1", stamp=999)]
        result = analyze_market_integrity(rows, [], [], 1000)
        self.assertIn("repeated_identical_print_pattern", result["flags"])

    def test_stale_future_and_invalid_prints_are_not_counted(self):
        rows = [trade(1, stamp=900), trade(2, stamp=1008),
                {"price": "NaN", "base_amount": "1", "side": "buy", "time": 999}]
        result = analyze_market_integrity(rows, [], [], 1000, max_age_seconds=50)
        self.assertEqual(result["trade_count"], 0)
        self.assertEqual(result["stale_trade_count"], 1)
        self.assertEqual(result["future_trade_count"], 1)
        self.assertEqual(result["invalid_trade_count"], 1)
        self.assertEqual(result["status"], "insufficient_recent_trade_data")
        self.assertEqual(result["sample_coverage_status"], "insufficient_sample")
        self.assertFalse(result["sample_is_complete_24h_window"])

    def test_duplicate_ids_and_top_level_concentration_flag(self):
        rows = [trade(i, "buy" if i < 3 else "sell", stamp=990 + i,
                      ident="same" if i in (0, 1) else str(i)) for i in range(6)]
        result = analyze_market_integrity(rows, [["10", "90"], ["9", "1"]],
                                          [["11", "1"], ["12", "10"]], 1000)
        self.assertEqual(result["duplicate_id_groups"], 1)
        self.assertIn("duplicate_trade_ids", result["flags"])
        self.assertIn("bid_depth_concentrated_at_top_level", result["flags"])

    def test_non_finite_and_oversized_epoch_values_fail_closed(self):
        for invalid_clock in (Decimal("1e10000"), Decimal("-1e10000"),
                              float("nan"), float("inf"), float("-inf")):
            with self.subTest(now_ts=invalid_clock):
                with self.assertRaises(ValueError):
                    analyze_market_integrity([], [], [], invalid_clock)
        rows = [trade(1, stamp=Decimal("1e10000"))]
        result = analyze_market_integrity(rows, [], [], 1000)
        self.assertEqual(result["trade_count"], 0)
        self.assertEqual(result["invalid_trade_count"], 1)

    def test_bounds_and_invalid_clock(self):
        with self.assertRaises(ValueError):
            analyze_market_integrity([], [], [], 0)
        with self.assertRaises(ValueError):
            analyze_market_integrity([], [], [], 1000, max_trades=2001)
        for invalid_age in (float("nan"), float("inf"), float("-inf"), 0, -1, True):
            with self.subTest(max_age_seconds=invalid_age):
                with self.assertRaises(ValueError):
                    analyze_market_integrity([], [], [], 1000, max_age_seconds=invalid_age)
        result = analyze_market_integrity([trade(i) for i in range(10)], [], [], 1000, max_trades=5)
        self.assertEqual(result["raw_trade_count"], 5)

    def test_trade_input_is_capped_without_copying_unbounded_tail(self):
        class GuardedList(list):
            def __getitem__(self, key):
                if isinstance(key, slice) and key.stop is None:
                    raise AssertionError("unbounded slice requested")
                return super().__getitem__(key)

        rows = GuardedList([trade(i, stamp=999) for i in range(6000)])
        result = analyze_market_integrity(rows, [], [], 1000, max_trades=25)
        self.assertEqual(result["raw_trade_count"], 25)
        self.assertEqual(result["trade_count"], 25)

    def test_streaming_trade_iterables_are_consumed_only_to_the_bound(self):
        consumed = []

        def rows():
            for i in range(1000):
                consumed.append(i)
                yield trade(i, stamp=999)

        result = analyze_market_integrity(rows(), [], [], 1000, max_trades=7)
        self.assertEqual(result["raw_trade_count"], 7)
        self.assertEqual(result["trade_count"], 7)
        self.assertEqual(consumed, list(range(7)))

    def test_order_book_levels_are_capped_for_direct_callers(self):
        bids = [["10", "1"] for _ in range(5000)]
        bids.append(["1000000", "1000000"])
        result = analyze_market_integrity([], bids, [], 1000)
        self.assertEqual(result["bid_depth_quote"], Decimal("50000"))

    def test_out_of_range_market_values_are_rejected_without_decimal_overflow(self):
        rows = [trade(1, price="1e10000", amount="1", stamp=999),
                trade(2, price="10", amount="1e10000", stamp=999),
                trade(3, price="1e200", amount="1e200", stamp=999)]
        result = analyze_market_integrity(rows, [["1e10000", "1"], ["10", "2"]],
                                          [["11", "1"]], 1000)
        self.assertEqual(result["trade_count"], 0)
        self.assertEqual(result["invalid_trade_count"], 3)
        self.assertEqual(result["status"], "insufficient_recent_trade_data")
        self.assertEqual(result["bid_depth_quote"], Decimal("20"))


if __name__ == "__main__":
    unittest.main()
