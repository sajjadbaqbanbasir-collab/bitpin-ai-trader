"""Bounded, append-only JSONL journal for public Bitpin market research.

Opt-in only: constructing the journal does not create a file. The first append
creates it with restrictive permissions. Only an allowlisted subset of public
market fields is persisted; credentials, account data and arbitrary objects are
never serialized.
"""
import json
import math
import os
import re
import stat
import threading
import uuid


_SCHEMA_VERSION = 1
_EVENT_KINDS = frozenset((
    "rest_initial_order_book",
    "websocket_order_book_snapshot",
    "rest_resync_order_book",
    "websocket_public_trade",
))
_TOP_LEVEL_FIELDS = frozenset((
    "symbol", "bids", "asks", "id", "trade_id", "side", "price",
    "amount", "quantity", "volume", "timestamp", "datetime",
))
_LEVEL_FIELDS = frozenset(("price", "amount", "quantity", "volume"))
_SECRET_PARTS = ("token", "secret", "password", "authorization", "api_key",
                 "apikey", "credential", "cookie", "account", "wallet",
                 "email", "phone", "address", "signature")


class JournalError(Exception):
    """Raised when the journal cannot safely persist or validate data."""


class JsonlMarketJournal:
    """A bounded local JSONL journal; no network, exchange, or order access."""

    def __init__(self, path, max_bytes=10 * 1024 * 1024, max_files=3,
                 max_record_bytes=256 * 1024, clock=None, fsync=False):
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        for name, value, low, high in (
            ("max_bytes", max_bytes, 1024, 1024 * 1024 * 1024),
            ("max_files", max_files, 1, 20),
            ("max_record_bytes", max_record_bytes, 256, 1024 * 1024),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise ValueError("%s is outside its allowed range" % name)
        if max_record_bytes > max_bytes:
            raise ValueError("max_record_bytes cannot exceed max_bytes")
        self.path = os.path.abspath(path)
        self.max_bytes = max_bytes
        self.max_files = max_files
        self.max_record_bytes = max_record_bytes
        self.clock = clock or __import__("time").time
        self.fsync = bool(fsync)
        self.recovery_status = "not_checked"
        self._lock = threading.RLock()
        self._validate_parent()
        self._recover_rotation_transaction()
        self._recover_and_validate_existing()

    def _validate_parent(self):
        parent = os.path.dirname(self.path)
        if not os.path.isdir(parent):
            raise JournalError("journal parent directory must already exist")
        # Reject symlinks in any parent component, not only the final one.
        # The directory should still be writable only by the journal owner.
        if os.path.realpath(parent) != parent:
            raise JournalError("journal parent path must not contain symlinks")
        if os.path.basename(self.path) in ("", ".", ".."):
            raise JournalError("invalid journal filename")

    def _read_existing(self):
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(self.path, flags)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise JournalError("cannot safely open existing journal: %s" % type(exc).__name__)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise JournalError("journal path must be a single-link regular file")
            if info.st_size > self.max_bytes:
                raise JournalError("existing journal exceeds configured max_bytes")
            chunks = []
            remaining = self.max_bytes + 1
            while remaining:
                chunk = os.read(fd, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            return b"".join(chunks)
        finally:
            os.close(fd)

    def _recover_and_validate_existing(self):
        data = self._read_existing()
        if data is None or not data:
            self.recovery_status = "clean_or_new"
            return
        if not data.endswith(b"\n"):
            last_newline = data.rfind(b"\n")
            valid_prefix = data[:last_newline + 1] if last_newline >= 0 else b""
            # Validate the complete prefix before modifying the file.
            self._validate_lines(valid_prefix)
            self._truncate_to(len(valid_prefix))
            self.recovery_status = "truncated_incomplete_final_line"
            return
        self._validate_lines(data)
        self.recovery_status = "clean"

    @staticmethod
    def _validate_lines(data):
        if not data:
            return
        for line in data.splitlines():
            try:
                record = json.loads(line.decode("utf-8"))
            except Exception:
                raise JournalError("malformed journal record; refusing to overwrite")
            if not isinstance(record, dict) or record.get("schema_version") != _SCHEMA_VERSION:
                raise JournalError("invalid journal schema; refusing to overwrite")

    def _truncate_to(self, size):
        flags = os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(self.path, flags)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise JournalError("journal path must be a single-link regular file")
            os.ftruncate(fd, size)
            if self.fsync:
                os.fsync(fd)
        finally:
            os.close(fd)

    @staticmethod
    def _safe_value(value, depth=0):
        if depth > 3:
            return None
        if value is None or isinstance(value, (bool, int, float)):
            return value
        if isinstance(value, str):
            return value[:256]
        if isinstance(value, (list, tuple)):
            return [JsonlMarketJournal._safe_value(item, depth + 1)
                    for item in list(value)[:1000]]
        return None

    @classmethod
    def _safe_payload(cls, payload):
        if not isinstance(payload, dict):
            # SDK market models may be dataclasses or simple attribute records.
            # Read only their already-materialized instance dictionary; never
            # call arbitrary serializers, properties, or methods.
            try:
                payload = vars(payload)
            except TypeError:
                raise JournalError("event payload must be a mapping or plain data record")
        clean = {}
        for key, value in payload.items():
            if not isinstance(key, str):
                continue
            normalized = key.lower()
            if any(part in normalized for part in _SECRET_PARTS):
                continue
            if key not in _TOP_LEVEL_FIELDS:
                continue
            if key in ("bids", "asks"):
                if not isinstance(value, (list, tuple)):
                    continue
                levels = []
                for level in list(value)[:1000]:
                    if isinstance(level, (list, tuple)) and len(level) >= 2:
                        levels.append([cls._safe_value(x, 1) for x in level[:3]])
                    elif isinstance(level, dict):
                        levels.append({k: cls._safe_value(v, 1)
                                       for k, v in level.items()
                                       if k in _LEVEL_FIELDS})
                clean[key] = levels
            else:
                clean[key] = cls._safe_value(value)
        return clean

    def _fsync_parent_directory(self):
        """Persist directory-entry changes when durable fsync mode is enabled.

        POSIX filesystems generally require syncing the containing directory
        separately from the file to make creation/rename/unlink durable.
        Platforms without directory fsync support retain file-only fsync.
        """
        if not self.fsync or os.name != "posix":
            return
        parent = os.path.dirname(self.path)
        flags = os.O_RDONLY
        if hasattr(os, "O_DIRECTORY"):
            flags |= os.O_DIRECTORY
        try:
            directory_fd = os.open(parent, flags)
            try:
                if not stat.S_ISDIR(os.fstat(directory_fd).st_mode):
                    raise JournalError("journal parent is not a directory")
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except JournalError:
            raise
        except OSError as exc:
            raise JournalError("cannot fsync journal parent directory: %s" %
                               type(exc).__name__)

    def _transaction_manifest_path(self):
        return self.path + ".rotation-manifest.json"

    def _sync_transaction_directory(self):
        # Directory descriptors and directory fsync are POSIX-specific.
        # Windows keeps file-level fsync but cannot provide this durability step.
        if os.name != "posix":
            return
        flags = os.O_RDONLY
        if hasattr(os, "O_DIRECTORY"):
            flags |= os.O_DIRECTORY
        directory_fd = os.open(os.path.dirname(self.path), flags)
        try:
            if not stat.S_ISDIR(os.fstat(directory_fd).st_mode):
                raise JournalError("journal parent is not a directory")
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)

    def _write_transaction_file(self, destination, data):
        temporary = destination + ".tmp." + uuid.uuid4().hex
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(temporary, flags, 0o600)
        try:
            view = memoryview(data)
            offset = 0
            while offset < len(view):
                written = os.write(fd, view[offset:])
                if written <= 0:
                    raise JournalError("short transaction metadata write")
                offset += written
            os.fsync(fd)
        except Exception:
            # Close before unlinking: Windows does not permit removing an open file.
            try:
                os.close(fd)
            except OSError:
                pass
            fd = None
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
        finally:
            if fd is not None:
                os.close(fd)
        os.replace(temporary, destination)
        self._sync_transaction_directory()

    def _copy_transaction_segment(self, source, destination):
        source_flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            source_flags |= os.O_NOFOLLOW
        source_fd = os.open(source, source_flags)
        try:
            info = os.fstat(source_fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise JournalError("rotation source must be a single-link regular file")
            if info.st_size > self.max_bytes:
                raise JournalError("rotation source exceeds configured max_bytes")
            chunks = []
            remaining = self.max_bytes + 1
            while remaining:
                chunk = os.read(source_fd, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
            if len(data) > self.max_bytes:
                raise JournalError("rotation source exceeds configured max_bytes")
        finally:
            os.close(source_fd)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        destination_fd = os.open(destination, flags, 0o600)
        try:
            view = memoryview(data)
            offset = 0
            while offset < len(view):
                written = os.write(destination_fd, view[offset:])
                if written <= 0:
                    raise JournalError("short rotation backup write")
                offset += written
            os.fsync(destination_fd)
        except Exception:
            os.close(destination_fd)
            destination_fd = None
            try:
                os.unlink(destination)
            except OSError:
                pass
            raise
        finally:
            if destination_fd is not None:
                os.close(destination_fd)

    def _load_rotation_manifest(self):
        path = self._transaction_manifest_path()
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(path, flags)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise JournalError("cannot safely open rotation manifest: %s" %
                               type(exc).__name__)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
                raise JournalError("invalid rotation manifest file")
            # A regular-file read may legally return fewer bytes than requested.
            # Read the declared size completely and reject truncation or growth.
            chunks = []
            remaining = info.st_size
            while remaining:
                chunk = os.read(fd, min(65536, remaining))
                if not chunk:
                    raise JournalError("truncated rotation manifest")
                chunks.append(chunk)
                remaining -= len(chunk)
            if os.read(fd, 1):
                raise JournalError("rotation manifest changed while being read")
            raw = b"".join(chunks)
        finally:
            os.close(fd)
        try:
            manifest = json.loads(raw.decode("utf-8"))
        except Exception:
            raise JournalError("malformed rotation manifest; refusing journal writes")
        if (not isinstance(manifest, dict) or
                type(manifest.get("version")) is not int or
                manifest.get("version") != 1):
            raise JournalError("unsupported rotation manifest; refusing journal writes")
        if set(manifest) != {"version", "transaction_id", "state", "entries"}:
            raise JournalError("unexpected rotation manifest fields")
        if manifest.get("state") not in ("prepared", "committed", "rolled_back"):
            raise JournalError("invalid rotation transaction state")
        transaction_id = manifest.get("transaction_id")
        entries = manifest.get("entries")
        if (not isinstance(transaction_id, str) or
                not re.match(r"^[0-9a-f]{32}$", transaction_id) or
                not isinstance(entries, list) or len(entries) != self.max_files):
            raise JournalError("invalid rotation manifest structure")
        expected = [self.path] + [self.path + "." + str(i)
                                  for i in range(1, self.max_files)]
        for index, entry in enumerate(entries):
            if (not isinstance(entry, dict) or
                    set(entry) != {"destination", "existed", "backup", "stage"} or
                    entry.get("destination") != expected[index]):
                raise JournalError("rotation manifest destination mismatch")
            prefix = self.path + ".rotation." + transaction_id + "."
            expected_backup = prefix + "backup." + str(index)
            backup = entry.get("backup")
            if entry.get("existed") is not True and entry.get("existed") is not False:
                raise JournalError("invalid rotation manifest entry")
            if entry["existed"] != (backup is not None):
                raise JournalError("rotation manifest backup mismatch")
            if backup is not None and backup != expected_backup:
                raise JournalError("rotation manifest backup path mismatch")
            stage = entry.get("stage")
            expected_stage = prefix + "stage." + str(index)
            if index == 0:
                if stage is not None:
                    raise JournalError("current segment cannot have a rotation stage")
            else:
                should_have_stage = entries[index - 1].get("existed") is True
                if should_have_stage != (stage is not None):
                    raise JournalError("rotation manifest stage presence mismatch")
                if stage is not None and stage != expected_stage:
                    raise JournalError("rotation manifest stage path mismatch")
        return manifest

    def _remove_transaction_artifacts(self, manifest):
        for entry in manifest["entries"]:
            for key in ("backup", "stage"):
                artifact = entry.get(key)
                if artifact:
                    try:
                        os.unlink(artifact)
                    except FileNotFoundError:
                        pass
        try:
            os.unlink(self._transaction_manifest_path())
        except FileNotFoundError:
            pass
        self._sync_transaction_directory()

    def _recover_rotation_transaction(self):
        manifest = self._load_rotation_manifest()
        if manifest is None:
            return
        if manifest["state"] in ("committed", "rolled_back"):
            self._remove_transaction_artifacts(manifest)
            return
        # Prepared transactions are rolled back from immutable backup copies.
        # Each restore is copy-then-replace, so recovery itself is restartable.
        for entry in manifest["entries"]:
            destination = entry["destination"]
            if entry["existed"]:
                backup = entry["backup"]
                restore = destination + ".restore." + uuid.uuid4().hex
                try:
                    self._copy_transaction_segment(backup, restore)
                    os.replace(restore, destination)
                except Exception:
                    try:
                        os.unlink(restore)
                    except OSError:
                        pass
                    raise
            else:
                try:
                    os.unlink(destination)
                except FileNotFoundError:
                    pass
        self._sync_transaction_directory()
        # Persist the rollback decision before deleting any backup. If cleanup
        # is interrupted, the next startup can safely finish cleanup without
        # trying to restore from backups that may already have been removed.
        manifest["state"] = "rolled_back"
        encoded_manifest = json.dumps(
            manifest, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        self._write_transaction_file(self._transaction_manifest_path(),
                                     encoded_manifest)
        self._remove_transaction_artifacts(manifest)
        self.recovery_status = "rotation_rolled_back"

    def _rotate_if_needed(self, incoming_size):
        try:
            current_size = os.path.getsize(self.path)
        except FileNotFoundError:
            current_size = 0
        if current_size + incoming_size <= self.max_bytes:
            return

        transaction_id = uuid.uuid4().hex
        prefix = self.path + ".rotation." + transaction_id + "."
        originals = [self.path] + [self.path + "." + str(i)
                                   for i in range(1, self.max_files)]
        entries = []
        try:
            # Create durable, independent backups before publishing the manifest
            # or changing any live segment. Orphan artifacts after a crash before
            # manifest publication are harmless and never treated as journal data.
            for index, destination in enumerate(originals):
                existed = os.path.lexists(destination)
                backup = prefix + "backup." + str(index) if existed else None
                if existed:
                    self._copy_transaction_segment(destination, backup)
                entries.append({
                    "destination": destination,
                    "existed": existed,
                    "backup": backup,
                    "stage": None,
                })

            # Stage the new retained history: current becomes .1, .1 becomes .2,
            # and the current file is intentionally absent until the new append.
            for index in range(1, self.max_files):
                previous = entries[index - 1]
                if previous["existed"]:
                    stage = prefix + "stage." + str(index)
                    self._copy_transaction_segment(previous["backup"], stage)
                    entries[index]["stage"] = stage

            manifest = {
                "version": 1,
                "transaction_id": transaction_id,
                "state": "prepared",
                "entries": entries,
            }
            encoded_manifest = json.dumps(
                manifest, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            self._write_transaction_file(self._transaction_manifest_path(),
                                         encoded_manifest)

            for entry in entries:
                destination = entry["destination"]
                stage = entry["stage"]
                if stage is None:
                    try:
                        os.unlink(destination)
                    except FileNotFoundError:
                        pass
                else:
                    os.replace(stage, destination)
            self._sync_transaction_directory()

            manifest["state"] = "committed"
            encoded_manifest = json.dumps(
                manifest, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            self._write_transaction_file(self._transaction_manifest_path(),
                                         encoded_manifest)
            self._remove_transaction_artifacts(manifest)
        except Exception as exc:
            try:
                self._recover_rotation_transaction()
            except Exception as recovery_exc:
                raise JournalError(
                    "rotation failed and automatic recovery is incomplete: %s" %
                    type(recovery_exc).__name__)
            if isinstance(exc, JournalError):
                raise
            raise JournalError("journal rotation failed: %s" % type(exc).__name__)

    def append(self, event, symbol=None):
        if not isinstance(event, dict):
            raise JournalError("event must be a mapping")
        kind = event.get("kind")
        if kind not in _EVENT_KINDS:
            raise JournalError("unsupported public market event kind")
        payload = self._safe_payload(event.get("payload"))
        safe_symbol = symbol if isinstance(symbol, str) else payload.get("symbol")
        if not isinstance(safe_symbol, str) or not re.match(r"^[A-Za-z0-9_]{2,40}$", safe_symbol):
            raise JournalError("a valid public market symbol is required")
        try:
            received = float(self.clock())
        except Exception:
            raise JournalError("journal clock is unavailable")
        if not math.isfinite(received) or received <= 0:
            raise JournalError("journal clock returned an invalid timestamp")
        source_timestamp = payload.get("timestamp")
        record = {
            "schema_version": _SCHEMA_VERSION,
            "event_id": str(uuid.uuid4()),
            "source": "bitpin_public_market",
            "event_type": kind,
            "symbol": safe_symbol,
            "received_at": received,
            "source_timestamp": source_timestamp,
            "payload": payload,
            "status": "recorded",
        }
        try:
            encoded = (json.dumps(record, ensure_ascii=False, sort_keys=True,
                                  separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        except Exception:
            raise JournalError("event could not be encoded safely")
        if len(encoded) > self.max_record_bytes or len(encoded) > self.max_bytes:
            raise JournalError("event exceeds configured record size")
        with self._lock:
            try:
                self._rotate_if_needed(len(encoded))
            except OSError as exc:
                raise JournalError("journal rotation failed: %s" %
                                   type(exc).__name__)
            flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            fd = os.open(self.path, flags, 0o600)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise JournalError("journal path must be a single-link regular file")
                if hasattr(os, "fchmod"):
                    os.fchmod(fd, 0o600)
                if info.st_size + len(encoded) > self.max_bytes:
                    raise JournalError("journal capacity exceeded")
                written = os.write(fd, encoded)
                if written != len(encoded):
                    raise JournalError("short journal write; record may be incomplete")
                if self.fsync:
                    os.fsync(fd)
                    # Also sync the containing directory so first-time file
                    # creation and any rotation renames are durable on POSIX.
                    self._fsync_parent_directory()
            finally:
                os.close(fd)
        return record["event_id"]


def make_journal_sink(journal, symbol):
    """Bind a journal and symbol to the collector's synchronous event_sink API."""
    if journal is None:
        raise ValueError("journal is required")
    def sink(event):
        journal.append(event, symbol=symbol)
    return sink


class BoundedAsyncJournalSink:
    """Bounded single-writer queue for fast collector callbacks.

    Queue overflow or a disk error permanently marks this sink failed. Callers
    must treat submit() exceptions / healthy=False as a degraded data pipeline.
    close() drains accepted records and joins the worker; it never authorizes
    orders and does not make an unflushed process crash safe.
    """
    def __init__(self, journal, max_queue=1000, symbol=None):
        import queue
        if journal is None:
            raise ValueError("journal is required")
        if isinstance(max_queue, bool) or not isinstance(max_queue, int) or not 1 <= max_queue <= 100000:
            raise ValueError("max_queue must be an integer from 1 to 100000")
        self.journal = journal
        self.symbol = symbol
        self._queue = queue.Queue(maxsize=max_queue)
        self._lock = threading.Lock()
        self._progress = threading.Condition(self._lock)
        self._close_lock = threading.Lock()
        self._failure = None
        self._processed = 0
        self._closed = False
        self._sentinel_sent = False
        self._overflows = 0
        self._accepted = 0
        self._written = 0
        self._thread = threading.Thread(
            target=self._run, name="bitpin-market-journal-writer", daemon=True)
        self._thread.start()

    def _run(self):
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                with self._lock:
                    failed = self._failure is not None
                if not failed:
                    try:
                        self.journal.append(item, symbol=self.symbol)
                        with self._lock:
                            self._written += 1
                    except Exception as exc:
                        with self._lock:
                            if self._failure is None:
                                self._failure = JournalError(
                                    "asynchronous journal write failed: %s" % type(exc).__name__)
            finally:
                self._queue.task_done()
                if item is not None:
                    with self._progress:
                        self._processed += 1
                        self._progress.notify_all()

    def __call__(self, event):
        return self.submit(event)

    def submit(self, event):
        import queue
        with self._lock:
            if self._closed:
                raise JournalError("asynchronous journal sink is closed")
            if self._failure is not None:
                raise JournalError("asynchronous journal sink is unhealthy")
            try:
                # Keep the state check and non-blocking enqueue atomic with close().
                self._queue.put_nowait(event)
            except queue.Full:
                self._overflows += 1
                if self._failure is None:
                    self._failure = JournalError("asynchronous journal queue overflow")
                raise JournalError("asynchronous journal queue overflow")
            self._accepted += 1
        return True

    def flush(self, timeout=None):
        import time
        if timeout is not None:
            if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                    or not math.isfinite(timeout) or timeout < 0):
                raise ValueError("timeout must be a finite non-negative number")
            deadline = time.monotonic() + timeout
        else:
            deadline = None
        with self._progress:
            target = self._accepted
            while self._processed < target:
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    raise JournalError("timed out waiting for journal flush")
                self._progress.wait(remaining)
            if self._failure is not None:
                raise JournalError("asynchronous journal sink failed")
            return self._written

    def close(self, timeout=None):
        import time
        if timeout is not None:
            if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                    or not math.isfinite(timeout) or timeout < 0):
                raise ValueError("timeout must be a finite non-negative number")
            deadline = time.monotonic() + timeout
        else:
            deadline = None
        with self._close_lock:
            with self._lock:
                self._closed = True
                sentinel_sent = self._sentinel_sent
            if not sentinel_sent:
                remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
                try:
                    self._queue.put(None, timeout=remaining)
                except __import__("queue").Full:
                    raise JournalError("timed out waiting to signal journal writer shutdown")
                with self._lock:
                    self._sentinel_sent = True
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            self._thread.join(remaining)
            if self._thread.is_alive():
                raise JournalError("timed out waiting for journal writer shutdown")
        with self._lock:
            if self._failure is not None:
                raise JournalError("asynchronous journal sink failed")
            return self._written

    def snapshot(self):
        with self._lock:
            return {
                "healthy": self._failure is None and not self._closed,
                "closed": self._closed,
                "queue_depth": self._queue.qsize(),
                "queue_capacity": self._queue.maxsize,
                "accepted": self._accepted,
                "written": self._written,
                "pending": self._accepted - self._written,
                "overflows": self._overflows,
                "failed": self._failure is not None,
                "execution_mode": "paper_only",
                "order_authorized": False,
            }

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


def make_async_journal_sink(journal, symbol, max_queue=1000):
    """Create a bounded, non-blocking callback compatible with the collector."""
    if not isinstance(symbol, str) or not re.match(r"^[A-Za-z0-9_]{2,40}$", symbol):
        raise ValueError("a valid public market symbol is required")
    return BoundedAsyncJournalSink(journal, max_queue=max_queue, symbol=symbol)
