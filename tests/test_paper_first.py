"""Tests for the fail-closed paper-first runtime boundary."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from bitpin.broker import LiveBroker, PaperBroker
from bitpin.runner import Runner
from bitpin.paper_first import PaperOnlyRuntimeError, guard_paper_runner, run_paper_cycle, validate_paper_runner
from test_runner import FixedWeights, RunnerBase


class FakeRunner:
    def __init__(self, broker, mode="paper", result=None):
        self.broker = broker
        self.mode = mode
        self.result = result
        self.calls = 0

    def run_once(self):
        self.calls += 1
        return self.result


class PaperFirstRuntimeTests(unittest.TestCase):
    def real_runner(self, broker, mode="paper", result=None):
        runner = Runner.__new__(Runner)
        runner.broker = broker
        runner.mode = mode
        runner.calls = 0
        runner.run_once = lambda: {"status": "paper"}
        return runner

    def paper_broker(self):
        # The runtime boundary only checks concrete type and immutable class mode;
        # no account, network, order book, or filesystem is needed for this unit test.
        return PaperBroker.__new__(PaperBroker)

    def test_accepts_real_runner_with_concrete_paper_broker(self):
        runner = self.real_runner(self.paper_broker())
        self.assertEqual(run_paper_cycle(runner), {"status": "paper"})

    def test_rejects_live_broker_on_real_runner(self):
        runner = self.real_runner(LiveBroker.__new__(LiveBroker))
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)

    def test_rejects_fake_runner_even_with_paper_broker(self):
        runner = FakeRunner(self.paper_broker())
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_paper_broker_subclass(self):
        class ExtendedPaperBroker(PaperBroker):
            pass
        runner = self.real_runner(ExtendedPaperBroker.__new__(ExtendedPaperBroker))
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_duck_typed_broker(self):
        class Lookalike:
            mode = "paper"
        runner = self.real_runner(Lookalike())
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_runner_live_mode_even_with_paper_broker(self):
        runner = self.real_runner(self.paper_broker(), mode="live")
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rechecks_broker_before_every_cycle(self):
        runner = self.real_runner(self.paper_broker())
        runner.broker = object()
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_runner_without_broker(self):
        runner = self.real_runner(self.paper_broker())
        del runner.broker
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_runner_without_explicit_paper_mode(self):
        runner = self.real_runner(self.paper_broker())
        del runner.mode
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_missing_cycle_method(self):
        runner = self.real_runner(self.paper_broker())
        runner.run_once = None
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)

    def test_validate_returns_none_for_valid_runner(self):
        self.assertIsNone(validate_paper_runner(self.real_runner(self.paper_broker())))

    def test_guard_rechecks_broker_before_each_run_once_attempt(self):
        runner = self.real_runner(self.paper_broker())
        calls = []
        runner.run_once = lambda: calls.append("cycle") or {"status": "ok"}
        guard_paper_runner(runner)
        self.assertEqual(runner.run_once(), {"status": "ok"})
        self.assertEqual(calls, ["cycle"])
        runner.broker = object()
        with self.assertRaises(PaperOnlyRuntimeError):
            runner.run_once()
        self.assertEqual(calls, ["cycle"])


class PaperFirstRealIntegrationTests(RunnerBase):
    def test_real_runner_constructor_and_real_paper_broker_run_one_simulated_cycle(self):
        runner = self.runner(FixedWeights())
        self.assertIs(type(runner), Runner)
        self.assertIs(type(runner.broker), PaperBroker)
        self.assertEqual(runner.mode, "paper")
        self.assertEqual(runner.broker.mode, "paper")
        # This integration fixture uses only injected synthetic market data.
        # PaperBroker has no authenticated client and no live-order transport.
        self.assertNotIn("client", runner.broker.__dict__)
        self.assertIsNone(runner.broker._range_source)

        # If any code path accidentally tries to use LiveBroker order methods,
        # fail immediately. The actual PaperBroker uses only synthetic candles
        # and an in-memory order book supplied by RunnerBase.
        with (
            mock.patch.object(LiveBroker, "market_buy", side_effect=AssertionError("live buy attempted")),
            mock.patch.object(LiveBroker, "market_sell", side_effect=AssertionError("live sell attempted")),
            mock.patch.object(LiveBroker, "place_limit", side_effect=AssertionError("live limit attempted")),
        ):
            report = run_paper_cycle(runner)

        self.assertEqual(report["status"], "ok")
        self.assertEqual([(fill["side"], fill["symbol"]) for fill in report["fills"]],
                         [("buy", "AAA_IRT"), ("buy", "BBB_IRT")])
        self.assertGreater(runner.broker.balances()["AAA"], 0)
        self.assertGreater(runner.broker.balances()["BBB"], 0)


if __name__ == "__main__":
    unittest.main()
