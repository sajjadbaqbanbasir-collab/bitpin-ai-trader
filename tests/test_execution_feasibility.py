"""Behavior and isolation tests for the paper-only execution feasibility model."""
import ast
import os
import subprocess
import sys
import unittest
from decimal import Decimal

from bitpin import execution_feasibility as feasibility
from bitpin.execution_feasibility import (
    DEFAULT_TAKER_FEE_RATE, MODEL_VERSION, not_simulated_feasibility,
    parse_notional, simulate_round_trip,
)
from bitpin.markets import DEFAULT_TAKER_FEE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE_PATH = os.path.join(ROOT, "bitpin", "execution_feasibility.py")


def _snapshot(**overrides):
    snapshot = {
        "symbol": "DOGE_USDT",
        "observed_at": 995.0,
        "mid_price": Decimal("100"),
        "bid_levels": (("99", "1"), ("98", "2")),
        "ask_levels": (("100", "1"), ("101", "2")),
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    snapshot.update(overrides)
    return snapshot


class RoundTripWalkTests(unittest.TestCase):
    def test_full_fill_walks_asks_on_entry_and_bids_on_exit(self):
        result = simulate_round_trip(_snapshot(), "150", 1000)
        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["partial_fill"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["model_version"], MODEL_VERSION)
        self.assertEqual(result["spent_quote"], Decimal("150"))
        self.assertEqual(result["entry_levels_consumed"], 2)
        self.assertEqual(result["exit_levels_consumed"], 2)
        self.assertEqual(result["filled_base"],
                         Decimal("1") + Decimal("50") / Decimal("101"))
        self.assertAlmostEqual(float(result["entry_vwap"]), 100.3311258278, places=9)
        self.assertAlmostEqual(float(result["entry_slippage_bps"]), 33.1125827814, places=9)
        self.assertAlmostEqual(float(result["received_quote"]), 147.5148514851, places=9)
        self.assertAlmostEqual(float(result["exit_vwap"]), 98.6688741721, places=9)
        self.assertAlmostEqual(float(result["exit_slippage_bps"]), 133.1125827814, places=9)
        self.assertEqual(result["unfilled_notional_quote"], Decimal("0"))
        self.assertEqual(result["unfilled_base"], Decimal("0"))
        self.assertEqual(result["modeled_taker_fee_quote"],
                         result["entry_fee_quote"] + result["exit_fee_quote"])
        self.assertAlmostEqual(float(result["total_round_trip_cost_bps"]),
                               235.0966996699, places=9)
        self.assertLess(result["net_quote"], 0)

    def test_flat_book_cost_equals_the_two_modelled_taker_fees(self):
        flat = _snapshot(ask_levels=(("100", "5"),), bid_levels=(("100", "5"),))
        result = simulate_round_trip(flat, Decimal("100"), 1000)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["entry_vwap"], Decimal("100"))
        self.assertEqual(result["exit_vwap"], Decimal("100"))
        self.assertEqual(result["entry_slippage_bps"], Decimal("0"))
        self.assertEqual(result["exit_slippage_bps"], Decimal("0"))
        self.assertEqual(result["total_round_trip_cost_bps"], Decimal("70.0000"))
        self.assertEqual(result["net_quote"], Decimal("-0.7000"))

    def test_depth_limited_entry_reports_partial_fill_and_remainder(self):
        thin = _snapshot(ask_levels=(("100", "1"),))
        result = simulate_round_trip(thin, "150", 1000)
        self.assertEqual(result["status"], "insufficient_depth")
        self.assertTrue(result["partial_fill"])
        self.assertEqual(result["filled_base"], Decimal("1"))
        self.assertEqual(result["spent_quote"], Decimal("100"))
        self.assertEqual(result["unfilled_notional_quote"], Decimal("50"))
        self.assertEqual(result["entry_vwap"], Decimal("100"))

    def test_depth_limited_exit_reports_unfilled_base(self):
        thin = _snapshot(bid_levels=(("99", "0.5"),))
        result = simulate_round_trip(thin, "100", 1000)
        self.assertEqual(result["status"], "insufficient_depth")
        self.assertTrue(result["partial_fill"])
        self.assertEqual(result["filled_base"], Decimal("1"))
        self.assertEqual(result["exit_sold_base"], Decimal("0.5"))
        self.assertEqual(result["unfilled_base"], Decimal("0.5"))
        self.assertEqual(result["received_quote"], Decimal("49.5"))

    def test_levels_beyond_the_fill_are_not_needed(self):
        deep = _snapshot(
            ask_levels=(("100", "10"), ("101", "10"), ("102", "10")),
            bid_levels=(("100", "10"), ("99", "10"), ("98", "10")),
        )
        result = simulate_round_trip(deep, "50", 1000)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["entry_levels_consumed"], 1)
        self.assertEqual(result["exit_levels_consumed"], 1)

    def test_repeated_calls_are_deterministic(self):
        first = simulate_round_trip(_snapshot(), "150", 1000)
        second = simulate_round_trip(_snapshot(), "150", 1000)
        self.assertEqual(first, second)

    def test_fee_increase_raises_total_round_trip_cost_monotonically(self):
        costs = [
            simulate_round_trip(_snapshot(), "150", 1000, taker_fee_rate=rate)[
                "total_round_trip_cost_bps"
            ]
            for rate in ("0", "0.001", "0.0035", "0.01")
        ]
        self.assertEqual(costs, sorted(costs))
        self.assertEqual(len(set(costs)), len(costs))

    def test_default_fee_rate_matches_the_exchange_constant(self):
        from bitpin.markets import DEFAULT_TAKER_FEE
        self.assertEqual(DEFAULT_TAKER_FEE_RATE, DEFAULT_TAKER_FEE)
        self.assertEqual(DEFAULT_TAKER_FEE_RATE, Decimal("0.0035"))


