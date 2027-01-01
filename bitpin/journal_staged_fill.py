"""Adapt one recorded public market-journal book record into a staged fill snapshot.

``bitpin.paper_fill_simulation.simulate_staged_fill`` consumes the snapshot shape
that ``bitpin.memecoin_market_data`` emits, but a record written by
``bitpin.market_journal.JsonlMarketJournal`` stores the same book evidence under
a different envelope: the local receive time is ``received_at``, and the levels
sit in ``payload.bids``/``payload.asks`` as JSON numbers or strings. This module
is only that transition. It never estimates a book, never synthesizes an
exchange timestamp, never reads the network, and never reaches an order path.

Provenance mirrors ``bitpin.event_execution_replay._validated_snapshot``:
``schema_version == 1``, ``source == "bitpin_public_market"``,
``status == "recorded"``, a book-kind ``event_type``, a symbol agreement,
``received_at >= source_timestamp``, and a bounded freshness window. On top of
that the adapter refuses a record whose envelope or payload declares a non-paper
``execution_mode``, an ``order_authorized`` other than ``False``, or a
credential-shaped key.

Every rejection is a named refusal, so a malformed record is attributed to the
adapter boundary and never to the cost model. A refusal reports the record's own
``symbol`` and ``observed_at`` only once both have been validated, so a record
refused earlier -- every credential-shaped record among them -- reports
``symbol: None`` and ``observed_at: None`` and no unvalidated field is echoed.
``mid_price`` follows the same
rule: a declared mid that is a float, null, non-finite, non-positive, or outside
the recorded spread is refused here instead of surfacing later as
``refused_cost_model``. When a record carries no mid at all, the default
``MID_POLICY_RECORDED_ONLY`` policy refuses it; the explicit
``MID_POLICY_ALLOW_BOOK_DERIVED`` policy instead computes the midpoint of the
recorded best bid and best ask as a ``Decimal``. The JSONL journal allowlist
subset does not persist ``mid_price``, so the paper CLI opts into the derived
policy and the result records which policy produced the value.

The module imports only the standard library. It imports no broker, runner,
wallet, notification, network, or credential module.
"""
import json
import math
import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

SCHEMA_VERSION = 1
TRUSTED_SOURCE = "bitpin_public_market"
RECORDED_STATUS = "recorded"
PAPER_EXECUTION_MODE = "paper_only"
BOOK_EVENT_TYPES = frozenset((
    "rest_initial_order_book",
    "websocket_order_book_snapshot",
    "rest_resync_order_book",
))

MID_POLICY_RECORDED_ONLY = "recorded_only"
MID_POLICY_ALLOW_BOOK_DERIVED = "allow_book_derived"
MID_POLICIES = frozenset((MID_POLICY_RECORDED_ONLY, MID_POLICY_ALLOW_BOOK_DERIVED))

MID_SOURCE_RECORDED = "recorded"
MID_SOURCE_DERIVED = "derived_best_bid_ask"

DEFAULT_MAX_BOOK_AGE_SECONDS = 120.0
FUTURE_TOLERANCE_SECONDS = 5.0
MAX_JOURNAL_BYTES = 64 * 1024 * 1024
MAX_JOURNAL_RECORDS = 20000

SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{2,20}_[A-Z0-9]{2,10}$")

