"""Append-only outcomes for every paper fill-simulation intent.

This journal is research evidence only. It never places, cancels, or authorizes
orders. Rates describe the recorded simulator outcomes and assumptions, not live
market execution or profitability.
"""
import contextlib
import hashlib
import json
import os
import stat
import time

from .paper_fill_simulation import (
    FILL_STATUSES, REFUSED_STATUSES, STAGE_COST_MODEL, STAGE_INTENT,
    STAGE_LATENCY, STAGE_PARTICIPATION,
)

SCHEMA_VERSION = 2
# Version 1 rows keep the same field set and hash rule, so they stay readable.
# Their attempt_id was derived with recorded_at included and is therefore not
# dedupable against version 2 identities.
READABLE_SCHEMA_VERSIONS = frozenset({1, SCHEMA_VERSION})
MAX_RECORD_BYTES = 16384
MAX_JOURNAL_BYTES = 64 * 1024 * 1024
# Appends are serialized so the duplicate check cannot be interleaved by a second
# writer. The wait is bounded so a wedged writer fails loudly instead of hanging.
LOCK_SUFFIX = ".lock"
LOCK_TIMEOUT_SECONDS = 10.0
LOCK_POLL_SECONDS = 0.01
FIELDS = frozenset({
    "schema_version", "attempt_id", "recorded_at", "symbol", "decision_at",
    "fill_attempt_at", "status", "refusal_stage", "execution_mode",
    "order_authorized", "content_sha256",
})
# Refusals whose cause is the recorded book: the simulator names them, and
# collapsing them onto refused_invalid_snapshot would report a missing book as a
# malformed one.
STATUS_REFUSED_NO_RECORDED_SNAPSHOT = "refused_no_recorded_snapshot"
STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS = "refused_snapshot_without_levels"
STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD = "refused_snapshot_unusable_record"
SNAPSHOT_REFUSAL_STATUSES = frozenset({
    STATUS_REFUSED_NO_RECORDED_SNAPSHOT,
    STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS,
    STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD,
})
REFUSAL_STATUSES = REFUSED_STATUSES | SNAPSHOT_REFUSAL_STATUSES
STATUSES = FILL_STATUSES | REFUSAL_STATUSES
# A book-availability refusal happens before participation and cost_model, but
# the simulator records it inside its latency stage; the journal names the real
# cause rather than echoing a stage that does not describe it.
STAGE_SNAPSHOT = "snapshot"
REFUSAL_STAGES = frozenset({
    STAGE_INTENT, STAGE_LATENCY, STAGE_PARTICIPATION, STAGE_COST_MODEL,
    STAGE_SNAPSHOT,
})


class IntentJournalError(ValueError):
    """A journal path or record was refused without partial aggregation."""


class IntentJournalLockError(IntentJournalError):
    """Another writer held the journal lock past the bounded wait."""


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def lock_path(path):
    """Return the advisory lock file guarding ``path``."""
    return os.fspath(path) + LOCK_SUFFIX


def _try_lock(fd):
    if os.name == "nt":
        import msvcrt
        if os.fstat(fd).st_size == 0:
            os.write(fd, b"0")
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fd):
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def _exclusive_journal_lock(path, timeout=LOCK_TIMEOUT_SECONDS):
    """Serialize the duplicate check and the append across processes.

    The advisory lock is taken before the id check and held across the write,
    because those two steps are only safe together. The lock file is created once
    and never unlinked: removing it would let two writers hold separate locks on
    separate inodes and bring the race back. Because the lock belongs to the file
    descriptor, a writer that dies releases it, so a lock file left behind by a
    crashed writer is acquirable and needs no manual repair. If a live writer holds
    the lock past ``timeout``, this refuses rather than stealing it; the remedy is
    to wait for that writer, and at worst to remove only the lock file named in the
    error, never the recorded journal rows.
    """
    path = lock_path(path)
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags, 0o600)
    except OSError as exc:
        # Same refusal name as the journal open: the destination is unusable,
        # and the caller already treats any refused_journal_* name as fatal.
        raise IntentJournalError("refused_journal_open:" + type(exc).__name__)
    try:
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            try:
                _try_lock(fd)
            except OSError:
                if time.monotonic() >= deadline:
                    raise IntentJournalLockError("refused_journal_lock_timeout:" + path)
                time.sleep(LOCK_POLL_SECONDS)
            else:
                break
        try:
            yield
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


