"""Simulate paper-only staged fills against recorded Bitpin public snapshots.

Usage: python scripts/paper_fill_sim.py --snapshots PATH --intents PATH
       python scripts/paper_fill_sim.py --journal PATH --intents PATH
       [--ledger PATH] [--intent-journal PATH] [--latency-seconds 2]
       [--queue-ahead-ratio 0.5] [--max-snapshot-age-seconds 120]
       [--taker-fee-rate 0.0035] [--max-intents 200] [--format json|text]
       [--journal-lock-timeout SECONDS] [--as-of EPOCH]

The command is fully offline. It reads already-recorded public market snapshots
(a JSONL of snapshot records, the JSON report printed by
``scripts/memecoin_research.py --format json``, or a JSONL journal written by
``bitpin.market_journal``) and a JSONL of explicit paper-only order intents.
Exactly one recorded source must be supplied. The paper-only intent gate of
``bitpin.paper_fill_simulation`` is evaluated first and independently of the
recorded source, so an intent-only violation is always named as such. For each
gate-passing intent the newest snapshot observed at or before the intent decision
time is selected, so future data is never used, and the staged fill simulation in
``bitpin.paper_fill_simulation`` runs. Journal records are converted by
``bitpin.journal_staged_fill``, which reports every unusable record as a named
refusal instead of dropping it silently.

A saved research report carries no order book by safety design: the producer
strips ``bid_levels``, ``ask_levels``, ``recent_trades`` and
``candles_by_timeframe`` before writing a candidate. ``--report`` therefore
cannot produce a fill; it reports the named refusal
``refused_snapshot_without_levels`` and ``--journal`` is the replay route for a
recorded book.

``--as-of EPOCH`` replays a recorded journal at a declared reference instant
instead of the wall clock. Every adapter freshness and future-evidence bound is
judged at that instant, so a book recorded hours ago is usable evidence when the
reference time sits beside it. The staged-fill freshness gate is unchanged and
still judges the book at ``decision_at + latency_seconds``. Omitting ``--as-of``
keeps the wall-clock behaviour exactly. ``--as-of`` applies only to ``--journal``,
the only route that reads a clock; supplying it with ``--snapshots`` or
``--report`` is an ``invalid_input`` error rather than a silent no-op.

Every record that is read but not indexed is named exactly once in
``inputs.snapshot_refusals``, so ``inputs.invalid_snapshot_records`` always
equals ``len(inputs.snapshot_refusals)``. What a refusal row can say depends on
the route that read the record. ``--snapshots`` and ``--report`` refuse with the
closed ``SNAPSHOT_REFUSAL_STATUSES`` set -- ``refused_snapshot_missing_levels``,
``refused_snapshot_malformed_levels``, ``refused_snapshot_not_a_mapping``,
``refused_snapshot_unusable_symbol``, ``refused_snapshot_unusable_observed_at``
-- and each row carries ``line``, ``symbol`` (echoed only when it is already a
usable non-empty string, else ``null``) and ``status``. ``--journal`` instead
passes the adapter's own ``refused_journal_*`` vocabulary through unchanged, in
``inputs.snapshot_refusals[].status`` and in ``inputs.journal_refusals``; those
statuses belong to ``bitpin.journal_staged_fill.REFUSED_STATUSES`` and none of
them is in ``SNAPSHOT_REFUSAL_STATUSES``. A journal row carries the record's
symbol only when the adapter validated it against ``SYMBOL_PATTERN``, so a record
refused earlier -- every credential-shaped record among them -- reports
``symbol: null``.

An intent whose only records for its symbol were refused as an unusable book is
reported as ``refused_snapshot_without_levels`` and counted in
``summary.no_usable_book``; one whose records were refused for identity or
freshness reasons is reported as ``refused_snapshot_unusable_record`` and counted
in ``summary.no_usable_record``. ``refused_no_recorded_snapshot`` stays reserved
for symbols with no record at all -- on ``--journal`` that includes records
refused before their symbol was validated, because such a record cannot be
attributed to any symbol.

Nothing here contacts an exchange, loads credentials, or imports a broker,
runner, or order path. The optional ``--ledger`` file records simulated fill
evidence outside runner/broker state. Every output keeps
``execution_mode="paper_only"`` and ``order_authorized=false``.

``--intent-journal PATH`` appends every simulated result -- fills and refusals
alike -- to ``bitpin.paper_intent_journal``, so the attempted-intent population
reaches disk instead of being discarded. Only the intent journal's own field set
is projected; the paper-only gate is not relaxed to fit it. A result refused
before its symbol and decision time were validated carries no journal identity,
so it is counted in ``intent_journal.not_journalable`` rather than invented. The
journal identity of an attempt excludes ``recorded_at``, so re-running the same
inputs reports ``duplicates`` and appends nothing: the attempted denominator does
not inflate. The payload gains an ``intent_journal`` block only when the flag is
supplied, so output without it is unchanged.

``--journal-lock-timeout SECONDS`` bounds how long a run waits for the exclusive
lock an append holds over its duplicate check and its write. When another process
owns that lock, the journal step reports ``status="write_failed"`` naming
``refused_journal_lock_timeout`` and the run exits ``4``; it never steals a live
writer's lock and never deletes recorded rows.
"""
import argparse
import json
import math
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.paper_fill_simulation import (  # noqa: E402
    ASSUMPTIONS, DEFAULT_LATENCY_SECONDS, DEFAULT_QUEUE_AHEAD_RATIO, FILL_STATUSES,
    GATE_REFUSAL_STATUSES, LIMITATIONS, MAX_LATENCY_SECONDS, MODEL_VERSION,
    PaperFillLedgerError, JsonlPaperFillLedger, gate_intent, refuse_staged_fill,
    simulate_staged_fill,
)
from bitpin.execution_feasibility import (  # noqa: E402
    DEFAULT_MAX_AGE_SECONDS, DEFAULT_TAKER_FEE_RATE,
)
from bitpin.journal_staged_fill import (  # noqa: E402
    MID_POLICY_ALLOW_BOOK_DERIVED, JournalReadError, read_journal,
    STATUS_REFUSED_CROSSED, STATUS_REFUSED_EMPTY_SIDE, STATUS_REFUSED_LEVEL,
    STATUS_REFUSED_LEVEL_ORDER, STATUS_REFUSED_MID_PRICE,
)
from bitpin.paper_intent_journal import (  # noqa: E402
    STATUS_REFUSED_NO_RECORDED_SNAPSHOT as STATUS_NO_RECORDED_SNAPSHOT,
    STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD as STATUS_SNAPSHOT_UNUSABLE_RECORD,
    STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS as STATUS_SNAPSHOT_WITHOUT_LEVELS,
    LOCK_TIMEOUT_SECONDS, IntentJournalError, IntentJournalLockError,
    IntentOutcomeJournal,
)