class FailClosedStatusTests(unittest.TestCase):
    def test_empty_book_sides_fail_closed(self):
        for overrides in ({"ask_levels": ()}, {"bid_levels": ()},
                          {"ask_levels": [], "bid_levels": []}):
            with self.subTest(overrides=overrides):
                result = simulate_round_trip(_snapshot(**overrides), "10", 1000)
                self.assertEqual(result["status"], "empty_book")
                self.assertIsNone(result["filled_base"])
                self.assertFalse(result["order_authorized"])

    def test_crossed_book_fails_closed(self):
        crossed = _snapshot(bid_levels=(("101", "1"),), ask_levels=(("100", "1"),),
                            mid_price=Decimal("100.5"))
        self.assertEqual(simulate_round_trip(crossed, "10", 1000)["status"],
                         "crossed_book")

    def test_stale_or_undated_observation_fails_closed(self):
        cases = {
            "too_old": _snapshot(observed_at=800.0),
            "missing": {k: v for k, v in _snapshot().items() if k != "observed_at"},
            "unusable": _snapshot(observed_at="not-a-time"),
            "future": _snapshot(observed_at=1200.0),
        }
        for label, snapshot in cases.items():
            with self.subTest(label=label):
                result = simulate_round_trip(snapshot, "10", 1000)
                self.assertEqual(result["status"], "stale_book")

    def test_freshness_bound_is_honoured(self):
        snapshot = _snapshot(observed_at=900.0)
        self.assertEqual(
            simulate_round_trip(snapshot, "10", 1000, max_age_seconds=100)["status"],
            "ok",
        )
        self.assertEqual(
            simulate_round_trip(snapshot, "10", 1000, max_age_seconds=99)["status"],
            "stale_book",
        )

    def test_unknown_mid_price_fails_closed(self):
        for mid in (None, "", "abc", "0", "-1", "NaN", 100.0, 100, True):
            with self.subTest(mid=mid):
                result = simulate_round_trip(_snapshot(mid_price=mid), "10", 1000)
                self.assertEqual(result["status"], "unknown_price")

    def test_invalid_notional_fails_closed(self):
        for notional in (0, "-5", "0", "NaN", "Infinity", "", "abc", None,
                         10.0, 10, True, Decimal("0"), Decimal("-1"),
                         Decimal("NaN")):
            with self.subTest(notional=notional):
                result = simulate_round_trip(_snapshot(), notional, 1000)
                self.assertEqual(result["status"], "invalid_notional")
                self.assertIsNone(result["entry_vwap"])

    def test_malformed_level_rows_fail_closed(self):
        malformed = {
            "single_element": {"ask_levels": (("100",),)},
            "not_a_pair": {"ask_levels": ("100",)},
            "float_price": {"ask_levels": ((100.0, "1"),)},
            "zero_price": {"ask_levels": (("0", "1"),)},
            "negative_amount": {"bid_levels": (("99", "-1"),)},
            "text_amount": {"bid_levels": (("99", "lots"),)},
            "not_a_sequence": {"ask_levels": "100x1"},
            "unsorted_asks": {"ask_levels": (("101", "1"), ("100", "1"))},
            "unsorted_bids": {"bid_levels": (("98", "1"), ("99", "1"))},
            "too_many_levels": {"ask_levels": tuple(("100", "1") for _ in range(
                feasibility.MAX_LEVELS + 1))},
            "missing_side": {"ask_levels": None},
        }
        for label, overrides in malformed.items():
            with self.subTest(label=label):
                result = simulate_round_trip(_snapshot(**overrides), "10", 1000)
                self.assertEqual(result["status"], "invalid_book")
                self.assertIsNone(result["total_round_trip_cost_bps"])

    def test_non_mapping_snapshot_fails_closed(self):
        self.assertEqual(simulate_round_trip(None, "10", 1000)["status"], "invalid_book")

    def test_bad_caller_configuration_raises(self):
        for now in (None, 0, -1, "abc", float("nan"), float("inf"), True):
            with self.subTest(now=now):
                with self.assertRaises(ValueError):
                    simulate_round_trip(_snapshot(), "10", now)
        for rate in ("-0.1", "1", "1.5", "nan", 0.0035, None):
            with self.subTest(rate=rate):
                with self.assertRaises(ValueError):
                    simulate_round_trip(_snapshot(), "10", 1000, taker_fee_rate=rate)
        for age in (0, -1, float("nan"), True):
            with self.subTest(age=age):
                with self.assertRaises(ValueError):
                    simulate_round_trip(_snapshot(), "10", 1000, max_age_seconds=age)

    def test_notional_parser_accepts_only_str_and_decimal(self):
        self.assertEqual(parse_notional("2.5"), Decimal("2.5"))
        self.assertEqual(parse_notional(Decimal("2.5")), Decimal("2.5"))
        for rejected in (2.5, 2, True, None, "0", "-1", "nan", "inf", ""):
            with self.subTest(rejected=rejected):
                self.assertIsNone(parse_notional(rejected))


