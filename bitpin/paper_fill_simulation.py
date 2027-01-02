"""Deterministic, paper-only staged fill simulation over recorded public snapshots.

The simulator walks one already-recorded snapshot through explicit stages:

1. intent gate — only a paper-only intent that explicitly refuses order
   authorization and asks for a simulated taker buy is accepted. This stage is
   evaluated first and independently of snapshot availability, by
   :func:`gate_intent`, so an intent-only violation is always named before any
   recorded-book question is asked;
2. latency — the fill attempt happens ``latency_seconds`` after the decision, and
   the snapshot must still be fresh at that attempt time;
3. participation — only ``1 - queue_ahead_ratio`` of every visible level is
   assumed to reach the simulated order, so depth is never over-credited;
4. cost model — the participation-adjusted book is priced by
   :func:`bitpin.execution_feasibility.simulate_round_trip` unchanged;
5. ledger — an optional append-only JSONL file, kept outside runner/broker
   state, records the fill evidence.

The module imports no exchange client, broker, runner, wallet, notification, or
credential code, performs no network read, and never authorizes an order.
"""
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
import re
import stat
import threading

from .execution_feasibility import (
    DEFAULT_MAX_AGE_SECONDS, DEFAULT_TAKER_FEE_RATE, STATUS_INSUFFICIENT_DEPTH,
    STATUS_OK, STATUS_STALE_BOOK, parse_notional, simulate_round_trip,
)

MODEL_VERSION = "paper_fill_simulation_v1"
LEDGER_SCHEMA_VERSION = 1

DEFAULT_LATENCY_SECONDS = 2.0
MAX_LATENCY_SECONDS = 60.0
DEFAULT_QUEUE_AHEAD_RATIO = "0.5"

STATUS_FILLED = "filled"
STATUS_PARTIAL_FILL = "partial_fill"
STATUS_REFUSED_NON_PAPER_INTENT = "refused_non_paper_intent"
STATUS_REFUSED_UNKNOWN_INTENT_FIELD = "refused_unknown_intent_field"
STATUS_REFUSED_INVALID_INTENT = "refused_invalid_intent"
STATUS_REFUSED_INVALID_SNAPSHOT = "refused_invalid_snapshot"
STATUS_REFUSED_NO_QUEUE_ACCESS = "refused_no_queue_access"
STATUS_REFUSED_STALE_AT_FILL = "refused_stale_at_fill"
STATUS_REFUSED_COST_MODEL = "refused_cost_model"

FILL_STATUSES = frozenset({STATUS_FILLED, STATUS_PARTIAL_FILL})

REFUSED_STATUSES = frozenset({
    STATUS_REFUSED_NON_PAPER_INTENT, STATUS_REFUSED_UNKNOWN_INTENT_FIELD,
    STATUS_REFUSED_INVALID_INTENT, STATUS_REFUSED_INVALID_SNAPSHOT,
    STATUS_REFUSED_NO_QUEUE_ACCESS, STATUS_REFUSED_STALE_AT_FILL,
    STATUS_REFUSED_COST_MODEL,
})

GATE_REFUSAL_STATUSES = frozenset({
    STATUS_REFUSED_NON_PAPER_INTENT, STATUS_REFUSED_UNKNOWN_INTENT_FIELD,
    STATUS_REFUSED_INVALID_INTENT,
})

INTENT_FIELDS = frozenset({
    "symbol", "notional_quote", "decision_at", "side", "execution_mode",
    "order_authorized",
})

STAGE_INTENT = "intent"
STAGE_LATENCY = "latency"
STAGE_PARTICIPATION = "participation"
STAGE_COST_MODEL = "cost_model"
STAGE_NAMES = (STAGE_INTENT, STAGE_LATENCY, STAGE_PARTICIPATION, STAGE_COST_MODEL)