SNAPSHOT_MISSING_LEVELS = "refused_snapshot_missing_levels"
SNAPSHOT_MALFORMED_LEVELS = "refused_snapshot_malformed_levels"
SNAPSHOT_NOT_A_MAPPING = "refused_snapshot_not_a_mapping"
SNAPSHOT_UNUSABLE_SYMBOL = "refused_snapshot_unusable_symbol"
SNAPSHOT_UNUSABLE_OBSERVED_AT = "refused_snapshot_unusable_observed_at"
SNAPSHOT_REFUSAL_STATUSES = frozenset({
    SNAPSHOT_MISSING_LEVELS,
    SNAPSHOT_MALFORMED_LEVELS,
    SNAPSHOT_NOT_A_MAPPING,
    SNAPSHOT_UNUSABLE_SYMBOL,
    SNAPSHOT_UNUSABLE_OBSERVED_AT,
})
# Journal-route refusals whose cause is the recorded book rather than the record's
# identity: the record carries levels that cannot price a fill, so it is placed at
# its own recorded time exactly as a refused --snapshots book is.
JOURNAL_BOOK_REFUSAL_STATUSES = frozenset({
    STATUS_REFUSED_EMPTY_SIDE,
    STATUS_REFUSED_LEVEL,
    STATUS_REFUSED_LEVEL_ORDER,
    STATUS_REFUSED_CROSSED,
    STATUS_REFUSED_MID_PRICE,
})
UNUSABLE_BOOK_REASON = (
    "the recorded source carries no usable bid_levels/ask_levels for this symbol "
    "at or before the decision time; a saved research report strips the book by "
    "safety design, so replay recorded books with --journal"
)
UNUSABLE_RECORD_REASON = (
    "a recorded snapshot exists for this symbol but could not be used: its "
    "identity or its observed_at is unusable at the decision time, so no fill can "
    "be priced and no level is invented"
)
MAX_INPUT_BYTES = 64 * 1024 * 1024
MIN_JOURNAL_LOCK_TIMEOUT = 0.05
MAX_JOURNAL_LOCK_TIMEOUT = 60.0
EXIT_OK = 0
EXIT_INVALID_INPUT = 2
EXIT_LEDGER_FAILED = 3
EXIT_INTENT_JOURNAL_FAILED = 4

MEANING = (
    "paper-only simulation evidence over recorded public snapshots; "
    "not a profit estimate, trade signal, or order authorization"
)


class InputError(Exception):
    """A recorded input file cannot be read or parsed safely."""


def _read_text(path):
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        raise InputError("cannot stat input file: %s" % type(exc).__name__)
    if size > MAX_INPUT_BYTES:
        raise InputError("input file exceeds the size bound")
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read(MAX_INPUT_BYTES + 1)
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError("cannot read input file: %s" % type(exc).__name__)


