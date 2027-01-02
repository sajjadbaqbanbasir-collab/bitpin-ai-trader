"""Append-only, fail-closed journal for public-data research forecasts.

The journal stores forecast evidence only. It has no exchange, broker, wallet,
network, or order dependencies. The caller chooses an explicit local path.
"""
import json
import math
import os
import re
import threading


SCHEMA_VERSION = 1
_SYMBOL = re.compile(r"^[A-Z0-9]{2,20}_[A-Z0-9]{2,10}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")


class ForecastJournalError(Exception):
    """Raised when forecast evidence cannot be safely read or appended."""


def _finite_number(value, name, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s must be a finite number" % name)
    value = float(value)
    if not math.isfinite(value) or (minimum is not None and value < minimum):
        raise ValueError("%s is outside its allowed range" % name)
    return value


def _canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class JsonlResearchForecastJournal:
    """Small append-only JSONL store with idempotent (symbol, issued_at) keys."""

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
            raise ForecastJournalError("journal parent must be an existing non-symlink directory")

    @staticmethod
    def _validate_record(record):
        required = {
            "schema_version", "run_id", "symbol", "issued_at", "horizon_seconds",
            "reference_price", "forecast_return", "source", "recorded_at",
            "execution_mode", "order_authorized",
        }
        if not isinstance(record, dict) or set(record) != required:
            raise ForecastJournalError("invalid forecast record fields")
        if type(record["schema_version"]) is not int or record["schema_version"] != SCHEMA_VERSION:
            raise ForecastJournalError("unsupported forecast schema")
        if not isinstance(record["run_id"], str) or not _RUN_ID.fullmatch(record["run_id"]):
            raise ForecastJournalError("invalid run identity")
        if not isinstance(record["symbol"], str) or not _SYMBOL.fullmatch(record["symbol"]):
            raise ForecastJournalError("invalid Bitpin symbol")
        for field in ("issued_at", "recorded_at"):
            _finite_number(record[field], field, 0)
        if type(record["horizon_seconds"]) is not int or not 1 <= record["horizon_seconds"] <= 31536000:
            raise ForecastJournalError("invalid forecast horizon")
        for field in ("reference_price", "forecast_return"):
            _finite_number(record[field], field)
        if record["reference_price"] <= 0:
            raise ForecastJournalError("reference price must be positive")
        if not isinstance(record["source"], dict) or not record["source"]:
            raise ForecastJournalError("record-level source provenance is required")
        if record["execution_mode"] != "paper_only" or record["order_authorized"] is not False:
            raise ForecastJournalError("forecast journal is paper-only and never authorizes orders")

    def _read_bytes(self):
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(self.path, flags)
        except FileNotFoundError:
            return b""
        except OSError as exc:
            raise ForecastJournalError("cannot safely open journal: %s" % type(exc).__name__)
        try:
            info = os.fstat(fd)
            if not __import__("stat").S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ForecastJournalError("journal must be a single-link regular file")
            if info.st_size > self.max_bytes:
                raise ForecastJournalError("journal exceeds configured size limit")
            chunks, remaining = [], self.max_bytes + 1
            while remaining:
                chunk = os.read(fd, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
            if len(data) > self.max_bytes:
                raise ForecastJournalError("journal exceeds configured size limit")
            return data
        finally:
            os.close(fd)

    def inspect(self):
        """Return valid records and explicit corruption/truncation diagnostics."""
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
                    self._validate_record(record)
                except Exception:
                    corrupt.append(number)
                    continue
                records.append(record)
            return {"records": records, "corrupt_lines": sorted(set(corrupt)),
                    "truncated_final_line": truncated,
                    "status": "corrupt" if corrupt or truncated else "clean",
                    "execution_mode": "paper_only", "order_authorized": False}

    def append(self, run_id, symbol, issued_at, horizon_seconds, reference_price,
               forecast_return, source, recorded_at=None):
        issued_at = _finite_number(issued_at, "issued_at", 0)
        reference_price = _finite_number(reference_price, "reference_price", 0)
        forecast_return = _finite_number(forecast_return, "forecast_return")
        if reference_price <= 0:
            raise ValueError("reference_price must be positive")
        if type(horizon_seconds) is not int or not 1 <= horizon_seconds <= 31536000:
            raise ValueError("horizon_seconds is outside its allowed range")
        if not isinstance(source, dict) or not source:
            raise ValueError("source provenance is required")
        # Only bounded primitive provenance is accepted; never serialize arbitrary objects.
        safe_source = {}
        for key, value in source.items():
            if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,40}", key):
                raise ValueError("invalid provenance field")
            if any(part in key.lower() for part in ("secret", "token", "password", "key", "path", "account")):
                raise ValueError("sensitive provenance field is not allowed")
            if not isinstance(value, (str, int, float, bool)) or isinstance(value, float) and not math.isfinite(value):
                raise ValueError("provenance values must be finite primitives")
            safe_source[key] = value[:200] if isinstance(value, str) else value
        record = {
            "schema_version": SCHEMA_VERSION, "run_id": run_id, "symbol": symbol,
            "issued_at": issued_at, "horizon_seconds": horizon_seconds,
            "reference_price": reference_price, "forecast_return": forecast_return,
            "source": safe_source,
            "recorded_at": _finite_number(self.clock() if recorded_at is None else recorded_at,
                                          "recorded_at", 0),
            "execution_mode": "paper_only", "order_authorized": False,
        }
        self._validate_record(record)
        encoded = (_canonical(record) + "\n").encode("utf-8")
        if len(encoded) > 256 * 1024:
            raise ForecastJournalError("forecast record exceeds size limit")
        with self._lock:
            data = self._read_bytes()
            if data and not data.endswith(b"\n"):
                raise ForecastJournalError("truncated final line; inspect and repair manually")
            if len(data) + len(encoded) > self.max_bytes:
                raise ForecastJournalError("journal size limit reached; rotate explicitly")
            existing = self.inspect()
            if existing["status"] == "corrupt":
                raise ForecastJournalError("corrupt journal; refusing append")
            for prior in existing["records"]:
                if prior["symbol"] == symbol and prior["issued_at"] == issued_at:
                    # recorded_at is journal metadata, not forecast identity. A retry
                    # of the same forecast naturally arrives at a later clock time.
                    prior_identity = dict(prior)
                    record_identity = dict(record)
                    prior_identity.pop("recorded_at", None)
                    record_identity.pop("recorded_at", None)
                    if _canonical(prior_identity) == _canonical(record_identity):
                        return {"status": "duplicate", "record": prior,
                                "execution_mode": "paper_only", "order_authorized": False}
                    raise ForecastJournalError("forecast idempotency key conflicts with existing record")
            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(self.path, flags, 0o600)
            except OSError as exc:
                raise ForecastJournalError("cannot safely append journal: %s" % type(exc).__name__)
            try:
                info = os.fstat(fd)
                if not __import__("stat").S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ForecastJournalError("journal must be a single-link regular file")
                if info.st_size != len(data):
                    raise ForecastJournalError("journal changed during append")
                view, offset = memoryview(encoded), 0
                while offset < len(view):
                    written = os.write(fd, view[offset:])
                    if written <= 0:
                        raise ForecastJournalError("short journal write")
                    offset += written
                os.fsync(fd)
            finally:
                os.close(fd)
        return {"status": "appended", "record": record,
                "execution_mode": "paper_only", "order_authorized": False}
