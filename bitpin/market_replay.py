"""Strict, read-only replay reader for a single Bitpin public-market JSONL journal.

This module validates provenance and record integrity. It does not infer missing
WebSocket messages, reconstruct order-book deltas, call strategies, or place orders.
"""
import json
import math
import os
import re
import stat
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple


_EVENT_KINDS = frozenset((
    "rest_initial_order_book",
    "websocket_order_book_snapshot",
    "rest_resync_order_book",
    "websocket_public_trade",
))
_SYMBOL_RE = re.compile(r"^[A-Za-z0-9_]{2,40}$")


class ReplayError(Exception):
    """Raised when journal content cannot be safely replayed."""


@dataclass(frozen=True)
class ReplayResult:
    path: str
    symbol: Optional[str]
    events: Tuple[Dict[str, Any], ...]
    records_read: int
    duplicate_trade_records: int
    first_received_at: Optional[float]
    last_received_at: Optional[float]
    continuity: str = "unknown"
    execution_mode: str = "paper_only"
    order_authorized: bool = False
    all_event_ids: Tuple[str, ...] = ()
    all_received_at: Tuple[float, ...] = ()


class JournalReplayReader:
    """Validate and read one journal file in append order; never repairs it."""

    def __init__(self, path, max_bytes=1024 * 1024 * 1024,
                 max_records=1000000, symbol=None):
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer")
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
            raise ValueError("max_records must be a positive integer")
        if symbol is not None and (not isinstance(symbol, str) or not _SYMBOL_RE.match(symbol)):
            raise ValueError("symbol filter is invalid")
        self.path = os.path.abspath(path)
        self.max_bytes = max_bytes
        self.max_records = max_records
        self.symbol = symbol

    def read(self):
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(self.path, flags)
        except OSError as exc:
            raise ReplayError("cannot safely open journal: %s" % type(exc).__name__)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ReplayError("replay source must be a single-link regular file")
            if info.st_size > self.max_bytes:
                raise ReplayError("journal exceeds replay byte limit")
            events = []
            seen_event_ids = set()
            seen_trade_ids = set()
            duplicate_trades = 0
            previous_received = None
            first_received = last_received = None
            all_event_ids = []
            all_received_at = []
            total_bytes = 0
            line_number = 0
            while True:
                raw = _readline(fd, 1024 * 1024 + 1)
                if raw == b"":
                    break
                line_number += 1
                if line_number > self.max_records:
                    raise ReplayError("record count exceeds configured replay limit")
                total_bytes += len(raw)
                if total_bytes > self.max_bytes:
                    raise ReplayError("journal exceeds replay byte limit")
                if len(raw) > 1024 * 1024:
                    raise ReplayError("record exceeds maximum line size at line %d" % line_number)
                if not raw.endswith(b"\n"):
                    raise ReplayError("incomplete final line at line %d; replay refused" % line_number)
                try:
                    record = json.loads(raw.decode("utf-8"))
                except Exception:
                    raise ReplayError("invalid JSON at line %d" % line_number)
                _validate_record(record, line_number)
                if record["event_id"] in seen_event_ids:
                    raise ReplayError("duplicate event_id at line %d" % line_number)
                seen_event_ids.add(record["event_id"])
                all_event_ids.append(record["event_id"])
                received = float(record["received_at"])
                all_received_at.append(received)
                if previous_received is not None and received < previous_received:
                    raise ReplayError("received_at moved backwards at line %d" % line_number)
                previous_received = received
                if first_received is None:
                    first_received = received
                last_received = received
                if self.symbol is not None and record["symbol"] != self.symbol:
                    continue
                if record["event_type"] == "websocket_public_trade":
                    payload = record["payload"]
                    trade_id = payload.get("trade_id", payload.get("id"))
                    if trade_id is not None:
                        key = (record["symbol"], str(trade_id))
                        if key in seen_trade_ids:
                            duplicate_trades += 1
                            continue
                        seen_trade_ids.add(key)
                events.append(record)
                if len(events) > self.max_records:
                    raise ReplayError("record count exceeds configured replay limit")
        finally:
            os.close(fd)
        return ReplayResult(
            path=self.path,
            symbol=self.symbol,
            events=tuple(events),
            records_read=line_number,
            duplicate_trade_records=duplicate_trades,
            first_received_at=first_received,
            last_received_at=last_received,
            all_event_ids=tuple(all_event_ids),
            all_received_at=tuple(all_received_at),
        )


