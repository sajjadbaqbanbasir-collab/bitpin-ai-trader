"""Fail-closed entry point for research cycles that must remain paper-only.

This module deliberately does not modify Runner's general paper/live execution path.
Call run_paper_cycle(runner) from a paper-first research workflow. The guard is
re-evaluated immediately before each cycle so replacing the broker after wrapper
construction cannot silently enable live execution.
"""
from .broker import PaperBroker
from .runner import Runner


class PaperOnlyRuntimeError(RuntimeError):
    """The supplied runner is not backed by the concrete simulated broker."""


def validate_paper_runner(runner):
    """Return None only for an actual PaperBroker in paper mode."""
    if type(runner) is not Runner:
        raise PaperOnlyRuntimeError("paper-first workflow requires the concrete bitpin.runner.Runner")
    broker = getattr(runner, "broker", None)
    mode = getattr(runner, "mode", None)
    if type(broker) is not PaperBroker:
        raise PaperOnlyRuntimeError(
            "paper-first workflow requires bitpin.broker.PaperBroker; "
            "live, base, missing, and duck-typed brokers are rejected"
        )
    if getattr(broker, "mode", None) != "paper" or mode != "paper":
        raise PaperOnlyRuntimeError(
            "paper-first workflow requires both broker.mode and runner.mode to equal 'paper'"
        )
    return None


def guard_paper_runner(runner):
    """Install a fail-closed check at the Runner cycle boundary.

    The wrapper preserves Runner.run_once semantics (including retry and loop
    behavior) while rechecking the concrete broker and both paper modes before
    every attempted cycle. It must be installed by the paper CLI before run().
    """
    validate_paper_runner(runner)
    original_cycle = getattr(runner, "run_once", None)
    if not callable(original_cycle):
        raise PaperOnlyRuntimeError("runner does not expose run_once()")

    def guarded_cycle():
        validate_paper_runner(runner)
        return original_cycle()

    runner.run_once = guarded_cycle
    return runner


def run_paper_cycle(runner):
    """Run exactly one Runner cycle, but only after a fresh paper-only check.

    The wrapped Runner may still be configured for dry_run=True (preview only)
    or dry_run=False (simulated PaperBroker fills). It can never use LiveBroker.
    """
    validate_paper_runner(runner)
    cycle = getattr(runner, "run_once", None)
    if not callable(cycle):
        raise PaperOnlyRuntimeError("runner does not expose run_once()")
    # No await or other callback is allowed between validation and invocation.
    return cycle()
