import unittest
from decimal import Decimal
from types import SimpleNamespace

from bitpin.portfolio_replay import (
    PortfolioReplayError, simulate_portfolio_replay,
    simulate_portfolio_journal_replay,
    simulate_research_report_portfolio_replay,
    build_portfolio_replay_report,
    run_research_report_portfolio_stress_suite,
)


def book(symbol, received, bid=9.9, ask=10.1, bid_size=10, ask_size=10):
    return {
        "schema_version": 1, "source": "bitpin_public_market",
        "status": "recorded", "event_type": "websocket_order_book_snapshot",
        "symbol": symbol, "received_at": received, "source_timestamp": received - 0.1,
        "payload": {
            "symbol": symbol,
            "bids": [[bid, bid_size]], "asks": [[ask, ask_size]],
        },
    }


class PortfolioReplayTests(unittest.TestCase):
    def test_journal_string_depth_levels_are_valid_for_marking(self):
        events = [{
            "schema_version": 1, "source": "bitpin_public_market",
            "status": "recorded", "event_type": "rest_initial_order_book",
            "symbol": "BTC_USDT", "received_at": 101,
            "source_timestamp": 100.9,
            "payload": {
                "symbol": "BTC_USDT",
                "bids": [["9.9", "10"]], "asks": [["10.1", "10"]],
            },
        }]
        decisions = [{
            "decision_received_at": 100, "symbol": "BTC_USDT",
            "side": "buy", "quantity": 1,
        }]
        result = simulate_portfolio_replay(events, decisions, 100, fee=0)
        self.assertEqual(len(result["fills"]), 1)
        self.assertAlmostEqual(result["fills"][0]["reference_mid_price"], 10.0)

    def test_presentation_report_preserves_unknowns_and_paper_only_boundary(self):
        events = [book("AAA_USDT", 101, bid=9.9, ask=10.1)]
        decisions = [{"decision_received_at": 100, "symbol": "AAA_USDT",
                      "side": "buy", "quantity": 1}]
        replay = simulate_portfolio_replay(events, decisions, 100, fee=0)
        report = build_portfolio_replay_report(replay)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["execution_mode"], "paper_only")
        self.assertIs(report["order_authorized"], False)
        self.assertAlmostEqual(report["final_equity"], replay["final_equity"])
        self.assertEqual(report["symbol_rows"][0]["symbol"], "AAA_USDT")
        self.assertEqual(report["symbol_rows"][0]["pnl_status"], "complete")
        self.assertEqual(len(report["fill_rows"]), 1)
        self.assertEqual(report["fill_rows"][0]["symbol"], "AAA_USDT")
        self.assertAlmostEqual(report["fill_rows"][0]["signed_slippage_bps"], 100.0)
        self.assertTrue(any("not a live trading result" in item for item in report["warnings"]))
        with self.assertRaises(PortfolioReplayError):
            build_portfolio_replay_report(dict(replay, order_authorized=True))
        with self.assertRaises(PortfolioReplayError):
            build_portfolio_replay_report(dict(replay, symbol_performance=[]))

    def test_multi_asset_buys_and_sells_update_shared_cash(self):
        events = [
            book("AAA_USDT", 101), book("BBB_USDT", 102),
            book("AAA_USDT", 103),
        ]
        decisions = [
            {"decision_received_at": 100, "symbol": "AAA_USDT",
             "side": "buy", "quantity": 2, "decision_id": "a1"},
            {"decision_received_at": 101.5, "symbol": "BBB_USDT",
             "side": "buy", "quantity": 1, "decision_id": "b1"},
            {"decision_received_at": 102.5, "symbol": "AAA_USDT",
             "side": "sell", "quantity": 1, "decision_id": "a2"},
        ]
        result = simulate_portfolio_replay(
            events, decisions, 100, fee=0.01, latency_seconds=0,
            max_book_age_seconds=5)
        self.assertEqual(len(result["fills"]), 3)
        self.assertAlmostEqual(result["holdings"]["AAA_USDT"], 1)
        self.assertAlmostEqual(result["holdings"]["BBB_USDT"], 1)
        self.assertGreater(result["fees_paid"], 0)
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["execution_mode"], "paper_only")

    def test_snapshot_cannot_be_reused_for_second_decision(self):
        events = [book("AAA_USDT", 101)]
        decisions = [
            {"decision_received_at": 100, "symbol": "AAA_USDT",
             "side": "buy", "quantity": 1},
            {"decision_received_at": 100.5, "symbol": "AAA_USDT",
             "side": "buy", "quantity": 1},
        ]
        result = simulate_portfolio_replay(events, decisions, 100, fee=0)
        self.assertEqual(len(result["fills"]), 1)
        self.assertEqual(len(result["rejected_decisions"]), 1)
        self.assertEqual(
            result["rejected_decisions"][0]["reason"],
            "no_book_snapshot_after_latency")

    def test_insufficient_cash_rejects_without_overdraft(self):
        events = [book("AAA_USDT", 101, ask=20, ask_size=10)]
        decisions = [{"decision_received_at": 100, "symbol": "AAA_USDT",
                      "side": "buy", "quantity": 10}]
        result = simulate_portfolio_replay(events, decisions, 50, fee=0)
        self.assertEqual(result["fills"], [])
        self.assertEqual(result["cash"], 50)
        self.assertEqual(
            result["rejected_decisions"][0]["reason"],
            "insufficient_quote_cash")

    def test_cannot_sell_more_than_inventory(self):
        events = [book("AAA_USDT", 101)]
        decisions = [{"decision_received_at": 100, "symbol": "AAA_USDT",
                      "side": "sell", "quantity": 1}]
        result = simulate_portfolio_replay(events, decisions, 100)
        self.assertEqual(result["fills"], [])
        self.assertEqual(
            result["rejected_decisions"][0]["reason"],
            "insufficient_base_inventory")

    def test_no_future_snapshot_lookahead(self):
        events = [book("AAA_USDT", 110)]
        decisions = [{"decision_received_at": 100, "symbol": "AAA_USDT",
                      "side": "buy", "quantity": 1}]
        result = simulate_portfolio_replay(
            events, decisions, 100, latency_seconds=20)
        self.assertEqual(result["fills"], [])
        self.assertEqual(
            result["rejected_decisions"][0]["reason"],
            "no_book_snapshot_after_latency")

    def test_rejects_out_of_order_decisions_and_events(self):
        with self.assertRaises(PortfolioReplayError):
            simulate_portfolio_replay(
                [book("AAA_USDT", 101), book("AAA_USDT", 100)], [], 100)
        with self.assertRaises(PortfolioReplayError):
            simulate_portfolio_replay([], [
                {"decision_received_at": 101, "symbol": "AAA_USDT",
                 "side": "buy", "quantity": 1},
                {"decision_received_at": 100, "symbol": "AAA_USDT",
                 "side": "buy", "quantity": 1},
            ], 100)


    def test_journal_adapter_requires_unknown_continuity_and_paper_mode(self):
        replay = SimpleNamespace(
            events=(book("AAA_USDT", 101),), continuity="unknown",
            execution_mode="paper_only", order_authorized=False,
        )
        result = simulate_portfolio_journal_replay(
            replay, [{"decision_received_at": 100, "symbol": "AAA_USDT",
                     "side": "buy", "quantity": 1}], 100, fee=0)
        self.assertEqual(len(result["fills"]), 1)
        replay.execution_mode = "live"
        with self.assertRaises(PortfolioReplayError):
            simulate_portfolio_journal_replay(replay, [], 100)

    def test_rejects_boolean_and_non_finite_money(self):
        with self.assertRaises(PortfolioReplayError):
            simulate_portfolio_replay([], [], True)
        with self.assertRaises(PortfolioReplayError):
            simulate_portfolio_replay([], [], float("nan"))


    def test_research_shortlist_builds_quote_isolated_paper_intents(self):
        def candidate(symbol, ask, eligible=True):
            return {
                "symbol": symbol,
                "screening": SimpleNamespace(
                    eligible_for_paper=eligible, order_authorized=False),
                "snapshot": {
                    "best_ask": ask, "execution_mode": "paper_only",
                    "order_authorized": False,
                },
            }
        report = {
            "generated_at": 1234,
            "paper_candidate_shortlist": [
                {"symbol": "AAA_USDT", "paper_eligible": True,
                 "order_authorized": False},
                {"symbol": "BBB_IRT", "paper_eligible": True,
                 "order_authorized": False},
                {"symbol": "CCC_USDT", "paper_eligible": True,
                 "order_authorized": False},
            ],
            "candidates": [
                candidate("AAA_USDT", Decimal("10")),
                candidate("BBB_IRT", 100),
                candidate("CCC_USDT", 5, eligible=False),
            ],
        }
        from bitpin.portfolio_replay import build_paper_buy_decisions
        decisions = build_paper_buy_decisions(
            report, "USDT", 1000, max_positions=5,
            allocation_pct=0.10, fee=0.01)
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["symbol"], "AAA_USDT")
        self.assertEqual(decisions[0]["side"], "buy")
        self.assertEqual(decisions[0]["decision_received_at"], 1234)
        self.assertAlmostEqual(decisions[0]["budget_quote"], 100)
        self.assertAlmostEqual(decisions[0]["quantity"], 100 / 10.1)
        self.assertEqual(decisions[0]["execution_mode"], "paper_only")
        self.assertFalse(decisions[0]["order_authorized"])

    def test_research_shortlist_adapter_fails_closed_for_invalid_gates(self):
        from bitpin.portfolio_replay import build_paper_buy_decisions
        report = {
            "generated_at": 1234,
            "paper_candidate_shortlist": [
                {"symbol": "AAA_USDT", "paper_eligible": True,
                 "order_authorized": False},
                {"symbol": "BBB_USDT", "paper_eligible": True,
                 "order_authorized": False},
            ],
            "candidates": [
                {
                    "symbol": "AAA_USDT",
                    "screening": {"eligible_for_paper": False,
                                  "order_authorized": False},
                    "snapshot": {"best_ask": 10, "execution_mode": "paper_only",
                                 "order_authorized": False},
                },
                {
                    "symbol": "BBB_USDT",
                    "screening": {"eligible_for_paper": True,
                                  "order_authorized": False},
                    "snapshot": {"best_ask": 10, "execution_mode": "live",
                                 "order_authorized": False},
                },
            ],
        }
        self.assertEqual(
            build_paper_buy_decisions(report, "USDT", 1000), ())
        with self.assertRaises(PortfolioReplayError):
            build_paper_buy_decisions(report, "USDT", 1000, allocation_pct=1.1)
        with self.assertRaises(PortfolioReplayError):
            build_paper_buy_decisions(report, "USDT", 1000, max_positions=True)



    def test_research_report_flows_into_recorded_book_portfolio_replay(self):
        report = {
            "generated_at": 100,
            "paper_candidate_shortlist": [{
                "symbol": "AAA_USDT", "paper_eligible": True,
                "order_authorized": False,
            }],
            "candidates": [{
                "symbol": "AAA_USDT",
                "screening": {
                    "eligible_for_paper": True, "order_authorized": False,
                },
                "snapshot": {
                    "best_ask": Decimal("10.1"),
                    "execution_mode": "paper_only",
                    "order_authorized": False,
                },
            }],
        }
        result = simulate_research_report_portfolio_replay(
            report, [book("AAA_USDT", 101, ask=10.1)],
            "USDT", 1000, allocation_pct=0.10, fee=0,
        )
        self.assertEqual(len(result["paper_decisions"]), 1)
        self.assertEqual(len(result["fills"]), 1)
        self.assertEqual(result["fills"][0]["symbol"], "AAA_USDT")
        self.assertEqual(result["quote_asset"], "USDT")
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertGreater(result["cash"], 0)
        self.assertLess(result["cash"], 1000)

    def test_research_report_replay_never_uses_pre_decision_snapshot(self):
        report = {
            "generated_at": 100,
            "paper_candidate_shortlist": [{
                "symbol": "AAA_USDT", "paper_eligible": True,
                "order_authorized": False,
            }],
            "candidates": [{
                "symbol": "AAA_USDT",
                "screening": {
                    "eligible_for_paper": True, "order_authorized": False,
                },
                "snapshot": {
                    "best_ask": 10.1, "execution_mode": "paper_only",
                    "order_authorized": False,
                },
            }],
        }
        result = simulate_research_report_portfolio_replay(
            report, [book("AAA_USDT", 99)],
            "USDT", 1000, fee=0,
        )
        self.assertEqual(result["fills"], [])
        self.assertEqual(result["cash"], 1000)
        self.assertEqual(
            result["rejected_decisions"][0]["reason"],
            "no_book_snapshot_after_latency",
        )


    def test_pnl_cost_basis_turnover_and_win_rate_use_fee_inclusive_average_cost(self):
        events = [
            book("AAA_USDT", 101, bid=9.9, ask=10.1),
            book("AAA_USDT", 102, bid=11.9, ask=12.1),
            book("AAA_USDT", 103, bid=9.9, ask=10.1),
        ]
        decisions = [
            {"decision_received_at": 100, "symbol": "AAA_USDT",
             "side": "buy", "quantity": 2, "decision_id": "buy"},
            {"decision_received_at": 101.5, "symbol": "AAA_USDT",
             "side": "sell", "quantity": 1, "decision_id": "win"},
            {"decision_received_at": 102.5, "symbol": "AAA_USDT",
             "side": "sell", "quantity": 1, "decision_id": "loss"},
        ]
        result = simulate_portfolio_replay(
            events, decisions, 100, fee=0.01, latency_seconds=0,
            max_book_age_seconds=5,
        )
        self.assertEqual(len(result["fills"]), 3)
        self.assertAlmostEqual(result["realized_pnl"], 1.18, places=8)
        self.assertAlmostEqual(
            result["realized_pnl_by_symbol"]["AAA_USDT"], 1.18, places=8)
        self.assertAlmostEqual(
            result["fills"][0]["acquisition_cost_basis"], 20.402, places=8)
        self.assertAlmostEqual(
            result["fills"][1]["allocated_cost_basis"], 10.201, places=8)
        self.assertAlmostEqual(result["fills"][1]["realized_pnl"], 1.58, places=8)
        self.assertAlmostEqual(result["fills"][2]["realized_pnl"], -0.4, places=8)
        self.assertAlmostEqual(result["unrealized_pnl"], 0.0, places=8)
        self.assertAlmostEqual(result["total_pnl"], 1.18, places=8)
        self.assertAlmostEqual(result["turnover_quote"], 42.0, places=8)
        self.assertAlmostEqual(result["fees_paid"], 0.42, places=8)
        self.assertEqual(result["cost_basis_by_symbol"]["AAA_USDT"], 0.0)
        self.assertEqual(result["average_cost_by_symbol"], {})
        self.assertEqual(result["sell_fill_count"], 2)
        self.assertEqual(result["winning_sell_fills"], 1)
        self.assertEqual(result["losing_sell_fills"], 1)
        self.assertAlmostEqual(result["win_rate"], 0.5)
        self.assertEqual(
            result["pnl_accounting_method"],
            "average_cost_including_buy_fees",
        )
        self.assertEqual(
            result["win_rate_unit"],
            "profitable_sell_fills_divided_by_sell_fills",
        )
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["execution_mode"], "paper_only")

    def test_drawdown_report_includes_initial_peak_and_recovery_path(self):
        events = [
            book("AAA_USDT", 101, bid=9.9, ask=10.1),
            book("AAA_USDT", 102, bid=7.9, ask=8.1),
            book("AAA_USDT", 103, bid=10.9, ask=11.1),
        ]
        decisions = [
            {"decision_received_at": 100, "symbol": "AAA_USDT",
             "side": "buy", "quantity": 2},
            {"decision_received_at": 101.5, "symbol": "AAA_USDT",
             "side": "sell", "quantity": 1},
            {"decision_received_at": 102.5, "symbol": "AAA_USDT",
             "side": "sell", "quantity": 1},
        ]
        result = simulate_portfolio_replay(
            events, decisions, 100, fee=0, latency_seconds=0,
            max_book_age_seconds=5,
        )
        curve = result["drawdown_curve"]
        self.assertEqual(curve[0]["observation_index"], 0)
        self.assertEqual(curve[0]["equity"], 100)
        self.assertEqual(len(curve), len(result["equity_curve"]) + 1)
        self.assertGreater(result["max_drawdown_quote"], 0)
        self.assertGreater(result["max_drawdown"], 0)
        self.assertEqual(
            result["max_drawdown_trough_index"],
            max(range(len(curve)), key=lambda i: curve[i]["drawdown_quote"]),
        )
        self.assertAlmostEqual(
            result["current_drawdown_quote"], curve[-1]["drawdown_quote"])
        self.assertAlmostEqual(
            result["current_drawdown_pct"], curve[-1]["drawdown_pct"])
        self.assertIn("intrade_path_not_observed",
                      result["drawdown_observation_policy"])

    def test_empty_replay_has_zero_drawdown_from_initial_cash(self):
        result = simulate_portfolio_replay([], [], 250)
        self.assertEqual(result["max_drawdown"], 0.0)
        self.assertEqual(result["max_drawdown_quote"], 0.0)
        self.assertEqual(result["current_drawdown_quote"], 0.0)
        self.assertEqual(result["drawdown_curve"][0]["equity"], 250)

    def test_symbol_performance_compares_realized_and_marked_pnl(self):
        events = [
            book("AAA_USDT", 101, bid=9.9, ask=10.1),
            book("BBB_USDT", 102, bid=19.9, ask=20.1),
            book("AAA_USDT", 103, bid=11.9, ask=12.1),
        ]
        decisions = [
            {"decision_received_at": 100, "symbol": "AAA_USDT",
             "side": "buy", "quantity": 2},
            {"decision_received_at": 101.5, "symbol": "BBB_USDT",
             "side": "buy", "quantity": 1},
            {"decision_received_at": 102.5, "symbol": "AAA_USDT",
             "side": "sell", "quantity": 1},
        ]
        result = simulate_portfolio_replay(
            events, decisions, 200, fee=0, latency_seconds=0,
            max_book_age_seconds=5,
        )
        aaa = result["symbol_performance"]["AAA_USDT"]
        bbb = result["symbol_performance"]["BBB_USDT"]
        self.assertAlmostEqual(aaa["realized_pnl"], 1.8)
        self.assertAlmostEqual(aaa["base_inventory"], 1.0)
        self.assertAlmostEqual(aaa["average_cost_per_base"], 10.1)
        self.assertAlmostEqual(aaa["last_observed_mark"], 12.0)
        self.assertAlmostEqual(aaa["unrealized_pnl"], 1.9)
        self.assertEqual(aaa["pnl_status"], "complete")
        self.assertEqual(aaa["fill_count"], 2)
        self.assertEqual(aaa["buy_fill_count"], 1)
        self.assertEqual(aaa["sell_fill_count"], 1)
        self.assertAlmostEqual(aaa["turnover_quote"], 32.1)
        self.assertAlmostEqual(aaa["fees_paid"], 0.0)
        self.assertAlmostEqual(aaa["filled_base_bought"], 2.0)
        self.assertAlmostEqual(aaa["filled_base_sold"], 1.0)
        self.assertAlmostEqual(result["fills"][0]["reference_mid_price"], 10.0)
        self.assertAlmostEqual(result["fills"][0]["signed_slippage_bps"], 100.0)
        self.assertAlmostEqual(result["fills"][2]["signed_slippage_bps"], 83.3333333333, places=6)
        self.assertAlmostEqual(aaa["adverse_slippage_quote"], 0.3)
        self.assertAlmostEqual(bbb["realized_pnl"], 0.0)
        self.assertAlmostEqual(bbb["base_inventory"], 1.0)
        self.assertAlmostEqual(bbb["unrealized_pnl"], -0.1)
        self.assertEqual(bbb["mark_status"], "available")
        self.assertEqual(bbb["fill_count"], 1)
        self.assertEqual(bbb["buy_fill_count"], 1)
        self.assertEqual(bbb["sell_fill_count"], 0)
        self.assertAlmostEqual(bbb["turnover_quote"], 20.1)
        self.assertAlmostEqual(bbb["filled_base_bought"], 1.0)
        self.assertAlmostEqual(bbb["filled_base_sold"], 0.0)
        self.assertAlmostEqual(result["gross_exposure_quote"], 32.0)
        self.assertAlmostEqual(result["exposure_by_symbol_quote"]["AAA_USDT"], 12.0)
        self.assertAlmostEqual(result["exposure_by_symbol_quote"]["BBB_USDT"], 20.0)
        self.assertAlmostEqual(result["exposure_pct_by_symbol"]["AAA_USDT"], 12.0 / result["final_equity"])
        self.assertAlmostEqual(result["exposure_pct_by_symbol"]["BBB_USDT"], 20.0 / result["final_equity"])
        self.assertAlmostEqual(result["cash_pct_of_equity"], result["cash"] / result["final_equity"])
        self.assertAlmostEqual(result["invested_pct_of_equity"], 32.0 / result["final_equity"])
        self.assertAlmostEqual(result["max_symbol_exposure_pct"], 20.0 / result["final_equity"])
        self.assertAlmostEqual(result["exposure_hhi"], (12.0 / result["final_equity"]) ** 2 + (20.0 / result["final_equity"]) ** 2)
        self.assertIn("last replay-observed marks", result["exposure_measurement_policy"])
        self.assertIn("last replay-observed mark only",
                      result["symbol_performance_policy"])

    def test_symbol_performance_marks_missing_data_as_partial(self):
        events = []
        decisions = [{"decision_received_at": 100, "symbol": "AAA_USDT",
                      "side": "buy", "quantity": 1}]
        result = simulate_portfolio_replay(events, decisions, 100, fee=0)
        self.assertEqual(result["symbol_performance"], {})
        self.assertIn("missing mark yields partial pnl",
                      result["symbol_performance_policy"])

    def test_open_position_reports_remaining_average_cost_and_unrealized_pnl(self):
        events = [book("AAA_USDT", 101, bid=10.9, ask=11.1)]
        decisions = [{"decision_received_at": 100, "symbol": "AAA_USDT",
                      "side": "buy", "quantity": 2}]
        result = simulate_portfolio_replay(events, decisions, 100, fee=0.01)
        expected_basis = 2 * 11.1 * 1.01
        expected_mark = 2 * 11.0
        self.assertAlmostEqual(
            result["cost_basis_by_symbol"]["AAA_USDT"], expected_basis)
        self.assertAlmostEqual(
            result["average_cost_by_symbol"]["AAA_USDT"], expected_basis / 2)
        self.assertAlmostEqual(
            result["unrealized_pnl"], expected_mark - expected_basis)
        self.assertEqual(result["realized_pnl"], 0.0)
        self.assertIsNone(result["win_rate"])
        self.assertEqual(result["sell_fill_count"], 0)


    def test_portfolio_report_csv_is_rectangular_safe_and_preserves_unknowns(self):
        import csv
        import io
        from bitpin.portfolio_replay import portfolio_replay_report_to_csv

        report = {
            "schema_version": 1,
            "status": "completed",
            "execution_mode": "paper_only",
            "order_authorized": False,
            "quote_asset": "USDT",
            "final_equity": 125.0,
            "total_return": 0.25,
            "win_rate": None,
            "symbol_rows": [{
                "symbol": "AAA_USDT",
                "total_pnl": None,
                "pnl_status": "partial",
                "last_observed_mark": None,
            }],
            "fill_rows": [{
                "symbol": "AAA_USDT",
                "decision_id": '=HYPERLINK("https://example.invalid")',
                "side": "buy",
                "filled_base": 2.0,
            }],
            "warnings": ["missing mark"],
        }
        rendered = portfolio_replay_report_to_csv(report)
        rows = list(csv.DictReader(io.StringIO(rendered)))
        self.assertEqual([row["record_type"] for row in rows],
                         ["summary", "symbol", "fill"])
        self.assertEqual(rows[0]["execution_mode"], "paper_only")
        self.assertEqual(rows[0]["order_authorized"], "False")
        self.assertEqual(rows[0]["win_rate"], "")
        self.assertEqual(rows[1]["total_pnl"], "")
        self.assertEqual(rows[1]["pnl_status"], "partial")
        self.assertEqual(rows[2]["decision_id"],
                         "'" + '=HYPERLINK("https://example.invalid")')
        self.assertEqual(rows[2]["filled_base"], "2.0")

    def test_portfolio_report_csv_rejects_non_paper_report(self):
        from bitpin.portfolio_replay import portfolio_replay_report_to_csv

        report = {
            "schema_version": 1,
            "status": "completed",
            "execution_mode": "live",
            "order_authorized": False,
            "symbol_rows": [],
            "fill_rows": [],
        }
        with self.assertRaises(PortfolioReplayError):
            portfolio_replay_report_to_csv(report)



    def test_portfolio_replay_stress_suite_compares_independent_cost_scenarios(self):
        from bitpin.portfolio_replay import run_portfolio_replay_stress_suite
        events = [book("AAA_USDT", 101, bid=9.9, ask=10.1),
                  book("AAA_USDT", 103, bid=10.9, ask=11.1)]
        decisions = [
            {"decision_received_at": 100, "symbol": "AAA_USDT", "side": "buy", "quantity": 1},
            {"decision_received_at": 102, "symbol": "AAA_USDT", "side": "sell", "quantity": 1},
        ]
        result = run_portfolio_replay_stress_suite(
            events, decisions, 100,
            [{"name": "zero-fee", "fee": 0}, {"name": "higher-fee", "fee": 0.01}],
            max_book_age_seconds=5,
        )
        self.assertEqual(result["status"], "completed_paper_replay_stress_suite")
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertIs(result["order_authorized"], False)
        self.assertEqual(result["scenario_count"], 2)
        low, high = result["scenarios"]
        self.assertEqual((low["fill_count"], high["fill_count"]), (2, 2))
        self.assertGreater(high["fees_paid"], low["fees_paid"])
        self.assertLess(high["final_equity"], low["final_equity"])
        self.assertIn("not compounded", result["aggregation"])

    def test_portfolio_replay_stress_suite_rejects_ambiguous_scenarios(self):
        from bitpin.portfolio_replay import run_portfolio_replay_stress_suite
        for scenarios in ([], [{"name": "same"}, {"name": "same"}],
                          [{"name": "bad", "slippage": 0.1}], [{"name": " "} ]):
            with self.subTest(scenarios=scenarios):
                with self.assertRaises(PortfolioReplayError):
                    run_portfolio_replay_stress_suite([], [], 100, scenarios)


    def test_research_report_portfolio_stress_suite_reuses_same_paper_decisions(self):
        report = {
            "generated_at": 100,
            "paper_candidate_shortlist": [{
                "symbol": "AAA_USDT", "paper_eligible": True,
                "order_authorized": False,
            }],
            "candidates": [{
                "symbol": "AAA_USDT",
                "screening": {"eligible_for_paper": True, "order_authorized": False},
                "snapshot": {
                    "execution_mode": "paper_only", "order_authorized": False,
                    "best_ask": 10.1,
                },
            }],
        }
        events = [book("AAA_USDT", 101, bid=9.9, ask=10.1)]
        result = run_research_report_portfolio_stress_suite(
            report, events, "USDT", 100,
            [{"name": "base", "fee": 0}, {"name": "costly", "fee": 0.01}],
            fee=0, max_book_age_seconds=5,
        )
        self.assertEqual(result["status"], "completed_paper_replay_stress_suite")
        self.assertEqual(result["quote_asset"], "USDT")
        self.assertEqual(len(result["paper_decisions"]), 1)
        self.assertEqual(result["paper_decisions"][0]["symbol"], "AAA_USDT")
        self.assertIn("identical paper decisions", result["decision_policy"])
        base, costly = result["scenarios"]
        self.assertEqual((base["fill_count"], costly["fill_count"]), (1, 1))
        self.assertGreater(base["final_equity"], costly["final_equity"])
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["execution_mode"], "paper_only")

    def test_research_report_portfolio_stress_suite_rejects_non_eligible_rows(self):
        report = {
            "generated_at": 100,
            "paper_candidate_shortlist": [{
                "symbol": "AAA_USDT", "paper_eligible": True,
                "order_authorized": False,
            }],
            "candidates": [{
                "symbol": "AAA_USDT",
                "screening": {"eligible_for_paper": False, "order_authorized": False},
                "snapshot": {
                    "execution_mode": "paper_only", "order_authorized": False,
                    "best_ask": 10.1,
                },
            }],
        }
        result = run_research_report_portfolio_stress_suite(
            report, [], "USDT", 100, [{"name": "base"}], fee=0,
        )
        self.assertEqual(result["paper_decisions"], [])
        self.assertEqual(result["scenarios"][0]["fill_count"], 0)


if __name__ == "__main__":
    unittest.main()