ASSUMPTIONS = (
    "the simulated order is a taker buy; limit, cancel, and modify behaviour "
    "are not modelled",
    "latency delays the fill attempt by the configured seconds and models no "
    "price drift during that delay",
    "the recorded snapshot must still be fresh at the simulated fill time",
    "queue_ahead_ratio is the share of every visible level assumed to be taken "
    "by orders ahead in the queue; only the remainder reaches this simulation",
    "fees, VWAP, slippage, and the round-trip cost floor are reused unchanged "
    "from bitpin.execution_feasibility",
    "the exit leg is a paper mark against the same recorded snapshot",
    "the ledger is research evidence stored apart from runner and broker state",
)

LIMITATIONS = (
    "the result is a research observation, never a profit estimate, trade "
    "signal, or order authorization",
    "no queue-position data exists, so queue_ahead_ratio is an assumption and "
    "not a measurement",
    "no market impact beyond the recorded visible levels is modelled",
    "a partial fill can mean the recorded snapshot was truncated at "
    "depth_levels, not that the market itself was thin",
    "an exit reusing the same snapshot does not model intervening book changes",
    "no live, authenticated, or order-capable path is reachable from this module",
)

_SYMBOL = re.compile(r"^[A-Z0-9]{2,20}_[A-Z0-9]{2,10}$")


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

_IDENTITY_FIELDS = (
    "model_version", "symbol", "decision_at", "fill_attempt_at",
    "target_notional_quote", "queue_ahead_ratio", "latency_seconds",
)


def _decimal(value):
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = Decimal(value.strip())
        except (InvalidOperation, ValueError):
            return None
    else:
        return None
    return parsed if parsed.is_finite() else None


def _epoch(value):
    if isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    try:
        stamp = float(number)
    except (OverflowError, ValueError):
        return None
    return stamp if math.isfinite(stamp) and stamp > 0 else None


def _representable(value):
    if not isinstance(value, Decimal) or not value.is_finite():
        return False
    try:
        converted = float(value)
    except (OverflowError, ValueError):
        return False
    return math.isfinite(converted) and (value == 0 or converted != 0.0)