class BookExtentTests(unittest.TestCase):
    """N11/N12: every result records the visible depth it could actually see."""

    def test_ok_result_records_the_visible_book_extent(self):
        result = simulate_round_trip(
            _snapshot(depth_levels=10), "150", 1000)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["best_bid"], Decimal("99"))
        self.assertEqual(result["best_ask"], Decimal("100"))
        self.assertEqual(result["bid_level_count"], 2)
        self.assertEqual(result["ask_level_count"], 2)
        self.assertEqual(result["depth_levels"], 10)
        self.assertFalse(result["order_authorized"])

    def test_extent_is_recorded_even_when_the_simulation_fails_closed(self):
        stale = simulate_round_trip(_snapshot(observed_at=800.0), "150", 1000)
        self.assertEqual(stale["status"], "stale_book")
        self.assertEqual(stale["best_ask"], Decimal("100"))
        self.assertEqual(stale["ask_level_count"], 2)
        empty = simulate_round_trip(_snapshot(ask_levels=()), "150", 1000)
        self.assertEqual(empty["status"], "empty_book")
        self.assertEqual(empty["ask_level_count"], 0)
        self.assertIsNone(empty["best_ask"])
        not_simulated = not_simulated_feasibility()
        self.assertIsNone(not_simulated["best_bid"])
        self.assertIsNone(not_simulated["bid_level_count"])

    def test_malformed_snapshots_report_unknown_extent_without_raising(self):
        cases = {
            "no_sides": ({"bid_levels": (), "ask_levels": ()}, 0, None),
            "text_side": ({"bid_levels": "99x1"}, 2, Decimal("100")),
            "none_side": ({"ask_levels": None}, None, None),
            "non_numeric_top": ({"ask_levels": (("abc", "1"),)}, 1, None),
            "depth_bool": ({"depth_levels": True}, 2, Decimal("100")),
            "depth_zero": ({"depth_levels": 0}, 2, Decimal("100")),
            "depth_text": ({"depth_levels": "10"}, 2, Decimal("100")),
        }
        for label, (overrides, ask_count, best_ask) in cases.items():
            with self.subTest(label=label):
                result = simulate_round_trip(_snapshot(**overrides), "150", 1000)
                self.assertIn(result["status"],
                              feasibility.FAIL_CLOSED_STATUSES | {"ok"})
                self.assertEqual(result["ask_level_count"], ask_count)
                self.assertEqual(result["best_ask"], best_ask)
                self.assertIsNone(result["depth_levels"])
        non_mapping = simulate_round_trip(["not", "a", "mapping"], "150", 1000)
        self.assertEqual(non_mapping["status"], "invalid_book")
        self.assertIsNone(non_mapping["best_bid"])

    def test_extent_recording_does_not_change_any_derived_metric(self):
        baseline = simulate_round_trip(_snapshot(), "150", 1000)
        annotated = simulate_round_trip(
            _snapshot(depth_levels=1, quote_volume_24h=Decimal("500")), "150", 1000)
        for key in ("status", "filled_base", "spent_quote", "entry_vwap",
                    "received_quote", "exit_vwap", "net_quote",
                    "total_round_trip_cost_bps", "entry_levels_consumed",
                    "exit_levels_consumed", "order_authorized"):
            self.assertEqual(baseline[key], annotated[key], key)

    def test_limitations_distinguish_truncated_depth_from_thin_market(self):
        result = simulate_round_trip(_snapshot(), "150", 1000)
        self.assertTrue(any(
            "depth_levels" in text and "truncated" in text
            for text in result["limitations"]
        ))


