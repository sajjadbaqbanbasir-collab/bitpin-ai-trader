"""Deterministic, allowlist-only projection of a completed research report.

This module is stdlib-only. It imports no broker, runner, wallet, notification,
order, or model module, so it can live on the research path. It turns a completed
research report payload into a versioned JSON document that downstream readers
can validate without parsing raw RSS text or trusting arbitrary report fields.

Every output field is built from an explicit allowlist. Unknown keys are dropped,
credential-shaped keys can never appear, text is length-bounded, and the rendered
bytes are deterministic for equal input. Nothing in this module authorizes an
order: a payload that claims ``order_authorized`` or a non-paper execution mode
is refused rather than rewritten.
"""
from decimal import Decimal, InvalidOperation
import json
import math
import os
import re
import stat
import tempfile

SCHEMA_VERSION = 2
SUPPORTED_SCHEMA_VERSIONS = frozenset({1, 2})
MAX_SNAPSHOT_BYTES = 1024 * 1024
MAX_SCREENED_CANDIDATES = 200
MAX_SHORTLIST = 50
MAX_REASON_KEYS = 64
MAX_TEXT_CHARS = 120
MAX_IDENTIFIER_CHARS = 80
MAX_NUMERIC_TEXT_CHARS = 64
SAVE_EXIT_CODE = 5

COMPLETED_REPORT_STATUSES = (
    "completed_with_candidates",
    "completed_no_markets",
    "completed_with_errors",
)

_EXECUTION_MODE = "paper_only"

_SAFE_TEXT = re.compile(r"^[^\x00-\x1f\x7f]*$")
_SYMBOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,%d}$" % (MAX_IDENTIFIER_CHARS - 1))
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:+/@-]{0,%d}$" % (MAX_IDENTIFIER_CHARS - 1))
_REASON = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_QUOTE = re.compile(r"^[A-Z0-9]{1,16}$")
_NUMERIC_TEXT = re.compile(r"^[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$")

_CREDENTIAL_EXACT = frozenset({
    "api_key", "apikey", "api_secret", "apisecret", "secret", "secrets",
    "secret_key", "client_secret", "private_key", "token", "tokens",
    "access_token", "refresh_token", "id_token", "bearer", "authorization",
    "auth", "password", "passwd", "credential", "credentials",
})
_CREDENTIAL_PREFIXES = (
    "api_key", "apikey", "api_secret", "apisecret", "secret", "password",
    "passwd", "authorization", "bearer", "access_token", "refresh_token",
    "private_key", "client_secret", "credential",
)
_CREDENTIAL_SUFFIXES = (
    "_api_key", "_apikey", "_secret", "_password", "_passwd", "_token",
    "_authorization", "_bearer", "_private_key", "_credential",
)


class ResearchSnapshotError(Exception):
    """Named, non-secret failure of the snapshot producer."""

    code = "snapshot_error"

    def __init__(self, detail=""):
        self.detail = str(detail)[:200]
        super().__init__(self.detail or self.code)


class SnapshotPayloadError(ResearchSnapshotError):
    code = "invalid_payload"


class SnapshotInvariantError(ResearchSnapshotError):
    code = "invariant_violation"


class SnapshotTooLarge(ResearchSnapshotError):
    code = "snapshot_too_large"


class SnapshotTargetError(ResearchSnapshotError):
    code = "invalid_target"


class SnapshotWriteError(ResearchSnapshotError):
    code = "write_failed"


def is_credential_key(key):
    """True when a mapping key names a credential rather than research data.

    Matching is separator-normalized and avoids substring matches so legitimate
    fields such as ``token_risk_status`` are not mistaken for secrets.
    """
    if not isinstance(key, str):
        return False
    normalized = key.strip().lower().replace("-", "_")
    if not normalized:
        return False
    if normalized in _CREDENTIAL_EXACT:
        return True
    if normalized.startswith(_CREDENTIAL_PREFIXES):
        return True
    return normalized.endswith(_CREDENTIAL_SUFFIXES)


def credential_keys_in(value):
    """Return every credential-shaped mapping key found anywhere in ``value``."""
    found = set()
    stack = [value]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            for key, nested in current.items():
                if is_credential_key(key):
                    found.add(key)
                stack.append(nested)
        elif isinstance(current, (list, tuple)):
            stack.extend(current)
    return found


