"""Run 13: recorded journal book evidence must reach the staged paper fill model.

The adapter is pinned on three axes: the snapshot it emits is exactly the
``simulate_staged_fill`` contract, every unusable record is a named refusal
attributed to the adapter rather than to the cost model, and the module cannot
reach a broker, runner, wallet, notification, network, or credential import.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin import journal_staged_fill as adapter  # noqa: E402
from bitpin.journal_staged_fill import (  # noqa: E402
    JournalReadError, adapt_journal_record, read_journal,
)
from bitpin.paper_fill_simulation import (  # noqa: E402
    STATUS_FILLED, STATUS_PARTIAL_FILL, STATUS_REFUSED_COST_MODEL,
    simulate_staged_fill,
)
from scripts import paper_fill_sim  # noqa: E402
from scripts.paper_fill_sim import EXIT_INVALID_INPUT, EXIT_OK, main  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = 1000.0
SNAPSHOT_FIELDS = frozenset((
    "symbol", "observed_at", "mid_price", "ask_levels", "bid_levels",
    "depth_levels",
))


def _payload(**overrides):
    payload = {
        "symbol": "DOGE_USDT",
        "bids": [["99", "2"], ["98", "4"]],
        "asks": [["100", "2"], ["101", "4"]],
        "timestamp": NOW - 5.5,
    }
    payload.update(overrides)
    return payload


def _record(**overrides):
    record = {
        "schema_version": 1,
        "event_id": "0f4b4b6e-1d5b-4a5c-9f5f-000000000001",
        "source": "bitpin_public_market",
        "event_type": "websocket_order_book_snapshot",
        "symbol": "DOGE_USDT",
        "received_at": NOW - 5.0,
        "source_timestamp": NOW - 5.5,
        "payload": _payload(),
        "status": "recorded",
    }
    record.update(overrides)
    return record


def _adapt(record, **kwargs):
    kwargs.setdefault("now", NOW)
    kwargs.setdefault("mid_price_policy", adapter.MID_POLICY_ALLOW_BOOK_DERIVED)
    return adapt_journal_record(record, **kwargs)


def _intent(notional="150", decision_at=None, symbol="DOGE_USDT"):
    return {
        "symbol": symbol,
        "notional_quote": notional,
        "decision_at": (NOW - 4.0) if decision_at is None else decision_at,
        "side": "buy",
        "execution_mode": "paper_only",
        "order_authorized": False,
    }


class ContractTests(unittest.TestCase):
    def test_adapted_snapshot_is_exactly_the_staged_fill_contract(self):
        result = _adapt(_record())
        self.assertEqual(result["status"], adapter.STATUS_ADAPTED)
        self.assertIsNone(result["reason"])
        self.assertEqual(set(result["snapshot"]), SNAPSHOT_FIELDS)
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_observed_at_is_the_journal_receive_time(self):
        result = _adapt(_record(received_at=NOW - 7.25, source_timestamp=NOW - 9.0))
        self.assertEqual(result["snapshot"]["observed_at"], NOW - 7.25)
        self.assertEqual(result["provenance"]["source_timestamp"], NOW - 9.0)
        self.assertNotEqual(result["snapshot"]["observed_at"],
                            result["provenance"]["source_timestamp"])

    def test_json_numeric_levels_become_text_levels(self):
        payload = _payload(bids=[[99, 2], [98.5, 4]], asks=[[99.75, 1.5], [101, 4]])
        result = _adapt(_record(payload=payload))
        self.assertEqual(result["status"], adapter.STATUS_ADAPTED)
        snapshot = result["snapshot"]
        for side in ("bid_levels", "ask_levels"):
            for price, amount in snapshot[side]:
                self.assertIsInstance(price, str)
                self.assertIsInstance(amount, str)
        self.assertEqual(snapshot["bid_levels"], [["99", "2"], ["98.5", "4"]])
        self.assertEqual(snapshot["ask_levels"], [["99.75", "1.5"], ["101", "4"]])

    def test_declared_mid_is_normalized_to_decimal(self):
        result = _adapt(_record(payload=_payload(mid_price="99.25")))
        self.assertEqual(result["status"], adapter.STATUS_ADAPTED)
        self.assertIsInstance(result["snapshot"]["mid_price"], Decimal)
        self.assertEqual(result["snapshot"]["mid_price"], Decimal("99.25"))
        self.assertEqual(result["provenance"]["mid_price_source"],
                         adapter.MID_SOURCE_RECORDED)

    def test_derived_mid_is_the_recorded_best_bid_and_ask_midpoint(self):
        result = _adapt(_record())
        self.assertEqual(result["snapshot"]["mid_price"], Decimal("99.5"))
        self.assertEqual(result["provenance"]["mid_price_source"],
                         adapter.MID_SOURCE_DERIVED)

    def test_depth_levels_reports_the_recorded_level_count(self):
        payload = _payload(bids=[["99", "2"]], asks=[["100", "1"], ["101", "1"], ["102", "1"]])
        result = _adapt(_record(payload=payload))
        self.assertEqual(result["snapshot"]["depth_levels"], 3)


class MidPriceTests(unittest.TestCase):
    def test_recorded_only_policy_refuses_a_record_without_a_mid(self):
        result = adapt_journal_record(_record(), now=NOW)
        self.assertEqual(result["status"], adapter.STATUS_REFUSED_MID_PRICE)
        self.assertIsNone(result["snapshot"])
        self.assertIn("never estimated", result["reason"])

    def test_float_mid_is_refused_at_the_adapter_boundary(self):
        result = _adapt(_record(payload=_payload(mid_price=99.25)))
        self.assertEqual(result["status"], adapter.STATUS_REFUSED_MID_PRICE)
        self.assertIn("float", result["reason"])

    def test_null_and_invalid_mids_are_refused(self):
        for value in (None, "abc", "", "NaN", "Infinity", "-1", "0", True, [1], 0):
            with self.subTest(mid=repr(value)):
                result = _adapt(_record(payload=_payload(mid_price=value)))
                self.assertEqual(result["status"],
                                 adapter.STATUS_REFUSED_MID_PRICE)

    def test_mid_outside_the_recorded_spread_is_refused(self):
        result = _adapt(_record(payload=_payload(mid_price="200")))
        self.assertEqual(result["status"], adapter.STATUS_REFUSED_MID_PRICE)
        self.assertIn("outside", result["reason"])

    def test_integer_mid_is_accepted_as_a_decimal(self):
        result = _adapt(_record(payload=_payload(bids=[["99", "2"]],
                                                asks=[["100", "1"]],
                                                mid_price=99)))
        self.assertEqual(result["status"], adapter.STATUS_ADAPTED)
        self.assertEqual(result["snapshot"]["mid_price"], Decimal("99"))

    def test_unknown_mid_policy_is_a_caller_error(self):
        with self.assertRaises(ValueError):
            adapt_journal_record(_record(), now=NOW, mid_price_policy="guess")

    def test_malformed_clock_is_a_caller_error(self):
        for now in (0, -1, "now", True, float("nan")):
            with self.subTest(now=repr(now)):
                with self.assertRaises(ValueError):
                    adapt_journal_record(_record(), now=now)


class ProvenanceTests(unittest.TestCase):
    def test_untrusted_provenance_is_refused(self):
        cases = (
            ({"schema_version": 2}, adapter.STATUS_REFUSED_SCHEMA_VERSION),
            ({"source": "bitpin_private_market"}, adapter.STATUS_REFUSED_SOURCE),
            ({"status": "pending"}, adapter.STATUS_REFUSED_STATUS),
            ({"event_type": "websocket_public_trade"},
             adapter.STATUS_REFUSED_EVENT_TYPE),
        )
        for override, expected in cases:
            with self.subTest(override=override):
                result = _adapt(_record(**override))
                self.assertEqual(result["status"], expected)
                self.assertIsNone(result["snapshot"])

    def test_every_allowlisted_book_event_type_is_accepted(self):
        for event_type in sorted(adapter.BOOK_EVENT_TYPES):
            with self.subTest(event_type=event_type):
                result = _adapt(_record(event_type=event_type))
                self.assertEqual(result["status"], adapter.STATUS_ADAPTED)

    def test_symbol_disagreement_is_refused(self):
        self.assertEqual(
            _adapt(_record(), symbol="PEPE_USDT")["status"],
            adapter.STATUS_REFUSED_SYMBOL)
        self.assertEqual(
            _adapt(_record(payload=_payload(symbol="PEPE_USDT")))["status"],
            adapter.STATUS_REFUSED_SYMBOL)
        self.assertEqual(
            _adapt(_record(symbol="doge_usdt"))["status"],
            adapter.STATUS_REFUSED_SYMBOL)
        self.assertEqual(
            _adapt(_record(), symbol="DOGE_USDT")["status"],
            adapter.STATUS_ADAPTED)

    def test_record_and_payload_must_be_mappings(self):
        self.assertEqual(_adapt([_record()])["status"], adapter.STATUS_REFUSED_RECORD)
        self.assertEqual(
            _adapt(_record(payload=[["99", "2"]]))["status"],
            adapter.STATUS_REFUSED_PAYLOAD)

    def test_missing_envelope_fields_are_named(self):
        for field in adapter.REQUIRED_ENVELOPE_FIELDS:
            with self.subTest(field=field):
                record = _record()
                record.pop(field)
                result = _adapt(record)
                self.assertEqual(result["status"], adapter.STATUS_REFUSED_MISSING_FIELD)
                self.assertIn(field, result["reason"])

    def test_extra_and_unknown_fields_are_refused(self):
        result = _adapt(_record(requested_side="buy"))
        self.assertEqual(result["status"], adapter.STATUS_REFUSED_UNKNOWN_FIELD)
        self.assertIn("requested_side", result["reason"])
        result = _adapt(_record(payload=_payload(private_note="x")))
        self.assertEqual(result["status"], adapter.STATUS_REFUSED_UNKNOWN_FIELD)
        self.assertIn("private_note", result["reason"])

    def test_credential_shaped_keys_are_refused_without_echoing_values(self):
        sentinel = "super-secret-value-should-not-surface"
        cases = (
            {"api_key": sentinel},
            {"payload": _payload(access_token=sentinel)},
            {"payload": _payload(bids=[{"price": "99", "amount": "2",
                                        "secret": sentinel}])},
        )
        for override in cases:
            with self.subTest(override=sorted(override)):
                result = _adapt(_record(**override))
                self.assertEqual(result["status"],
                                 adapter.STATUS_REFUSED_CREDENTIAL_FIELD)
                self.assertNotIn(sentinel, json.dumps(result))

    def test_non_paper_execution_mode_is_refused(self):
        self.assertEqual(
            _adapt(_record(execution_mode="live"))["status"],
            adapter.STATUS_REFUSED_EXECUTION_MODE)
        self.assertEqual(
            _adapt(_record(execution_mode=None))["status"],
            adapter.STATUS_REFUSED_EXECUTION_MODE)
        self.assertEqual(
            _adapt(_record(execution_mode="paper_only"))["status"],
            adapter.STATUS_ADAPTED)

    def test_order_authorization_must_be_false(self):
        for value in (True, "false", 0, None, 1):
            with self.subTest(value=repr(value)):
                self.assertEqual(
                    _adapt(_record(order_authorized=value))["status"],
                    adapter.STATUS_REFUSED_ORDER_AUTHORIZED)
        self.assertEqual(
            _adapt(_record(order_authorized=False))["status"],
            adapter.STATUS_ADAPTED)

    def test_timestamps_must_be_usable_and_ordered(self):
        for value in (None, 0, -5, "not-a-time", float("nan")):
            with self.subTest(received_at=repr(value)):
                self.assertEqual(
                    _adapt(_record(received_at=value))["status"],
                    adapter.STATUS_REFUSED_TIMESTAMP)
        record = _record()
        record.pop("source_timestamp")
        self.assertEqual(_adapt(record)["status"],
                         adapter.STATUS_REFUSED_MISSING_FIELD)
        self.assertEqual(
            _adapt(_record(received_at=NOW - 5.0, source_timestamp=NOW - 4.0))["status"],
            adapter.STATUS_REFUSED_TIMESTAMP_ORDER)

    def test_future_and_stale_evidence_are_refused(self):
        self.assertEqual(
            _adapt(_record(received_at=NOW + 60.0,
                           source_timestamp=NOW + 59.0))["status"],
            adapter.STATUS_REFUSED_FUTURE)
        self.assertEqual(
            _adapt(_record(), now=NOW + 4000.0)["status"],
            adapter.STATUS_REFUSED_STALE)
        self.assertEqual(
            _adapt(_record(received_at=NOW - 5.0,
                           source_timestamp=NOW - 405.0))["status"],
            adapter.STATUS_REFUSED_STALE)

    def test_empty_and_missing_sides_are_refused(self):
        self.assertEqual(
            _adapt(_record(payload=_payload(bids=[])))["status"],
            adapter.STATUS_REFUSED_EMPTY_SIDE)
        self.assertEqual(
            _adapt(_record(payload=_payload(asks=())))["status"],
            adapter.STATUS_REFUSED_EMPTY_SIDE)
        payload = _payload()
        payload.pop("bids")
        self.assertEqual(_adapt(_record(payload=payload))["status"],
                         adapter.STATUS_REFUSED_MISSING_FIELD)

    def test_malformed_and_nonpositive_levels_are_refused(self):
        cases = (
            {"bids": [["99"]]},
            {"bids": [{"amount": "2"}]},
            {"bids": ["99"]},
            {"bids": [[True, "2"]]},
            {"bids": [[float("nan"), "2"]]},
            {"bids": [[float("inf"), "2"]]},
            {"bids": [["-99", "2"]]},
            {"bids": [["99", "0"]]},
            {"bids": [["99", "-2"]]},
            {"bids": [["99", "abc"]]},
            {"asks": [["100", None]]},
        )
        for override in cases:
            with self.subTest(override=override):
                result = _adapt(_record(payload=_payload(**override)))
                self.assertEqual(result["status"], adapter.STATUS_REFUSED_LEVEL)

    def test_duplicate_and_unsorted_levels_are_refused(self):
        cases = (
            {"bids": [["99", "2"], ["99", "4"]]},
            {"bids": [["98", "2"], ["99", "4"]]},
            {"asks": [["101", "2"], ["101", "4"]]},
            {"asks": [["102", "2"], ["101", "4"]]},
        )
        for override in cases:
            with self.subTest(override=override):
                result = _adapt(_record(payload=_payload(**override)))
                self.assertEqual(result["status"], adapter.STATUS_REFUSED_LEVEL_ORDER)

    def test_crossed_and_locked_books_are_refused(self):
        for override in ({"bids": [["100", "2"]], "asks": [["99", "2"]]},
                         {"bids": [["100", "2"]], "asks": [["100", "2"]]}):
            with self.subTest(override=override):
                result = _adapt(_record(payload=_payload(**override)))
                self.assertEqual(result["status"], adapter.STATUS_REFUSED_CROSSED)

    def test_level_dicts_are_accepted(self):
        payload = _payload(
            bids=[{"price": "99", "amount": "2"}],
            asks=[{"price": "100", "quantity": "2"}])
        result = _adapt(_record(payload=payload))
        self.assertEqual(result["status"], adapter.STATUS_ADAPTED)
        self.assertEqual(result["snapshot"]["bid_levels"], [["99", "2"]])
        self.assertEqual(result["snapshot"]["ask_levels"], [["100", "2"]])

    def test_every_refusal_is_attributed_to_the_adapter_module(self):
        for status in adapter.REFUSED_STATUSES:
            self.assertTrue(status.startswith("refused_journal_"), status)
        self.assertNotIn(STATUS_REFUSED_COST_MODEL, adapter.REFUSED_STATUSES)


class StagedFillEndToEndTests(unittest.TestCase):
    def _simulate(self, record, notional="150", **kwargs):
        adapted = _adapt(record, **kwargs)
        self.assertEqual(adapted["status"], adapter.STATUS_ADAPTED)
        return simulate_staged_fill(adapted["snapshot"], _intent(notional))

    def test_adapted_journal_record_fills_inside_visible_depth(self):
        result = self._simulate(_record())
        self.assertEqual(result["status"], STATUS_FILLED)
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["snapshot_observed_at"], NOW - 5.0)

    def test_adapted_journal_record_can_partially_fill(self):
        result = self._simulate(_record(), notional="400")
        self.assertEqual(result["status"], STATUS_PARTIAL_FILL)
        self.assertTrue(result["partial_fill"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_declared_mid_record_fills(self):
        result = self._simulate(_record(payload=_payload(mid_price="99.5")))
        self.assertIn(result["status"], (STATUS_FILLED, STATUS_PARTIAL_FILL))
        self.assertFalse(result["order_authorized"])

    def test_stale_future_crossed_and_float_mid_records_never_fill(self):
        cases = (
            (_record(received_at=NOW - 5.0, source_timestamp=NOW - 405.0),
             adapter.STATUS_REFUSED_STALE),
            (_record(received_at=NOW + 60.0, source_timestamp=NOW + 59.0),
             adapter.STATUS_REFUSED_FUTURE),
            (_record(payload=_payload(bids=[["100", "2"]], asks=[["99", "2"]])),
             adapter.STATUS_REFUSED_CROSSED),
            (_record(payload=_payload(mid_price=99.25)),
             adapter.STATUS_REFUSED_MID_PRICE),
            (_record(payload=_payload(asks=[["101", "2"], ["100", "2"]])),
             adapter.STATUS_REFUSED_LEVEL_ORDER),
        )
        for record, expected in cases:
            with self.subTest(expected=expected):
                adapted = _adapt(record)
                self.assertEqual(adapted["status"], expected)
                self.assertIsNone(adapted["snapshot"])
                self.assertEqual(adapted["execution_mode"], "paper_only")
                self.assertFalse(adapted["order_authorized"])
                self.assertNotEqual(adapted["status"], STATUS_REFUSED_COST_MODEL)


class JournalStreamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def _write(self, name, lines):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            for line in lines:
                handle.write(line + "\n")
        return path

    def test_one_bad_line_does_not_abort_the_stream(self):
        path = self._write("journal.jsonl", [
            json.dumps(_record(event_id="a")),
            "{not json}",
            "",
            json.dumps(["not", "a", "record"]),
            json.dumps(_record(event_id="b",
                               received_at=NOW - 5.0,
                               source_timestamp=NOW - 405.0)),
        ])
        read = read_journal(
            path, now=NOW, mid_price_policy=adapter.MID_POLICY_ALLOW_BOOK_DERIVED)
        self.assertEqual(read["records"], 4)
        self.assertEqual(read["adapted"], 1)
        self.assertEqual(read["invalid_records"], 3)
        self.assertEqual([row["line"] for row in read["refusals"]], [2, 4, 5])
        self.assertEqual([row["status"] for row in read["refusals"]], [
            adapter.STATUS_REFUSED_LINE, adapter.STATUS_REFUSED_RECORD,
            adapter.STATUS_REFUSED_STALE,
        ])
        self.assertEqual(read["snapshots"][0]["symbol"], "DOGE_USDT")
        self.assertEqual(read["execution_mode"], "paper_only")
        self.assertFalse(read["order_authorized"])

    def test_recorded_only_policy_refuses_stream_records_without_a_mid(self):
        path = self._write("journal.jsonl", [json.dumps(_record())])
        read = read_journal(path, now=NOW)
        self.assertEqual(read["adapted"], 0)
        self.assertEqual(read["refusals"][0]["status"],
                         adapter.STATUS_REFUSED_MID_PRICE)

    def test_whole_file_problems_are_bounded_and_named(self):
        empty = self._write("empty.jsonl", [""])
        with self.assertRaises(JournalReadError):
            read_journal(empty, now=NOW)
        with self.assertRaises(JournalReadError):
            read_journal(os.path.join(self.dir, "absent.jsonl"), now=NOW)
        big = self._write("big.jsonl", [json.dumps(_record()) for _ in range(4)])
        with self.assertRaises(JournalReadError):
            read_journal(big, now=NOW, max_bytes=1024)
        with self.assertRaises(JournalReadError):
            read_journal(big, now=NOW, max_records=1)

    def test_bounds_and_policy_are_validated(self):
        path = self._write("journal.jsonl", [json.dumps(_record())])
        with self.assertRaises(ValueError):
            read_journal(path, now=NOW, max_bytes=10)
        with self.assertRaises(ValueError):
            read_journal(path, now=NOW, max_records=0)
        with self.assertRaises(ValueError):
            read_journal(path, now=NOW, mid_price_policy="guess")
        with self.assertRaises(ValueError):
            read_journal(path, now=NOW, max_book_age_seconds=0)


class RealJournalWriterTests(unittest.TestCase):
    def test_a_record_written_by_the_real_journal_is_adaptable(self):
        from bitpin.market_journal import JsonlMarketJournal
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "journal.jsonl")
            journal = JsonlMarketJournal(path, clock=lambda: NOW - 5.0)
            journal.append({
                "kind": "websocket_order_book_snapshot",
                "payload": {
                    "symbol": "DOGE_USDT", "timestamp": NOW - 5.5,
                    "bids": [["99", "2"], ["98", "4"]],
                    "asks": [["100", "2"], ["101", "4"]],
                },
            }, symbol="DOGE_USDT")
            with open(path, encoding="utf-8") as handle:
                written = json.loads(handle.read())
            self.assertNotIn("mid_price", written["payload"])
            read = read_journal(
                path, now=NOW, mid_price_policy=adapter.MID_POLICY_ALLOW_BOOK_DERIVED)
        self.assertEqual(read["records"], 1)
        self.assertEqual(read["invalid_records"], 0)
        self.assertEqual(read["snapshots"][0]["observed_at"], NOW - 5.0)
        self.assertEqual(read["snapshots"][0]["mid_price"], Decimal("99.5"))
        self.assertEqual(read["snapshots"][0]["bid_levels"], [["99", "2"], ["98", "4"]])

    def test_the_real_journal_record_is_refused_under_the_default_mid_policy(self):
        from bitpin.market_journal import JsonlMarketJournal
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "journal.jsonl")
            journal = JsonlMarketJournal(path, clock=lambda: NOW - 5.0)
            journal.append({
                "kind": "rest_initial_order_book",
                "payload": {
                    "symbol": "DOGE_USDT", "timestamp": NOW - 5.5,
                    "bids": [["99", "2"]], "asks": [["100", "2"]],
                },
            }, symbol="DOGE_USDT")
            read = read_journal(path, now=NOW)
        self.assertEqual(read["adapted"], 0)
        self.assertEqual(read["refusals"][0]["status"],
                         adapter.STATUS_REFUSED_MID_PRICE)


class ImportIsolationTests(unittest.TestCase):
    ALWAYS_EXCLUDED = (
        "bitpin.broker", "bitpin.runner", "bitpin.notify", "bitpin.paper_first",
        "bitpin.llm", "bitpin.capital", "bitpin.risk", "bitpin.api",
        "bitpin.markets", "bitpin.wallet_context", "bitpin.personal_wallets",
        "bitpin.websocket_research", "bitpin.news", "bitpin.data",
    )
    STDLIB_ALLOWED = frozenset((
        "json", "math", "os", "re", "time", "datetime", "decimal",
    ))

    def _parsed(self):
        path = os.path.join(ROOT, "bitpin", "journal_staged_fill.py")
        with open(path, encoding="utf-8") as handle:
            return ast.parse(handle.read())

    def test_module_imports_only_allowlisted_standard_library(self):
        imported = set()
        for node in ast.walk(self._parsed()):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, "relative imports are not allowed")
                imported.add((node.module or "").split(".")[0])
        self.assertTrue(imported)
        self.assertEqual(imported - self.STDLIB_ALLOWED, set())

    def test_module_carries_no_bitpin_import_directive(self):
        for node in ast.walk(self._parsed()):
            if isinstance(node, ast.ImportFrom):
                self.assertFalse((node.module or "").startswith("bitpin"))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(alias.name.startswith("bitpin"))

    def test_importing_the_adapter_pulls_in_no_execution_or_credential_module(self):
        script = (
            "import sys;"
            "import bitpin.journal_staged_fill;"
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


class CliJournalRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def _write(self, name, lines):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            for line in lines:
                handle.write(line + "\n")
        return path

    def _journal(self, *records, extra=()):
        lines = [json.dumps(record) for record in records]
        lines.extend(extra)
        return self._write("journal.jsonl", lines)

    def _run(self, argv):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def _intents(self, **overrides):
        return self._write("intents.jsonl", [json.dumps(_intent(**overrides))])

    @staticmethod
    def _live_received():
        import time
        return time.time() - 5.0

    def _live_record(self, received_at=None, payload_overrides=None):
        received = self._live_received() if received_at is None else received_at
        payload = _payload(timestamp=received - 0.5, **(payload_overrides or {}))
        return _record(received_at=received, source_timestamp=received - 0.5,
                       payload=payload)

    def _live_intent(self, **overrides):
        return _intent(decision_at=self._live_received() + 2.0, **overrides)

    def test_journal_route_fills_and_stays_paper_only(self):
        journal = self._journal(self._live_record())
        intents = self._write("intents.jsonl", [json.dumps(self._live_intent())])
        code, stdout, stderr = self._run(["--journal", journal, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertTrue(payload["inputs"]["journal_provided"])
        self.assertFalse(payload["inputs"]["snapshots_provided"])
        self.assertEqual(payload["inputs"]["journal_records"], 1)
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 1)
        self.assertEqual(payload["inputs"]["journal_mid_price_policy"],
                         adapter.MID_POLICY_ALLOW_BOOK_DERIVED)
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])
        self.assertIn(payload["results"][0]["status"],
                      (STATUS_FILLED, STATUS_PARTIAL_FILL))
        self.assertEqual(payload["results"][0]["execution_mode"], "paper_only")
        self.assertFalse(payload["results"][0]["order_authorized"])

    def test_bad_journal_lines_are_counted_and_do_not_abort(self):
        journal = self._journal(self._live_record(), extra=["{not json}"])
        intents = self._write("intents.jsonl", [json.dumps(self._live_intent())])
        code, stdout, _ = self._run(["--journal", journal, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["journal_records"], 2)
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 1)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"], 1)
        self.assertEqual(payload["inputs"]["journal_refusals"][0]["status"],
                         adapter.STATUS_REFUSED_LINE)

    def test_refused_journal_records_never_fill(self):
        stale = _record(received_at=1000.0, source_timestamp=999.5,
                        payload=_payload(timestamp=999.5))
        journal = self._journal(stale)
        intents = self._write("intents.jsonl", [json.dumps(self._live_intent())])
        code, stdout, _ = self._run(["--journal", journal, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 0)
        self.assertEqual(payload["inputs"]["journal_refusals"][0]["status"],
                         adapter.STATUS_REFUSED_STALE)
        self.assertEqual(payload["summary"]["filled"], 0)
        self.assertEqual(payload["summary"]["partial_fill"], 0)
        self.assertEqual(payload["summary"]["refused"], 1)

    def test_float_mid_journal_record_is_a_named_adapter_refusal(self):
        float_mid = self._live_record(payload_overrides={"mid_price": 99.25})
        journal = self._journal(float_mid)
        intents = self._write("intents.jsonl", [json.dumps(self._live_intent())])
        code, stdout, _ = self._run(["--journal", journal, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["journal_refusals"][0]["status"],
                         adapter.STATUS_REFUSED_MID_PRICE)
        self.assertNotIn(STATUS_REFUSED_COST_MODEL,
                         [row["status"] for row in payload["results"]])

    def test_exactly_one_recorded_source_is_enforced(self):
        journal = self._journal(self._live_record())
        intents = self._write("intents.jsonl", [json.dumps(self._live_intent())])
        for argv in (
            ["--journal", journal, "--snapshots", journal, "--intents", intents],
            ["--journal", journal, "--report", journal, "--intents", intents],
            ["--snapshots", journal, "--report", journal, "--intents", intents],
            ["--journal", journal, "--snapshots", journal, "--report", journal,
             "--intents", intents],
        ):
            with self.subTest(argv=argv[:-2]):
                code, stdout, _ = self._run(argv)
                self.assertEqual(code, EXIT_INVALID_INPUT)
                payload = json.loads(stdout)
                self.assertEqual(payload["status"], "invalid_input")
                self.assertIn("exactly one recorded snapshot source", payload["error"])
                self.assertEqual(payload["execution_mode"], "paper_only")
                self.assertFalse(payload["order_authorized"])

    def test_missing_journal_file_exits_two_with_a_safe_payload(self):
        intents = self._intents()
        code, stdout, _ = self._run(
            ["--journal", os.path.join(self.dir, "absent.jsonl"),
             "--intents", intents])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "invalid_input")
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])

    def test_existing_snapshot_and_report_routes_are_unchanged(self):
        snapshot = {
            "symbol": "DOGE_USDT", "observed_at": 995.0, "mid_price": "100",
            "bid_levels": [["99", "2"], ["98", "4"]],
            "ask_levels": [["100", "2"], ["101", "4"]], "depth_levels": 10,
        }
        snapshots = self._write("snap.jsonl", [json.dumps(snapshot)])
        intents = self._write("intents.jsonl", [json.dumps(_intent())])
        code, stdout, _ = self._run(["--snapshots", snapshots, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertFalse(payload["inputs"]["journal_provided"])
        self.assertEqual(payload["summary"]["filled"], 1)

    def test_journal_loader_matches_the_snapshot_index_contract(self):
        journal = self._journal(self._live_record())
        loaded = paper_fill_sim.load_journal_snapshots(journal, 120.0)
        self.assertEqual(sorted(loaded), [
            "index", "invalid_records", "journal_records", "journal_refusals",
            "loaded", "mid_price_policy", "refusals", "refused_at", "symbols",
            "unusable_record_symbols",
        ])
        self.assertEqual(loaded["symbols"], ["DOGE_USDT"])
        self.assertEqual(loaded["loaded"], 1)
        self.assertEqual(loaded["refusals"], [])
        self.assertEqual(loaded["index"]["DOGE_USDT"][0][0],
                         loaded["index"]["DOGE_USDT"][0][1]["observed_at"])

    def test_journal_route_keeps_the_named_refusal_invariant(self):
        journal = self._journal(self._live_record(), extra=["{not json}"])
        loaded = paper_fill_sim.load_journal_snapshots(journal, 120.0)
        self.assertEqual(loaded["invalid_records"], 1)
        self.assertEqual(len(loaded["refusals"]), loaded["invalid_records"])
        self.assertEqual(loaded["refusals"], [{
            "line": 2, "symbol": None,
            "status": adapter.STATUS_REFUSED_LINE,
        }])
        intents = self._write("intents.jsonl", [json.dumps(self._live_intent())])
        code, stdout, _ = self._run(["--journal", journal, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["invalid_snapshot_records"],
                         len(payload["inputs"]["snapshot_refusals"]))
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])


class ReplayReferenceTimeTests(unittest.TestCase):
    """Run 18 (N79): a recorded journal must be replayable at a declared instant.

    The adapter judges freshness against its caller's clock. Before Run 18 the
    only production caller never supplied that clock, so it fell back to the wall
    clock and refused every book older than ``max_book_age_seconds``. The same
    bytes were therefore valid evidence at their own instant and unreplayable
    later. These tests pin both halves: the replay clock reaches the adapter, and
    no freshness or future-evidence gate is weakened by having reached it.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.record_at = NOW

    def _journal(self, received_at=None):
        received = self.record_at if received_at is None else received_at
        record = _record(received_at=received, source_timestamp=received - 0.5,
                         payload=_payload(timestamp=received - 0.5))
        path = os.path.join(self.dir, "journal.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
        return path

    def _intents(self, decision_at):
        path = os.path.join(self.dir, "intents.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(_intent(decision_at=decision_at)) + "\n")
        return path

    def _run(self, argv):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        out, err = io.StringIO(), io.StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(argv)
        except SystemExit as exc:
            return exc.code, out.getvalue(), err.getvalue()
        return code, out.getvalue(), err.getvalue()

    def _replay(self, as_of, decision_at=None):
        journal = self._journal()
        intents = self._intents(
            self.record_at + 3.0 if decision_at is None else decision_at)
        return self._run(["--journal", journal, "--intents", intents,
                          "--as-of", str(as_of)])

    def test_reference_time_reaches_the_adapter(self):
        loaded = paper_fill_sim.load_journal_snapshots(
            self._journal(), 120.0, now=self.record_at + 5.0)
        self.assertEqual(loaded["loaded"], 1)
        self.assertEqual(loaded["refusals"], [])
        self.assertEqual(loaded["symbols"], ["DOGE_USDT"])

    def test_omitting_the_reference_time_keeps_the_wall_clock(self):
        loaded = paper_fill_sim.load_journal_snapshots(self._journal(), 120.0)
        self.assertEqual(loaded["loaded"], 0)
        self.assertEqual([row["status"] for row in loaded["refusals"]],
                         [adapter.STATUS_REFUSED_STALE])

    def test_recorded_book_replays_and_fills_at_its_own_instant(self):
        code, stdout, stderr = self._replay(self.record_at + 5.0)
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 1)
        self.assertEqual(payload["inputs"]["journal_refusals"], [])
        self.assertIn(payload["results"][0]["status"],
                      (STATUS_FILLED, STATUS_PARTIAL_FILL))
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])
        self.assertEqual(payload["results"][0]["execution_mode"], "paper_only")
        self.assertFalse(payload["results"][0]["order_authorized"])

    def test_the_reference_time_is_echoed_in_config_and_text(self):
        code, stdout, _ = self._replay(self.record_at + 5.0)
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["config"]["replay_reference_time"],
                         self.record_at + 5.0)
        journal = self._journal()
        intents = self._intents(self.record_at + 3.0)
        code, text, _ = self._run(
            ["--journal", journal, "--intents", intents,
             "--as-of", str(self.record_at + 5.0), "--format", "text"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Replay reference time:", text)

    def test_omitting_as_of_leaves_the_report_unchanged(self):
        journal = self._journal()
        intents = self._intents(self.record_at + 3.0)
        code, stdout, _ = self._run(["--journal", journal, "--intents", intents])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertNotIn("replay_reference_time", payload["config"])
        self.assertEqual(sorted(payload["config"]), [
            "latency_seconds", "max_snapshot_age_seconds", "queue_ahead_ratio",
            "taker_fee_rate",
        ])
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 0)
        self.assertNotIn("Replay reference time:", stdout)

    def test_a_reference_time_before_the_record_refuses_future_evidence(self):
        code, stdout, _ = self._replay(self.record_at - 10.0)
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 0)
        self.assertEqual([row["status"]
                          for row in payload["inputs"]["journal_refusals"]],
                         [adapter.STATUS_REFUSED_FUTURE])
        # N80: a record exists for the symbol, so it must not be reported missing.
        self.assertEqual(payload["results"][0]["status"],
                         paper_fill_sim.STATUS_SNAPSHOT_UNUSABLE_RECORD)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["no_usable_record"], 1)

    def test_a_reference_time_past_the_age_bound_still_refuses_stale_evidence(self):
        code, stdout, _ = self._replay(self.record_at + 121.0)
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 0)
        self.assertEqual([row["status"]
                          for row in payload["inputs"]["journal_refusals"]],
                         [adapter.STATUS_REFUSED_STALE])
        # N80: freshness is still refused, but the record is named as unusable
        # rather than denied.
        self.assertEqual(payload["results"][0]["status"],
                         paper_fill_sim.STATUS_SNAPSHOT_UNUSABLE_RECORD)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["no_usable_record"], 1)

    def test_the_fill_gate_still_judges_the_book_at_decision_plus_latency(self):
        code, stdout, _ = self._replay(self.record_at + 120.0,
                                       decision_at=self.record_at + 119.0)
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertEqual(payload["inputs"]["adapted_journal_records"], 1)
        self.assertEqual(payload["results"][0]["status"],
                         "refused_stale_at_fill")
        self.assertEqual(payload["summary"]["filled"], 0)

    def test_replaying_the_same_bytes_twice_is_byte_identical(self):
        journal = self._journal()
        intents = self._intents(self.record_at + 3.0)
        argv = ["--journal", journal, "--intents", intents,
                "--as-of", str(self.record_at + 5.0)]
        first_code, first, _ = self._run(argv)
        second_code, second, _ = self._run(argv)
        self.assertEqual(first_code, EXIT_OK)
        self.assertEqual(second_code, EXIT_OK)
        self.assertEqual(first, second)

    def test_a_malformed_reference_time_exits_two_without_a_traceback(self):
        journal = self._journal()
        intents = self._intents(self.record_at + 3.0)
        for value in ("bogus", "", "-5", "0", "nan", "inf"):
            with self.subTest(as_of=value):
                code, _, stderr = self._run(
                    ["--journal", journal, "--intents", intents,
                     "--as-of", value])
                self.assertEqual(code, EXIT_INVALID_INPUT)
                self.assertNotIn("Traceback", stderr)

    def test_as_of_without_a_journal_is_refused_rather_than_ignored(self):
        snapshot = {
            "symbol": "DOGE_USDT", "observed_at": self.record_at,
            "mid_price": "100", "bid_levels": [["99", "2"]],
            "ask_levels": [["100", "2"]], "depth_levels": 10,
        }
        snapshots = os.path.join(self.dir, "snap.jsonl")
        with open(snapshots, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(snapshot) + "\n")
        for flag in ("--snapshots", "--report"):
            with self.subTest(flag=flag):
                code, stdout, _ = self._run(
                    [flag, snapshots, "--intents", self._intents(
                        self.record_at + 3.0),
                     "--as-of", str(self.record_at + 5.0)])
                self.assertEqual(code, EXIT_INVALID_INPUT)
                payload = json.loads(stdout)
                self.assertEqual(payload["status"], "invalid_input")
                self.assertIn("--as-of", payload["error"])
                self.assertEqual(payload["execution_mode"], "paper_only")
                self.assertFalse(payload["order_authorized"])


