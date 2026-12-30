"""Behavior, ledger, and isolation tests for the paper-only staged fill simulation."""
import ast
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal

from bitpin import execution_feasibility
from bitpin import paper_fill_simulation as simulation
from bitpin.paper_fill_simulation import (
    FILL_STATUSES, MAX_LATENCY_SECONDS, MODEL_VERSION, REFUSED_STATUSES,
    JsonlPaperFillLedger, PaperFillLedgerError, fill_id, simulate_staged_fill,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE_PATH = os.path.join(ROOT, "bitpin", "paper_fill_simulation.py")


def _snapshot(**overrides):
    snapshot = {
        "symbol": "DOGE_USDT",
        "observed_at": 995.0,
        "mid_price": Decimal("100"),
        "bid_levels": (("99", "1"), ("98", "2")),
        "ask_levels": (("100", "1"), ("101", "2")),
        "depth_levels": 10,
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    snapshot.update(overrides)
    return snapshot


def _intent(**overrides):
    intent = {
        "symbol": "DOGE_USDT",
        "notional_quote": "150",
        "decision_at": 1000.0,
        "side": "buy",
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    intent.update(overrides)
    return intent


def _canonical(value):
    return json.dumps(value, sort_keys=True, default=str)


class IntentGateTests(unittest.TestCase):
    def test_paper_only_taker_buy_intent_is_simulated(self):
        result = simulate_staged_fill(_snapshot(), _intent(), latency_seconds=2.0)
        self.assertIn(result["status"], FILL_STATUSES)
        self.assertEqual(result["model_version"], MODEL_VERSION)
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["decision_at"], 1000.0)
        self.assertEqual(result["fill_attempt_at"], 1002.0)
        self.assertEqual(result["target_notional_quote"], Decimal("150"))
        self.assertEqual([stage["stage"] for stage in result["stages"]],
                         ["intent", "latency", "participation", "cost_model"])
        self.assertTrue(all(stage["status"] == "passed" for stage in result["stages"]))

    def test_live_execution_mode_is_refused_without_a_cost_model_run(self):
        result = simulate_staged_fill(_snapshot(), _intent(execution_mode="live"))
        self.assertEqual(result["status"], "refused_non_paper_intent")
        self.assertIsNone(result["execution"])
        self.assertEqual(result["stages"][0]["status"], "refused")
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_authorized_intent_is_refused(self):
        result = simulate_staged_fill(_snapshot(), _intent(order_authorized=True))
        self.assertEqual(result["status"], "refused_non_paper_intent")

    def test_missing_execution_mode_is_refused(self):
        intent = _intent()
        intent.pop("execution_mode")
        self.assertEqual(simulate_staged_fill(_snapshot(), intent)["status"],
                         "refused_non_paper_intent")

    def test_missing_authorization_flag_is_refused(self):
        intent = _intent()
        intent.pop("order_authorized")
        self.assertEqual(simulate_staged_fill(_snapshot(), intent)["status"],
                         "refused_non_paper_intent")

    def test_extra_intent_fields_are_refused(self):
        for field in ("api_key", "credential_path", "order_type", "limit_price"):
            with self.subTest(field=field):
                result = simulate_staged_fill(_snapshot(), _intent(**{field: "x"}))
                self.assertEqual(result["status"], "refused_unknown_intent_field")
                self.assertIn(field, result["reason"])

    def test_non_buy_side_is_refused(self):
        self.assertEqual(simulate_staged_fill(_snapshot(), _intent(side="sell"))["status"],
                         "refused_invalid_intent")

    def test_invalid_symbol_notional_and_decision_are_refused(self):
        cases = {
            "symbol": ("do ge", "refused_invalid_intent"),
            "notional_quote": ("0", "refused_invalid_intent"),
            "decision_at": ("not-a-time", "refused_invalid_intent"),
            "decision_at_zero": (0, "refused_invalid_intent"),
        }
        for name, (value, expected) in cases.items():
            field = "decision_at" if name == "decision_at_zero" else name
            with self.subTest(case=name):
                result = simulate_staged_fill(_snapshot(), _intent(**{field: value}))
                self.assertEqual(result["status"], expected)

    def test_non_mapping_intent_is_refused(self):
        self.assertEqual(simulate_staged_fill(_snapshot(), ["buy"])["status"],
                         "refused_invalid_intent")

    def test_every_refusal_keeps_paper_only_flags(self):
        for intent in ({}, _intent(execution_mode="live"), _intent(side="sell")):
            with self.subTest(intent=intent):
                result = simulate_staged_fill(_snapshot(), intent)
                self.assertIn(result["status"], REFUSED_STATUSES)
                self.assertEqual(result["execution_mode"], "paper_only")
                self.assertFalse(result["order_authorized"])


class LatencyAndFreshnessTests(unittest.TestCase):
    def test_stale_at_fill_time_is_refused_even_when_fresh_at_decision(self):
        fresh_at_decision = simulate_staged_fill(
            _snapshot(observed_at=1000.0), _intent(decision_at=1004.0),
            latency_seconds=0.0, max_snapshot_age_seconds=10.0)
        self.assertIn(fresh_at_decision["status"], FILL_STATUSES)
        stale_at_fill = simulate_staged_fill(
            _snapshot(observed_at=1000.0), _intent(decision_at=1004.0),
            latency_seconds=8.0, max_snapshot_age_seconds=10.0)
        self.assertEqual(stale_at_fill["status"], "refused_stale_at_fill")
        self.assertEqual(stale_at_fill["fill_attempt_at"], 1012.0)
        self.assertIsNone(stale_at_fill["filled_base"])
        self.assertEqual(stale_at_fill["stages"][-1]["status"], "not_reached")

    def test_snapshot_after_the_fill_attempt_is_refused_as_future_data(self):
        result = simulate_staged_fill(_snapshot(observed_at=1005.0),
                                      _intent(decision_at=1000.0), latency_seconds=2.0)
        self.assertEqual(result["status"], "refused_stale_at_fill")
        self.assertIn("future", result["reason"])

    def test_snapshot_without_timestamp_is_refused(self):
        snapshot = _snapshot()
        snapshot.pop("observed_at")
        self.assertEqual(simulate_staged_fill(snapshot, _intent())["status"],
                         "refused_invalid_snapshot")

    def test_snapshot_symbol_mismatch_is_refused(self):
        result = simulate_staged_fill(_snapshot(symbol="PEPE_USDT"), _intent())
        self.assertEqual(result["status"], "refused_invalid_snapshot")
        self.assertIn("symbol", result["reason"])

    def test_non_mapping_snapshot_is_refused(self):
        self.assertEqual(simulate_staged_fill(None, _intent())["status"],
                         "refused_invalid_snapshot")

    def test_invalid_latency_configuration_raises(self):
        for value in (-1, MAX_LATENCY_SECONDS + 1, float("nan"), True, "2"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    simulate_staged_fill(_snapshot(), _intent(), latency_seconds=value)


class ParticipationTests(unittest.TestCase):
    def test_queue_ahead_ratio_reduces_the_simulated_fill(self):
        shallow = _snapshot(ask_levels=(("100", "1.0"),), bid_levels=(("99", "5"),))
        without_queue = simulate_staged_fill(
            shallow, _intent(notional_quote="100"), latency_seconds=0.0,
            queue_ahead_ratio="0")
        with_half_queue = simulate_staged_fill(
            shallow, _intent(notional_quote="100"), latency_seconds=0.0,
            queue_ahead_ratio="0.5")
        self.assertEqual(without_queue["status"], "filled")
        self.assertEqual(without_queue["filled_base"], Decimal("1"))
        self.assertEqual(with_half_queue["status"], "partial_fill")
        self.assertTrue(with_half_queue["partial_fill"])
        self.assertEqual(with_half_queue["filled_base"], Decimal("0.5"))
        self.assertLess(with_half_queue["spent_quote"], without_queue["spent_quote"])

    def test_depth_limited_partial_fill_is_named(self):
        result = simulate_staged_fill(
            _snapshot(ask_levels=(("100", "1"),), bid_levels=(("99", "1"),)),
            _intent(notional_quote="500"), latency_seconds=0.0, queue_ahead_ratio="0")
        self.assertEqual(result["status"], "partial_fill")
        self.assertTrue(result["partial_fill"])
        self.assertEqual(result["filled_base"], Decimal("1"))

    def test_full_queue_ahead_leaves_nothing_to_simulate(self):
        result = simulate_staged_fill(_snapshot(), _intent(), queue_ahead_ratio="1")
        self.assertEqual(result["status"], "refused_no_queue_access")
        self.assertEqual([stage["stage"] for stage in result["stages"]],
                         ["intent", "latency", "participation", "cost_model"])
        self.assertEqual(result["stages"][2]["status"], "refused")
        self.assertEqual(result["stages"][3]["status"], "not_reached")

    def test_queue_ratio_outside_the_unit_interval_raises(self):
        for value in ("-0.1", "1.1", "nan", 0.5, None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    simulate_staged_fill(_snapshot(), _intent(), queue_ahead_ratio=value)

    def test_unusable_book_levels_are_refused_not_guessed(self):
        bad = _snapshot(ask_levels=(("100", "0"),))
        result = simulate_staged_fill(bad, _intent())
        self.assertEqual(result["status"], "refused_invalid_snapshot")
        self.assertIn("positive", result["reason"])


class CostModelReuseTests(unittest.TestCase):
    def test_flat_book_without_queue_ahead_matches_the_two_taker_fees(self):
        flat = _snapshot(ask_levels=(("100", "5"),), bid_levels=(("100", "5"),),
                         mid_price=Decimal("100"))
        result = simulate_staged_fill(
            flat, _intent(notional_quote="100"), latency_seconds=0.0,
            queue_ahead_ratio="0")
        self.assertEqual(result["status"], "filled")
        self.assertEqual(result["total_round_trip_cost_bps"], Decimal("70.0000"))
        self.assertEqual(result["net_quote"], Decimal("-0.7000"))
        direct = execution_feasibility.simulate_round_trip(flat, "100", 1000.0)
        self.assertEqual(result["entry_vwap"], direct["entry_vwap"])
        self.assertEqual(result["total_round_trip_cost_bps"],
                         direct["total_round_trip_cost_bps"])

    def test_cost_model_result_is_preserved_inside_the_stage_result(self):
        result = simulate_staged_fill(_snapshot(), _intent(), latency_seconds=0.0)
        self.assertEqual(result["execution"]["model_version"],
                         execution_feasibility.MODEL_VERSION)
        self.assertEqual(result["execution"]["execution_mode"], "paper_only")
        self.assertFalse(result["execution"]["order_authorized"])

    def test_recorded_snapshot_is_not_mutated(self):
        snapshot = _snapshot()
        before = _canonical(snapshot)
        simulate_staged_fill(snapshot, _intent(), queue_ahead_ratio="0.5")
        self.assertEqual(_canonical(snapshot), before)


class DeterminismTests(unittest.TestCase):
    def test_equal_input_produces_an_identical_result_and_fill_id(self):
        first = simulate_staged_fill(_snapshot(), _intent(), latency_seconds=3.0)
        second = simulate_staged_fill(_snapshot(), _intent(), latency_seconds=3.0)
        self.assertEqual(_canonical(first), _canonical(second))
        self.assertEqual(fill_id(first), fill_id(second))

    def test_different_decisions_produce_different_fill_ids(self):
        first = simulate_staged_fill(_snapshot(), _intent(), latency_seconds=3.0)
        second = simulate_staged_fill(_snapshot(), _intent(decision_at=1001.0),
                                      latency_seconds=3.0)
        self.assertNotEqual(fill_id(first), fill_id(second))
        third = simulate_staged_fill(_snapshot(), _intent(), latency_seconds=4.0)
        self.assertNotEqual(fill_id(first), fill_id(third))

    def test_stage_assumptions_and_limitations_are_explicit(self):
        result = simulate_staged_fill(_snapshot(), _intent())
        joined = " ".join(result["assumptions"]).lower()
        self.assertIn("queue_ahead_ratio", joined)
        self.assertIn("latency", joined)
        limitations = " ".join(result["limitations"]).lower()
        self.assertIn("never", limitations)
        self.assertIn("order authorization", limitations)


class IsolationTests(unittest.TestCase):
    FORBIDDEN = ("broker", "runner", "notify", "paper_first", "llm", "capital",
                 "risk", "api", "markets", "wallet_context", "personal_wallets")

    def _imports(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                found.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("bitpin"):
                found.add(node.module.split(".")[1])
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("bitpin."):
                        parts = alias.name.split(".")
                        found.add(parts[1] if len(parts) > 1 else "")
        return found

    def test_module_imports_only_the_cost_model(self):
        self.assertEqual(self._imports(), {"execution_feasibility"})

    def test_module_reaches_no_execution_or_network_module(self):
        self.assertEqual(self._imports() & set(self.FORBIDDEN), set())

    def test_importing_the_module_loads_no_execution_path(self):
        forbidden = ["bitpin.%s" % name for name in self.FORBIDDEN]
        code = (
            "import sys\n"
            "import bitpin.paper_fill_simulation\n"
            "print(','.join(name for name in %r if name in sys.modules))\n"
            % (forbidden,)
        )
        completed = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
            env=dict(os.environ, PYTHONPATH=ROOT), check=True,
        )
        self.assertEqual(completed.stdout.strip(), "")

    def test_module_source_names_no_order_endpoint(self):
        with open(MODULE_PATH, encoding="utf-8") as handle:
            source = handle.read()
        for token in ("create_order", "place_order", "withdraw", "deposit",
                      "transfer", "LiveBroker", "requests.", "urllib", "socket"):
            with self.subTest(token=token):
                self.assertNotIn(token, source)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "fills.jsonl")

    def _filled(self):
        return simulate_staged_fill(_snapshot(), _intent(), latency_seconds=2.0)

    def test_fill_is_appended_with_private_permissions(self):
        ledger = JsonlPaperFillLedger(self.path)
        outcome = ledger.append(self._filled(), recorded_at=2000)
        self.assertEqual(outcome["status"], "appended")
        self.assertEqual(outcome["execution_mode"], "paper_only")
        self.assertFalse(outcome["order_authorized"])
        state = ledger.inspect()
        self.assertEqual(state["status"], "clean")
        self.assertEqual(len(state["records"]), 1)
        record = state["records"][0]
        self.assertEqual(record["symbol"], "DOGE_USDT")
        self.assertEqual(record["status"], "filled")
        self.assertEqual(record["execution_mode"], "paper_only")
        self.assertFalse(record["order_authorized"])
        mode = stat.S_IMODE(os.stat(self.path).st_mode)
        self.assertEqual(mode & 0o777, 0o600)

    def test_repeated_fill_is_idempotent_across_record_times(self):
        ledger = JsonlPaperFillLedger(self.path)
        ledger.append(self._filled(), recorded_at=2000)
        second = ledger.append(self._filled(), recorded_at=3000)
        self.assertEqual(second["status"], "duplicate")
        self.assertEqual(len(ledger.inspect()["records"]), 1)

    def test_conflicting_record_for_the_same_fill_identity_is_refused(self):
        ledger = JsonlPaperFillLedger(self.path)
        ledger.append(self._filled(), recorded_at=2000)
        tampered = self._filled()
        tampered["status"] = "partial_fill"
        with self.assertRaises(PaperFillLedgerError):
            ledger.append(tampered, recorded_at=3000)

    def test_refused_result_is_not_journaled(self):
        ledger = JsonlPaperFillLedger(self.path)
        refused = simulate_staged_fill(_snapshot(), _intent(execution_mode="live"))
        with self.assertRaises(PaperFillLedgerError):
            ledger.append(refused)
        self.assertFalse(os.path.exists(self.path))

    def test_non_paper_result_is_not_journaled(self):
        ledger = JsonlPaperFillLedger(self.path)
        tampered = self._filled()
        tampered["execution_mode"] = "live"
        with self.assertRaises(PaperFillLedgerError):
            ledger.append(tampered)

    def test_authorized_result_is_not_journaled(self):
        ledger = JsonlPaperFillLedger(self.path)
        tampered = self._filled()
        tampered["order_authorized"] = True
        with self.assertRaises(PaperFillLedgerError):
            ledger.append(tampered)

    def test_truncated_final_line_blocks_append_until_repaired(self):
        ledger = JsonlPaperFillLedger(self.path)
        ledger.append(self._filled(), recorded_at=2000)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write('{"schema_version":1,"fill_id"')
        self.assertTrue(ledger.inspect()["truncated_final_line"])
        with self.assertRaises(PaperFillLedgerError):
            ledger.append(self._filled(), recorded_at=3000)

    def test_corrupt_line_blocks_append(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{not json}\n")
        ledger = JsonlPaperFillLedger(self.path)
        with self.assertRaises(PaperFillLedgerError):
            ledger.append(self._filled())

    def test_tampered_record_fails_identity_validation(self):
        ledger = JsonlPaperFillLedger(self.path)
        ledger.append(self._filled(), recorded_at=2000)
        state = ledger.inspect()
        record = dict(state["records"][0])
        record["spent_quote"] = record["spent_quote"] + 1
        with self.assertRaises(PaperFillLedgerError):
            simulation._validate_record(record)

    def test_missing_parent_directory_is_rejected(self):
        with self.assertRaises(PaperFillLedgerError):
            JsonlPaperFillLedger(os.path.join(self.tmp.name, "missing", "fills.jsonl"))


if __name__ == "__main__":
    unittest.main()