def _readline(fd, limit):
    chunks = []
    remaining = limit
    while remaining > 0:
        chunk = os.read(fd, min(65536, remaining))
        if not chunk:
            break
        newline = chunk.find(b"\n")
        if newline >= 0:
            chunks.append(chunk[:newline + 1])
            # A regular file descriptor is sequential. Rewind unread bytes
            # from this read so the next call begins at the following line.
            unread = len(chunk) - newline - 1
            if unread:
                os.lseek(fd, -unread, os.SEEK_CUR)
            return b"".join(chunks)
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _validate_record(record, line_number):
    if not isinstance(record, dict):
        raise ReplayError("record is not an object at line %d" % line_number)
    if record.get("schema_version") != 1:
        raise ReplayError("unsupported schema at line %d" % line_number)
    if record.get("source") != "bitpin_public_market":
        raise ReplayError("untrusted provenance at line %d" % line_number)
    if record.get("status") != "recorded":
        raise ReplayError("record status is not replayable at line %d" % line_number)
    if record.get("event_type") not in _EVENT_KINDS:
        raise ReplayError("unsupported event type at line %d" % line_number)
    if not isinstance(record.get("event_id"), str) or not record["event_id"]:
        raise ReplayError("missing event_id at line %d" % line_number)
    if not isinstance(record.get("symbol"), str) or not _SYMBOL_RE.match(record["symbol"]):
        raise ReplayError("invalid symbol at line %d" % line_number)
    received = record.get("received_at")
    if isinstance(received, bool) or not isinstance(received, (int, float)):
        raise ReplayError("invalid received_at at line %d" % line_number)
    if not math.isfinite(float(received)) or received <= 0:
        raise ReplayError("invalid received_at at line %d" % line_number)
    source_ts = record.get("source_timestamp")
    if source_ts is not None:
        if isinstance(source_ts, bool):
            raise ReplayError("invalid source_timestamp at line %d" % line_number)
        if isinstance(source_ts, (int, float)):
            if not math.isfinite(float(source_ts)) or source_ts <= 0:
                raise ReplayError("invalid source_timestamp at line %d" % line_number)
        elif not isinstance(source_ts, str) or not source_ts or len(source_ts) > 64:
            raise ReplayError("invalid source_timestamp at line %d" % line_number)
    if not isinstance(record.get("payload"), dict):
        raise ReplayError("invalid payload at line %d" % line_number)
    if record["payload"].get("symbol") not in (None, record["symbol"]):
        raise ReplayError("payload symbol mismatch at line %d" % line_number)


@dataclass(frozen=True)
class MultiReplayResult:
    """Validated replay across explicitly ordered journal segments."""
    paths: Tuple[str, ...]
    symbol: Optional[str]
    events: Tuple[Dict[str, Any], ...]
    records_read: int
    duplicate_trade_records: int
    first_received_at: Optional[float]
    last_received_at: Optional[float]
    continuity: str = "unknown"
    execution_mode: str = "paper_only"
    order_authorized: bool = False


class MultiJournalReplayReader:
    """Replay caller-ordered segments (oldest to newest), failing closed.

    Rotation order is deliberately explicit: callers must pass e.g.
    [journal.2, journal.1, journal] when those files exist. This reader does
    not discover files, infer missing segments, or authorize execution.
    """
    def __init__(self, paths, max_bytes=1024 * 1024 * 1024,
                 max_records=1000000, symbol=None):
        if not isinstance(paths, (list, tuple)) or not paths:
            raise ValueError("paths must be a non-empty ordered list")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer")
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
            raise ValueError("max_records must be a positive integer")
        normalized = []
        for path in paths:
            if not isinstance(path, str) or not path:
                raise ValueError("every path must be non-empty text")
            normalized.append(os.path.abspath(path))
        if len(set(normalized)) != len(normalized):
            raise ValueError("duplicate journal paths are not allowed")
        if symbol is not None and (not isinstance(symbol, str) or not _SYMBOL_RE.match(symbol)):
            raise ValueError("symbol filter is invalid")
        self.paths = tuple(normalized)
        self.max_bytes = max_bytes
        self.max_records = max_records
        self.symbol = symbol

    def read(self):
        total_bytes = 0
        total_records = 0
        previous_received = None
        first_received = last_received = None
        seen_event_ids = set()
        seen_trade_ids = set()
        duplicate_trades = 0
        events = []

        for path in self.paths:
            try:
                size = os.path.getsize(path)
            except OSError as exc:
                raise ReplayError("cannot stat journal segment: %s" % type(exc).__name__)
            total_bytes += size
            if total_bytes > self.max_bytes:
                raise ReplayError("combined journals exceed replay byte limit")

            result = JournalReplayReader(
                path, max_bytes=self.max_bytes, max_records=self.max_records
            ).read()
            total_records += result.records_read
            duplicate_trades += result.duplicate_trade_records
            if total_records > self.max_records:
                raise ReplayError("combined record count exceeds configured replay limit")

            # Check every validated row, including trade rows removed by the
            # per-file deduplicator, for cross-segment ID and chronology integrity.
            for event_id in result.all_event_ids:
                if event_id in seen_event_ids:
                    raise ReplayError("duplicate event_id across journal segments")
                seen_event_ids.add(event_id)
            for received in result.all_received_at:
                if previous_received is not None and received < previous_received:
                    raise ReplayError("received_at moved backwards across journal segments")
                previous_received = received
                if first_received is None:
                    first_received = received
                last_received = received

            for record in result.events:
                if self.symbol is not None and record["symbol"] != self.symbol:
                    continue
                if record["event_type"] == "websocket_public_trade":
                    payload = record["payload"]
                    trade_id = payload.get("trade_id", payload.get("id"))
                    if trade_id is not None:
                        key = (record["symbol"], str(trade_id))
                        if key in seen_trade_ids:
                            duplicate_trades += 1
                            continue
                        seen_trade_ids.add(key)
                events.append(record)

        return MultiReplayResult(
            paths=self.paths,
            symbol=self.symbol,
            events=tuple(events),
            records_read=total_records,
            duplicate_trade_records=duplicate_trades,
            first_received_at=first_received,
            last_received_at=last_received,
        )
