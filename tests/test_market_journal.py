import json
import os
import tempfile
import unittest
from unittest import mock

from bitpin.market_journal import JournalError, JsonlMarketJournal, make_journal_sink


class MarketJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "market.jsonl")

    def tearDown(self):
        self.temp.cleanup()

    def make_journal(self, **kwargs):
        return JsonlMarketJournal(self.path, clock=lambda: 1700000000.0, **kwargs)

    def event(self, payload=None):
        return {
            "kind": "websocket_public_trade",
            "payload": payload or {
                "symbol": "DOGE_USDT", "id": "trade-1", "side": "buy",
                "price": "0.12", "amount": "25", "timestamp": 1699999999,
                "api_key": "must-not-persist", "account_id": "private",
                "arbitrary_private_field": "discard",
            },
        }

    def read_records(self, path=None):
        with open(path or self.path, "r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
 
    def test_rotation_manifest_reader_handles_short_reads(self):
        self.make_journal(max_files=2)
        manifest_path = self.path + ".rotation-manifest.json"
        transaction_id = "c" * 32
        manifest = {
            "version": 1,
            "transaction_id": transaction_id,
            "state": "rolled_back",
            "entries": [
                {"destination": self.path, "existed": False,
                 "backup": None, "stage": None},
                {"destination": self.path + ".1", "existed": False,
                 "backup": None, "stage": None},
            ],
        }
        with open(manifest_path, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle)

        real_read = os.read

        def short_read(fd, size):
            return real_read(fd, min(size, 3))

        with mock.patch("bitpin.market_journal.os.read", side_effect=short_read):
            self.make_journal(max_files=2)

        self.assertFalse(os.path.exists(manifest_path))

    def test_rotation_manifest_rejects_boolean_version_and_unknown_fields(self):
        journal = self.make_journal(max_files=2)
        manifest_path = self.path + ".rotation-manifest.json"
        transaction_id = "b" * 32
        entries = [
            {"destination": self.path, "existed": False,
             "backup": None, "stage": None},
            {"destination": self.path + ".1", "existed": False,
             "backup": None, "stage": None},
        ]
        for manifest in (
            {"version": True, "transaction_id": transaction_id,
             "state": "prepared", "entries": entries},
            {"version": 1, "transaction_id": transaction_id,
             "state": "prepared", "entries": entries, "unexpected": "field"},
            {"version": 1, "transaction_id": transaction_id,
             "state": "prepared",
             "entries": [dict(entries[0], unexpected="field"), entries[1]]},
        ):
            with open(manifest_path, "w", encoding="utf-8") as handle:
                json.dump(manifest, handle)
            with self.assertRaises(JournalError):
                self.make_journal(max_files=2)
            os.unlink(manifest_path)

    def test_rotation_manifest_rejects_unexpected_stage_artifact_name(self):
        journal = self.make_journal(max_files=2)
        transaction_id = "a" * 32
        prefix = self.path + ".rotation." + transaction_id + "."
        manifest = {
            "version": 1,
            "transaction_id": transaction_id,
            "state": "prepared",
            "entries": [
                {"destination": self.path, "existed": False,
                 "backup": None, "stage": None},
                {"destination": self.path + ".1", "existed": False,
                 "backup": None, "stage": prefix + "stage.99"},
            ],
        }
        with open(self.path + ".rotation-manifest.json", "w",
                  encoding="utf-8") as handle:
            json.dump(manifest, handle)
        with self.assertRaises(JournalError):
            self.make_journal(max_files=2)


    def test_opt_in_and_append_only_restart(self):
        journal = self.make_journal()
        self.assertFalse(os.path.exists(self.path))
        first_id = journal.append(self.event())
        second_id = self.make_journal().append(self.event({"symbol": "BTC_USDT", "price": "1"}))
        self.assertNotEqual(first_id, second_id)
        rows = self.read_records()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["schema_version"], 1)
        self.assertEqual(rows[1]["symbol"], "BTC_USDT")

    def test_allowlist_excludes_secrets_and_unknown_fields(self):
        self.make_journal().append(self.event())
        raw = open(self.path, "r", encoding="utf-8").read()
        self.assertNotIn("must-not-persist", raw)
        self.assertNotIn("private", raw)
        self.assertNotIn("arbitrary_private_field", raw)
        self.assertIn("DOGE_USDT", raw)

    def test_incomplete_final_line_is_truncated_and_reported(self):
        journal = self.make_journal()
        journal.append(self.event())
        with open(self.path, "ab") as handle:
            handle.write(b'{"schema_version":1,"broken":')
        recovered = self.make_journal()
        self.assertEqual(recovered.recovery_status, "truncated_incomplete_final_line")
        recovered.append(self.event())
        self.assertEqual(len(self.read_records()), 2)

    def test_malformed_middle_line_fails_closed(self):
        with open(self.path, "wb") as handle:
            handle.write(b'{"schema_version":1}\nnot-json\n{"schema_version":1}\n')
        with self.assertRaises(JournalError):
            self.make_journal()

    def test_wrong_schema_fails_closed(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write('{"schema_version":99}\n')
        with self.assertRaises(JournalError):
            self.make_journal()

    @unittest.skipUnless(os.name == "posix", "directory fsync requires POSIX")
    def test_fsync_mode_syncs_parent_directory(self):
        import stat
        from unittest import mock

        real_fsync = os.fsync
        synced_directories = []

        def recording_fsync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                synced_directories.append(True)
            return real_fsync(fd)

        journal = self.make_journal(fsync=True)
        with mock.patch("bitpin.market_journal.os.fsync",
                        side_effect=recording_fsync):
            journal.append(self.event())

        self.assertTrue(synced_directories,
                        "durable mode should fsync the parent directory")

    @unittest.skipUnless(os.name == "posix", "directory fsync requires POSIX")
    def test_fsync_mode_syncs_parent_directory_after_rotation(self):
        import stat
        from unittest import mock

        real_fsync = os.fsync
        real_replace = os.replace
        rotation_seen = []
        directory_synced_after_rotation = []

        def recording_replace(source, target):
            result = real_replace(source, target)
            rotation_seen.append(True)
            return result

        def recording_fsync(fd):
            if rotation_seen and stat.S_ISDIR(os.fstat(fd).st_mode):
                directory_synced_after_rotation.append(True)
            return real_fsync(fd)

        journal = self.make_journal(
            max_bytes=1024, max_files=2, max_record_bytes=512, fsync=True)
        with mock.patch("bitpin.market_journal.os.replace",
                        side_effect=recording_replace):
            with mock.patch("bitpin.market_journal.os.fsync",
                            side_effect=recording_fsync):
                for _ in range(8):
                    journal.append(self.event({
                        "symbol": "DOGE_USDT", "price": "0.123456789"}))

        self.assertTrue(rotation_seen, "test should exercise journal rotation")
        self.assertTrue(directory_synced_after_rotation,
                        "rotation metadata should be followed by directory fsync")

    @unittest.skipUnless(os.name == "posix", "directory fsync requires POSIX")
    def test_directory_fsync_error_fails_closed(self):
        import stat
        from unittest import mock

        real_fsync = os.fsync

        def fail_directory_sync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("simulated directory sync failure")
            return real_fsync(fd)

        journal = self.make_journal(fsync=True)
        with mock.patch("bitpin.market_journal.os.fsync",
                        side_effect=fail_directory_sync):
            with self.assertRaises(JournalError):
                journal.append(self.event())

    def test_non_durable_mode_does_not_call_fsync(self):
        from unittest import mock

        journal = self.make_journal(fsync=False)
        with mock.patch("bitpin.market_journal.os.fsync",
                        side_effect=AssertionError("fsync must be disabled")):
            journal.append(self.event())

    def test_rotation_os_error_fails_closed_without_appending_new_record(self):
        from unittest import mock

        journal = self.make_journal(
            max_bytes=1024, max_files=2, max_record_bytes=512)
        while not os.path.exists(self.path) or os.path.getsize(self.path) < 800:
            journal.append(self.event({
                "symbol": "DOGE_USDT", "price": "0.123456789"}))
        before = self.read_records()
        real_replace = os.replace

        def fail_current_segment(source, target):
            if ".rotation." in source and ".stage." in source:
                raise OSError("simulated staged-segment install failure")
            return real_replace(source, target)

        with mock.patch("bitpin.market_journal.os.replace",
                        side_effect=fail_current_segment):
            with self.assertRaises(JournalError):
                journal.append(self.event({
                    "symbol": "DOGE_USDT", "price": "0.987654321"}))

        self.assertEqual(self.read_records(), before)
        self.assertTrue(os.path.exists(self.path))

    def test_interrupted_rotation_is_rolled_back_on_restart(self):
        from unittest import mock

        journal = self.make_journal(
            max_bytes=1024, max_files=3, max_record_bytes=512)
        while not os.path.exists(self.path) or os.path.getsize(self.path) < 800:
            journal.append(self.event({
                "symbol": "DOGE_USDT", "price": "0.123456789"}))
        before = {
            path: open(path, "rb").read()
            for path in (self.path, self.path + ".1", self.path + ".2")
            if os.path.exists(path)
        }
        real_replace = os.replace
        installed = []

        def interrupt_after_first_install(source, target):
            result = real_replace(source, target)
            if ".rotation." in source and ".stage." in source:
                installed.append(target)
                if len(installed) == 1:
                    raise SystemExit("simulated process interruption")
            return result

        with mock.patch("bitpin.market_journal.os.replace",
                        side_effect=interrupt_after_first_install):
            with self.assertRaises(SystemExit):
                journal.append(self.event({
                    "symbol": "DOGE_USDT", "price": "0.987654321"}))

        self.assertTrue(os.path.exists(self.path + ".rotation-manifest.json"))
        recovered = self.make_journal(
            max_bytes=1024, max_files=3, max_record_bytes=512)
        self.assertFalse(os.path.exists(self.path + ".rotation-manifest.json"))
        for path, content in before.items():
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), content)
        self.assertEqual(recovered.recovery_status, "clean")


    @unittest.skipUnless(os.name == "posix", "SIGKILL process recovery requires POSIX")
    def test_sigkill_during_rotation_recovers_original_segments_on_restart(self):
        import signal
        import subprocess
        import sys
        import textwrap

        journal = self.make_journal(
            max_bytes=1024, max_files=3, max_record_bytes=512)
        while not os.path.exists(self.path) or os.path.getsize(self.path) < 800:
            journal.append(self.event({
                "symbol": "DOGE_USDT", "price": "0.123456789"}))
        before = {
            path: open(path, "rb").read()
            for path in (self.path, self.path + ".1", self.path + ".2")
            if os.path.exists(path)
        }

        child = textwrap.dedent("""
            import os
            import signal
            import sys
            from bitpin.market_journal import JsonlMarketJournal

            path = sys.argv[1]
            real_replace = os.replace
            installed = []

            def kill_after_first_stage_install(source, target):
                result = real_replace(source, target)
                if ".rotation." in source and ".stage." in source:
                    installed.append(target)
                    if len(installed) == 1:
                        os.kill(os.getpid(), signal.SIGKILL)
                return result

            os.replace = kill_after_first_stage_install
            journal = JsonlMarketJournal(
                path, clock=lambda: 1700000000.0,
                max_bytes=1024, max_files=3, max_record_bytes=512)
            journal.append({
                "kind": "websocket_public_trade",
                "payload": {"symbol": "DOGE_USDT", "price": "0.987654321"}
            })
        """)
        result = subprocess.run(
            [sys.executable, "-c", child, self.path],
            cwd=os.getcwd(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=10)
        self.assertEqual(result.returncode, -signal.SIGKILL,
                         "child must be terminated by SIGKILL; stderr=%r" %
                         result.stderr[-2000:])
        manifest_path = self.path + ".rotation-manifest.json"
        self.assertTrue(os.path.exists(manifest_path),
                        "SIGKILL should leave the prepared manifest for recovery")

        recovered = self.make_journal(
            max_bytes=1024, max_files=3, max_record_bytes=512)
        self.assertFalse(os.path.exists(manifest_path))
        for original_path, original_content in before.items():
            with open(original_path, "rb") as handle:
                self.assertEqual(handle.read(), original_content)
        self.assertEqual(recovered.recovery_status, "clean")

    def test_single_file_rotation_discards_old_segment_only_after_commit(self):
        journal = self.make_journal(
            max_bytes=1024, max_files=1, max_record_bytes=512)
        while not os.path.exists(self.path) or os.path.getsize(self.path) < 800:
            journal.append(self.event({
                "symbol": "DOGE_USDT", "price": "0.123456789"}))
        journal.append(self.event({
            "symbol": "DOGE_USDT", "price": "0.987654321"}))
        rows = self.read_records()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["payload"]["price"], "0.987654321")
        self.assertFalse(os.path.exists(self.path + ".1"))

    def test_rotation_is_bounded(self):
        journal = self.make_journal(max_bytes=1024, max_files=2, max_record_bytes=512)
        for _ in range(8):
            journal.append(self.event({"symbol": "DOGE_USDT", "price": "0.123456789"}))
        self.assertTrue(os.path.exists(self.path))
        self.assertTrue(os.path.exists(self.path + ".1"))
        self.assertLessEqual(os.path.getsize(self.path), 1024)
        self.assertLessEqual(os.path.getsize(self.path + ".1"), 1024)

    def test_rejects_oversized_record_and_invalid_symbol(self):
        journal = self.make_journal(max_bytes=1024, max_record_bytes=256)
        with self.assertRaises(JournalError):
            journal.append(self.event({"symbol": "DOGE_USDT", "price": "x" * 300}))
        with self.assertRaises(JournalError):
            journal.append(self.event({"symbol": "../secret", "price": "1"}))

    def test_rejects_symlink_target_when_supported(self):
        if not hasattr(os, "O_NOFOLLOW"):
            self.skipTest("O_NOFOLLOW unavailable on this platform")
        target = os.path.join(self.temp.name, "target")
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("")
        os.symlink(target, self.path)
        with self.assertRaises(JournalError):
            self.make_journal()


    def test_plain_sdk_record_is_filtered_without_calling_serializer(self):
        class PublicTrade:
            def __init__(self):
                self.symbol = "DOGE_USDT"
                self.price = "0.25"
                self.amount = "4"
                self.api_key = "private"
                self.extra = "discard"

            def to_dict(self):
                raise AssertionError("arbitrary serializer must not be called")

        journal = self.make_journal()
        journal.append({"kind": "websocket_public_trade", "payload": PublicTrade()})
        raw = open(self.path, "r", encoding="utf-8").read()
        self.assertIn('"price":"0.25"', raw)
        self.assertNotIn("private", raw)
        self.assertNotIn("discard", raw)

    def test_rejects_non_finite_clock(self):
        for value in (float("inf"), float("-inf"), float("nan")):
            journal = JsonlMarketJournal(self.path, clock=lambda value=value: value)
            with self.assertRaises(JournalError):
                journal.append(self.event())
            self.assertFalse(os.path.exists(self.path))

    def test_rejects_symlinked_parent_directory(self):
        real_dir = os.path.join(self.temp.name, "real")
        os.mkdir(real_dir)
        link_dir = os.path.join(self.temp.name, "linked")
        os.symlink(real_dir, link_dir)
        path = os.path.join(link_dir, "market.jsonl")
        with self.assertRaises(JournalError):
            JsonlMarketJournal(path, clock=lambda: 1700000000.0)

    def test_rejects_hard_link_target(self):
        target = os.path.join(self.temp.name, "target.jsonl")
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("")
        os.link(target, self.path)
        with self.assertRaises(JournalError):
            self.make_journal()

    def test_bounded_async_sink_drains_accepted_events(self):
        from bitpin.market_journal import make_async_journal_sink

        journal = self.make_journal()
        sink = make_async_journal_sink(journal, "DOGE_USDT", max_queue=4)
        for index in range(3):
            sink({"kind": "websocket_public_trade",
                  "payload": {"symbol": "DOGE_USDT", "id": "async-%d" % index,
                              "price": "1"}})
        self.assertEqual(sink.flush(), 3)
        self.assertEqual(sink.close(), 3)
        self.assertEqual(len(self.read_records()), 3)
        state = sink.snapshot()
        self.assertEqual(state["accepted"], 3)
        self.assertEqual(state["written"], 3)
        self.assertFalse(state["order_authorized"])

    def test_async_journal_orderly_restart_preserves_all_flushed_records(self):
        from bitpin.market_journal import make_async_journal_sink

        first_journal = self.make_journal()
        first_sink = make_async_journal_sink(first_journal, "DOGE_USDT", max_queue=4)
        for index in range(3):
            first_sink({"kind": "websocket_public_trade",
                        "payload": {"symbol": "DOGE_USDT", "id": "restart-%d" % index,
                                    "price": "1"}})
        self.assertEqual(first_sink.flush(timeout=2), 3)
        self.assertEqual(first_sink.close(timeout=2), 3)

        restarted = self.make_journal()
        second_sink = make_async_journal_sink(restarted, "DOGE_USDT", max_queue=2)
        second_sink({"kind": "websocket_public_trade",
                     "payload": {"symbol": "DOGE_USDT", "id": "after-restart",
                                 "price": "2"}})
        self.assertEqual(second_sink.close(timeout=2), 1)

        rows = self.read_records()
        self.assertEqual(len(rows), 4)
        self.assertEqual([row["payload"]["id"] for row in rows],
                         ["restart-0", "restart-1", "restart-2", "after-restart"])
        self.assertEqual(restarted.recovery_status, "clean")

    def test_bounded_async_sink_overflow_fails_closed(self):
        import threading
        from bitpin.market_journal import BoundedAsyncJournalSink

        started = threading.Event()
        release = threading.Event()

        class SlowJournal:
            def __init__(self):
                self.written = 0

            def append(self, event, symbol=None):
                started.set()
                release.wait(2)
                self.written += 1

        sink = BoundedAsyncJournalSink(SlowJournal(), max_queue=1, symbol="DOGE_USDT")
        event = {"kind": "websocket_public_trade",
                 "payload": {"symbol": "DOGE_USDT", "id": "x"}}
        sink.submit(event)
        self.assertTrue(started.wait(1))
        sink.submit(event)  # occupy the one waiting slot
        with self.assertRaises(JournalError):
            sink.submit(event)  # overflow must be visible to the collector
        self.assertEqual(sink.snapshot()["overflows"], 1)
        release.set()
        with self.assertRaises(JournalError):
            sink.close(timeout=2)
        self.assertTrue(sink.snapshot()["failed"])

    def test_bounded_async_sink_shutdown_timeout_includes_full_queue(self):
        import threading
        from bitpin.market_journal import BoundedAsyncJournalSink

        started = threading.Event()
        release = threading.Event()

        class SlowJournal:
            def __init__(self):
                self.written = 0

            def append(self, event, symbol=None):
                started.set()
                release.wait(2)
                self.written += 1

        sink = BoundedAsyncJournalSink(SlowJournal(), max_queue=1, symbol="DOGE_USDT")
        event = {"kind": "websocket_public_trade", "payload": {"id": "x"}}
        sink.submit(event)
        self.assertTrue(started.wait(1))
        sink.submit(event)
        with self.assertRaises(JournalError):
            sink.close(timeout=0.01)
        release.set()
        self.assertEqual(sink.close(timeout=2), 2)

    def test_bounded_async_sink_flush_timeout_is_bounded(self):
        import threading
        from bitpin.market_journal import BoundedAsyncJournalSink

        started = threading.Event()
        release = threading.Event()

        class SlowJournal:
            def append(self, event, symbol=None):
                started.set()
                release.wait(2)

        sink = BoundedAsyncJournalSink(SlowJournal(), max_queue=2, symbol="DOGE_USDT")
        sink.submit({"kind": "websocket_public_trade", "payload": {"id": "x"}})
        self.assertTrue(started.wait(1))
        with self.assertRaises(JournalError):
            sink.flush(timeout=0.01)
        release.set()
        self.assertEqual(sink.flush(timeout=2), 1)
        self.assertEqual(sink.close(timeout=2), 1)

    def test_bounded_async_sink_flush_rejects_invalid_timeout(self):
        from bitpin.market_journal import BoundedAsyncJournalSink

        class EmptyJournal:
            def append(self, event, symbol=None):
                pass

        sink = BoundedAsyncJournalSink(EmptyJournal(), max_queue=1, symbol="DOGE_USDT")
        for invalid in (True, -1, float("inf"), float("nan"), "1"):
            with self.assertRaises(ValueError):
                sink.flush(timeout=invalid)
        self.assertEqual(sink.close(timeout=2), 0)

    def test_bounded_async_sink_surfaces_disk_errors(self):
        from bitpin.market_journal import BoundedAsyncJournalSink

        class BrokenJournal:
            def append(self, event, symbol=None):
                raise OSError("disk unavailable")

        sink = BoundedAsyncJournalSink(BrokenJournal(), max_queue=2, symbol="DOGE_USDT")
        sink.submit({"kind": "websocket_public_trade", "payload": {"id": "x"}})
        with self.assertRaises(JournalError):
            sink.flush()
        with self.assertRaises(JournalError):
            sink.close(timeout=2)
        self.assertTrue(sink.snapshot()["failed"])

    def test_collector_sink_adapter(self):
        journal = self.make_journal()
        sink = make_journal_sink(journal, "DOGE_USDT")
        sink({"kind": "websocket_order_book_snapshot",
              "payload": {"bids": [["1", "2"]], "asks": [["2", "3"]]}})
        row = self.read_records()[0]
        self.assertEqual(row["symbol"], "DOGE_USDT")
        self.assertEqual(row["event_type"], "websocket_order_book_snapshot")


    @unittest.skipUnless(hasattr(os, "kill") and os.name == "posix",
                         "requires POSIX process signals")
    def test_abrupt_process_termination_keeps_completed_record_and_drops_queued_work(self):
        import signal
        import subprocess
        import sys
        import time
        from bitpin.market_replay import JournalReplayReader

        marker = os.path.join(self.temp.name, "first-write-complete")
        script = r"""
import os
import sys
import threading
import time
from bitpin.market_journal import BoundedAsyncJournalSink, JsonlMarketJournal

path, marker = sys.argv[1], sys.argv[2]
journal = JsonlMarketJournal(path, clock=lambda: 1700000000.0)

class PauseAfterFirstWrite:
    def append(self, event, symbol=None):
        journal.append(event, symbol=symbol)
        if not os.path.exists(marker):
            with open(marker, "w") as handle:
                handle.write("written")
            threading.Event().wait(60)

sink = BoundedAsyncJournalSink(PauseAfterFirstWrite(), max_queue=4,
                               symbol="DOGE_USDT")
for index in range(3):
    sink.submit({"kind": "websocket_public_trade",
                 "payload": {"symbol": "DOGE_USDT",
                             "id": "crash-%d" % index, "price": "1"}})
time.sleep(60)
"""
        process = subprocess.Popen(
            [sys.executable, "-c", script, self.path, marker],
            cwd=os.getcwd(),
        )
        try:
            deadline = time.monotonic() + 8
            while not os.path.exists(marker) and time.monotonic() < deadline:
                if process.poll() is not None:
                    self.fail("child exited before completing its first journal write")
                time.sleep(0.02)
            self.assertTrue(os.path.exists(marker), "child did not reach the crash point")
        finally:
            if process.poll() is None:
                os.kill(process.pid, signal.SIGKILL)
            process.wait(timeout=5)

        recovered = JsonlMarketJournal(self.path, clock=lambda: 1700000001.0)
        replay = JournalReplayReader(self.path).read()
        self.assertEqual(recovered.recovery_status, "clean")
        self.assertEqual(len(replay.events), 1)
        self.assertEqual(replay.events[0]["payload"]["id"], "crash-0")
        self.assertEqual(replay.continuity, "unknown")
        self.assertFalse(replay.order_authorized)


if __name__ == "__main__":
    unittest.main()
