"""Tests for the fail-closed paper-first runtime boundary."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.broker import PaperBroker
from bitpin.paper_first import PaperOnlyRuntimeError, run_paper_cycle, validate_paper_runner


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
    def paper_broker(self):
        # The runtime boundary only checks concrete type and immutable class mode;
        # no account, network, order book, or filesystem is needed for this unit test.
        return PaperBroker.__new__(PaperBroker)

    def test_accepts_concrete_paper_broker_and_runs_one_cycle(self):
        runner = FakeRunner(self.paper_broker(), result={"status": "paper"})
        self.assertEqual(run_paper_cycle(runner), {"status": "paper"})
        self.assertEqual(runner.calls, 1)

    def test_rejects_paper_broker_subclass(self):
        class ExtendedPaperBroker(PaperBroker):
            pass
        runner = FakeRunner(ExtendedPaperBroker.__new__(ExtendedPaperBroker))
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_duck_typed_broker(self):
        class Lookalike:
            mode = "paper"
        runner = FakeRunner(Lookalike())
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_runner_live_mode_even_with_paper_broker(self):
        runner = FakeRunner(self.paper_broker(), mode="live")
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rechecks_broker_before_every_cycle(self):
        runner = FakeRunner(self.paper_broker())
        runner.broker = object()
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)
        self.assertEqual(runner.calls, 0)

    def test_rejects_missing_cycle_method(self):
        runner = mock.Mock()
        runner.broker = self.paper_broker()
        runner.mode = "paper"
        runner.run_once = None
        with self.assertRaises(PaperOnlyRuntimeError):
            run_paper_cycle(runner)

    def test_validate_returns_none_for_valid_runner(self):
        self.assertIsNone(validate_paper_runner(FakeRunner(self.paper_broker())))


if __name__ == "__main__":
    unittest.main()
