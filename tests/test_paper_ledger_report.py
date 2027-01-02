"""Tests for the read-only aggregate report over the paper-only fill ledger.

Every aggregate assertion is hand-computed from the values written into the
ledger, so a float-based regression cannot pass by accident. The tests also pin
the refusal states: a corrupt or truncated ledger must never yield an average
over the records ``inspect()`` happened to keep.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal

from bitpin import paper_ledger_report as report_module
from bitpin.paper_fill_simulation import JsonlPaperFillLedger, simulate_staged_fill
from bitpin.paper_ledger_report import (
    INTENT_OUTCOME_COVERAGE, STATUS_EMPTY, STATUS_INSUFFICIENT_SAMPLE, STATUS_OK,
    STATUS_REFUSED_CORRUPT_LEDGER, STATUS_REFUSED_UNREADABLE_LEDGER, build_report,
    render_json, render_text,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE_PATH = os.path.join(ROOT, "bitpin", "paper_ledger_report.py")
SCRIPT_PATH = os.path.join(ROOT, "scripts", "paper_ledger_report.py")


def _snapshot(symbol="DOGE_USDT"):
    return {
        "symbol": symbol,
        "observed_at": 995.0,
        "mid_price": Decimal("100"),
        "bid_levels": (("99", "1"), ("98", "2")),
        "ask_levels": (("100", "1"), ("101", "2")),
        "depth_levels": 10,
        "execution_mode": "paper_only",
        "order_authorized": False,
    }


def _intent(symbol="DOGE_USDT", decision_at=1000.0):
    return {
        "symbol": symbol,
        "notional_quote": "150",
        "decision_at": decision_at,
        "side": "buy",
        "execution_mode": "paper_only",
        "order_authorized": False,
    }


def _append(ledger, *, spent, received, entry_fee, exit_fee, net, bps,
            recorded_at, decision_at, symbol="DOGE_USDT", status="filled"):
    result = simulate_staged_fill(_snapshot(symbol), _intent(symbol, decision_at),
                                  latency_seconds=2.0)
    result["status"] = status
    result["partial_fill"] = status == "partial_fill"
    result["spent_quote"] = Decimal(spent)
    result["received_quote"] = Decimal(received)
    result["entry_fee_quote"] = Decimal(entry_fee)
    result["exit_fee_quote"] = Decimal(exit_fee)
    result["net_quote"] = Decimal(net)
    result["total_round_trip_cost_bps"] = Decimal(bps)
    outcome = ledger.append(result, recorded_at=recorded_at)
    assert outcome["status"] == "appended", outcome
    return outcome["record"]


class LedgerReportTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "fills.jsonl")
        self.ledger = JsonlPaperFillLedger(self.path)

    def _three_fills(self):
        """Three hand-computed fills used by most aggregate assertions."""
        self._r1 = _append(
            self.ledger, spent="100", received="101", entry_fee="0.35",
            exit_fee="0.3535", net="0.2965", bps="73.5", recorded_at=2000,
            decision_at=1000.0)
        self._r2 = _append(
            self.ledger, spent="50", received="49", entry_fee="0.175",
            exit_fee="0.1715", net="-1.3465", bps="65.0", recorded_at=2001,
            decision_at=1001.0)
        self._r3 = _append(
            self.ledger, spent="25", received="26", entry_fee="0.0875",
            exit_fee="0.091", net="0.8215", bps="71.0", recorded_at=2002,
            decision_at=1002.0)


class CleanAggregateTests(LedgerReportTestCase):
    def test_clean_aggregate_sums_match_hand_computed_decimal_totals(self):
        self._three_fills()
        report = build_report(self.path, min_records=3)
        self.assertEqual(report["status"], STATUS_OK)
        self.assertEqual(report["record_count"], 3)
        self.assertEqual(report["ledger_schema_versions"], [1])
        self.assertEqual(report["totals"]["sums"], {
            "spent_quote": "175",
            "received_quote": "176",
            "entry_fee_quote": "0.6125",
            "exit_fee_quote": "0.616",
            "net_quote": "-0.2285",
        })

    def test_turnover_is_gross_traded_notional(self):
        self._three_fills()
        report = build_report(self.path, min_records=3)
        self.assertEqual(
            report["totals"]["turnover"]["gross_traded_quote"], "351")
        self.assertEqual(report["quote_unit"], "quote_asset_units")
        self.assertEqual(report["cost_bps_unit"], "basis_points")

    def test_round_trip_cost_bps_statistics_are_hand_computed(self):
        self._three_fills()
        cost = build_report(self.path, min_records=3)["totals"]["round_trip_cost_bps"]
        self.assertEqual(cost["min"], "65")
        self.assertEqual(cost["max"], "73.5")
        self.assertEqual(cost["median"], "71")
        self.assertEqual(cost["mean"], "69.833333333333")

    def test_even_sized_cost_sample_median_is_mean_of_two_middles(self):
        for index, bps in enumerate(("10", "20", "30", "40")):
            _append(self.ledger, spent="10", received="10", entry_fee="0",
                    exit_fee="0", net="0", bps=bps, recorded_at=2000 + index,
                    decision_at=1000.0 + index)
        cost = build_report(self.path, min_records=2)["totals"]["round_trip_cost_bps"]
        self.assertEqual(cost["median"], "25")
        self.assertEqual(cost["mean"], "25")

    def test_profit_to_loss_counts_and_ratio(self):
        self._three_fills()
        distribution = build_report(
            self.path, min_records=3)["totals"]["net_quote_distribution"]
        self.assertEqual(distribution["positive_count"], 2)
        self.assertEqual(distribution["zero_count"], 0)
        self.assertEqual(distribution["negative_count"], 1)
        self.assertEqual(distribution["gross_profit_quote"], "1.118")
        self.assertEqual(distribution["gross_loss_quote"], "1.3465")
        self.assertEqual(distribution["win_ratio"], "0.666666666667")
        self.assertAlmostEqual(
            float(distribution["profit_to_loss_ratio"]), 1.118 / 1.3465, places=9)

    def test_profit_to_loss_ratio_is_none_when_gross_loss_is_zero(self):
        _append(self.ledger, spent="10", received="12", entry_fee="0",
                exit_fee="0", net="2", bps="5", recorded_at=2000,
                decision_at=1000.0)
        distribution = build_report(
            self.path, min_records=1)["totals"]["net_quote_distribution"]
        self.assertEqual(distribution["gross_loss_quote"], "0")
        self.assertIsNone(distribution["profit_to_loss_ratio"])
        self.assertEqual(distribution["win_ratio"], "1")

    def test_drawdown_is_hand_computed_on_the_realized_curve(self):
        self._three_fills()
        drawdown = build_report(self.path, min_records=3)["totals"]["drawdown"]
        self.assertEqual(drawdown["max_drawdown_quote"], "1.3465")
        self.assertEqual(drawdown["peak_fill_id"], self._r1["fill_id"])
        self.assertEqual(drawdown["trough_fill_id"], self._r2["fill_id"])
        self.assertAlmostEqual(
            float(drawdown["max_drawdown_ratio"]), 1.3465 / 0.2965, places=9)

    def test_drawdown_ratio_is_none_when_the_curve_never_rises_above_zero(self):
        for index, net in enumerate(("-1", "-2")):
            _append(self.ledger, spent="10", received="9", entry_fee="0",
                    exit_fee="0", net=net, bps="5", recorded_at=2000 + index,
                    decision_at=1000.0 + index)
        drawdown = build_report(self.path, min_records=2)["totals"]["drawdown"]
        self.assertEqual(drawdown["max_drawdown_quote"], "3")
        self.assertIsNone(drawdown["max_drawdown_ratio"])
        self.assertIsNone(drawdown["peak_fill_id"])
        self.assertIsNotNone(drawdown["trough_fill_id"])

    def test_confidence_interval_declares_its_method_and_bounds(self):
        for index, net in enumerate(("1", "2", "3")):
            _append(self.ledger, spent="10", received="10", entry_fee="0",
                    exit_fee="0", net=net, bps="5", recorded_at=2000 + index,
                    decision_at=1000.0 + index)
        interval = build_report(
            self.path, min_records=3)["totals"]["confidence_interval"]
        self.assertEqual(interval["method"],
                         "normal_approximation_z_times_sample_std_over_sqrt_n")
        self.assertEqual(interval["z"], "1.96")
        self.assertEqual(interval["sample_size"], 3)
        self.assertEqual(interval["mean_quote"], "2")
        self.assertEqual(interval["sample_std_quote"], "1")
        self.assertLess(Decimal(interval["lower_quote"]), Decimal("2"))
        self.assertGreater(Decimal(interval["upper_quote"]), Decimal("2"))
        self.assertAlmostEqual(float(interval["lower_quote"]),
                               2 - 1.96 / 3 ** 0.5, places=9)
        self.assertAlmostEqual(float(interval["upper_quote"]),
                               2 + 1.96 / 3 ** 0.5, places=9)

    def test_confidence_interval_is_none_below_two_records(self):
        _append(self.ledger, spent="10", received="10", entry_fee="0",
                exit_fee="0", net="1", bps="5", recorded_at=2000,
                decision_at=1000.0)
        interval = build_report(
            self.path, min_records=1)["totals"]["confidence_interval"]
        self.assertIsNone(interval)

    def test_per_symbol_blocks_group_without_normalizing_symbols(self):
        self._three_fills()
        _append(self.ledger, spent="7", received="8", entry_fee="0",
                exit_fee="0", net="1", bps="9", recorded_at=2003,
                decision_at=1003.0, symbol="BTC_USDT")
        report = build_report(self.path, min_records=3)
        self.assertEqual(sorted(report["symbols"]), ["BTC_USDT", "DOGE_USDT"])
        doge = report["symbols"]["DOGE_USDT"]
        self.assertEqual(doge["symbol"], "DOGE_USDT")
        self.assertEqual(doge["record_count"], 3)
        self.assertEqual(doge["sums"]["net_quote"], "-0.2285")
        self.assertEqual(report["symbols"]["BTC_USDT"]["record_count"], 1)
        self.assertEqual(report["symbols"]["BTC_USDT"]["sums"]["net_quote"], "1")
        self.assertEqual(report["totals"]["record_count"], 4)

    def test_numeric_precision_uses_decimal_not_float_addition(self):
        _append(self.ledger, spent="10", received="10", entry_fee="0",
                exit_fee="0", net="0.1", bps="5", recorded_at=2000,
                decision_at=1000.0)
        _append(self.ledger, spent="10", received="10", entry_fee="0",
                exit_fee="0", net="0.2", bps="5", recorded_at=2001,
                decision_at=1001.0)
        totals = build_report(self.path, min_records=2)["totals"]
        self.assertEqual(totals["sums"]["net_quote"], "0.3")
        self.assertNotIn("0.30000000000000004", render_json(
            build_report(self.path, min_records=2)))

    def test_partial_fill_is_counted_without_claiming_a_fill_rate(self):
        self._three_fills()
        _append(self.ledger, spent="40", received="39", entry_fee="0.14",
                exit_fee="0.1365", net="-1.2765", bps="70", recorded_at=2003,
                decision_at=1003.0, status="partial_fill")
        report = build_report(self.path, min_records=3)
        self.assertEqual(report["filled_count"], 3)
        self.assertEqual(report["partial_fill_count"], 1)
        self.assertEqual(report["record_count"], 4)
        self.assertEqual(report["intent_outcome_coverage"],
                         INTENT_OUTCOME_COVERAGE)
        self.assertIn("fill rate", report["intent_outcome_reason"])
        self.assertIn("refusal rate", report["intent_outcome_reason"])
        rendered = render_json(report).lower()
        for forbidden in ('"fill_rate"', '"refusal_rate"', '"win_rate_over_intents"'):
            self.assertNotIn(forbidden, rendered)
        self.assertEqual(report["benchmark_coverage"], "unavailable_from_ledger")
        self.assertIn("benchmark", report["benchmark_reason"])

    def test_fixed_output_flags_are_present_on_every_status(self):
        self._three_fills()
        for report in (build_report(self.path, min_records=3),
                       build_report(self.path, min_records=99),
                       build_report(os.path.join(self.tmp.name, "absent.jsonl"))):
            self.assertEqual(report["execution_mode"], "paper_only")
            self.assertIs(report["order_authorized"], False)
            self.assertIs(report["profitability_claim"], False)
            self.assertEqual(report["schema_version"], 2)


class ReturnRatioTests(LedgerReportTestCase):
    """Gross and net percentage return over the deployed quote notional (N90).

    ``_three_fills`` deploys spent_quote=175, receives 176, and realizes
    net_quote=-0.2285, so gross = 1/175, net = -0.2285/175, and the fee share is
    (0.6125 + 0.616)/175 = 0.00702. Every expectation below is that hand arithmetic.
    """

    def _totals_returns(self, min_records=3):
        return build_report(self.path, min_records=min_records)["totals"]["return_ratios"]

    def test_gross_and_net_return_are_hand_computed_over_deployed_notional(self):
        self._three_fills()
        returns = self._totals_returns()
        self.assertEqual(returns["basis"], "deployed_notional_quote")
        self.assertEqual(returns["deployed_notional_quote"], "175")
        self.assertEqual(returns["gross_return_ratio"], "0.005714285714")
        self.assertEqual(returns["net_return_ratio"], "-0.001305714286")
        self.assertIsNone(returns["unavailable_reason"])

    def test_gross_return_matches_received_minus_spent_over_spent(self):
        self._three_fills()
        returns = self._totals_returns()
        spent = Decimal("175")
        expected = (Decimal("176") - spent) / spent
        self.assertAlmostEqual(Decimal(returns["gross_return_ratio"]),
                               expected, places=11)

    def test_net_return_matches_net_quote_over_spent_notional(self):
        self._three_fills()
        returns = self._totals_returns()
        expected = Decimal("-0.2285") / Decimal("175")
        self.assertAlmostEqual(Decimal(returns["net_return_ratio"]),
                               expected, places=11)

    def test_gross_minus_net_equals_the_modeled_fee_share(self):
        self._three_fills()
        returns = self._totals_returns()
        difference = (Decimal(returns["gross_return_ratio"])
                      - Decimal(returns["net_return_ratio"]))
        self.assertAlmostEqual(difference, Decimal("0.00702"), places=9)
        self.assertEqual(returns["fee_share_ratio"], "0.00702")
        fees = Decimal("0.6125") + Decimal("0.616")
        self.assertAlmostEqual(Decimal(returns["fee_share_ratio"]),
                               fees / Decimal("175"), places=11)

    def test_per_symbol_return_ratios_are_reported_independently(self):
        self._three_fills()
        _append(self.ledger, spent="7", received="8", entry_fee="0",
                exit_fee="0", net="1", bps="9", recorded_at=2003,
                decision_at=1003.0, symbol="BTC_USDT")
        report = build_report(self.path, min_records=3)
        doge = report["symbols"]["DOGE_USDT"]["return_ratios"]
        btc = report["symbols"]["BTC_USDT"]["return_ratios"]
        self.assertEqual(doge["deployed_notional_quote"], "175")
        self.assertEqual(doge["net_return_ratio"], "-0.001305714286")
        self.assertEqual(btc["deployed_notional_quote"], "7")
        self.assertEqual(btc["gross_return_ratio"], "0.142857142857")
        self.assertEqual(btc["net_return_ratio"], "0.142857142857")
        self.assertEqual(btc["fee_share_ratio"], "0")
        self.assertEqual(report["totals"]["return_ratios"]
                         ["deployed_notional_quote"], "182")

    def test_return_ratios_are_none_when_deployed_notional_is_zero(self):
        for index, net in enumerate(("0", "0")):
            _append(self.ledger, spent="0", received="0", entry_fee="0",
                    exit_fee="0", net=net, bps="5", recorded_at=2000 + index,
                    decision_at=1000.0 + index)
        returns = self._totals_returns(min_records=2)
        self.assertEqual(returns["deployed_notional_quote"], "0")
        self.assertIsNone(returns["gross_return_ratio"])
        self.assertIsNone(returns["net_return_ratio"])
        self.assertIsNone(returns["fee_share_ratio"])
        self.assertIn("not positive", returns["unavailable_reason"])

    def test_return_ratios_are_none_when_deployed_notional_is_negative(self):
        for index, spent in enumerate(("-10", "-5")):
            _append(self.ledger, spent=spent, received="-20", entry_fee="0",
                    exit_fee="0", net="-5", bps="5", recorded_at=2000 + index,
                    decision_at=1000.0 + index)
        returns = self._totals_returns(min_records=2)
        self.assertEqual(returns["deployed_notional_quote"], "-15")
        self.assertIsNone(returns["gross_return_ratio"])
        self.assertIsNone(returns["net_return_ratio"])
        self.assertIsNone(returns["fee_share_ratio"])

    def test_no_return_ratio_renders_as_infinity_or_nan(self):
        for index, spent in enumerate(("0", "-1")):
            _append(self.ledger, spent=spent, received="1", entry_fee="0",
                    exit_fee="0", net="0", bps="5", recorded_at=2000 + index,
                    decision_at=1000.0 + index)
        report = build_report(self.path, min_records=2)
        returns = report["totals"]["return_ratios"]
        self.assertEqual(returns["deployed_notional_quote"], "-1")
        self.assertIn('"gross_return_ratio": null', render_json(report))
        for name in ("gross_return_ratio", "net_return_ratio", "fee_share_ratio"):
            if returns[name] is not None:
                self.assertTrue(Decimal(returns[name]).is_finite())

    def test_a_measured_zero_return_is_zero_not_null(self):
        for index in range(2):
            _append(self.ledger, spent="10", received="10", entry_fee="0",
                    exit_fee="0", net="0", bps="5", recorded_at=2000 + index,
                    decision_at=1000.0 + index)
        returns = self._totals_returns(min_records=2)
        self.assertEqual(returns["deployed_notional_quote"], "20")
        self.assertEqual(returns["gross_return_ratio"], "0")
        self.assertEqual(returns["net_return_ratio"], "0")
        self.assertIsNone(returns["unavailable_reason"])

    def test_return_ratios_appear_in_text_and_json_for_totals_and_symbols(self):
        self._three_fills()
        report = build_report(self.path, min_records=3)
        text = render_text(report)
        self.assertIn("gross_return_ratio=0.005714285714", text)
        self.assertIn("net_return_ratio=-0.001305714286", text)
        self.assertIn("fee_share_ratio=0.00702", text)
        self.assertIn("basis=deployed_notional_quote", text)
        payload = json.loads(render_json(report))
        self.assertEqual(payload["totals"]["return_ratios"]["gross_return_ratio"],
                         "0.005714285714")
        self.assertEqual(
            payload["symbols"]["DOGE_USDT"]["return_ratios"]["net_return_ratio"],
            "-0.001305714286")

    def test_limitations_separate_deployed_notional_return_from_capital_return(self):
        self._three_fills()
        report = build_report(self.path, min_records=3)
        joined = " ".join(report["limitations"])
        self.assertIn("not a portfolio or capital return", joined)
        self.assertIn("undeployed capital", joined)
        self.assertIn("unrealized positions", joined)
        self.assertIn("fee_share_ratio", joined)
        self.assertIn("null, never zero and never infinite", joined)

    def test_sums_block_shape_is_unchanged_by_the_return_ratios(self):
        self._three_fills()
        report = build_report(self.path, min_records=3)
        totals = report["totals"]
        self.assertEqual(sorted(totals["sums"]), [
            "entry_fee_quote", "exit_fee_quote", "net_quote", "received_quote",
            "spent_quote"])
        self.assertIn("return_ratios", totals)
        self.assertIn("return_ratios", report["symbols"]["DOGE_USDT"])
        self.assertNotIn("return_ratios", totals["sums"])

    def test_return_ratios_stay_none_on_refused_empty_and_thin_ledgers(self):
        self._three_fills()
        self.assertIsNone(
            build_report(self.path, min_records=99)["totals"])
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write("{broken}\n")
        refused = build_report(self.path, min_records=1)
        self.assertEqual(refused["status"], STATUS_REFUSED_CORRUPT_LEDGER)
        self.assertIsNone(refused["totals"])
        empty = build_report(os.path.join(self.tmp.name, "absent.jsonl"))
        self.assertEqual(empty["status"], STATUS_EMPTY)
        self.assertIsNone(empty["totals"])

    def test_return_ratios_are_deterministic_and_order_independent(self):
        self._three_fills()
        with open(self.path, encoding="utf-8") as handle:
            lines = handle.readlines()
        reversed_path = os.path.join(self.tmp.name, "reversed.jsonl")
        with open(reversed_path, "w", encoding="utf-8") as handle:
            handle.writelines(reversed(lines))
        forward = build_report(self.path, min_records=3)["totals"]["return_ratios"]
        backward = build_report(reversed_path, min_records=3)["totals"]["return_ratios"]
        self.assertEqual(forward, backward)


class RefusalAndEmptyTests(LedgerReportTestCase):
    def test_missing_ledger_file_is_empty_with_none_aggregates(self):
        report = build_report(os.path.join(self.tmp.name, "absent.jsonl"))
        self.assertEqual(report["status"], STATUS_EMPTY)
        self.assertEqual(report["record_count"], 0)
        self.assertIsNone(report["totals"])
        self.assertEqual(report["symbols"], {})
        self.assertEqual(report["records"], [])

    def test_empty_ledger_reports_none_never_zero(self):
        with open(self.path, "w", encoding="utf-8"):
            pass
        report = build_report(self.path)
        self.assertEqual(report["status"], STATUS_EMPTY)
        self.assertIsNone(report["totals"])
        self.assertIsNone(report["ledger_schema_versions"])
        self.assertEqual(report["corrupt_lines"], [])

    def test_insufficient_sample_reports_counts_but_no_aggregate(self):
        self._three_fills()
        report = build_report(self.path, min_records=10)
        self.assertEqual(report["status"], STATUS_INSUFFICIENT_SAMPLE)
        self.assertEqual(report["record_count"], 3)
        self.assertEqual(report["filled_count"], 3)
        self.assertIsNone(report["totals"])
        self.assertIsNone(report["symbols"])
        self.assertEqual(len(report["records"]), 3)

    def test_corrupt_line_refuses_every_aggregate(self):
        self._three_fills()
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write("{not json}\n")
        report = build_report(self.path, min_records=1)
        self.assertEqual(report["status"], STATUS_REFUSED_CORRUPT_LEDGER)
        self.assertEqual(report["corrupt_lines"], [4])
        self.assertIsNone(report["totals"])
        self.assertIsNone(report["symbols"])
        self.assertIsNone(report["record_count"])
        self.assertIsNone(report["filled_count"])
        self.assertIsNone(report["partial_fill_count"])
        self.assertIsNone(report["ledger_schema_versions"])
        self.assertEqual(report["records"], [])
        self.assertIn("incomplete evidence", report["status_reason"])

    def test_truncated_final_line_refuses_every_aggregate(self):
        self._three_fills()
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write('{"schema_version":1,"fill_id"')
        report = build_report(self.path, min_records=1)
        self.assertEqual(report["status"], STATUS_REFUSED_CORRUPT_LEDGER)
        self.assertTrue(report["truncated_final_line"])
        self.assertIsNone(report["totals"])
        self.assertIsNone(report["record_count"])

    def test_duplicate_fill_identity_is_refused_instead_of_double_counted(self):
        self._three_fills()
        with open(self.path, encoding="utf-8") as handle:
            lines = handle.readlines()
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.writelines(lines + [lines[0]])
        report = build_report(self.path, min_records=1)
        self.assertEqual(report["status"], STATUS_REFUSED_CORRUPT_LEDGER)
        self.assertIsNone(report["totals"])
        self.assertIsNone(report["record_count"])
        self.assertIn("double-count", report["status_reason"])

    def test_unreadable_ledger_is_refused_without_aggregates(self):
        os.mkdir(self.path)
        report = build_report(self.path, min_records=1)
        self.assertEqual(report["status"], STATUS_REFUSED_UNREADABLE_LEDGER)
        self.assertIsNone(report["totals"])
        self.assertIsNone(report["record_count"])
        self.assertEqual(report["records"], [])

    def test_unknown_status_constant_is_not_reachable_from_aggregates(self):
        self._three_fills()
        self.assertIn(build_report(self.path, min_records=3)["status"],
                      report_module.STATUSES)


class DeterminismAndReadOnlyTests(LedgerReportTestCase):
    def test_report_is_byte_identical_for_identical_ledger_bytes(self):
        self._three_fills()
        first = render_json(build_report(self.path, min_records=3))
        second = render_json(build_report(self.path, min_records=3))
        self.assertEqual(first, second)
        self.assertEqual(json.loads(first), json.loads(second))

    def test_aggregation_is_independent_of_file_line_order(self):
        self._three_fills()
        with open(self.path, encoding="utf-8") as handle:
            lines = handle.readlines()
        reversed_path = os.path.join(self.tmp.name, "reversed.jsonl")
        with open(reversed_path, "w", encoding="utf-8") as handle:
            handle.writelines(reversed(lines))
        forward = build_report(self.path, min_records=3)
        backward = build_report(reversed_path, min_records=3)
        self.assertEqual(render_json(forward), render_json(backward))
        self.assertEqual(forward["totals"]["drawdown"],
                         backward["totals"]["drawdown"])

    def test_records_are_ordered_by_recorded_at_and_fill_id(self):
        self._r3 = _append(
            self.ledger, spent="25", received="26", entry_fee="0",
            exit_fee="0", net="1", bps="5", recorded_at=2002, decision_at=1002.0)
        self._r1 = _append(
            self.ledger, spent="100", received="101", entry_fee="0",
            exit_fee="0", net="2", bps="5", recorded_at=2000, decision_at=1000.0)
        report = build_report(self.path, min_records=2)
        self.assertEqual([row["fill_id"] for row in report["records"]],
                         [self._r1["fill_id"], self._r3["fill_id"]])

    def test_source_ledger_is_never_mutated(self):
        self._three_fills()
        with open(self.path, "rb") as handle:
            before = handle.read()
        before_stat = os.stat(self.path)
        build_report(self.path, min_records=3)
        render_text(build_report(self.path, min_records=3))
        with open(self.path, "rb") as handle:
            after = handle.read()
        after_stat = os.stat(self.path)
        self.assertEqual(before, after)
        self.assertEqual(before_stat.st_size, after_stat.st_size)
        self.assertEqual(before_stat.st_mtime_ns, after_stat.st_mtime_ns)

    def test_text_render_names_the_unexpressible_metrics(self):
        self._three_fills()
        text = render_text(build_report(self.path, min_records=3))
        self.assertIn("intent_outcome_coverage=unavailable_from_ledger", text)
        self.assertIn("benchmark_coverage=unavailable_from_ledger", text)
        self.assertIn("net_quote=-0.2285", text)
        self.assertIn("limitations:", text)


class ImportIsolationTests(unittest.TestCase):
    ALWAYS_EXCLUDED = (
        "bitpin.broker", "bitpin.runner", "bitpin.notify", "bitpin.paper_first",
        "bitpin.llm", "bitpin.capital", "bitpin.risk", "bitpin.api",
        "bitpin.markets", "bitpin.wallet_context", "bitpin.personal_wallets",
        "bitpin.websocket_research", "bitpin.news", "bitpin.data",
    )
    STDLIB_ALLOWED = frozenset(("decimal", "json"))
    PACKAGE_ALLOWED = frozenset(("paper_fill_simulation",))

    def _parsed(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            return ast.parse(handle.read())

    def test_module_imports_only_allowlisted_standard_library(self):
        imported = set()
        for node in ast.walk(self._parsed()):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    self.assertEqual(node.level, 1)
                    self.assertIn(node.module, self.PACKAGE_ALLOWED)
                else:
                    imported.add((node.module or "").split(".")[0])
        self.assertTrue(imported)
        self.assertEqual(imported - self.STDLIB_ALLOWED, set())

    def test_module_imports_only_the_ledger_simulation_module(self):
        for node in ast.walk(self._parsed()):
            if isinstance(node, ast.ImportFrom) and node.level:
                self.assertEqual(node.module, "paper_fill_simulation")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(alias.name.startswith("bitpin"))

    def test_importing_the_report_pulls_in_no_execution_or_credential_module(self):
        script = (
            "import sys;"
            "import bitpin.paper_ledger_report;"
            "print('\\n'.join(sorted(sys.modules)))"
        )
        completed = subprocess.run(
            [sys.executable, "-c", script], cwd=ROOT, capture_output=True,
            text=True, timeout=120,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        loaded = set(completed.stdout.split())
        for module in self.ALWAYS_EXCLUDED:
            with self.subTest(module=module):
                self.assertNotIn(module, loaded)


class CliTests(LedgerReportTestCase):
    def _run(self, *args):
        return subprocess.run(
            [sys.executable, SCRIPT_PATH, *args], cwd=ROOT, capture_output=True,
            text=True, timeout=120,
        )

    def test_json_output_is_ok_and_exits_zero(self):
        self._three_fills()
        completed = self._run("--ledger", self.path, "--min-records", "3")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], STATUS_OK)
        self.assertEqual(payload["totals"]["sums"]["net_quote"], "-0.2285")
        self.assertIs(payload["order_authorized"], False)

    def test_text_output_names_status_and_totals(self):
        self._three_fills()
        completed = self._run("--ledger", self.path, "--min-records", "3",
                              "--format", "text")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("status=ok", completed.stdout)
        self.assertIn("net_quote=-0.2285", completed.stdout)
        self.assertIn("drawdown", completed.stdout)

    def test_empty_and_insufficient_sample_share_a_non_zero_exit_code(self):
        empty = self._run("--ledger", os.path.join(self.tmp.name, "absent.jsonl"))
        self.assertEqual(empty.returncode, 4)
        self.assertEqual(json.loads(empty.stdout)["status"], STATUS_EMPTY)
        self._three_fills()
        thin = self._run("--ledger", self.path, "--min-records", "10")
        self.assertEqual(thin.returncode, 4)
        self.assertEqual(json.loads(thin.stdout)["status"],
                         STATUS_INSUFFICIENT_SAMPLE)

    def test_corrupt_ledger_exits_with_the_refusal_code(self):
        self._three_fills()
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write("{broken}\n")
        completed = self._run("--ledger", self.path)
        self.assertEqual(completed.returncode, 5)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], STATUS_REFUSED_CORRUPT_LEDGER)
        self.assertIsNone(payload["totals"])

    def test_invalid_min_records_is_rejected_before_reading(self):
        completed = self._run("--ledger", self.path, "--min-records", "0")
        self.assertEqual(completed.returncode, 2)
        self.assertIn("expected a positive integer", completed.stderr)

    def test_cli_does_not_mutate_the_source_ledger(self):
        self._three_fills()
        with open(self.path, "rb") as handle:
            before = handle.read()
        self._run("--ledger", self.path, "--min-records", "3")
        with open(self.path, "rb") as handle:
            self.assertEqual(before, handle.read())


if __name__ == "__main__":
    unittest.main()