class OutputContractTests(unittest.TestCase):
    def test_never_uses_volume_or_trade_samples_as_liquidity(self):
        baseline = simulate_round_trip(_snapshot(), "150", 1000)
        noisy = simulate_round_trip(_snapshot(
            quote_volume_24h=Decimal("999999999"),
            volume_status="available",
            candles_by_timeframe={"1h": ({"volume": 10 ** 12},)},
            recent_trades=({"price": "100", "base_amount": "50"},),
        ), "150", 1000)
        self.assertEqual(baseline["status"], noisy["status"])
        self.assertEqual(baseline["filled_base"], noisy["filled_base"])
        self.assertEqual(baseline["total_round_trip_cost_bps"],
                         noisy["total_round_trip_cost_bps"])
        for key in baseline:
            self.assertNotIn("volume", key)
            self.assertNotIn("trade", key)

    def test_result_carries_paper_only_contract_and_assumptions(self):
        result = simulate_round_trip(_snapshot(), "150", 1000)
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertIs(result["order_authorized"], False)
        self.assertTrue(result["assumptions"])
        self.assertTrue(result["limitations"])
        self.assertTrue(all(isinstance(text, str) for text in result["limitations"]))
        self.assertTrue(any("never an order" in text or "never an order instruction" in text
                            for text in result["limitations"]))

    def test_not_simulated_result_is_explicit_and_not_authorized(self):
        result = not_simulated_feasibility()
        self.assertEqual(result["status"], "not_simulated")
        self.assertIsNone(result["target_notional_quote"])
        self.assertIsNone(result["total_round_trip_cost_bps"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertIs(result["order_authorized"], False)
        self.assertEqual(result["model_version"], MODEL_VERSION)

    def test_fail_closed_statuses_are_named(self):
        self.assertEqual(
            feasibility.FAIL_CLOSED_STATUSES,
            frozenset({"invalid_notional", "invalid_book", "empty_book",
                       "crossed_book", "unknown_price", "stale_book",
                       "insufficient_depth"}),
        )


class ModuleIsolationTests(unittest.TestCase):
    FORBIDDEN = {"markets", "api", "broker", "runner", "notify", "paper_first",
                 "llm", "capital", "risk", "wallet_context"}

    def test_direct_imports_are_stdlib_only(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertFalse(node.level, "no relative package imports allowed")
                self.assertIsNotNone(node.module)
                imported.add(node.module.split(".")[0])
        self.assertEqual(imported, {"decimal", "math"})

    def test_importing_the_module_loads_no_exchange_path(self):
        code = (
            "import sys\n"
            "import bitpin.execution_feasibility\n"
            "print(','.join(sorted(name for name in sys.modules\n"
            "    if name.startswith('bitpin.') and name.split('.')[1] in %r)))\n"
            % sorted(self.FORBIDDEN)
        )
        output = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
            env=dict(os.environ, PYTHONPATH=ROOT), check=True,
        )
        self.assertEqual(output.stdout.strip(), "")
