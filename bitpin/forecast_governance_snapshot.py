"""Allowlist-only projection of forecast governance evidence for the panel.

The governance CLI computes a drift comparison and prints it; nothing persisted it,
so the operator panel could not review the evidence. This module turns that
payload into a versioned, bounded document and re-validates it on read.

It reuses the research snapshot module's atomic writer and credential-key guard.
It has no strategy, market-eligibility, broker, order, or portfolio interface, and
it never records a promotion or an order authorization: a payload claiming a
non-paper execution mode, an authorized order, or a promoted outcome is refused
rather than rewritten.
"""
import json
import math
import re

from bitpin.forecast_governance import GOVERNANCE_MEANING
from bitpin.research_snapshot import (
    MAX_SNAPSHOT_BYTES,
    ResearchSnapshotError,
    credential_keys_in,
    write_snapshot_atomic,
)

SCHEMA_VERSION = 1
SUPPORTED_SCHEMA_VERSIONS = frozenset({1})
DOCUMENT_STATUS = "recorded"
EXECUTION_MODE = "paper_only"
MAX_COUNT = 2 ** 62
MAX_EPOCH = 253402214400
MAX_DELTA_MAGNITUDE = 1e6
MAX_SYMBOLS_RECORDED = 200

DELTA_METRICS = ("coverage", "hit_rate", "median_forward_return", "rank_statistic")
COMPARISON_STATUSES = frozenset({"compared", "insufficient_sample"})
COMPARISON_REASONS = frozenset({
    "both_windows_meet_minimum",
    "one_or_both_windows_below_minimum",
})
WINDOW_VERDICTS = frozenset({"descriptive_evidence_only", "insufficient_sample"})
GATE_STATUSES = frozenset({"not_promoted", "insufficient_evidence"})
GATE_REASONS = frozenset({
    "calibration_never_authorizes_promotion",
    "missing_or_insufficient_calibration_evidence",
    "invalid_summary",
})
JOURNAL_STATUSES = frozenset({"clean", "empty", "corrupt"})

_TOKEN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_TIMEFRAME = re.compile(r"^[0-9]{1,4}[a-z]{1,2}$")
_SYMBOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,79}$")


class GovernanceSnapshotError(Exception):
    """Named, non-secret failure of the governance projection."""

    code = "governance_snapshot_error"

    def __init__(self, detail=""):
        self.detail = str(detail)[:200]
        super().__init__(self.detail or self.code)


class GovernancePayloadError(GovernanceSnapshotError):
    code = "invalid_payload"


class GovernanceInvariantError(GovernanceSnapshotError):
    code = "invariant_violation"


class GovernanceTooLarge(GovernanceSnapshotError):
    code = "document_too_large"


class GovernanceTargetError(GovernanceSnapshotError):
    code = "invalid_target"


class GovernanceWriteError(GovernanceSnapshotError):
    code = "write_failed"


def _token(value, allowed, label):
    if not isinstance(value, str) or not _TOKEN.match(value) or value not in allowed:
        raise GovernancePayloadError("%s is not an allowlisted token" % label)
    return value


def _count(value, label):
    if isinstance(value, bool) or type(value) is not int:
        raise GovernancePayloadError("%s must be a bounded non-negative integer" % label)
    if not 0 <= value < MAX_COUNT:
        raise GovernancePayloadError("%s must be a bounded non-negative integer" % label)
    return value


def _epoch(value, label):
    if isinstance(value, bool) or type(value) not in (int, float):
        raise GovernancePayloadError("%s must be a finite epoch timestamp" % label)
    number = float(value)
    if not math.isfinite(number) or number <= 0 or number > MAX_EPOCH:
        raise GovernancePayloadError("%s must be a finite epoch timestamp" % label)
    return number


def _ratio(value, label):
    if value is None:
        return None
    if isinstance(value, bool) or type(value) not in (int, float):
        raise GovernancePayloadError("%s must be a ratio or unavailable" % label)
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise GovernancePayloadError("%s must be a ratio or unavailable" % label)
    return number


def _delta(value, label):
    """An unavailable delta stays unavailable; it is never rewritten as zero."""
    if value is None or value == "unavailable":
        return None
    if isinstance(value, bool) or type(value) not in (int, float):
        raise GovernancePayloadError("%s must be a bounded number or unavailable" % label)
    number = float(value)
    if not math.isfinite(number) or abs(number) > MAX_DELTA_MAGNITUDE:
        raise GovernancePayloadError("%s must be a bounded number or unavailable" % label)
    return number