STATUS_ADAPTED = "adapted"
STATUS_REFUSED_RECORD = "refused_journal_record_malformed"
STATUS_REFUSED_MISSING_FIELD = "refused_journal_missing_field"
STATUS_REFUSED_UNKNOWN_FIELD = "refused_journal_unknown_field"
STATUS_REFUSED_CREDENTIAL_FIELD = "refused_journal_credential_field"
STATUS_REFUSED_SCHEMA_VERSION = "refused_journal_schema_version"
STATUS_REFUSED_SOURCE = "refused_journal_untrusted_source"
STATUS_REFUSED_STATUS = "refused_journal_not_recorded"
STATUS_REFUSED_EVENT_TYPE = "refused_journal_event_type"
STATUS_REFUSED_SYMBOL = "refused_journal_symbol_mismatch"
STATUS_REFUSED_EXECUTION_MODE = "refused_journal_execution_mode"
STATUS_REFUSED_ORDER_AUTHORIZED = "refused_journal_order_authorized"
STATUS_REFUSED_TIMESTAMP = "refused_journal_timestamp"
STATUS_REFUSED_TIMESTAMP_ORDER = "refused_journal_timestamp_order"
STATUS_REFUSED_FUTURE = "refused_journal_future_evidence"
STATUS_REFUSED_STALE = "refused_journal_stale_evidence"
STATUS_REFUSED_MID_PRICE = "refused_journal_mid_price"
STATUS_REFUSED_EMPTY_SIDE = "refused_journal_empty_side"
STATUS_REFUSED_LEVEL = "refused_journal_level"
STATUS_REFUSED_LEVEL_ORDER = "refused_journal_level_order"
STATUS_REFUSED_CROSSED = "refused_journal_crossed_book"
STATUS_REFUSED_PAYLOAD = "refused_journal_payload"
STATUS_REFUSED_LINE = "refused_journal_line_not_json"

REFUSED_STATUSES = frozenset((
    STATUS_REFUSED_RECORD, STATUS_REFUSED_MISSING_FIELD,
    STATUS_REFUSED_UNKNOWN_FIELD, STATUS_REFUSED_CREDENTIAL_FIELD,
    STATUS_REFUSED_SCHEMA_VERSION, STATUS_REFUSED_SOURCE,
    STATUS_REFUSED_STATUS, STATUS_REFUSED_EVENT_TYPE, STATUS_REFUSED_SYMBOL,
    STATUS_REFUSED_EXECUTION_MODE, STATUS_REFUSED_ORDER_AUTHORIZED,
    STATUS_REFUSED_TIMESTAMP, STATUS_REFUSED_TIMESTAMP_ORDER,
    STATUS_REFUSED_FUTURE, STATUS_REFUSED_STALE, STATUS_REFUSED_MID_PRICE,
    STATUS_REFUSED_EMPTY_SIDE, STATUS_REFUSED_LEVEL,
    STATUS_REFUSED_LEVEL_ORDER, STATUS_REFUSED_CROSSED,
    STATUS_REFUSED_PAYLOAD, STATUS_REFUSED_LINE,
))

ENVELOPE_FIELDS = frozenset((
    "schema_version", "event_id", "source", "event_type", "symbol",
    "received_at", "source_timestamp", "payload", "status", "execution_mode",
    "order_authorized",
))
REQUIRED_ENVELOPE_FIELDS = (
    "schema_version", "source", "event_type", "symbol", "received_at",
    "source_timestamp", "payload", "status",
)
PAYLOAD_FIELDS = frozenset((
    "symbol", "bids", "asks", "mid_price", "id", "trade_id", "side", "price",
    "amount", "quantity", "volume", "timestamp", "datetime",
))
REQUIRED_PAYLOAD_FIELDS = ("bids", "asks")
SENSITIVE_KEY_PARTS = (
    "token", "secret", "password", "authorization", "api_key", "apikey",
    "credential", "cookie", "account", "wallet", "email", "phone", "address",
    "signature", "private_key", "passphrase",
)


class JournalReadError(Exception):
    """Raised when a whole journal file cannot be read inside its bounds."""


def _refusal(status, reason, provenance=None, symbol=None, observed_at=None):
    return {
        "status": status,
        "reason": reason,
        "snapshot": None,
        "provenance": provenance,
        "execution_mode": PAPER_EXECUTION_MODE,
        "order_authorized": False,
        "symbol": symbol,
        "observed_at": observed_at,
    }


def _sensitive_key(key):
    if not isinstance(key, str):
        return False
    lowered = key.lower()
    return any(part in lowered for part in SENSITIVE_KEY_PARTS)