class RefusalSymbolTests(unittest.TestCase):
    """Run 19a (N81/N85): a refusal names a symbol only after it is validated.

    The adapter is the boundary that decides what a refused record may disclose.
    It reports the record's own symbol once ``SYMBOL_PATTERN`` accepted it, so an
    operator can attribute the refusal, and ``None`` for every refusal raised
    before that step -- including the credential guard, which fires first and must
    never echo a field it quarantines.
    """

    REFUSAL_FIELDS = frozenset((
        "status", "reason", "snapshot", "provenance", "execution_mode",
        "order_authorized", "symbol", "observed_at",
    ))

    def test_refusal_row_shape_is_explicit(self):
        result = _adapt(_record(payload=_payload(
            bids=[["100", "2"]], asks=[["99", "2"]])))
        self.assertEqual(result["status"], adapter.STATUS_REFUSED_CROSSED)
        self.assertEqual(set(result), self.REFUSAL_FIELDS)
        self.assertIsNone(result["snapshot"])
        self.assertIsNone(result["provenance"])
        self.assertEqual(result["execution_mode"], "paper_only")
        self.assertFalse(result["order_authorized"])

    def test_every_book_refusal_names_the_validated_symbol(self):
        cases = (
            (adapter.STATUS_REFUSED_CROSSED,
             {"bids": [["100", "2"]], "asks": [["99", "2"]]}),
            (adapter.STATUS_REFUSED_EMPTY_SIDE, {"bids": []}),
            (adapter.STATUS_REFUSED_LEVEL, {"bids": [["-99", "2"]]}),
            (adapter.STATUS_REFUSED_LEVEL_ORDER,
             {"bids": [["98", "2"], ["99", "4"]]}),
            (adapter.STATUS_REFUSED_MID_PRICE, {"mid_price": 99.25}),
        )
        for status, override in cases:
            with self.subTest(status=status):
                result = _adapt(_record(payload=_payload(**override)))
                self.assertEqual(result["status"], status)
                self.assertEqual(result["symbol"], "DOGE_USDT")
                self.assertEqual(result["observed_at"], NOW - 5.0)

    def test_freshness_refusals_name_the_symbol_and_the_recorded_time(self):
        stale = _adapt(_record(), now=NOW + 4000.0)
        self.assertEqual(stale["status"], adapter.STATUS_REFUSED_STALE)
        self.assertEqual(stale["symbol"], "DOGE_USDT")
        self.assertEqual(stale["observed_at"], NOW - 5.0)
        future = _adapt(_record(received_at=NOW + 60.0,
                                source_timestamp=NOW + 59.0))
        self.assertEqual(future["status"], adapter.STATUS_REFUSED_FUTURE)
        self.assertEqual(future["symbol"], "DOGE_USDT")

    def test_credential_shaped_records_never_name_a_symbol(self):
        sentinel = "super-secret-value-should-not-surface"
        for symbol in ("DOGE_USDT", "not-a-symbol"):
            for override in ({"api_key": sentinel},
                             {"payload": _payload(access_token=sentinel)}):
                with self.subTest(symbol=symbol, override=sorted(override)):
                    result = _adapt(_record(symbol=symbol, **override))
                    self.assertEqual(result["status"],
                                     adapter.STATUS_REFUSED_CREDENTIAL_FIELD)
                    self.assertIsNone(result["symbol"])
                    self.assertIsNone(result["observed_at"])
                    self.assertNotIn(sentinel, json.dumps(result))

    def test_refusals_raised_before_symbol_validation_name_no_symbol(self):
        cases = (
            (adapter.STATUS_REFUSED_RECORD, "not a record"),
            (adapter.STATUS_REFUSED_UNKNOWN_FIELD, _record(requested_side="buy")),
            (adapter.STATUS_REFUSED_SCHEMA_VERSION, _record(schema_version=2)),
            (adapter.STATUS_REFUSED_SOURCE, _record(source="unknown_source")),
            (adapter.STATUS_REFUSED_STATUS, _record(status="proposed")),
            (adapter.STATUS_REFUSED_EVENT_TYPE, _record(event_type="trade")),
            (adapter.STATUS_REFUSED_SYMBOL, _record(symbol="not-a-symbol")),
            (adapter.STATUS_REFUSED_SYMBOL, _record(symbol=None)),
        )
        for status, record in cases:
            with self.subTest(status=status, record=repr(record)[:60]):
                result = _adapt(record)
                self.assertEqual(result["status"], status)
                self.assertIsNone(result["symbol"])
                self.assertIsNone(result["observed_at"])

    def test_a_symbol_mismatch_names_the_validated_record_symbol(self):
        result = _adapt(_record(), symbol="PEPE_USDT")
        self.assertEqual(result["status"], adapter.STATUS_REFUSED_SYMBOL)
        self.assertEqual(result["symbol"], "DOGE_USDT")

    def test_stream_rows_carry_the_symbol_and_the_received_time(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "journal.jsonl")
        crossed = _record(payload=_payload(bids=[["100", "2"]], asks=[["99", "2"]]))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(crossed) + "\n")
            handle.write("{not json}\n")
        read = read_journal(path, now=NOW,
                            mid_price_policy=adapter.MID_POLICY_ALLOW_BOOK_DERIVED)
        rows = read["refusals"]
        self.assertEqual([row["status"] for row in rows],
                         [adapter.STATUS_REFUSED_CROSSED, adapter.STATUS_REFUSED_LINE])
        self.assertEqual([row["symbol"] for row in rows], ["DOGE_USDT", None])
        self.assertEqual([row["observed_at"] for row in rows], [NOW - 5.0, None])
        for row in rows:
            self.assertEqual(set(row),
                             {"line", "status", "reason", "symbol", "observed_at"})