def _timeframe(value):
    if not isinstance(value, str) or not _TIMEFRAME.match(value):
        raise GovernancePayloadError("timeframe is not a bounded token")
    return value


def _window(value, label):
    if not isinstance(value, dict):
        raise GovernancePayloadError("%s must be a mapping" % label)
    record_count = _count(value.get("record_count"), "%s.record_count" % label)
    resolved_count = _count(value.get("resolved_count"), "%s.resolved_count" % label)
    if resolved_count > record_count:
        raise GovernanceInvariantError("%s resolved more records than it holds" % label)
    return {
        "verdict": _token(value.get("verdict"), WINDOW_VERDICTS, "%s.verdict" % label),
        "record_count": record_count,
        "resolved_count": resolved_count,
        "coverage": _ratio(value.get("coverage"), "%s.coverage" % label),
    }


def _comparison(value):
    if not isinstance(value, dict):
        raise GovernancePayloadError("comparison must be a mapping")
    earlier_at = _epoch(value.get("earlier_at"), "comparison.earlier_at")
    later_at = _epoch(value.get("later_at"), "comparison.later_at")
    if later_at <= earlier_at:
        raise GovernanceInvariantError("comparison.later_at must exceed earlier_at")
    deltas = value.get("deltas")
    if not isinstance(deltas, dict):
        raise GovernancePayloadError("comparison.deltas must be a mapping")
    return {
        "status": _token(value.get("status"), COMPARISON_STATUSES, "comparison.status"),
        "reason": _token(value.get("reason"), COMPARISON_REASONS, "comparison.reason"),
        "min_sample": _count(value.get("min_sample"), "comparison.min_sample"),
        "earlier_at": earlier_at,
        "later_at": later_at,
        "earlier": _window(value.get("earlier"), "comparison.earlier"),
        "later": _window(value.get("later"), "comparison.later"),
        "deltas": {
            metric: _delta(deltas.get(metric), "comparison.deltas.%s" % metric)
            for metric in DELTA_METRICS
        },
    }


def _gate(value):
    if not isinstance(value, dict):
        raise GovernancePayloadError("promotion_gate must be a mapping")
    return {
        "status": _token(value.get("status"), GATE_STATUSES, "promotion_gate.status"),
        "reason": _token(value.get("reason"), GATE_REASONS, "promotion_gate.reason"),
    }


def _require_gate_consistency(comparison, gate):
    """A comparison that reached a verdict can only ever end in not_promoted."""
    expected = "not_promoted" if comparison["status"] == "compared" else "insufficient_evidence"
    if gate["status"] != expected:
        raise GovernanceInvariantError(
            "promotion_gate %s contradicts comparison %s"
            % (gate["status"], comparison["status"])
        )


def _journal(value):
    if not isinstance(value, dict):
        raise GovernancePayloadError("journal must be a mapping")
    if value.get("writes_performed") is not False:
        raise GovernanceInvariantError("governance run reported a write")
    evaluated = value.get("symbols_evaluated")
    if not isinstance(evaluated, list) or len(evaluated) > MAX_SYMBOLS_RECORDED:
        raise GovernancePayloadError("journal.symbols_evaluated must be a bounded list")
    for symbol in evaluated:
        if not isinstance(symbol, str) or not _SYMBOL.match(symbol):
            raise GovernancePayloadError("journal.symbols_evaluated holds an invalid symbol")
    errors = value.get("candle_read_errors")
    if not isinstance(errors, dict) or len(errors) > MAX_SYMBOLS_RECORDED:
        raise GovernancePayloadError("journal.candle_read_errors must be a bounded mapping")
    return {
        "inspect_status": _token(value.get("inspect_status"), JOURNAL_STATUSES,
                                 "journal.inspect_status"),
        "symbols_evaluated_count": len(evaluated),
        "symbols_skipped_due_to_limit": _count(
            value.get("symbols_skipped_due_to_limit"), "journal.symbols_skipped_due_to_limit"),
        "candle_read_error_count": len(errors),
        "writes_performed": False,
    }