def _age_bound(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("max_book_age_seconds must be a finite number")
    bound = float(value)
    if not math.isfinite(bound) or bound <= 0:
        raise ValueError("max_book_age_seconds must be a positive finite duration")
    return bound


def _clock(now):
    if now is None:
        import time
        now = time.time()
    if isinstance(now, bool) or not isinstance(now, (int, float, Decimal)):
        raise ValueError("now must be a finite epoch timestamp")
    stamp = float(now)
    if not math.isfinite(stamp) or stamp <= 0:
        raise ValueError("now must be a positive finite epoch timestamp")
    return stamp


def _timestamp(value):
    """Epoch seconds from a recorded journal timestamp, or None when unusable."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        stamp = float(value)
        if not math.isfinite(stamp):
            return None
        if stamp > 100000000000:
            stamp /= 1000.0
        return stamp if stamp > 0 else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            numeric = Decimal(text)
        except (InvalidOperation, ValueError):
            numeric = None
        if numeric is not None:
            if not numeric.is_finite() or numeric <= 0:
                return None
            stamp = float(numeric)
            if stamp > 100000000000:
                stamp /= 1000.0
            return stamp if stamp > 0 else None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except (ValueError, OverflowError):
            return None
        if parsed.tzinfo is None:
            return None
        try:
            stamp = parsed.timestamp()
        except (OverflowError, ValueError):
            return None
        return stamp if math.isfinite(stamp) and stamp > 0 else None
    return None


def _level_decimal(value):
    """Positive finite Decimal for a recorded level value, or None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int):
        parsed = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            return None
        parsed = Decimal(str(value))
    elif isinstance(value, str):
        try:
            parsed = Decimal(value.strip())
        except (InvalidOperation, ValueError):
            return None
    else:
        return None
    if not parsed.is_finite() or parsed <= 0:
        return None
    try:
        converted = float(parsed)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(converted) or converted <= 0:
        return None
    return parsed


def _declared_mid(value):
    """Decimal from a mid_price the record itself declares, or a refusal reason."""
    if isinstance(value, float):
        return None, "declared mid_price is a float; a recorded mid must be a str/Decimal"
    if isinstance(value, bool) or value is None:
        return None, "declared mid_price is null/boolean; it is not usable recorded evidence"
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int):
        parsed = Decimal(value)
    elif isinstance(value, str):
        try:
            parsed = Decimal(value.strip())
        except (InvalidOperation, ValueError):
            return None, "declared mid_price is not a decimal value"
    else:
        return None, "declared mid_price is not a decimal value"
    if not parsed.is_finite() or parsed <= 0:
        return None, "declared mid_price is not a positive finite value"
    try:
        converted = float(parsed)
    except (OverflowError, ValueError):
        return None, "declared mid_price is outside the representable range"
    if not math.isfinite(converted) or converted <= 0:
        return None, "declared mid_price is outside the representable range"
    return parsed, None


def _level_row(row, side, index):
    """Return (Decimal price, Decimal amount) or a refusal reason."""
    if isinstance(row, dict):
        price_value = row.get("price")
        amount_value = row.get("amount")
        if amount_value is None:
            amount_value = row.get("quantity")
        if amount_value is None:
            amount_value = row.get("volume")
    elif isinstance(row, (list, tuple)) and len(row) >= 2:
        price_value, amount_value = row[0], row[1]
    else:
        return None, None, "%s level %d is not a price/amount pair" % (side, index)
    price = _level_decimal(price_value)
    if price is None:
        return None, None, "%s level %d price is not a positive finite value" % (side, index)
    amount = _level_decimal(amount_value)
    if amount is None:
        return None, None, "%s level %d amount is not a positive finite value" % (side, index)
    return price, amount, None


def _book_side(payload, key, side):
    """Return (levels as (str, str) pairs, refusal status, refusal reason)."""
    if key not in payload:
        return None, STATUS_REFUSED_MISSING_FIELD, "payload.%s is missing" % key
    rows = payload.get(key)
    if not isinstance(rows, (list, tuple)) or not rows:
        return None, STATUS_REFUSED_EMPTY_SIDE, "payload.%s is empty or not a level list" % key
    levels = []
    previous = None
    for index, row in enumerate(rows, 1):
        price, amount, error = _level_row(row, side, index)
        if error is not None:
            return None, STATUS_REFUSED_LEVEL, error
        if previous is not None:
            if price == previous:
                return None, STATUS_REFUSED_LEVEL_ORDER, (
                    "%s level %d duplicates a recorded price" % (side, index))
            if side == "bids" and price > previous:
                return None, STATUS_REFUSED_LEVEL_ORDER, (
                    "bid levels are not strictly descending")
            if side == "asks" and price < previous:
                return None, STATUS_REFUSED_LEVEL_ORDER, (
                    "ask levels are not strictly ascending")
        previous = price
        levels.append((str(price), str(amount)))
    return levels, None, None