def _safe_regular_file(path, create=False):
    flags = os.O_WRONLY | os.O_APPEND
    if create:
        flags |= os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags, 0o600)
    except OSError as exc:
        raise IntentJournalError("refused_journal_open:" + type(exc).__name__)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        os.close(fd)
        raise IntentJournalError("refused_journal_not_regular")
    if info.st_nlink != 1:
        os.close(fd)
        raise IntentJournalError("refused_journal_multiple_links")
    if info.st_size > MAX_JOURNAL_BYTES:
        os.close(fd)
        raise IntentJournalError("refused_journal_size_limit")
    return fd


def _validate_result(result, recorded_at):
    if not isinstance(result, dict):
        raise IntentJournalError("refused_intent_not_mapping")
    allowed = {
        "symbol", "decision_at", "fill_attempt_at", "status", "stages",
        "execution_mode", "order_authorized",
    }
    if set(result) - allowed:
        raise IntentJournalError("refused_intent_unknown_field")
    if result.get("execution_mode") != "paper_only":
        raise IntentJournalError("refused_intent_non_paper")
    if result.get("order_authorized") is not False:
        raise IntentJournalError("refused_intent_order_authorized")
    status = result.get("status")
    if status not in STATUSES:
        raise IntentJournalError("refused_intent_unknown_status")
    symbol = result.get("symbol")
    if not isinstance(symbol, str) or not symbol or len(symbol) > 80:
        raise IntentJournalError("refused_intent_invalid_symbol")
    decision_at = result.get("decision_at")
    if isinstance(decision_at, bool) or not isinstance(decision_at, (int, float)):
        raise IntentJournalError("refused_intent_invalid_decision_time")
    fill_at = result.get("fill_attempt_at")
    if fill_at is not None and (isinstance(fill_at, bool) or not isinstance(fill_at, (int, float))):
        raise IntentJournalError("refused_intent_invalid_fill_time")
    stages = result.get("stages", ())
    if not isinstance(stages, (list, tuple)):
        raise IntentJournalError("refused_intent_invalid_stages")
    refusal_stage = None
    if status in SNAPSHOT_REFUSAL_STATUSES:
        refusal_stage = STAGE_SNAPSHOT
    elif status in REFUSED_STATUSES:
        refusal_stage = next((row.get("stage") for row in stages
                              if isinstance(row, dict) and row.get("status") == "refused"), None)
        if refusal_stage is not None and refusal_stage not in REFUSAL_STAGES:
            raise IntentJournalError("refused_intent_unknown_refusal_stage")
    base = {
        "schema_version": SCHEMA_VERSION,
        "recorded_at": float(recorded_at),
        "symbol": symbol,
        "decision_at": float(decision_at),
        "fill_attempt_at": float(fill_at) if fill_at is not None else None,
        "status": status,
        "refusal_stage": refusal_stage,
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    # recorded_at is journal metadata, not attempt identity: including it would
    # give one logical attempt a new id on every run and double the denominator.
    identity = {key: value for key, value in base.items() if key != "recorded_at"}
    base["attempt_id"] = hashlib.sha256(_canonical(identity).encode("utf-8")).hexdigest()
    base["content_sha256"] = hashlib.sha256(_canonical(base).encode("utf-8")).hexdigest()
    encoded = _canonical(base).encode("utf-8")
    if len(encoded) > MAX_RECORD_BYTES:
        raise IntentJournalError("refused_intent_record_too_large")
    return base


class IntentOutcomeJournal:
    """Append every simulated intent result to a protected JSONL file.

    Re-offering a logical attempt that is already on disk is idempotent: the
    second append reports ``duplicate`` and writes nothing, so a repeated run
    leaves the attempted-intent denominator unchanged. That idempotency holds
    across processes because ``append`` holds an exclusive lock over both the
    check and the write; ``IntentJournalLockError`` is raised instead of waiting
    forever or stealing a live writer's lock.
    """

    def __init__(self, path, lock_timeout=LOCK_TIMEOUT_SECONDS):
        self.path = os.fspath(path)
        self.lock_path = lock_path(self.path)
        self.lock_timeout = lock_timeout
        self._known_attempt_ids = None
        self._cache_stat_key = None

    def _journal_stat_key(self):
        try:
            info = os.lstat(self.path)
        except OSError:
            return None
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)

    def known_attempt_ids(self):
        """Load the ids already on disk so a re-append cannot double a row.

        An unreadable or unsafe existing journal raises instead of being
        appended to, because appending would make the file unaggregatable.
        The cache is keyed on the journal's identity and size, so a row written by
        another process invalidates it instead of staying invisible to this writer.
        """
        key = self._journal_stat_key()
        if self._known_attempt_ids is not None and key == self._cache_stat_key:
            return self._known_attempt_ids
        ids = (frozenset(row["attempt_id"] for row in read_intent_journal(self.path))
               if key is not None else frozenset())
        self._known_attempt_ids, self._cache_stat_key = ids, key
        return ids

    def append(self, result, recorded_at=None):
        """Append one result; return its attempt id and whether it was written."""
        row = _validate_result(result, time.time() if recorded_at is None else recorded_at)
        outcome = {"attempt_id": row["attempt_id"], "recorded_at": row["recorded_at"]}
        with _exclusive_journal_lock(self.path, self.lock_timeout):
            known = self.known_attempt_ids()
            if row["attempt_id"] in known:
                return dict(outcome, status="duplicate")
            fd = _safe_regular_file(self.path, create=True)
            try:
                with os.fdopen(fd, "ab", closefd=True) as handle:
                    handle.write((_canonical(row) + "\n").encode("utf-8"))
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                raise IntentJournalError("refused_journal_write:" + type(exc).__name__)
            self._known_attempt_ids = known | {row["attempt_id"]}
            self._cache_stat_key = self._journal_stat_key()
            return dict(outcome, status="appended")


