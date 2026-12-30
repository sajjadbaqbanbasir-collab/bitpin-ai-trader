"""Tests for the fail-closed paper-first runtime boundary."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from bitpin.broker import LiveBroker, PaperBroker
from bitpin.runner import Runner
from bitpin.paper_first import PaperOnlyRuntimeError, guard_paper_runner, run_paper_cycle, validate_paper_runner
from test_runner import FixedWeights, RunnerBase
import scripts.run_bot as cli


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


class PaperCliGuardIntegrationTests(unittest.TestCase):
    def test_cmd_paper_installs_guard_before_shared_run_entrypoint(self):
        args = SimpleNamespace(
            brain=False, test_kimi_reply=None, test_kimi_news=None, dry_run=True,
            reset_paper=False, log_level="ERROR", fill_through=None,
            capital_irt=None, once=True, max_wait=0, kimi_config=None,
        )
        cfg = {"state_dir": "unused-paper-state", "base_url": "https://example.invalid",
               "fee_rate": "0.0035"}
        observed = {}

        def runner_init(instance, strategy, supplied_broker, risk, config, state_dir, mode, **kwargs):
            instance.broker = supplied_broker
            instance.mode = mode
            instance.run_once = lambda: {"status": "guarded-cycle"}

        def fake_run(runner, run_args, state_dir, dry_run):
            observed["runner"] = runner
            observed["cycle_result"] = runner.run_once()
            return 0

        with (
            mock.patch.object(cli, "build_config", return_value=cfg),
            mock.patch.object(cli, "setup_logging"),
            mock.patch.object(cli, "make_strategy", return_value=FixedWeights()),
            mock.patch.object(cli, "BitpinClient", return_value=object()),
            mock.patch.object(cli, "MarketCache", return_value=object()),
            mock.patch.object(PaperBroker, "__init__", return_value=None),
            mock.patch.object(Runner, "__init__", runner_init),
            mock.patch.object(cli, "make_risk", return_value=object()),
            mock.patch.object(cli, "run", side_effect=fake_run),
            mock.patch.object(cli, "guard_paper_runner", wraps=guard_paper_runner) as guard,
        ):
            self.assertEqual(cli.cmd_paper(args), 0)

        guard.assert_called_once()
        self.assertIs(type(observed["runner"]), Runner)
        self.assertIs(type(observed["runner"].broker), PaperBroker)
        self.assertEqual(observed["runner"].mode, "paper")
        self.assertEqual(observed["cycle_result"], {"status": "guarded-cycle"})


    def test_cmd_paper_refuses_to_run_when_guard_rejects_runner(self):
        args = SimpleNamespace(
            brain=False, test_kimi_reply=None, test_kimi_news=None, dry_run=True,
            reset_paper=False, log_level="ERROR", fill_through=None,
            capital_irt=None, once=True, max_wait=0, kimi_config=None,
        )
        cfg = {"state_dir": "unused-paper-state", "base_url": "https://example.invalid",
               "fee_rate": "0.0035"}

        with (
            mock.patch.object(cli, "build_config", return_value=cfg),
            mock.patch.object(cli, "setup_logging"),
            mock.patch.object(cli, "make_strategy", return_value=FixedWeights()),
            mock.patch.object(cli, "BitpinClient", return_value=object()),
            mock.patch.object(cli, "MarketCache", return_value=object()),
            mock.patch.object(PaperBroker, "__init__", return_value=None),
            mock.patch.object(Runner, "__init__", lambda instance, *a, **k: None),
            mock.patch.object(cli, "make_risk", return_value=object()),
            mock.patch.object(cli, "guard_paper_runner",
                              side_effect=PaperOnlyRuntimeError("simulated guard rejection")),
            mock.patch.object(cli, "run") as run,
        ):
            with self.assertRaises(SystemExit) as raised:
                cli.cmd_paper(args)

        self.assertEqual(raised.exception.code, cli.EXIT_CONFIG)
        run.assert_not_called()


class LiveCliDisabledTests(unittest.TestCase):
    def test_live_confirmation_and_live_cancel_commands_fail_closed(self):
        with self.assertRaises(SystemExit):
            cli.cmd_live(SimpleNamespace())
        with self.assertRaises(SystemExit):
            cli.cmd_confirm_live(SimpleNamespace())
        with self.assertRaises(SystemExit):
            cli.cmd_cancel_resting(SimpleNamespace(mode="live"))


if __name__ == "__main__":
    unittest.main()