class JournalRefusedRecordReportingTests(unittest.TestCase):
    """Run 19b (N80): a refused journal record is never reported as a missing one.

    Before Run 19b the journal loader returned neither ``refused_at`` nor
    ``unusable_record_symbols``, so both reporting branches of
    ``simulate_intents`` were unreachable on ``--journal``: every refused record
    was surfaced as ``refused_no_recorded_snapshot`` with ``no_usable_book`` and
    ``no_usable_record`` structurally zero. The refusals themselves are unchanged
    -- nothing here makes a refused record usable.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def _write(self, name, lines):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.writelines(line + "\n" for line in lines)
        return path

    def _run(self, argv):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def _journal(self, *records):
        return self._write("journal.jsonl",
                           [json.dumps(record) for record in records])

    def _report(self, *records, intents=None):
        journal = self._journal(*records)
        intents_path = self._write(
            "intents.jsonl",
            [json.dumps(intent) for intent in (intents or [_intent()])])
        code, stdout, stderr = self._run(
            ["--journal", journal, "--intents", intents_path, "--as-of", str(NOW)])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(stderr, "")
        return json.loads(stdout)

    def test_each_book_refusal_names_the_book_not_a_missing_record(self):
        cases = (
            ("crossed", {"bids": [["100", "2"]], "asks": [["99", "2"]]}),
            ("empty_side", {"bids": []}),
            ("level", {"bids": [["-99", "2"]]}),
            ("level_order", {"bids": [["98", "2"], ["99", "4"]]}),
            ("mid_price", {"mid_price": 99.25}),
        )
        for name, override in cases:
            with self.subTest(case=name):
                payload = self._report(_record(payload=_payload(**override)))
                result = payload["results"][0]
                self.assertEqual(result["status"],
                                 paper_fill_sim.STATUS_SNAPSHOT_WITHOUT_LEVELS)
                self.assertEqual(payload["summary"]["no_usable_book"], 1)
                self.assertEqual(payload["summary"]["no_usable_record"], 0)
                self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
                self.assertEqual(payload["summary"]["filled"], 0)
                self.assertIsNone(result["filled_base"])
                self.assertIsNone(result["spent_quote"])
                self.assertIsNone(result["snapshot_observed_at"])
                self.assertEqual(result["execution_mode"], "paper_only")
                self.assertFalse(result["order_authorized"])
                self.assertEqual(payload["inputs"]["adapted_journal_records"], 0)
                self.assertEqual(payload["inputs"]["snapshot_refusals"][0]["symbol"],
                                 "DOGE_USDT")

    def test_a_stale_record_is_named_as_an_unusable_record(self):
        stale = _record(received_at=NOW - 500.0, source_timestamp=NOW - 500.5,
                        payload=_payload(timestamp=NOW - 500.5))
        payload = self._report(stale)
        self.assertEqual(payload["inputs"]["journal_refusals"][0]["status"],
                         adapter.STATUS_REFUSED_STALE)
        self.assertEqual(payload["results"][0]["status"],
                         paper_fill_sim.STATUS_SNAPSHOT_UNUSABLE_RECORD)
        self.assertEqual(payload["summary"]["no_usable_record"], 1)
        self.assertEqual(payload["summary"]["no_usable_book"], 0)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["filled"], 0)

    def test_a_symbol_with_no_record_keeps_the_missing_snapshot_status(self):
        payload = self._report(_record(
            symbol="PEPE_USDT", payload=_payload(symbol="PEPE_USDT")))
        self.assertEqual(payload["results"][0]["status"],
                         paper_fill_sim.STATUS_NO_RECORDED_SNAPSHOT)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 1)
        self.assertEqual(payload["summary"]["no_usable_book"], 0)
        self.assertEqual(payload["summary"]["no_usable_record"], 0)

    def test_a_record_refused_before_symbol_validation_is_not_attributed(self):
        sentinel = "super-secret-value-should-not-surface"
        record = _record()
        record["api_key"] = sentinel
        payload = self._report(record)
        self.assertIsNone(payload["inputs"]["snapshot_refusals"][0]["symbol"])
        self.assertIsNone(payload["inputs"]["journal_refusals"][0]["symbol"])
        self.assertEqual(payload["results"][0]["status"],
                         paper_fill_sim.STATUS_NO_RECORDED_SNAPSHOT)
        self.assertEqual(payload["summary"]["no_usable_record"], 0)
        self.assertNotIn(sentinel, json.dumps(payload))

    def test_no_usable_book_and_no_usable_record_are_both_reachable(self):
        crossed = _record(payload=_payload(bids=[["100", "2"]], asks=[["99", "2"]]))
        stale = _record(symbol="PEPE_USDT", received_at=NOW - 500.0,
                        source_timestamp=NOW - 500.5,
                        payload=_payload(symbol="PEPE_USDT", timestamp=NOW - 500.5))
        payload = self._report(crossed, stale, intents=[
            _intent(), _intent(symbol="PEPE_USDT")])
        self.assertEqual([result["status"] for result in payload["results"]],
                         [paper_fill_sim.STATUS_SNAPSHOT_WITHOUT_LEVELS,
                          paper_fill_sim.STATUS_SNAPSHOT_UNUSABLE_RECORD])
        self.assertEqual(payload["summary"]["no_usable_book"], 1)
        self.assertEqual(payload["summary"]["no_usable_record"], 1)
        self.assertEqual(payload["summary"]["no_recorded_snapshot"], 0)
        self.assertEqual(payload["summary"]["filled"], 0)
        self.assertEqual(payload["summary"]["refused"], 2)

    def test_the_loader_exposes_the_refusal_time_and_unusable_symbols(self):
        crossed = _record(payload=_payload(bids=[["100", "2"]], asks=[["99", "2"]]))
        stale = _record(symbol="PEPE_USDT", received_at=NOW - 500.0,
                        source_timestamp=NOW - 500.5,
                        payload=_payload(symbol="PEPE_USDT", timestamp=NOW - 500.5))
        loaded = paper_fill_sim.load_journal_snapshots(
            self._journal(crossed, stale), 120.0, now=NOW)
        self.assertEqual(loaded["refused_at"], {"DOGE_USDT": [NOW - 5.0]})
        self.assertEqual(loaded["unusable_record_symbols"], ["PEPE_USDT"])
        self.assertEqual(loaded["index"], {})
        self.assertEqual(loaded["invalid_records"], 2)
        self.assertEqual(len(loaded["refusals"]), loaded["invalid_records"])


class RefusalVocabularyDocumentationTests(unittest.TestCase):
    """Run 19b (N86/N77): the documented vocabulary must match the route.

    The module docstring is the CLI's own help text. It claimed one closed status
    set and one refusal-reporting rule for all three routes, while the journal
    route emits its own ``refused_journal_*`` statuses. The claim is now stated
    per route, and the journal route is pinned to the adapter's declared set.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def test_module_docstring_states_per_route_behaviour(self):
        doc = paper_fill_sim.__doc__
        self.assertNotIn("on all three routes", doc)
        self.assertIn("refused_journal_", doc)
        self.assertIn("SNAPSHOT_REFUSAL_STATUSES", doc)
        for status in paper_fill_sim.SNAPSHOT_REFUSAL_STATUSES:
            self.assertIn(status, doc)

    def test_the_journal_route_emits_only_the_adapter_status_set(self):
        crossed = _record(payload=_payload(bids=[["100", "2"]], asks=[["99", "2"]]))
        bad_symbol = _record(symbol="not-a-symbol")
        credential = _record()
        credential["api_key"] = "super-secret-value-should-not-surface"
        path = os.path.join(self.dir, "journal.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(record) + "\n"
                              for record in (crossed, bad_symbol, credential))
            handle.write("{not json}\n")
        loaded = paper_fill_sim.load_journal_snapshots(path, 120.0, now=NOW)
        statuses = {row["status"] for row in loaded["refusals"]}
        self.assertEqual(statuses, {
            adapter.STATUS_REFUSED_CROSSED, adapter.STATUS_REFUSED_SYMBOL,
            adapter.STATUS_REFUSED_CREDENTIAL_FIELD, adapter.STATUS_REFUSED_LINE,
        })
        self.assertLessEqual(statuses, adapter.REFUSED_STATUSES)
        self.assertFalse(statuses & paper_fill_sim.SNAPSHOT_REFUSAL_STATUSES)


if __name__ == "__main__":
    unittest.main()