def read_intent_journal(path):
    """Read all rows atomically; any malformed/duplicate row refuses the report."""
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise IntentJournalError("refused_journal_read:" + type(exc).__name__)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise IntentJournalError("refused_journal_path_type")
    if info.st_size > MAX_JOURNAL_BYTES:
        raise IntentJournalError("refused_journal_size_limit")
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_JOURNAL_BYTES + 1)
    except OSError as exc:
        raise IntentJournalError("refused_journal_read:" + type(exc).__name__)
    if len(raw) > MAX_JOURNAL_BYTES or (raw and not raw.endswith(b"\n")):
        raise IntentJournalError("refused_journal_truncated_or_oversize")
    rows, seen = [], set()
    for number, line in enumerate(raw.splitlines(), 1):
        try:
            row = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise IntentJournalError("refused_journal_invalid_json_line:%d" % number)
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise IntentJournalError("refused_journal_schema_mismatch:%d" % number)
        if row.get("schema_version") not in READABLE_SCHEMA_VERSIONS:
            raise IntentJournalError("refused_journal_schema_version:%d" % number)
        if row.get("execution_mode") != "paper_only" or row.get("order_authorized") is not False:
            raise IntentJournalError("refused_journal_execution_boundary:%d" % number)
        if row.get("status") not in STATUSES:
            raise IntentJournalError("refused_journal_unknown_status:%d" % number)
        digest = row.get("content_sha256")
        check = dict(row)
        check.pop("content_sha256", None)
        if digest != hashlib.sha256(_canonical(check).encode("utf-8")).hexdigest():
            raise IntentJournalError("refused_journal_hash_mismatch:%d" % number)
        attempt_id = row.get("attempt_id")
        if not isinstance(attempt_id, str) or attempt_id in seen:
            raise IntentJournalError("refused_journal_duplicate_or_invalid_id:%d" % number)
        seen.add(attempt_id)
        rows.append(row)
    return rows


def aggregate_intent_outcomes(rows):
    """Return deterministic rates with attempted-intent denominator."""
    if not isinstance(rows, (list, tuple)):
        raise IntentJournalError("refused_aggregate_invalid_rows")
    counts = {}
    for row in rows:
        status = row.get("status") if isinstance(row, dict) else None
        if status not in STATUSES:
            raise IntentJournalError("refused_aggregate_unknown_status")
        counts[status] = counts.get(status, 0) + 1
    attempted = len(rows)
    filled = counts.get("filled", 0)
    partial = counts.get("partial_fill", 0)
    refused = attempted - filled - partial

    def rate(numerator):
        if not attempted:
            return {"value": None, "denominator": 0,
                    "unavailable_reason": "no_attempted_intents"}
        return {"value": numerator / attempted, "denominator": attempted,
                "unavailable_reason": None}

    return {
        "attempted": attempted, "filled": filled, "partial_fill": partial,
        "refused": refused,
        "refused_by_status": {key: counts[key] for key in sorted(counts)
                              if key in REFUSAL_STATUSES},
        "fill_rate": rate(filled + partial),
        "refusal_rate": rate(refused),
        "partial_fill_rate": rate(partial),
        "basis": "attempted_intents",
        "partial_fill_counts_as_filled": True,
        "execution_mode": "paper_only", "order_authorized": False,
        "profitability_claim": False,
        "limitations": [
            "Rates describe recorded simulator outcomes under recorded snapshot and cost assumptions.",
            "They are not live-market fill rates, a profit estimate, or an order authorization.",
        ],
    }


def report_from_path(path):
    """Read and aggregate; a corrupt file yields no partial metrics."""
    rows = read_intent_journal(path)
    return aggregate_intent_outcomes(rows)