def _text(value, limit=MAX_TEXT_CHARS):
    if not isinstance(value, str):
        return None
    collapsed = " ".join(value.split())
    if not collapsed or not _SAFE_TEXT.match(collapsed):
        return None
    return collapsed[:limit]


def _symbol(value):
    text = _text(value, MAX_IDENTIFIER_CHARS)
    if text is None:
        return None
    return text if _SYMBOL.match(text) else None


def _identifier(value):
    text = _text(value, MAX_IDENTIFIER_CHARS)
    if text is None:
        return None
    return text if _IDENTIFIER.match(text) else None


def _reason(value):
    text = _text(value, 64)
    if text is None:
        return "unnamed_reason"
    return text if _REASON.match(text) else "unnamed_reason"


def _count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return value


def _optional_count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _optional_int(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _number(value):
    """Return a JSON-safe finite number, or None. Never copies arbitrary text."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return str(value) if value.is_finite() else None
    if isinstance(value, str):
        text = value.strip()
        if not text or len(text) > MAX_NUMERIC_TEXT_CHARS:
            return None
        if not _NUMERIC_TEXT.match(text):
            return None
        try:
            parsed = Decimal(text)
        except (InvalidOperation, ValueError):
            return None
        return text if parsed.is_finite() else None
    return None


def _tri_state(value):
    if value is True or value is False:
        return value
    return None


def _require_false(value, label):
    if value is None or value is False:
        return False
    raise SnapshotInvariantError("%s must be false, not %s" % (label, type(value).__name__))


def _require_paper_mode(value, label):
    if value is None:
        return
    if value != _EXECUTION_MODE:
        raise SnapshotInvariantError("%s must be %r" % (label, _EXECUTION_MODE))


def _length_or_count(value, fallback):
    if isinstance(value, (list, tuple, dict)):
        return len(value)
    return _count(fallback)


def _reason_counts(value):
    if not isinstance(value, dict):
        return {}
    projected = {}
    for raw_key, raw_count in value.items():
        key = _reason(raw_key)
        projected[key] = projected.get(key, 0) + _count(raw_count)
    return {
        key: projected[key] for key in sorted(projected)[:MAX_REASON_KEYS]
    }


def _quote_coverage(value):
    if not isinstance(value, dict):
        return {}
    coverage = {}
    for raw_quote in sorted(value, key=lambda item: str(item)):
        if not isinstance(raw_quote, str):
            continue
        quote = raw_quote.strip().upper()
        row = value.get(raw_quote)
        if not _QUOTE.match(quote) or not isinstance(row, dict):
            continue
        coverage[quote] = {
            "catalogue_symbol_count": _count(row.get("catalogue_symbol_count")),
            "scanned_symbol_count": _count(row.get("scanned_symbol_count")),
            "unscanned_symbol_count": _count(row.get("unscanned_symbol_count")),
            "scan_coverage_pct": _number(row.get("scan_coverage_pct")),
            "snapshot_attempt_count": _count(row.get("snapshot_attempt_count")),
            "snapshot_success_count": _count(row.get("snapshot_success_count")),
            "snapshot_fetch_error_count": _count(
                row.get("snapshot_fetch_error_count")
            ),
            "snapshot_success_coverage_pct": _number(
                row.get("snapshot_success_coverage_pct")
            ),
        }
    return coverage


def _universe(payload):
    return {
        "active_symbol_count": _length_or_count(
            payload.get("active_symbols"), payload.get("active_symbol_count")
        ),
        "catalogue_symbol_count": _count(payload.get("catalogue_symbol_count")),
        "scanned_symbol_count": _count(payload.get("scanned_symbol_count")),
        "unscanned_symbol_count": _count(payload.get("unscanned_symbol_count")),
        "scan_coverage_pct": _number(payload.get("scan_coverage_pct")),
        "screened_count": _count(payload.get("screened_count")),
        "eligible_for_paper_count": _count(
            payload.get("eligible_for_paper_count")
        ),
        "rejected_count": _count(payload.get("rejected_count")),
        "error_count": _count(payload.get("error_count")),
        "quote_scan_coverage": _quote_coverage(
            payload.get("quote_scan_coverage")
        ),
    }


def _news(payload):
    feeds = []
    rows = payload.get("news_feed_results")
    if isinstance(rows, (list, tuple)):
        for row in rows[:MAX_SHORTLIST]:
            if not isinstance(row, dict):
                continue
            feeds.append({
                "site": _identifier(row.get("site")),
                "ok": row.get("ok") is True,
                "status": _optional_int(row.get("status")),
                "entry_count": _count(row.get("entry_count")),
                "route": _text(row.get("route"), 16),
            })
    return {
        "status": _text(payload.get("news_status"), 64),
        "headline_count": _count(payload.get("news_headline_count")),
        "source_count": _count(payload.get("news_source_count")),
        "feeds_tried": _count(payload.get("news_feeds_tried")),
        "feeds_ok": _count(payload.get("news_feeds_ok")),
        "feeds_failed": _count(payload.get("news_feeds_failed")),
        "feeds": feeds,
    }


def _screened_candidate(row):
    if not isinstance(row, dict):
        return None
    screening = row.get("screening") if isinstance(row.get("screening"), dict) else {}
    feasibility = (
        row.get("execution_feasibility")
        if isinstance(row.get("execution_feasibility"), dict) else {}
    )
    token_risk = row.get("token_risk") if isinstance(row.get("token_risk"), dict) else {}
    integrity = (
        row.get("market_integrity")
        if isinstance(row.get("market_integrity"), dict) else {}
    )
    technical = (
        row.get("technical_analysis")
        if isinstance(row.get("technical_analysis"), dict) else {}
    )
    opportunity = (
        technical.get("technical_opportunity")
        if isinstance(technical.get("technical_opportunity"), dict) else {}
    )
    _require_false(screening.get("order_authorized"), "screening.order_authorized")
    _require_false(
        feasibility.get("order_authorized"),
        "execution_feasibility.order_authorized",
    )
    reasons = screening.get("reasons")
    projected_reasons = []
    if isinstance(reasons, (list, tuple)):
        projected_reasons = [_reason(reason) for reason in reasons]
    return {
        "symbol": _symbol(row.get("symbol")),
        "screening_status": _text(screening.get("status"), 64),
        "eligible_for_paper": screening.get("eligible_for_paper") is True,
        "order_authorized": False,
        "screening_score": _count(screening.get("score")),
        "rejection_reasons": projected_reasons,
        "research_priority_rank": _optional_int(row.get("research_priority_rank")),
        "quote_volume_status": _text(row.get("quote_volume_status"), 32),
        "contract_risk_status": _text(row.get("contract_risk_status"), 32),
        "token_risk_status": _text(token_risk.get("status"), 32),
        "market_integrity_status": _text(integrity.get("status"), 32),
        "technical_score": _number(opportunity.get("score")),
        "data_coverage_pct": _number(
            opportunity.get("data_coverage_pct", opportunity.get("confidence_pct"))
        ),
        "execution_feasibility_status": _text(feasibility.get("status"), 40),
    }


def _weight_identity(container):
    """Scoring identity declared by one row, or None when the row declares none.

    A key holding ``None`` is "not declared", not a disagreement; a non-empty
    value that fails shape validation is declared-but-unusable and is kept as
    ``(None, version)`` so the report-level block cannot claim agreement. An
    over-long id is refused rather than silently truncated into a new id.
    """
    if not isinstance(container, dict):
        return None
    raw_id = container.get("weight_set_id")
    raw_version = container.get("weight_schema_version")
    if raw_id is None and raw_version is None:
        return None
    weight_set_id = (
        None if isinstance(raw_id, str) and len(raw_id) > MAX_IDENTIFIER_CHARS
        else _identifier(raw_id)
    )
    return (weight_set_id, _optional_int(raw_version))


def _technical_scoring(payload):
    """One report-level copy of the producer-reported scoring weight identity.

    The same identity explains both rendered tables, so it is projected once
    rather than per candidate. Rows that disagree yield no id instead of a
    guessed one; a malformed id is dropped rather than forwarded.
    """
    identities = []
    candidates = payload.get("candidates")
    if isinstance(candidates, (list, tuple)):
        for row in candidates[:MAX_SCREENED_CANDIDATES]:
            if not isinstance(row, dict):
                continue
            technical = row.get("technical_analysis")
            if not isinstance(technical, dict):
                continue
            identity = _weight_identity(technical.get("technical_opportunity"))
            if identity is not None:
                identities.append(identity)
    shortlist = payload.get("paper_candidate_shortlist")
    if isinstance(shortlist, (list, tuple)):
        for row in shortlist[:MAX_SHORTLIST]:
            identity = _weight_identity(row)
            if identity is not None:
                identities.append(identity)
    ids = {identity[0] for identity in identities}
    versions = {identity[1] for identity in identities}
    weight_set_id = next(iter(ids)) if len(ids) == 1 else None
    weight_schema_version = next(iter(versions)) if len(versions) == 1 else None
    return {
        "weight_set_id": weight_set_id,
        "weight_schema_version": weight_schema_version,
        "consistent": (weight_set_id is not None
                       and weight_schema_version is not None),
        "reporting_row_count": len(identities),
        "execution_mode": _EXECUTION_MODE,
        "order_authorized": False,
    }


def _screened_candidates(payload):
    rows = payload.get("candidates")
    if not isinstance(rows, (list, tuple)):
        return [], False
    projected = []
    for row in rows[:MAX_SCREENED_CANDIDATES]:
        candidate = _screened_candidate(row)
        if candidate is not None:
            projected.append(candidate)
    return projected, len(rows) > MAX_SCREENED_CANDIDATES


def _shortlist_row(row):
    if not isinstance(row, dict):
        return None
    _require_false(row.get("order_authorized"), "shortlist.order_authorized")
    return {
        "symbol": _symbol(row.get("symbol")),
        "research_priority_rank": _optional_int(row.get("research_priority_rank")),
        "technical_score": _number(row.get("technical_score")),
        "data_coverage_pct": _number(row.get("data_coverage_pct")),
        "momentum_alignment": _text(row.get("momentum_alignment"), 32),
        "hourly_confirmation": _tri_state(row.get("hourly_confirmation")),
        "paper_eligible": row.get("paper_eligible") is True,
        "order_authorized": False,
    }


def _shortlist(payload):
    rows = payload.get("paper_candidate_shortlist")
    if not isinstance(rows, (list, tuple)):
        return [], False
    projected = []
    for row in rows[:MAX_SHORTLIST]:
        candidate = _shortlist_row(row)
        if candidate is not None:
            projected.append(candidate)
    return projected, len(rows) > MAX_SHORTLIST


def _forecast_journal(value):
    if not isinstance(value, dict):
        return None
    _require_paper_mode(
        value.get("execution_mode"), "forecast_journal.execution_mode"
    )
    _require_false(
        value.get("order_authorized"), "forecast_journal.order_authorized"
    )
    summary = {
        "status": _text(value.get("status"), 64),
        "run_id": _identifier(value.get("run_id")),
        "horizon_seconds": _optional_int(value.get("horizon_seconds")),
        "baseline_rule": _text(value.get("baseline_rule"), 64),
        "forecast_count": _count(value.get("forecast_count")),
        "issued_count": _count(value.get("issued_count")),
        "not_issued_count": _count(value.get("not_issued_count")),
        "appended_count": _count(value.get("appended_count")),
        "duplicate_count": _count(value.get("duplicate_count")),
        "write_error_count": _count(value.get("write_error_count")),
        "refusal_reason_counts": _reason_counts(
            value.get("refusal_reason_counts")
        ),
        "error": _text(value.get("error"), 64),
        "execution_mode": _EXECUTION_MODE,
        "order_authorized": False,
    }
    return summary


def _cost_floor(payload):
    config = (
        payload.get("execution_feasibility_config")
        if isinstance(payload.get("execution_feasibility_config"), dict) else {}
    )
    rows = payload.get("candidates")
    projected_rows = []
    model_versions = set()
    if isinstance(rows, (list, tuple)):
        for row in rows[:MAX_SCREENED_CANDIDATES]:
            if not isinstance(row, dict):
                continue
            feasibility = row.get("execution_feasibility")
            if not isinstance(feasibility, dict):
                continue
            _require_false(
                feasibility.get("order_authorized"),
                "execution_feasibility.order_authorized",
            )
            model_version = _text(feasibility.get("model_version"), 32)
            if model_version is not None:
                model_versions.add(model_version)
            projected_rows.append({
                "symbol": _symbol(row.get("symbol")),
                "status": _text(feasibility.get("status"), 40),
                "reason": _text(feasibility.get("reason"), 120),
                "model_version": model_version,
                "total_round_trip_cost_bps": _number(
                    feasibility.get("total_round_trip_cost_bps")
                ),
            })
    if not config and not projected_rows:
        return None
    status_counts = _reason_counts(payload.get("execution_feasibility_status_counts"))
    return {
        "configured_notional_quote": _number(
            config.get("execution_notional_quote")
            if config.get("execution_notional_quote") is not None
            else payload.get("execution_notional_quote")
        ),
        "configured_depth_levels": _optional_int(
            config.get("configured_depth_levels")
        ),
        "model_version": (
            next(iter(model_versions)) if len(model_versions) == 1 else None
        ),
        "status_counts": status_counts,
        "candidates": projected_rows,
        "execution_mode": _EXECUTION_MODE,
        "order_authorized": False,
    }


def build_research_snapshot(payload):
    """Project ``payload`` into a versioned snapshot; refuse unsafe claims."""
    if not isinstance(payload, dict):
        raise SnapshotPayloadError("research payload must be a mapping")
    _require_paper_mode(payload.get("execution_mode"), "execution_mode")
    _require_false(payload.get("order_authorized"), "order_authorized")

    candidates, candidates_truncated = _screened_candidates(payload)
    shortlist, shortlist_truncated = _shortlist(payload)
    snapshot = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _number(payload.get("generated_at")),
        "status": _text(payload.get("status"), 64),
        "execution_mode": _EXECUTION_MODE,
        "order_authorized": False,
        "universe": _universe(payload),
        "news": _news(payload),
        "screened_candidates": candidates,
        "screened_candidates_truncated": candidates_truncated,
        "shortlist": shortlist,
        "shortlist_truncated": shortlist_truncated,
        "technical_scoring": _technical_scoring(payload),
        "rejection_reason_counts": _reason_counts(
            payload.get("rejection_reason_counts")
        ),
    }
    journal = _forecast_journal(payload.get("forecast_journal"))
    if journal is not None:
        snapshot["forecast_journal"] = journal
    cost_floor = _cost_floor(payload)
    if cost_floor is not None:
        snapshot["execution_cost_floor"] = cost_floor

    leaked = credential_keys_in(snapshot)
    if leaked:
        raise SnapshotInvariantError(
            "credential-shaped key in output: %s" % sorted(leaked)[0]
        )
    return snapshot


def render_snapshot(snapshot):
    """Canonical, deterministic JSON text for a built snapshot."""
    try:
        text = json.dumps(
            snapshot,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise SnapshotPayloadError(type(exc).__name__) from exc
    data = text + "\n"
    if len(data.encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise SnapshotTooLarge(
            "rendered snapshot exceeds %d bytes" % MAX_SNAPSHOT_BYTES
        )
    return data


def _validate_target(path):
    if not isinstance(path, str) or not path.strip():
        raise SnapshotTargetError("save path must be a non-empty string")
    target = os.path.abspath(path)
    directory = os.path.dirname(target)
    if not os.path.isdir(directory):
        raise SnapshotTargetError("target directory does not exist or is not a directory")
    try:
        info = os.lstat(target)
    except FileNotFoundError:
        info = None
    except OSError as exc:
        raise SnapshotTargetError("target is not readable") from exc
    if info is not None:
        if stat.S_ISLNK(info.st_mode):
            raise SnapshotTargetError("target is a symlink")
        if not stat.S_ISREG(info.st_mode):
            raise SnapshotTargetError("target is not a regular file")
    return target, directory


def _sync_directory(directory):
    try:
        descriptor = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def write_snapshot_atomic(data, path):
    """Atomically replace ``path`` with ``data`` via a temp file in its directory."""
    if not isinstance(data, (bytes, bytearray)):
        raise SnapshotPayloadError("snapshot data must be bytes")
    if len(data) > MAX_SNAPSHOT_BYTES:
        raise SnapshotTooLarge(
            "rendered snapshot exceeds %d bytes" % MAX_SNAPSHOT_BYTES
        )
    target, directory = _validate_target(path)
    descriptor = None
    temporary = None
    try:
        descriptor, temporary = tempfile.mkstemp(
            prefix=".research-snapshot-", suffix=".tmp", dir=directory
        )
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        temporary = None
        _sync_directory(directory)
    except OSError as exc:
        raise SnapshotWriteError(type(exc).__name__) from exc
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    return target


def is_completed_report(payload):
    if not isinstance(payload, dict):
        return False
    status = payload.get("status")
    return isinstance(status, str) and status in COMPLETED_REPORT_STATUSES


def save_research_snapshot(payload, path):
    """Build, render, and atomically save a snapshot for a completed report."""
    if not is_completed_report(payload):
        raise SnapshotPayloadError("report did not complete; nothing was saved")
    snapshot = build_research_snapshot(payload)
    data = render_snapshot(snapshot).encode("utf-8")
    write_snapshot_atomic(data, path)
    return len(data)
