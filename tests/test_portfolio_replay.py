import unittest
from types import SimpleNamespace

from bitpin.portfolio_replay import (
    PortfolioReplayError, simulate_portfolio_replay,
    simulate_portfolio_journal_replay,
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


if __name__ == "__main__":
    unittest.main()