def _latency(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("latency_seconds must be a finite number")
    latency = float(value)
    if not math.isfinite(latency) or latency < 0 or latency > MAX_LATENCY_SECONDS:
        raise ValueError("latency_seconds must be within [0, %s]" % MAX_LATENCY_SECONDS)
    return latency


def _queue_ahead_ratio(value):
    ratio = _decimal(value)
    if ratio is None or ratio < 0 or ratio > 1:
        raise ValueError("queue_ahead_ratio must be a finite Decimal/str within [0, 1]")
    return ratio


def _max_age(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("max_snapshot_age_seconds must be a finite number")
    age = float(value)
    if not math.isfinite(age) or age <= 0:
        raise ValueError("max_snapshot_age_seconds must be a positive finite duration")
    return age


def _fee_rate(value):
    rate = _decimal(value)
    if rate is None or rate < 0 or rate >= 1:
        raise ValueError("taker_fee_rate must be a finite Decimal/str in [0, 1)")
    return rate


def _base_result(latency, ratio, max_age, fee_rate):
    return {
        "model_version": MODEL_VERSION,
        "status": STATUS_REFUSED_INVALID_INTENT,
        "reason": "intent was not evaluated",
        "symbol": None,
        "decision_at": None,
        "fill_attempt_at": None,
        "latency_seconds": latency,
        "queue_ahead_ratio": str(ratio),
        "max_snapshot_age_seconds": max_age,
        "taker_fee_rate": fee_rate,
        "snapshot_observed_at": None,
        "target_notional_quote": None,
        "stages": [],
        "execution": None,
        "filled_base": None,
        "spent_quote": None,
        "entry_vwap": None,
        "entry_fee_quote": None,
        "exit_sold_base": None,
        "received_quote": None,
        "exit_fee_quote": None,
        "net_quote": None,
        "total_round_trip_cost_bps": None,
        "partial_fill": None,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "assumptions": ASSUMPTIONS,
        "limitations": LIMITATIONS,
    }


def _stage(result, stage, status, detail):
    result["stages"].append({"stage": stage, "status": status, "detail": detail})


def _not_reached(result, from_stage):
    for stage in STAGE_NAMES[STAGE_NAMES.index(from_stage) + 1:]:
        _stage(result, stage, "not_reached", "an earlier stage refused the simulation")


def _refuse(result, status, reason, stage):
    result["status"] = status
    result["reason"] = reason
    _stage(result, stage, "refused", reason)
    _not_reached(result, stage)
    return result


def _intent_gate(intent, result):
    """Return parsed intent fields, or refuse with a named status."""
    if not isinstance(intent, dict):
        _refuse(result, STATUS_REFUSED_INVALID_INTENT,
                "intent must be a mapping", STAGE_INTENT)
        return None
    unknown = sorted(set(intent) - INTENT_FIELDS)
    if unknown:
        _refuse(result, STATUS_REFUSED_UNKNOWN_INTENT_FIELD,
                "intent carries unsupported fields: %s" % ", ".join(unknown),
                STAGE_INTENT)
        return None
    if intent.get("execution_mode") != "paper_only":
        _refuse(result, STATUS_REFUSED_NON_PAPER_INTENT,
                "intent must declare execution_mode=paper_only", STAGE_INTENT)
        return None
    if intent.get("order_authorized") is not False:
        _refuse(result, STATUS_REFUSED_NON_PAPER_INTENT,
                "intent must declare order_authorized=false", STAGE_INTENT)
        return None
    side = intent.get("side", "buy")
    if side != "buy":
        _refuse(result, STATUS_REFUSED_INVALID_INTENT,
                "only simulated taker buys are supported", STAGE_INTENT)
        return None
    symbol = intent.get("symbol")
    if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
        _refuse(result, STATUS_REFUSED_INVALID_INTENT,
                "symbol must be an upper-case Bitpin market symbol", STAGE_INTENT)
        return None
    notional = parse_notional(intent.get("notional_quote"))
    if notional is None:
        _refuse(result, STATUS_REFUSED_INVALID_INTENT,
                "notional_quote must be a positive finite str/Decimal", STAGE_INTENT)
        return None
    decision_at = _epoch(intent.get("decision_at"))
    if decision_at is None:
        _refuse(result, STATUS_REFUSED_INVALID_INTENT,
                "decision_at must be a positive finite epoch timestamp", STAGE_INTENT)
        return None
    result["symbol"] = symbol
    result["target_notional_quote"] = notional
    result["decision_at"] = decision_at
    _stage(result, STAGE_INTENT, "passed",
           "paper-only taker-buy intent accepted")
    return {"symbol": symbol, "notional": notional, "decision_at": decision_at}


def gate_intent(intent, latency_seconds=DEFAULT_LATENCY_SECONDS,
                queue_ahead_ratio=DEFAULT_QUEUE_AHEAD_RATIO,
                max_snapshot_age_seconds=DEFAULT_MAX_AGE_SECONDS,
                taker_fee_rate=DEFAULT_TAKER_FEE_RATE):
    """Evaluate only the paper-only intent gate, before any snapshot is looked up.

    Returns ``(result, parsed)``. ``parsed`` is ``None`` when the gate refused;
    ``result`` then carries the named gate status with the ``intent`` stage
    refused and every later stage ``not_reached``. A passing gate returns the
    base result with the accepted intent fields and the ``intent`` stage passed,
    so a caller may refuse it later without re-running the gate. Configuration
    values raise ``ValueError`` exactly as :func:`simulate_staged_fill` does.
    """
    latency = _latency(latency_seconds)
    ratio = _queue_ahead_ratio(queue_ahead_ratio)
    max_age = _max_age(max_snapshot_age_seconds)
    fee_rate = _fee_rate(taker_fee_rate)
    result = _base_result(latency, ratio, max_age, fee_rate)
    return result, _intent_gate(intent, result)


def refuse_staged_fill(result, status, reason, stage=STAGE_LATENCY):
    """Refuse a gated result at ``stage`` and close every later stage."""
    return _refuse(result, status, reason, stage)


def _queue_view(snapshot, ratio):
    """Scale every visible level amount by the reachable share, or report why not."""
    keep = Decimal(1) - ratio
    sides = {}
    for key in ("ask_levels", "bid_levels"):
        rows = snapshot.get(key)
        if not isinstance(rows, (list, tuple)):
            return None, "snapshot %s is not a level list" % key
        scaled = []
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                return None, "snapshot level row is not a price/amount pair"
            price, amount = _decimal(row[0]), _decimal(row[1])
            if price is None or amount is None or price <= 0 or amount <= 0:
                return None, "snapshot level price or amount is not a positive finite value"
            reachable = amount * keep
            if reachable <= 0 or not _representable(reachable):
                return None, "participation-adjusted level amount left the numeric range"
            scaled.append((str(price), str(reachable)))
        sides[key] = tuple(scaled)
    return {
        "symbol": snapshot.get("symbol"),
        "observed_at": snapshot.get("observed_at"),
        "mid_price": snapshot.get("mid_price"),
        "ask_levels": sides["ask_levels"],
        "bid_levels": sides["bid_levels"],
        "depth_levels": snapshot.get("depth_levels"),
        "queue_ahead_ratio": str(ratio),
    }, None


def simulate_staged_fill(snapshot, intent, latency_seconds=DEFAULT_LATENCY_SECONDS,
                         queue_ahead_ratio=DEFAULT_QUEUE_AHEAD_RATIO,
                         max_snapshot_age_seconds=DEFAULT_MAX_AGE_SECONDS,
                         taker_fee_rate=DEFAULT_TAKER_FEE_RATE):
    """Run the staged paper-only fill simulation for one intent and snapshot.

    Configuration values raise ``ValueError`` when malformed, because they are
    caller settings, not market data. Every problem with the intent or the
    recorded snapshot is reported as a named refusal status instead of an
    estimated fill.
    """
    latency = _latency(latency_seconds)
    ratio = _queue_ahead_ratio(queue_ahead_ratio)
    max_age = _max_age(max_snapshot_age_seconds)
    fee_rate = _fee_rate(taker_fee_rate)
    result, parsed = gate_intent(intent, latency, ratio, max_age, fee_rate)
    if parsed is None:
        return result
    fill_attempt_at = parsed["decision_at"] + latency
    result["fill_attempt_at"] = fill_attempt_at

    if not isinstance(snapshot, dict):
        return _refuse(result, STATUS_REFUSED_INVALID_SNAPSHOT,
                       "recorded snapshot must be a mapping", STAGE_LATENCY)
    if snapshot.get("symbol") != parsed["symbol"]:
        return _refuse(result, STATUS_REFUSED_INVALID_SNAPSHOT,
                       "recorded snapshot symbol does not match the intent symbol",
                       STAGE_LATENCY)
    observed_at = _epoch(snapshot.get("observed_at"))
    if observed_at is None:
        return _refuse(result, STATUS_REFUSED_INVALID_SNAPSHOT,
                       "recorded snapshot has no usable observation timestamp",
                       STAGE_LATENCY)
    result["snapshot_observed_at"] = observed_at
    age_at_fill = fill_attempt_at - observed_at
    if age_at_fill < 0:
        return _refuse(result, STATUS_REFUSED_STALE_AT_FILL,
                       "recorded snapshot is after the simulated fill attempt; "
                       "future data is never used",
                       STAGE_LATENCY)
    if age_at_fill > max_age:
        return _refuse(result, STATUS_REFUSED_STALE_AT_FILL,
                       "recorded snapshot is older than the freshness bound at the "
                       "simulated fill attempt",
                       STAGE_LATENCY)
    _stage(result, STAGE_LATENCY, "passed",
           "snapshot is fresh at decision time plus configured latency")

    if ratio == 1:
        return _refuse(result, STATUS_REFUSED_NO_QUEUE_ACCESS,
                       "queue_ahead_ratio leaves no visible depth for this simulation",
                       STAGE_PARTICIPATION)
    view, error = _queue_view(snapshot, ratio)
    if view is None:
        return _refuse(result, STATUS_REFUSED_INVALID_SNAPSHOT, error,
                       STAGE_PARTICIPATION)
    _stage(result, STAGE_PARTICIPATION, "passed",
           "only the share of visible depth behind the assumed queue is simulated")

    execution = simulate_round_trip(
        view, parsed["notional"], fill_attempt_at,
        max_age_seconds=max_age, taker_fee_rate=fee_rate,
    )
    result["execution"] = execution
    status = execution.get("status")
    if status == STATUS_STALE_BOOK:
        return _refuse(result, STATUS_REFUSED_STALE_AT_FILL,
                       "the cost model rejected the snapshot freshness at fill time",
                       STAGE_COST_MODEL)
    if execution.get("filled_base") is None:
        return _refuse(
            result, STATUS_REFUSED_COST_MODEL,
            "cost model status %s: %s" % (status, execution.get("reason")),
            STAGE_COST_MODEL,
        )
    partial = bool(execution.get("partial_fill")) or status == STATUS_INSUFFICIENT_DEPTH
    if status not in (STATUS_OK, STATUS_INSUFFICIENT_DEPTH):
        return _refuse(
            result, STATUS_REFUSED_COST_MODEL,
            "cost model status %s: %s" % (status, execution.get("reason")),
            STAGE_COST_MODEL,
        )
    result["status"] = STATUS_PARTIAL_FILL if partial else STATUS_FILLED
    result["reason"] = (
        "visible depth behind the assumed queue cannot fill the whole target notional"
        if partial else "target notional filled inside visible depth behind the queue"
    )
    _stage(result, STAGE_COST_MODEL, "passed",
           "paper cost model priced the participation-adjusted book")
    for field in ("filled_base", "spent_quote", "entry_vwap", "entry_fee_quote",
                  "exit_sold_base", "received_quote", "exit_fee_quote", "net_quote",
                  "total_round_trip_cost_bps", "partial_fill"):
        result[field] = execution.get(field)
    result["partial_fill"] = partial
    return result


def _normalized(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, str):
        parsed = _decimal(value)
        if parsed is not None:
            return float(parsed)
    return value


def fill_id(result):
    """Deterministic identity of one simulated fill, independent of wall-clock time."""
    values = {field: _normalized(result.get(field)) for field in _IDENTITY_FIELDS}
    return hashlib.sha256(_canonical(values).encode("utf-8")).hexdigest()[:32]


def _content_hash(record):
    payload = {key: value for key, value in record.items()
               if key not in ("content_hash", "recorded_at")}
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()[:32]


def _number_field(result, name):
    value = result.get(name)
    if not isinstance(value, Decimal):
        raise PaperFillLedgerError("%s must be a Decimal model value" % name)
    if not _representable(value):
        raise PaperFillLedgerError("%s is outside the representable range" % name)
    return float(value)


def _record_from_result(result, recorded_at):
    if not isinstance(result, dict):
        raise PaperFillLedgerError("only a simulation result can be journaled")
    if result.get("status") not in FILL_STATUSES:
        raise PaperFillLedgerError("only filled or partial fill results can be journaled")
    if result.get("execution_mode") != "paper_only" or result.get("order_authorized") is not False:
        raise PaperFillLedgerError("ledger is paper-only and never authorizes orders")
    record = {
        "schema_version": LEDGER_SCHEMA_VERSION,
        "fill_id": fill_id(result),
        "recorded_at": recorded_at,
        "model_version": result.get("model_version"),
        "symbol": result.get("symbol"),
        "decision_at": result.get("decision_at"),
        "fill_attempt_at": result.get("fill_attempt_at"),
        "snapshot_observed_at": result.get("snapshot_observed_at"),
        "target_notional_quote": _number_field(result, "target_notional_quote"),
        "queue_ahead_ratio": float(_decimal(result.get("queue_ahead_ratio"))),
        "latency_seconds": result.get("latency_seconds"),
        "status": result.get("status"),
        "filled_base": _number_field(result, "filled_base"),
        "spent_quote": _number_field(result, "spent_quote"),
        "entry_vwap": _number_field(result, "entry_vwap"),
        "entry_fee_quote": _number_field(result, "entry_fee_quote"),
        "exit_sold_base": _number_field(result, "exit_sold_base"),
        "received_quote": _number_field(result, "received_quote"),
        "exit_fee_quote": _number_field(result, "exit_fee_quote"),
        "net_quote": _number_field(result, "net_quote"),
        "total_round_trip_cost_bps": _number_field(result, "total_round_trip_cost_bps"),
        "partial_fill": bool(result.get("partial_fill")),
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    record["content_hash"] = _content_hash(record)
    _validate_record(record)
    return record


_RECORD_FIELDS = frozenset({
    "schema_version", "fill_id", "recorded_at", "model_version", "symbol",
    "decision_at", "fill_attempt_at", "snapshot_observed_at",
    "target_notional_quote", "queue_ahead_ratio", "latency_seconds", "status",
    "filled_base", "spent_quote", "entry_vwap", "entry_fee_quote",
    "exit_sold_base", "received_quote", "exit_fee_quote", "net_quote",
    "total_round_trip_cost_bps", "partial_fill", "execution_mode",
    "order_authorized", "content_hash",
})

_NUMERIC_RECORD_FIELDS = (
    "recorded_at", "decision_at", "fill_attempt_at", "snapshot_observed_at",
    "target_notional_quote", "queue_ahead_ratio", "latency_seconds", "filled_base",
    "spent_quote", "entry_vwap", "entry_fee_quote", "exit_sold_base",
    "received_quote", "exit_fee_quote", "net_quote", "total_round_trip_cost_bps",
)


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PaperFillLedgerError("%s must be a JSON number" % name)
    if not math.isfinite(float(value)):
        raise PaperFillLedgerError("%s must be finite" % name)
    return float(value)


def _validate_record(record):
    if not isinstance(record, dict) or set(record) != _RECORD_FIELDS:
        raise PaperFillLedgerError("invalid ledger record fields")
    if type(record["schema_version"]) is not int or record["schema_version"] != LEDGER_SCHEMA_VERSION:
        raise PaperFillLedgerError("unsupported ledger schema")
    if record["model_version"] != MODEL_VERSION:
        raise PaperFillLedgerError("unexpected simulation model version")
    if record["status"] not in FILL_STATUSES:
        raise PaperFillLedgerError("ledger records only filled or partial fill results")
    if not isinstance(record["symbol"], str) or not _SYMBOL.fullmatch(record["symbol"]):
        raise PaperFillLedgerError("invalid Bitpin symbol")
    for name in _NUMERIC_RECORD_FIELDS:
        _finite(record[name], name)
    if record["target_notional_quote"] <= 0:
        raise PaperFillLedgerError("target notional must be positive")
    if not 0 <= record["queue_ahead_ratio"] < 1:
        raise PaperFillLedgerError("queue ahead ratio must be within [0, 1)")
    if not 0 <= record["latency_seconds"] <= MAX_LATENCY_SECONDS:
        raise PaperFillLedgerError("latency is outside its allowed range")
    if not isinstance(record["partial_fill"], bool):
        raise PaperFillLedgerError("partial_fill must be a boolean")
    if record["fill_id"] != fill_id(record):
        raise PaperFillLedgerError("fill identity does not match the recorded values")
    if record["content_hash"] != _content_hash(record):
        raise PaperFillLedgerError("record content does not match its integrity hash")
    if record["execution_mode"] != "paper_only" or record["order_authorized"] is not False:
        raise PaperFillLedgerError("ledger is paper-only and never authorizes orders")


class PaperFillLedgerError(Exception):
    """Raised when simulated fill evidence cannot be safely read or appended."""


class JsonlPaperFillLedger:
    """Append-only JSONL ledger of simulated fills, keyed by deterministic fill_id."""

    def __init__(self, path, max_bytes=16 * 1024 * 1024, clock=None):
        if not isinstance(path, str) or not path:
            raise ValueError("path must be an explicit non-empty string")
        if type(max_bytes) is not int or not 1024 <= max_bytes <= 1024 * 1024 * 1024:
            raise ValueError("max_bytes is outside its allowed range")
        self.path = os.path.abspath(path)
        self.max_bytes = max_bytes
        self.clock = clock or __import__("time").time
        self._lock = threading.RLock()
        parent = os.path.dirname(self.path)
        if not os.path.isdir(parent) or os.path.realpath(parent) != parent:
            raise PaperFillLedgerError("ledger parent must be an existing non-symlink directory")

    def _read_bytes(self):
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(self.path, flags)
        except FileNotFoundError:
            return b""
        except OSError as exc:
            raise PaperFillLedgerError("cannot safely open ledger: %s" % type(exc).__name__)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise PaperFillLedgerError("ledger must be a single-link regular file")
            if info.st_size > self.max_bytes:
                raise PaperFillLedgerError("ledger exceeds configured size limit")
            chunks, remaining = [], self.max_bytes + 1
            while remaining:
                chunk = os.read(fd, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
            if len(data) > self.max_bytes:
                raise PaperFillLedgerError("ledger exceeds configured size limit")
            return data
        finally:
            os.close(fd)

    def inspect(self):
        """Return valid records plus explicit corruption and truncation diagnostics."""
        with self._lock:
            data = self._read_bytes()
            if not data:
                return {"records": [], "corrupt_lines": [], "truncated_final_line": False,
                        "status": "empty", "execution_mode": "paper_only",
                        "order_authorized": False}
            truncated = not data.endswith(b"\n")
            lines = data.splitlines()
            corrupt, records = [], []
            for number, raw in enumerate(lines, 1):
                if truncated and number == len(lines):
                    corrupt.append(number)
                    continue
                try:
                    record = json.loads(raw.decode("utf-8"))
                    _validate_record(record)
                except Exception:
                    corrupt.append(number)
                    continue
                records.append(record)
            return {"records": records, "corrupt_lines": sorted(set(corrupt)),
                    "truncated_final_line": truncated,
                    "status": "corrupt" if corrupt or truncated else "clean",
                    "execution_mode": "paper_only", "order_authorized": False}

    def append(self, result, recorded_at=None):
        """Append one simulated fill, refusing anything that is not paper-only."""
        stamp = _finite(self.clock() if recorded_at is None else recorded_at, "recorded_at")
        if stamp <= 0:
            raise PaperFillLedgerError("recorded_at must be a positive epoch timestamp")
        record = _record_from_result(result, stamp)
        encoded = (_canonical(record) + "\n").encode("utf-8")
        if len(encoded) > 64 * 1024:
            raise PaperFillLedgerError("ledger record exceeds size limit")
        with self._lock:
            data = self._read_bytes()
            if data and not data.endswith(b"\n"):
                raise PaperFillLedgerError("truncated final line; inspect and repair manually")
            if len(data) + len(encoded) > self.max_bytes:
                raise PaperFillLedgerError("ledger size limit reached; rotate explicitly")
            existing = self.inspect()
            if existing["status"] == "corrupt":
                raise PaperFillLedgerError("corrupt ledger; refusing append")
            for prior in existing["records"]:
                if prior["fill_id"] == record["fill_id"]:
                    prior_identity = dict(prior)
                    record_identity = dict(record)
                    prior_identity.pop("recorded_at", None)
                    record_identity.pop("recorded_at", None)
                    if _canonical(prior_identity) == _canonical(record_identity):
                        return {"status": "duplicate", "fill_id": record["fill_id"],
                                "record": prior, "execution_mode": "paper_only",
                                "order_authorized": False}
                    raise PaperFillLedgerError(
                        "fill identity conflicts with an existing ledger record")
            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(self.path, flags, 0o600)
            except OSError as exc:
                raise PaperFillLedgerError("cannot safely append ledger: %s" % type(exc).__name__)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise PaperFillLedgerError("ledger must be a single-link regular file")
                if info.st_size != len(data):
                    raise PaperFillLedgerError("ledger changed during append")
                view, offset = memoryview(encoded), 0
                while offset < len(view):
                    written = os.write(fd, view[offset:])
                    if written <= 0:
                        raise PaperFillLedgerError("short ledger write")
                    offset += written
                os.fsync(fd)
            finally:
                os.close(fd)
        return {"status": "appended", "fill_id": record["fill_id"], "record": record,
                "execution_mode": "paper_only", "order_authorized": False}