def _credential_key(record, payload):
    for key in record:
        if _sensitive_key(key):
            return True
    if isinstance(payload, dict):
        for key, value in payload.items():
            if _sensitive_key(key):
                return True
            if key in ("bids", "asks") and isinstance(value, (list, tuple)):
                for row in value:
                    if isinstance(row, dict):
                        for level_key in row:
                            if _sensitive_key(level_key):
                                return True
    return False


_ABSENT = object()


def _declared_flag(record, payload, key):
    """The declared value of ``key`` from the envelope or the payload."""
    if key in record:
        return record.get(key)
    if isinstance(payload, dict) and key in payload:
        return payload.get(key)
    return _ABSENT


def adapt_journal_record(record, symbol=None, *, now=None,
                         max_book_age_seconds=DEFAULT_MAX_BOOK_AGE_SECONDS,
                         mid_price_policy=MID_POLICY_RECORDED_ONLY):
    """Convert one validated journal record into a staged-fill snapshot mapping.

    ``symbol`` pins the market the caller intends to simulate; a record for any
    other market is refused. ``now`` is the caller clock used for the freshness
    and future-evidence bounds. Configuration problems raise ``ValueError``;
    every problem with the record itself returns a named refusal result.
    """
    if mid_price_policy not in MID_POLICIES:
        raise ValueError("mid_price_policy must be one of %s"
                         % ", ".join(sorted(MID_POLICIES)))
    age_bound = _age_bound(max_book_age_seconds)
    clock = _clock(now)

    # A refusal may name the record's own symbol only after SYMBOL_PATTERN accepts
    # it, so a record refused before that step -- every credential-shaped record
    # among them -- can never echo an unvalidated envelope field.
    refusal_symbol = None
    refusal_observed_at = None

    def _refuse(status, reason):
        return _refusal(status, reason, symbol=refusal_symbol,
                        observed_at=refusal_observed_at)

    if not isinstance(record, dict):
        return _refuse(STATUS_REFUSED_RECORD, "journal record must be a mapping")

    payload = record.get("payload")
    if _credential_key(record, payload):
        return _refuse(
            STATUS_REFUSED_CREDENTIAL_FIELD,
            "journal record carries a credential-shaped key; its value is never read",
        )

    unknown = sorted(str(key) for key in set(record) - ENVELOPE_FIELDS)
    if unknown:
        return _refuse(STATUS_REFUSED_UNKNOWN_FIELD,
                       "journal record carries unsupported fields: %s" % ", ".join(unknown))
    missing = [field for field in REQUIRED_ENVELOPE_FIELDS if field not in record]
    if missing:
        return _refuse(STATUS_REFUSED_MISSING_FIELD,
                       "journal record is missing fields: %s" % ", ".join(missing))

    if record.get("schema_version") != SCHEMA_VERSION:
        return _refuse(STATUS_REFUSED_SCHEMA_VERSION,
                       "journal record schema_version is not %d" % SCHEMA_VERSION)
    if record.get("source") != TRUSTED_SOURCE:
        return _refuse(STATUS_REFUSED_SOURCE,
                       "journal record source is not the trusted public market source")
    if record.get("status") != RECORDED_STATUS:
        return _refuse(STATUS_REFUSED_STATUS, "journal record status is not recorded")
    if record.get("event_type") not in BOOK_EVENT_TYPES:
        return _refuse(STATUS_REFUSED_EVENT_TYPE,
                       "journal record event_type is not an allowlisted book event")

    record_symbol = record.get("symbol")
    if not isinstance(record_symbol, str) or not SYMBOL_PATTERN.fullmatch(record_symbol):
        return _refuse(STATUS_REFUSED_SYMBOL,
                       "journal record symbol is not an upper-case Bitpin market symbol")
    refusal_symbol = record_symbol
    if symbol is not None and record_symbol != symbol:
        return _refuse(STATUS_REFUSED_SYMBOL,
                       "journal record symbol does not match the requested symbol")
    if not isinstance(payload, dict):
        return _refuse(STATUS_REFUSED_PAYLOAD, "journal record payload must be a mapping")
    payload_symbol = payload.get("symbol")
    if payload_symbol is not None and payload_symbol != record_symbol:
        return _refuse(STATUS_REFUSED_SYMBOL,
                       "journal record payload symbol does not match the record symbol")

    execution_mode = _declared_flag(record, payload, "execution_mode")
    if execution_mode is not _ABSENT and execution_mode != PAPER_EXECUTION_MODE:
        return _refuse(STATUS_REFUSED_EXECUTION_MODE,
                       "journal record declares an execution_mode other than paper_only")
    declared_authorization = _declared_flag(record, payload, "order_authorized")
    if declared_authorization is not _ABSENT and declared_authorization is not False:
        return _refuse(STATUS_REFUSED_ORDER_AUTHORIZED,
                       "journal record declares an order_authorized value other "
                       "than false; recorded public market evidence never "
                       "authorizes an order")

    unknown = sorted(str(key) for key in set(payload) - PAYLOAD_FIELDS)
    if unknown:
        return _refuse(STATUS_REFUSED_UNKNOWN_FIELD,
                       "journal payload carries unsupported fields: %s" % ", ".join(unknown))
    missing = [field for field in REQUIRED_PAYLOAD_FIELDS if field not in payload]
    if missing:
        return _refuse(STATUS_REFUSED_MISSING_FIELD,
                       "journal payload is missing fields: %s" % ", ".join(missing))

    received_at = _timestamp(record.get("received_at"))
    if received_at is None:
        return _refuse(STATUS_REFUSED_TIMESTAMP,
                       "journal record received_at is missing or not a usable epoch timestamp")
    refusal_observed_at = received_at
    source_timestamp = _timestamp(record.get("source_timestamp"))
    if source_timestamp is None:
        return _refuse(STATUS_REFUSED_TIMESTAMP,
                       "journal record source_timestamp is missing or not a usable epoch timestamp")
    if received_at < source_timestamp:
        return _refuse(STATUS_REFUSED_TIMESTAMP_ORDER,
                       "journal record source_timestamp is after the local receive time")
    if received_at > clock + FUTURE_TOLERANCE_SECONDS:
        return _refuse(STATUS_REFUSED_FUTURE,
                       "journal record received_at is in the future")
    if clock - received_at > age_bound:
        return _refuse(STATUS_REFUSED_STALE,
                       "journal record received_at is older than the freshness bound")
    if received_at - source_timestamp > age_bound:
        return _refuse(STATUS_REFUSED_STALE,
                       "journal record carried evidence older than the freshness bound")

    bids, status, reason = _book_side(payload, "bids", "bids")
    if bids is None:
        return _refuse(status, reason)
    asks, status, reason = _book_side(payload, "asks", "asks")
    if asks is None:
        return _refuse(status, reason)
    best_bid = Decimal(bids[0][0])
    best_ask = Decimal(asks[0][0])
    if best_bid >= best_ask:
        return _refuse(STATUS_REFUSED_CROSSED,
                       "journal record book is crossed or locked")

    mid_source = MID_SOURCE_DERIVED
    if "mid_price" in payload:
        mid, reason = _declared_mid(payload.get("mid_price"))
        if mid is None:
            return _refuse(STATUS_REFUSED_MID_PRICE, reason)
        if mid < best_bid or mid > best_ask:
            return _refuse(STATUS_REFUSED_MID_PRICE,
                           "declared mid_price is outside the recorded best bid and best ask")
        mid_source = MID_SOURCE_RECORDED
    elif mid_price_policy == MID_POLICY_ALLOW_BOOK_DERIVED:
        mid = (best_bid + best_ask) / Decimal(2)
        if not mid.is_finite() or mid <= 0:
            return _refuse(STATUS_REFUSED_MID_PRICE,
                           "recorded best bid and best ask do not yield a usable mid_price")
        try:
            converted = float(mid)
        except (OverflowError, ValueError):
            converted = None
        if converted is None or not math.isfinite(converted) or converted <= 0:
            return _refuse(STATUS_REFUSED_MID_PRICE,
                           "recorded best bid and best ask do not yield a usable mid_price")
    else:
        return _refuse(
            STATUS_REFUSED_MID_PRICE,
            "journal record carries no mid_price and the recorded-only mid policy is "
            "in force; a mid is never estimated silently",
        )

    snapshot = {
        "symbol": record_symbol,
        "observed_at": received_at,
        "mid_price": mid,
        "ask_levels": [list(level) for level in asks],
        "bid_levels": [list(level) for level in bids],
        "depth_levels": max(len(bids), len(asks)),
    }
    provenance = {
        "event_id": record.get("event_id"),
        "event_type": record.get("event_type"),
        "symbol": record_symbol,
        "schema_version": SCHEMA_VERSION,
        "source": TRUSTED_SOURCE,
        "status": RECORDED_STATUS,
        "observed_at": received_at,
        "received_at": received_at,
        "source_timestamp": source_timestamp,
        "book_age_seconds": clock - received_at,
        "source_lag_seconds": received_at - source_timestamp,
        "mid_price_source": mid_source,
        "mid_price_policy": mid_price_policy,
    }
    return {
        "status": STATUS_ADAPTED,
        "reason": None,
        "snapshot": snapshot,
        "provenance": provenance,
        "execution_mode": PAPER_EXECUTION_MODE,
        "order_authorized": False,
    }