def _epoch(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def snapshots_from_report(payload):
    """Extract recorded snapshots from a saved read-only research report."""
    if not isinstance(payload, dict):
        return None
    candidates = payload.get("candidates")
    if not isinstance(candidates, list):
        return None
    snapshots = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        snapshot = candidate.get("snapshot")
        if isinstance(snapshot, dict):
            snapshots.append(snapshot)
    return snapshots


def _load_records(path, extractor=None):
    """Parse records with their 1-based source ordinal (JSONL line or list index)."""
    text = _read_text(path)
    stripped = text.strip()
    if not stripped:
        raise InputError("input file is empty")
    try:
        document = json.loads(stripped)
    except ValueError:
        document = None
    if document is not None:
        records = extractor(document) if extractor is not None else None
        if records is None:
            if isinstance(document, list):
                records = document
            elif isinstance(document, dict):
                records = [document]
            else:
                raise InputError("JSON document is not a record list or a research report")
        return [(ordinal, record) for ordinal, record in enumerate(records, 1)]
    records = []
    for number, line in enumerate(stripped.splitlines(), 1):
        if not line.strip():
            continue
        try:
            records.append((number, json.loads(line)))
        except ValueError:
            raise InputError("invalid JSON on line %d" % number)
    if not records:
        raise InputError("input file carries no records")
    return records


def _positive_decimal(value):
    """True for a value the fill contract can price: positive, finite, numeric."""
    if isinstance(value, bool):
        return False
    try:
        number = Decimal(str(value).strip())
    except (ArithmeticError, ValueError, TypeError):
        return False
    return number.is_finite() and number > 0


def _usable_level_side(rows):
    """True when one recorded side is a non-empty list of price/amount rows."""
    if not isinstance(rows, (list, tuple)) or not rows:
        return False
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            return False
        if not (_positive_decimal(row[0]) and _positive_decimal(row[1])):
            return False
    return True


def _book_status(record):
    """Named refusal for a record whose book cannot price a fill, else ``None``."""
    for key in ("bid_levels", "ask_levels"):
        rows = record.get(key)
        if not isinstance(rows, (list, tuple)) or not rows:
            return SNAPSHOT_MISSING_LEVELS
        if not _usable_level_side(rows):
            return SNAPSHOT_MALFORMED_LEVELS
    return None


def load_snapshots(path, report_source=False):
    """Index recorded snapshots that can actually price a fill.

    A record is indexed only when it carries a usable ``symbol``, a usable
    ``observed_at``, and both book sides as non-empty price/amount lists, so a
    newer level-less record can never shadow an older usable one. Every record
    that is read but not indexed is named exactly once in ``refusals`` with a
    status from ``SNAPSHOT_REFUSAL_STATUSES``, so ``invalid_records`` is by
    construction ``len(refusals)``. ``symbol`` is echoed only when it is already
    a usable non-empty string; no other payload value is echoed.
    ``report_source`` additionally counts level-less candidates in
    ``report_snapshots_without_levels``.
    """
    records = _load_records(path, snapshots_from_report)
    index, refusals = {}, []
    refused_at, unusable_symbols, report_without_levels = {}, set(), 0
    for ordinal, record in records:
        if not isinstance(record, dict):
            refusals.append({"line": ordinal, "symbol": None,
                             "status": SNAPSHOT_NOT_A_MAPPING})
            continue
        symbol = record.get("symbol")
        if not isinstance(symbol, str) or not symbol:
            refusals.append({"line": ordinal, "symbol": None,
                             "status": SNAPSHOT_UNUSABLE_SYMBOL})
            continue
        observed_at = _epoch(record.get("observed_at"))
        if observed_at is None:
            # Without a usable timestamp the record cannot be placed relative to
            # the decision time, so it is named for the symbol rather than denied.
            refusals.append({"line": ordinal, "symbol": symbol,
                             "status": SNAPSHOT_UNUSABLE_OBSERVED_AT})
            unusable_symbols.add(symbol)
            continue
        book_status = _book_status(record)
        if book_status is not None:
            refusals.append({"line": ordinal, "symbol": symbol, "status": book_status})
            refused_at.setdefault(symbol, []).append(observed_at)
            if report_source and book_status == SNAPSHOT_MISSING_LEVELS:
                report_without_levels += 1
            continue
        index.setdefault(symbol, []).append((observed_at, record))
    for rows in index.values():
        rows.sort(key=lambda row: row[0])
    return {"index": index, "loaded": len(records), "invalid_records": len(refusals),
            "symbols": sorted(index), "refusals": refusals, "refused_at": refused_at,
            "unusable_record_symbols": sorted(unusable_symbols),
            "report_snapshots_without_levels": report_without_levels}


def load_journal_snapshots(path, max_snapshot_age_seconds, now=None):
    """Adapt a JSONL market journal into the snapshot index used by the simulation.

    The journal allowlist does not persist a mid price, so the recorded
    best-bid/best-ask midpoint is derived explicitly and the policy is reported
    with the input counts. Every unusable record keeps its named refusal, and
    ``refusals`` repeats it in the snapshot-input shape so
    ``invalid_records == len(refusals)`` holds here exactly as it does for
    ``--snapshots``. A row carries the adapter's own ``refused_journal_*`` status
    and the record's symbol, which the adapter reports only once ``SYMBOL_PATTERN``
    accepted it; a record refused before that step reports ``symbol: None``.

    ``refused_at`` and ``unusable_record_symbols`` carry the same meaning as on
    ``--snapshots``: a book-level refusal that carries a recorded time is placed
    at that time so a later intent can be told its book was unusable, and every
    other symbol-attributable refusal names the symbol whose record could not be
    used. A refusal that never reached symbol validation cannot be attributed to a
    symbol at all, so it is reported in ``refusals`` only.

    ``now`` is the replay reference instant handed to the adapter's freshness and
    future-evidence bounds. ``None`` means the wall clock, which is why a book
    recorded long ago needs an explicit reference time to be replayed at all.
    """
    read = read_journal(
        path, max_book_age_seconds=max_snapshot_age_seconds,
        mid_price_policy=MID_POLICY_ALLOW_BOOK_DERIVED, now=now,
    )
    index, refusals = {}, []
    refused_at, unusable_symbols = {}, set()
    for refusal in read["refusals"]:
        symbol = refusal.get("symbol")
        refusals.append({"line": refusal.get("line"), "symbol": symbol,
                         "status": refusal.get("status")})
        if not symbol:
            continue
        observed_at = refusal.get("observed_at")
        if (refusal.get("status") in JOURNAL_BOOK_REFUSAL_STATUSES
                and observed_at is not None):
            refused_at.setdefault(symbol, []).append(float(observed_at))
        else:
            unusable_symbols.add(symbol)
    for snapshot in read["snapshots"]:
        index.setdefault(snapshot["symbol"], []).append(
            (float(snapshot["observed_at"]), snapshot))
    for rows in index.values():
        rows.sort(key=lambda row: row[0])
    return {
        "index": index,
        "loaded": read["adapted"],
        "invalid_records": read["invalid_records"],
        "symbols": sorted(index),
        "refusals": refusals,
        "refused_at": refused_at,
        "unusable_record_symbols": sorted(unusable_symbols),
        "journal_records": read["records"],
        "journal_refusals": read["refusals"],
        "mid_price_policy": read["mid_price_policy"],
    }


def load_intents(path, max_intents):
    records = _load_records(path)
    if len(records) > max_intents:
        raise InputError("intent count exceeds the configured bound")
    return [record for _, record in records]


def select_snapshot(index, symbol, decision_at):
    """Newest recorded snapshot at or before the decision time; never a future one."""
    rows = index.get(symbol) if isinstance(symbol, str) else None
    if not rows or decision_at is None:
        return None
    selected = None
    for observed_at, snapshot in rows:
        if observed_at <= decision_at:
            selected = snapshot
    return selected


def _refused_before(refused_at, symbol, decision_at):
    """True when an unusable-book record for the symbol is at or before the decision."""
    if not isinstance(symbol, str) or decision_at is None:
        return False
    return any(stamp <= decision_at for stamp in refused_at.get(symbol, ()))


def _has_unusable_record(symbols, symbol):
    """True when a record for the symbol was read but dropped for identity reasons."""
    return isinstance(symbol, str) and symbol in (symbols or ())


def _refusal_without_snapshot(intent, reason, status=STATUS_NO_RECORDED_SNAPSHOT):
    return {
        "model_version": MODEL_VERSION,
        "status": status,
        "reason": reason,
        "symbol": intent.get("symbol") if isinstance(intent, dict) else None,
        "decision_at": _epoch(intent.get("decision_at")) if isinstance(intent, dict) else None,
        "fill_attempt_at": None,
        "stages": [{"stage": "latency", "status": "refused", "detail": reason}],
        "execution": None,
        "filled_base": None,
        "spent_quote": None,
        "net_quote": None,
        "total_round_trip_cost_bps": None,
        "partial_fill": None,
        "execution_mode": "paper_only",
        "order_authorized": False,
    }


def _snapshot_refusal(gated, parsed, reason, status):
    """Refuse an already-gated intent because no usable recorded book was found."""
    gated["fill_attempt_at"] = parsed["decision_at"] + gated["latency_seconds"]
    return refuse_staged_fill(gated, status, reason)


def _decimal_text(value):
    return str(value) if isinstance(value, Decimal) else None


def _result_row(result):
    return {
        "symbol": result.get("symbol"),
        "status": result.get("status"),
        "reason": result.get("reason"),
        "decision_at": result.get("decision_at"),
        "fill_attempt_at": result.get("fill_attempt_at"),
        "snapshot_observed_at": result.get("snapshot_observed_at"),
        "filled_base": _decimal_text(result.get("filled_base")),
        "spent_quote": _decimal_text(result.get("spent_quote")),
        "net_quote": _decimal_text(result.get("net_quote")),
        "total_round_trip_cost_bps": _decimal_text(result.get("total_round_trip_cost_bps")),
        "partial_fill": result.get("partial_fill"),
        "stages": result.get("stages", ()),
        "execution_mode": "paper_only",
        "order_authorized": False,
    }


def simulate_intents(snapshots, intents, latency_seconds, queue_ahead_ratio,
                     max_snapshot_age_seconds, taker_fee_rate):
    """Simulate every intent in file order and summarize the outcome counts.

    The paper-only intent gate is evaluated before any recorded snapshot is
    selected, so an intent-only violation is always named as such instead of
    being reported as a missing or unusable recorded book.
    """
    results, summary_counts = [], {}
    spent, received, net, costs = Decimal(0), Decimal(0), Decimal(0), []
    no_snapshot = without_levels = unusable_record = 0
    for intent in intents:
        gated, parsed = gate_intent(
            intent, latency_seconds, queue_ahead_ratio,
            max_snapshot_age_seconds, taker_fee_rate,
        )
        if parsed is None:
            result = gated
        else:
            snapshot = select_snapshot(
                snapshots["index"], parsed["symbol"], parsed["decision_at"])
            if snapshot is not None:
                result = simulate_staged_fill(
                    snapshot, intent, latency_seconds=latency_seconds,
                    queue_ahead_ratio=queue_ahead_ratio,
                    max_snapshot_age_seconds=max_snapshot_age_seconds,
                    taker_fee_rate=taker_fee_rate,
                )
            elif _refused_before(
                    snapshots.get("refused_at", {}), parsed["symbol"],
                    parsed["decision_at"]):
                result = _snapshot_refusal(
                    gated, parsed, UNUSABLE_BOOK_REASON, STATUS_SNAPSHOT_WITHOUT_LEVELS)
                without_levels += 1
            elif _has_unusable_record(
                    snapshots.get("unusable_record_symbols", ()), parsed["symbol"]):
                result = _snapshot_refusal(
                    gated, parsed, UNUSABLE_RECORD_REASON, STATUS_SNAPSHOT_UNUSABLE_RECORD)
                unusable_record += 1
            else:
                result = _snapshot_refusal(
                    gated, parsed,
                    "no recorded snapshot exists at or before the decision time",
                    STATUS_NO_RECORDED_SNAPSHOT)
                no_snapshot += 1
        status = result.get("status")
        summary_counts[status] = summary_counts.get(status, 0) + 1
        if status in FILL_STATUSES:
            spent += result["spent_quote"] or Decimal(0)
            received += result["received_quote"] or Decimal(0)
            net += result["net_quote"] or Decimal(0)
            costs.append(result["total_round_trip_cost_bps"])
        results.append(result)
    filled = sum(summary_counts.get(status, 0) for status in FILL_STATUSES)
    refused = len(results) - filled
    return {
        "results": results,
        "summary": {
            "intents": len(results),
            "filled": summary_counts.get("filled", 0),
            "partial_fill": summary_counts.get("partial_fill", 0),
            "refused": refused,
            "intent_gate_refusals": sum(
                summary_counts.get(status, 0) for status in GATE_REFUSAL_STATUSES),
            "no_recorded_snapshot": no_snapshot,
            "no_usable_book": without_levels,
            "no_usable_record": unusable_record,
            "status_counts": summary_counts,
            "simulated_spent_quote": _decimal_text(spent),
            "simulated_received_quote": _decimal_text(received),
            "simulated_net_quote": _decimal_text(net),
            "mean_total_round_trip_cost_bps": (
                _decimal_text(sum(costs) / Decimal(len(costs))) if costs else None
            ),
        },
    }


def _append_to_ledger(ledger_path, results, write_errors):
    ledger = JsonlPaperFillLedger(ledger_path)
    appended = duplicates = 0
    for result in results:
        if result.get("status") not in FILL_STATUSES:
            continue
        try:
            outcome = ledger.append(result)
        except PaperFillLedgerError as exc:
            write_errors.append({"symbol": result.get("symbol"),
                                 "error": type(exc).__name__})
            continue
        if outcome["status"] == "duplicate":
            duplicates += 1
        else:
            appended += 1
    return {"enabled": True, "status": "ok", "appended": appended,
            "duplicates": duplicates, "write_errors": write_errors}


def _intent_journal_record(result):
    """Project one simulated result onto the intent journal's allowed fields."""
    return {
        "symbol": result.get("symbol"),
        "decision_at": result.get("decision_at"),
        "fill_attempt_at": result.get("fill_attempt_at"),
        "status": result.get("status"),
        "stages": result.get("stages", ()),
        "execution_mode": result.get("execution_mode"),
        "order_authorized": result.get("order_authorized"),
    }


def _append_to_intent_journal(journal_path, results, write_errors,
                              lock_timeout=LOCK_TIMEOUT_SECONDS):
    """Journal every evaluated result, fills and refusals alike.

    A gate refusal is counted as ``not_journalable``: the gate refuses before the
    symbol and decision time are validated, so journaling it would require
    inventing the identity the journal keys on.
    """
    journal = IntentOutcomeJournal(journal_path, lock_timeout=lock_timeout)
    # Refuse an unreadable journal once, before any row is attempted, rather
    # than appending to a file that could never be aggregated.
    journal.known_attempt_ids()
    appended = duplicates = not_journalable = 0
    for result in results:
        if result.get("status") in GATE_REFUSAL_STATUSES:
            not_journalable += 1
            continue
        try:
            outcome = journal.append(_intent_journal_record(result))
        except IntentJournalLockError:
            # Another writer owns the journal, so every remaining row would wait
            # out the same bound again. Fail the journal step as a whole instead.
            raise
        except IntentJournalError as exc:
            write_errors.append({"symbol": result.get("symbol"),
                                 "error": str(exc)})
            continue
        if outcome["status"] == "duplicate":
            duplicates += 1
        else:
            appended += 1
    return {"enabled": True, "status": "ok", "appended": appended,
            "duplicates": duplicates, "not_journalable": not_journalable,
            "write_errors": write_errors}


def build_payload(snapshots, snapshots_path, intents, intents_path, config,
                  ledger_path, journal_path=None, report_source=False,
                  intent_journal_path=None,
                  intent_journal_lock_timeout=LOCK_TIMEOUT_SECONDS):
    outcome = simulate_intents(
        snapshots, intents, config["latency_seconds"], config["queue_ahead_ratio"],
        config["max_snapshot_age_seconds"], config["taker_fee_rate"],
    )
    inputs = {
        "snapshots_provided": snapshots_path is not None,
        "journal_provided": journal_path is not None,
        "snapshots_loaded": snapshots["loaded"],
        "invalid_snapshot_records": snapshots["invalid_records"],
        "snapshot_refusals": snapshots.get("refusals", []),
        "snapshot_symbols": snapshots["symbols"],
        "intents_provided": intents_path is not None,
        "intents_loaded": len(intents),
    }
    if report_source:
        inputs["report_snapshots_without_levels"] = snapshots.get(
            "report_snapshots_without_levels", 0)
    payload = {
        "status": "completed",
        "mode": "paper_fill_simulation",
        "model_version": MODEL_VERSION,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "meaning": MEANING,
        "config": {
            "latency_seconds": config["latency_seconds"],
            "queue_ahead_ratio": str(config["queue_ahead_ratio"]),
            "max_snapshot_age_seconds": config["max_snapshot_age_seconds"],
            "taker_fee_rate": str(config["taker_fee_rate"]),
        },
        "inputs": inputs,
        "summary": outcome["summary"],
        "results": [_result_row(result) for result in outcome["results"]],
        "ledger": {"enabled": False, "status": "not_configured",
                   "appended": 0, "duplicates": 0, "write_errors": [],
                   "execution_mode": "paper_only", "order_authorized": False},
        "assumptions": ASSUMPTIONS,
        "limitations": LIMITATIONS,
    }
    if config.get("replay_reference_time") is not None:
        payload["config"]["replay_reference_time"] = config["replay_reference_time"]
    failed = False
    if ledger_path is not None:
        write_errors = []
        try:
            summary = _append_to_ledger(ledger_path, outcome["results"], write_errors)
        except (PaperFillLedgerError, ValueError) as exc:
            payload["ledger"] = {
                "enabled": True, "status": "write_failed",
                "error": type(exc).__name__, "appended": 0, "duplicates": 0,
                "write_errors": write_errors,
                "execution_mode": "paper_only", "order_authorized": False,
            }
            failed = True
        else:
            if write_errors:
                summary["status"] = "partial_write_failure"
                failed = True
            summary["execution_mode"] = "paper_only"
            summary["order_authorized"] = False
            payload["ledger"] = summary
    if journal_path is not None:
        payload["inputs"]["journal_records"] = snapshots["journal_records"]
        payload["inputs"]["adapted_journal_records"] = snapshots["loaded"]
        payload["inputs"]["journal_mid_price_policy"] = snapshots["mid_price_policy"]
        payload["inputs"]["journal_refusals"] = snapshots["journal_refusals"]
    journal_failed = False
    if intent_journal_path is not None:
        write_errors = []
        try:
            summary = _append_to_intent_journal(
                intent_journal_path, outcome["results"], write_errors,
                lock_timeout=intent_journal_lock_timeout)
        except (IntentJournalError, ValueError) as exc:
            payload["intent_journal"] = {
                "enabled": True, "status": "write_failed",
                "error": str(exc), "appended": 0, "duplicates": 0,
                "not_journalable": 0, "write_errors": write_errors,
                "execution_mode": "paper_only", "order_authorized": False,
            }
            journal_failed = True
        else:
            if write_errors:
                summary["status"] = "partial_write_failure"
                journal_failed = True
            summary["execution_mode"] = "paper_only"
            summary["order_authorized"] = False
            payload["intent_journal"] = summary
    for failure in payload["ledger"]["write_errors"]:
        print("ledger write error: %s: %s" % (failure["error"], failure["symbol"]),
              file=sys.stderr)
    if payload["ledger"]["status"] == "write_failed":
        print("ledger error: %s" % payload["ledger"].get("error", "unknown"),
              file=sys.stderr)
    if "intent_journal" in payload:
        for failure in payload["intent_journal"]["write_errors"]:
            print("intent journal error: %s: %s"
                  % (failure["error"], failure["symbol"]), file=sys.stderr)
        if payload["intent_journal"]["status"] == "write_failed":
            print("intent journal error: %s"
                  % payload["intent_journal"].get("error", "unknown"), file=sys.stderr)
    return payload, failed, journal_failed


def _render_text(payload):
    summary = payload["summary"]
    lines = [
        "Bitpin paper-only staged fill simulation",
        f"Execution: {payload['execution_mode']} "
        f"(orders authorized: {bool(payload['order_authorized'])})",
        f"Snapshots loaded: {payload['inputs']['snapshots_loaded']} "
        f"(unusable records skipped: {payload['inputs']['invalid_snapshot_records']})",
        f"Snapshot refusals: {len(payload['inputs']['snapshot_refusals'])} "
        "(named in inputs.snapshot_refusals)",
        f"Intents: {summary['intents']}; filled: {summary['filled']}; "
        f"partial: {summary['partial_fill']}; refused: {summary['refused']}",
        f"Intent gate refusals: {summary['intent_gate_refusals']} "
        "(intent stage is evaluated before any snapshot lookup)",
        "Refusal counts: " + (
            ", ".join(f"{status}={count}" for status, count in
                      sorted(summary["status_counts"].items()))
            or "none"
        ),
        f"Simulated spent quote: {summary['simulated_spent_quote']}; "
        f"net quote: {summary['simulated_net_quote']}; "
        f"mean round-trip cost bps: {summary['mean_total_round_trip_cost_bps']}",
        f"Ledger: {payload['ledger']['status']} "
        f"(appended {payload['ledger']['appended']}, "
        f"duplicates {payload['ledger']['duplicates']})",
        "",
        "This report is research simulation evidence over recorded public "
        "snapshots. It is not a profit estimate, trade signal, or order "
        "authorization.",
    ]
    if "report_snapshots_without_levels" in payload["inputs"]:
        lines.insert(7, (
            "Report snapshots without levels: "
            f"{payload['inputs']['report_snapshots_without_levels']} "
            "(--report carries no book by safety design; --journal is the "
            "recorded-book replay route)"))
    if "replay_reference_time" in payload["config"]:
        lines.insert(2, (
            "Replay reference time: "
            f"{payload['config']['replay_reference_time']} "
            "(--as-of; journal freshness is judged at this instant, the fill "
            "gate still judges it at decision time plus latency)"))
    if "intent_journal" in payload:
        block = payload["intent_journal"]
        position = next(index for index, line in enumerate(lines)
                        if line.startswith("Ledger:")) + 1
        lines.insert(position, (
            f"Intent journal: {block['status']} "
            f"(appended {block['appended']}, duplicates {block['duplicates']}, "
            f"not journalable {block['not_journalable']})"))
    return "\n".join(lines)


def _decimal_arg(text):
    try:
        value = Decimal(text.strip())
    except Exception:
        raise argparse.ArgumentTypeError("expected a decimal string")
    if not value.is_finite():
        raise argparse.ArgumentTypeError("expected a finite decimal string")
    return value


def _finite_float(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("expected a number")
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError("expected a finite number")
    return value


def _epoch_arg(text):
    value = _finite_float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("expected a positive epoch timestamp")
    return value


def _positive_int(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("expected an integer")
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", default=None, metavar="PATH",
                        help="JSONL snapshot records or a saved research report JSON")
    parser.add_argument("--report", default=None, metavar="PATH",
                        help="alias of --snapshots for a saved research report JSON")
    parser.add_argument("--journal", default=None, metavar="PATH",
                        help="JSONL journal written by bitpin.market_journal")
    parser.add_argument("--intents", required=True, metavar="PATH",
                        help="JSONL of explicit paper-only order intents")
    parser.add_argument("--ledger", default=None, metavar="PATH",
                        help="optional append-only JSONL ledger for simulated fills")
    parser.add_argument("--intent-journal", default=None, metavar="PATH",
                        help="optional append-only JSONL journal of every simulated "
                             "intent outcome, fills and refusals alike")
    parser.add_argument("--journal-lock-timeout", type=_finite_float,
                        default=LOCK_TIMEOUT_SECONDS, metavar="SECONDS",
                        help="bounded wait for a concurrent writer's intent-journal "
                             "lock before the run fails closed (0.05..60)")
    parser.add_argument("--latency-seconds", type=_finite_float,
                        default=DEFAULT_LATENCY_SECONDS, metavar="SECONDS")
    parser.add_argument("--queue-ahead-ratio", type=_decimal_arg,
                        default=Decimal(DEFAULT_QUEUE_AHEAD_RATIO), metavar="RATIO")
    parser.add_argument("--max-snapshot-age-seconds", type=_finite_float,
                        default=DEFAULT_MAX_AGE_SECONDS, metavar="SECONDS")
    parser.add_argument("--taker-fee-rate", type=_decimal_arg,
                        default=DEFAULT_TAKER_FEE_RATE, metavar="RATE")
    parser.add_argument("--max-intents", type=_positive_int, default=200, metavar="N")
    parser.add_argument("--as-of", type=_epoch_arg, default=None, metavar="EPOCH",
                        help="replay the recorded journal at this epoch second "
                             "instead of the wall clock")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)

    sources = [(flag, path) for flag, path in (
        ("--journal", args.journal), ("--snapshots", args.snapshots),
        ("--report", args.report)) if path is not None]
    if not sources:
        print(json.dumps({
            "status": "invalid_input",
            "error": "a recorded snapshot source is required: exactly one of "
                     "--journal, --snapshots, or --report",
            "execution_mode": "paper_only", "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT
    if len(sources) > 1:
        print(json.dumps({
            "status": "invalid_input",
            "error": "exactly one recorded snapshot source is allowed; got %s"
                     % " and ".join(flag for flag, _ in sources),
            "execution_mode": "paper_only", "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT
    snapshots_path = sources[0][1]
    report_source = args.report is not None
    if args.as_of is not None and args.journal is None:
        print(json.dumps({
            "status": "invalid_input",
            "error": "--as-of replays a recorded journal clock and is only "
                     "meaningful with --journal",
            "execution_mode": "paper_only", "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT

    config = {
        "latency_seconds": args.latency_seconds,
        "queue_ahead_ratio": args.queue_ahead_ratio,
        "max_snapshot_age_seconds": args.max_snapshot_age_seconds,
        "taker_fee_rate": args.taker_fee_rate,
        "replay_reference_time": args.as_of,
    }
    if config["latency_seconds"] < 0 or config["latency_seconds"] > MAX_LATENCY_SECONDS:
        print(json.dumps({
            "status": "invalid_input",
            "error": "latency-seconds is outside the allowed range",
            "execution_mode": "paper_only", "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT
    if not MIN_JOURNAL_LOCK_TIMEOUT <= args.journal_lock_timeout <= MAX_JOURNAL_LOCK_TIMEOUT:
        print(json.dumps({
            "status": "invalid_input",
            "error": "journal-lock-timeout is outside the allowed range",
            "execution_mode": "paper_only", "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT

    try:
        if args.journal is not None:
            snapshots = load_journal_snapshots(
                args.journal, config["max_snapshot_age_seconds"],
                now=config["replay_reference_time"])
        else:
            snapshots = load_snapshots(snapshots_path, report_source=report_source)
        intents = load_intents(args.intents, args.max_intents)
    except (InputError, JournalReadError) as exc:
        print(json.dumps({
            "status": "invalid_input", "error": str(exc),
            "execution_mode": "paper_only", "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT

    payload, ledger_failed, journal_failed = build_payload(
        snapshots, None if args.journal is not None else snapshots_path,
        intents, args.intents, config, args.ledger, journal_path=args.journal,
        report_source=report_source, intent_journal_path=args.intent_journal,
        intent_journal_lock_timeout=args.journal_lock_timeout,
    )
    if args.format == "text":
        print(_render_text(payload))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    if ledger_failed:
        return EXIT_LEDGER_FAILED
    return EXIT_INTENT_JOURNAL_FAILED if journal_failed else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