def _stored_journal(value):
    """Validate the already-projected journal counts; nothing is recounted."""
    if not isinstance(value, dict):
        raise GovernancePayloadError("journal must be a mapping")
    if value.get("writes_performed") is not False:
        raise GovernanceInvariantError("stored document claims a governance write")
    return {
        "inspect_status": _token(value.get("inspect_status"), JOURNAL_STATUSES,
                                 "journal.inspect_status"),
        "symbols_evaluated_count": _count(
            value.get("symbols_evaluated_count"), "journal.symbols_evaluated_count"),
        "symbols_skipped_due_to_limit": _count(
            value.get("symbols_skipped_due_to_limit"), "journal.symbols_skipped_due_to_limit"),
        "candle_read_error_count": _count(
            value.get("candle_read_error_count"), "journal.candle_read_error_count"),
        "writes_performed": False,
    }


def _is_supported_version(value):
    """Strict integer match; ``True`` must not pass as schema version 1."""
    return type(value) is int and value in SUPPORTED_SCHEMA_VERSIONS


def _require_paper(mapping, label):
    if mapping.get("execution_mode") != EXECUTION_MODE:
        raise GovernanceInvariantError("%s is not paper_only" % label)
    if mapping.get("order_authorized") is not False:
        raise GovernanceInvariantError("%s does not deny order authorization" % label)


def _require_no_credentials(document):
    leaked = credential_keys_in(document)
    if leaked:
        raise GovernanceInvariantError(
            "credential-shaped key in output: %s" % sorted(leaked)[0]
        )


def build_governance_projection(payload, generated_at):
    """Project a completed governance payload; refuse unsafe or malformed claims."""
    if not isinstance(payload, dict):
        raise GovernancePayloadError("governance payload must be a mapping")
    _require_paper(payload, "governance payload")
    if not _is_supported_version(payload.get("schema_version")):
        raise GovernancePayloadError("unsupported producer schema_version")
    if payload.get("status") != "governed":
        raise GovernancePayloadError("governance run did not complete")
    governance = payload.get("governance")
    if not isinstance(governance, dict):
        raise GovernancePayloadError("governance payload has no governance block")
    _require_paper(governance, "governance block")
    if not _is_supported_version(governance.get("schema_version")):
        raise GovernancePayloadError("unsupported governance schema_version")

    comparison = _comparison(governance.get("comparison"))
    gate = _gate(governance.get("promotion_gate"))
    _require_gate_consistency(comparison, gate)
    projection = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _epoch(generated_at, "generated_at"),
        "status": DOCUMENT_STATUS,
        "execution_mode": EXECUTION_MODE,
        "order_authorized": False,
        "meaning": GOVERNANCE_MEANING,
        "timeframe": _timeframe(payload.get("timeframe")),
        "comparison": comparison,
        "promotion_gate": gate,
        "journal": _journal(governance.get("journal")),
    }
    _require_no_credentials(projection)
    return projection


def validate_governance_document(document):
    """Re-validate a stored projection; returns only allowlisted fields."""
    if not isinstance(document, dict):
        raise GovernancePayloadError("governance document must be a mapping")
    if not _is_supported_version(document.get("schema_version")):
        raise GovernancePayloadError("unsupported schema_version")
    _require_paper(document, "governance document")
    if document.get("status") != DOCUMENT_STATUS:
        raise GovernancePayloadError("governance document status is not recorded")

    comparison = _comparison(document.get("comparison"))
    gate = _gate(document.get("promotion_gate"))
    _require_gate_consistency(comparison, gate)
    clean = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _epoch(document.get("generated_at"), "generated_at"),
        "status": DOCUMENT_STATUS,
        "execution_mode": EXECUTION_MODE,
        "order_authorized": False,
        "meaning": GOVERNANCE_MEANING,
        "timeframe": _timeframe(document.get("timeframe")),
        "comparison": comparison,
        "promotion_gate": gate,
        "journal": _stored_journal(document.get("journal")),
    }
    _require_no_credentials(clean)
    return clean


def render_governance(projection):
    """Canonical, deterministic JSON text for a validated projection."""
    try:
        text = json.dumps(
            projection,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise GovernancePayloadError(type(exc).__name__) from exc
    data = text + "\n"
    if len(data.encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise GovernanceTooLarge("rendered document exceeds %d bytes" % MAX_SNAPSHOT_BYTES)
    return data


def save_governance_snapshot(payload, path, generated_at):
    """Build, render, and atomically save a governance document."""
    projection = build_governance_projection(payload, generated_at)
    data = render_governance(projection).encode("utf-8")
    try:
        write_snapshot_atomic(data, path)
    except ResearchSnapshotError as exc:
        error = GovernanceTargetError if exc.code == "invalid_target" else GovernanceWriteError
        raise error(exc.code) from exc
    return len(data)