def read_journal(path, *, symbol=None, now=None,
                 max_book_age_seconds=DEFAULT_MAX_BOOK_AGE_SECONDS,
                 mid_price_policy=MID_POLICY_RECORDED_ONLY,
                 max_bytes=MAX_JOURNAL_BYTES, max_records=MAX_JOURNAL_RECORDS):
    """Adapt a bounded JSONL journal, keeping per-record refusals out of the way.

    A single unreadable or invalid line is reported as a named refusal and does
    not abort the stream. Whole-file problems (unreadable path, empty file,
    size or record bound exceeded) raise :class:`JournalReadError`.
    """
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1024:
        raise ValueError("max_bytes must be an integer of at least 1024")
    if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
        raise ValueError("max_records must be a positive integer")
    age_bound = _age_bound(max_book_age_seconds)
    clock = _clock(now)
    if mid_price_policy not in MID_POLICIES:
        raise ValueError("mid_price_policy must be one of %s"
                         % ", ".join(sorted(MID_POLICIES)))

    if not isinstance(path, str) or not path:
        raise JournalReadError("journal path must be a non-empty string")
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        raise JournalReadError("cannot stat journal file: %s" % type(exc).__name__)
    if size > max_bytes:
        raise JournalReadError("journal file exceeds the size bound")
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read(max_bytes + 1)
    except (OSError, UnicodeDecodeError) as exc:
        raise JournalReadError("cannot read journal file: %s" % type(exc).__name__)
    if len(text) > max_bytes:
        raise JournalReadError("journal file exceeds the size bound")
    if not text.strip():
        raise JournalReadError("journal file is empty")

    snapshots, refusals = [], []
    records = 0
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        records += 1
        if records > max_records:
            raise JournalReadError("journal record count exceeds the configured bound")
        try:
            record = json.loads(line)
        except ValueError:
            refusals.append({"line": number, "status": STATUS_REFUSED_LINE,
                             "reason": "journal line is not valid JSON",
                             "symbol": None, "observed_at": None})
            continue
        result = adapt_journal_record(
            record, symbol, now=clock, max_book_age_seconds=age_bound,
            mid_price_policy=mid_price_policy,
        )
        if result["status"] == STATUS_ADAPTED:
            snapshots.append(result["snapshot"])
        else:
            refusals.append({"line": number, "status": result["status"],
                             "reason": result["reason"],
                             "symbol": result["symbol"],
                             "observed_at": result["observed_at"]})
    return {
        "snapshots": snapshots,
        "records": records,
        "adapted": len(snapshots),
        "invalid_records": len(refusals),
        "refusals": refusals,
        "mid_price_policy": mid_price_policy,
        "execution_mode": PAPER_EXECUTION_MODE,
        "order_authorized": False,
    }
