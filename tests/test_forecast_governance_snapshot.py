# -*- coding: utf-8 -*-
"""Run 12 (N48): the governance drift payload must reach the panel as a bounded,
paper-only, re-validated document that can never render as an authorization.

These tests cover the producer (build/render/save), the reader
(validate), and the panel projection plus its rendered block: present, absent,
empty-versus-zero, malformed, hostile, stale, and non-paper cases.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scripts.memecoin_research as cli

from bitpin import forecast_governance_snapshot as gov
from bitpin import panel_research as research
from bitpin.forecast_governance import (
    GOVERNANCE_MEANING,
    compare_windows,
    promotion_gate,
)
from bitpin.panel_i18n import reset_lang, set_lang

NOW = 1791779000


def record(index, forecast=0.02):
    return {"schema_version": 1, "run_id": "r%d" % index,
            "symbol": "DOGE_USDT", "issued_at": 1000.0 + index * 60,
            "horizon_seconds": 60, "reference_price": 100.0,
            "forecast_return": forecast, "source": {"rule": "fixture"},
            "recorded_at": 2000.0, "execution_mode": "paper_only",
            "order_authorized": False}


def candle(ts, close):
    return {"resolution": "1m", "ts": ts, "open": close, "high": close,
            "low": close, "close": close, "volume": 1}


def cli_payload(records=None, candles=None, earlier_at=100000, later_at=100001,
                min_sample=20, timeframe="1m"):
    records = [record(i) for i in range(20)] if records is None else records
    candles = candles if candles is not None else {
        "DOGE_USDT": [candle(1020 + i * 60, 101 + i if i < 3 else 90) for i in range(20)]}
    comparison = compare_windows(records, candles, earlier_at, later_at,
                                 timeframe=timeframe, min_sample=min_sample)
    return {
        "status": "governed",
        "timeframe": timeframe,
        "schema_version": gov.SCHEMA_VERSION,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "governance": {
            "schema_version": gov.SCHEMA_VERSION,
            "execution_mode": "paper_only",
            "order_authorized": False,
            "meaning": GOVERNANCE_MEANING,
            "journal": {
                "inspect_status": "clean",
                "symbols_evaluated": ["DOGE_USDT"],
                "symbols_skipped_due_to_limit": 0,
                "candle_read_errors": {},
                "candle_limit": 500,
                "writes_performed": False,
            },
            "comparison": comparison,
            "promotion_gate": promotion_gate(comparison),
        },
    }


def document(**overrides):
    payload = cli_payload()
    projection = gov.build_governance_projection(payload, NOW)
    projection.update(overrides)
    return projection


class GovernanceProjectionTests(unittest.TestCase):
    def test_completed_payload_projects_bounded_paper_only_document(self):
        projection = gov.build_governance_projection(cli_payload(), NOW)
        self.assertEqual(projection["schema_version"], gov.SCHEMA_VERSION)
        self.assertEqual(projection["status"], "recorded")
        self.assertEqual(projection["execution_mode"], "paper_only")
        self.assertIs(projection["order_authorized"], False)
        self.assertEqual(projection["generated_at"], NOW)
        self.assertEqual(projection["timeframe"], "1m")
        self.assertEqual(sorted(projection["comparison"]["deltas"]),
                         sorted(gov.DELTA_METRICS))
        self.assertEqual(projection["promotion_gate"]["status"], "not_promoted")
        self.assertEqual(projection["journal"]["symbols_evaluated_count"], 1)
        self.assertIs(projection["journal"]["writes_performed"], False)

    def test_projection_drops_unknown_metric_keys(self):
        payload = cli_payload()
        payload["governance"]["comparison"]["deltas"]["eligible_for_paper"] = 1.0
        payload["governance"]["comparison"]["deltas"]["expected_return"] = 99.0
        projection = gov.build_governance_projection(payload, NOW)
        self.assertNotIn("eligible_for_paper", projection["comparison"]["deltas"])
        self.assertNotIn("expected_return", projection["comparison"]["deltas"])
        self.assertNotIn("eligible_for_paper", json.dumps(projection))

    def test_unavailable_delta_is_never_rewritten_as_zero(self):
        payload = cli_payload(earlier_at=1100, later_at=100000)
        self.assertEqual(payload["governance"]["comparison"]["status"],
                         "insufficient_sample")
        projection = gov.build_governance_projection(payload, NOW)
        for metric in gov.DELTA_METRICS:
            self.assertIsNone(projection["comparison"]["deltas"][metric], metric)
            self.assertNotEqual(projection["comparison"]["deltas"][metric], 0, metric)
        self.assertEqual(projection["promotion_gate"]["status"], "insufficient_evidence")

    def test_empty_journal_window_is_a_refusal_not_a_pass(self):
        payload = cli_payload(records=[], candles={}, earlier_at=1000, later_at=2000)
        self.assertEqual(payload["governance"]["comparison"]["status"],
                         "insufficient_sample")
        projection = gov.build_governance_projection(payload, NOW)
        self.assertEqual(projection["comparison"]["earlier"]["record_count"], 0)
        self.assertIsNone(projection["comparison"]["deltas"]["hit_rate"])
        self.assertEqual(projection["promotion_gate"]["status"], "insufficient_evidence")

    def test_non_paper_payload_is_refused(self):
        for mode in ("live", "dry_run", "", None):
            payload = cli_payload()
            payload["execution_mode"] = mode
            with self.assertRaises(gov.GovernanceInvariantError):
                gov.build_governance_projection(payload, NOW)

    def test_authorized_order_payload_is_refused(self):
        for value in (True, "false", 0, None):
            payload = cli_payload()
            payload["order_authorized"] = value
            with self.assertRaises(gov.GovernanceInvariantError):
                gov.build_governance_projection(payload, NOW)

    def test_governance_block_must_also_deny_authorization(self):
        payload = cli_payload()
        payload["governance"]["order_authorized"] = True
        with self.assertRaises(gov.GovernanceInvariantError):
            gov.build_governance_projection(payload, NOW)

    def test_unknown_schema_version_is_refused(self):
        for value in (2, 0, "1", None, True):
            payload = cli_payload()
            payload["governance"]["schema_version"] = value
            with self.assertRaises(gov.GovernancePayloadError):
                gov.build_governance_projection(payload, NOW)

    def test_incomplete_run_is_refused(self):
        for status in ("journal_missing", "journal_corrupt", "governance_unavailable"):
            payload = cli_payload()
            payload["status"] = status
            with self.assertRaises(gov.GovernancePayloadError):
                gov.build_governance_projection(payload, NOW)

    def test_malformed_and_hostile_fields_are_refused(self):
        hostile = [
            ("comparison", {"status": "promoted"}),
            ("comparison", {"reason": "trust_me"}),
            ("comparison", {"min_sample": -1}),
            ("comparison", {"min_sample": True}),
            ("comparison", {"earlier": {"record_count": -5}}),
            ("comparison", {"earlier": {"verdict": "profitable"}}),
            ("comparison", {"later": {"record_count": 1, "resolved_count": 5}}),
            ("comparison", {"deltas": {"hit_rate": "excellent"}}),
            ("comparison", {"deltas": {"hit_rate": 1e12}}),
            ("comparison", {"deltas": {"hit_rate": True}}),
            ("comparison", {"earlier_at": 0}),
            ("comparison", {"earlier_at": "soon"}),
            ("journal", {"writes_performed": True}),
            ("journal", {"inspect_status": "trusted"}),
            ("journal", {"symbols_evaluated": ["DOGE_USDT\x00"]}),
        ]
        for field, patch in hostile:
            payload = cli_payload()
            payload["governance"][field].update(patch)
            with self.assertRaises(gov.GovernanceSnapshotError, msg=str(patch)):
                gov.build_governance_projection(payload, NOW)

    def test_gate_must_agree_with_the_comparison(self):
        payload = cli_payload()
        payload["governance"]["promotion_gate"] = {
            "schema_version": gov.SCHEMA_VERSION,
            "status": "insufficient_evidence",
            "reason": "missing_or_insufficient_calibration_evidence",
            "execution_mode": "paper_only",
            "order_authorized": False,
        }
        with self.assertRaises(gov.GovernanceInvariantError):
            gov.build_governance_projection(payload, NOW)

    def test_promoted_gate_is_never_accepted(self):
        payload = cli_payload()
        payload["governance"]["promotion_gate"]["status"] = "promoted"
        with self.assertRaises(gov.GovernanceSnapshotError):
            gov.build_governance_projection(payload, NOW)

    def test_credential_shaped_input_keys_never_reach_the_document(self):
        payload = cli_payload()
        payload["governance"]["api_key"] = "placeholder-not-a-secret"
        payload["governance"]["comparison"]["token"] = "placeholder"
        projection = gov.build_governance_projection(payload, NOW)
        rendered = gov.render_governance(projection)
        self.assertNotIn("api_key", rendered)
        self.assertNotIn("placeholder", rendered)

    def test_non_finite_generation_time_is_refused(self):
        for value in (float("nan"), float("inf"), -1, 0, "now", True):
            with self.assertRaises(gov.GovernancePayloadError, msg=repr(value)):
                gov.build_governance_projection(cli_payload(), value)

    def test_rendering_is_deterministic(self):
        first = gov.render_governance(gov.build_governance_projection(cli_payload(), NOW))
        second = gov.render_governance(gov.build_governance_projection(cli_payload(), NOW))
        self.assertEqual(first, second)
        self.assertTrue(first.endswith("\n"))


class GovernanceDocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="governance-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "governance.json")

    def test_save_then_validate_round_trips(self):
        written = gov.save_governance_snapshot(cli_payload(), self.path, NOW)
        with open(self.path, encoding="utf-8") as handle:
            raw = handle.read()
        self.assertEqual(written, len(raw.encode("utf-8")))
        clean = gov.validate_governance_document(json.loads(raw))
        self.assertEqual(clean, gov.build_governance_projection(cli_payload(), NOW))

    def test_saved_document_keeps_the_paper_boundary(self):
        gov.save_governance_snapshot(cli_payload(), self.path, NOW)
        with open(self.path, encoding="utf-8") as handle:
            stored = json.load(handle)
        self.assertEqual(stored["execution_mode"], "paper_only")
        self.assertIs(stored["order_authorized"], False)
        self.assertNotIn("eligible_for_paper", json.dumps(stored))
        self.assertNotIn("forecast_return", json.dumps(stored))

    def test_refused_payload_writes_nothing(self):
        payload = cli_payload()
        payload["order_authorized"] = True
        with self.assertRaises(gov.GovernanceInvariantError):
            gov.save_governance_snapshot(payload, self.path, NOW)
        self.assertFalse(os.path.exists(self.path))

    def test_missing_target_directory_is_refused(self):
        with self.assertRaises(gov.GovernanceTargetError):
            gov.save_governance_snapshot(
                cli_payload(), os.path.join(self.tmp, "absent", "governance.json"), NOW)

    def test_symlink_target_is_refused(self):
        real = os.path.join(self.tmp, "real.json")
        with open(real, "w", encoding="utf-8") as handle:
            handle.write("{}")
        link = os.path.join(self.tmp, "link.json")
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(gov.GovernanceTargetError):
            gov.save_governance_snapshot(cli_payload(), link, NOW)
        with open(real, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "{}")

    def test_reader_refuses_tampered_documents(self):
        tampered = [
            {"execution_mode": "live"},
            {"order_authorized": True},
            {"status": "accepted"},
            {"schema_version": 7},
            {"promotion_gate": {"status": "promoted",
                                "reason": "calibration_never_authorizes_promotion"}},
            {"comparison": {"deltas": {"hit_rate": "unavailable", "extra": 1}}},
        ]
        for patch in tampered:
            stored = document()
            stored.update(patch)
            with self.assertRaises(gov.GovernanceSnapshotError, msg=str(patch)):
                gov.validate_governance_document(stored)

    def test_reader_rejects_non_mapping(self):
        for value in ([], None, "document", 3):
            with self.assertRaises(gov.GovernancePayloadError):
                gov.validate_governance_document(value)


class GovernancePanelTests(unittest.TestCase):
    def setUp(self):
        set_lang("fa")
        self.addCleanup(reset_lang)
        self.tmp = tempfile.mkdtemp(prefix="governance-panel-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.paths = {}
        for key in research.PUBLIC_PATHS:
            self.paths[key] = os.path.join(self.tmp, key + ".json")
        patcher = mock.patch.object(research, "PUBLIC_PATHS", self.paths)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, doc):
        with open(self.paths["forecast_governance"], "w", encoding="utf-8") as handle:
            if isinstance(doc, str):
                handle.write(doc)
            else:
                json.dump(doc, handle)

    def collected(self, now=NOW):
        return research.collect(self.tmp, now)

    def test_absent_document_is_named_not_zeroed(self):
        data = self.collected()
        self.assertEqual(data["governance_snapshot"]["status"], "missing")
        self.assertEqual(data["sources"]["forecast_governance"]["status"], "missing")
        html = research.render(data)
        self.assertIn("research-forecast-governance", html)
        section = html.split("research-forecast-governance")[1].split("</section>")[0]
        self.assertIn("سند حاکمیت ثبت نشده است", section)
        self.assertNotIn("research-result-meta", section)

    def test_recorded_document_renders_the_comparison(self):
        gov.save_governance_snapshot(cli_payload(), self.paths["forecast_governance"], NOW)
        data = self.collected()
        snapshot = data["governance_snapshot"]
        self.assertEqual(snapshot["status"], "recorded")
        self.assertEqual(snapshot["comparison"]["status"], "compared")
        html = research.render(data)
        section = html.split("research-forecast-governance")[1].split("</section>")[0]
        self.assertIn("مقایسه‌شده", section)
        self.assertIn("هر دو پنجره حداقل نمونه را دارند", section)
        self.assertIn("فقط شواهد توصیفی", section)
        self.assertIn("ارتقا داده نشد", section)
        self.assertIn("نرخ برد", section)

    def test_insufficient_sample_renders_unavailable_never_zero(self):
        gov.save_governance_snapshot(
            cli_payload(earlier_at=1100, later_at=100000),
            self.paths["forecast_governance"], NOW)
        data = self.collected()
        self.assertEqual(data["governance_snapshot"]["comparison"]["status"],
                         "insufficient_sample")
        section = research.render(data).split("research-forecast-governance")[1].split("</section>")[0]
        self.assertIn("در دسترس نیست", section)
        self.assertIn("نمونهٔ ناکافی", section)
        self.assertNotIn("+0.000000", section)

    def test_stale_document_is_named(self):
        gov.save_governance_snapshot(cli_payload(), self.paths["forecast_governance"], NOW)
        data = self.collected(NOW + research.GOVERNANCE_SNAPSHOT_MAX_AGE + 1)
        self.assertEqual(data["governance_snapshot"]["status"], "stale")
        html = research.render(data)
        self.assertIn("سند حاکمیت قدیمی‌تر از پنجرهٔ مجاز است", html)
        self.assertNotIn("مقایسه‌شده", html.split("research-forecast-governance")[1].split("</section>")[0])

    def test_non_paper_document_is_invalid_and_hidden(self):
        stored = document()
        stored["execution_mode"] = "live"
        self.write(stored)
        data = self.collected()
        self.assertEqual(data["governance_snapshot"]["status"], "invalid")
        section = research.render(data).split("research-forecast-governance")[1].split("</section>")[0]
        self.assertIn("سند حاکمیت نامعتبر است", section)
        self.assertNotIn("مقایسه‌شده", section)

    def test_malformed_json_and_duplicate_keys_are_invalid(self):
        for raw in ("{not json", '{"a":1,"a":2}', "[]"):
            self.write(raw)
            data = self.collected()
            self.assertEqual(data["governance_snapshot"]["status"], "invalid", raw)

    def test_hostile_text_is_escaped_and_not_rendered(self):
        stored = document()
        stored["comparison"]["status"] = "compared"
        stored["timeframe"] = "1m<script>alert(1)</script>"
        self.write(stored)
        data = self.collected()
        self.assertEqual(data["governance_snapshot"]["status"], "invalid")
        self.assertNotIn("<script>", research.render(data))

    def test_section_adds_no_order_or_activation_control(self):
        gov.save_governance_snapshot(cli_payload(), self.paths["forecast_governance"], NOW)
        section = research.render(self.collected()).split("research-forecast-governance")[1].split("</section>")[0]
        for forbidden in ("<button", "<form", "type=\"submit\"", "<input",
                          "action=", "href="):
            self.assertNotIn(forbidden, section.lower())

    def test_governance_source_is_additive(self):
        self.assertEqual(len(research.PUBLIC_PATHS), 7)
        self.assertIn("forecast_governance", research.NAMES)
        data = self.collected()
        self.assertEqual(set(data["sources"]), set(research.PUBLIC_PATHS))
        self.assertIn("حاکمیت پیش‌بینی", research.render(data))


class GovernanceSaveCLITests(unittest.TestCase):
    """``--save-governance`` is opt-in and only writes a completed comparison."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="governance-cli-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.journal_path = os.path.join(self.tmp, "forecasts.jsonl")
        self.target = os.path.join(self.tmp, "governance.json")

    def _write_records(self, count):
        journal = cli.JsonlResearchForecastJournal(
            self.journal_path, clock=lambda: 5000.0)
        for index in range(count):
            journal.append(run_id="r1", symbol="DOGE_USDT",
                           issued_at=1000.0 + index, horizon_seconds=900,
                           reference_price=100.0, forecast_return=0.04,
                           source={"rule": "direction_atr_baseline_v1"})

    def _client(self):
        client = mock.Mock()
        client.has_credentials = False
        client.candles = lambda symbol, timeframe="1m", limit=500: [candle(1860, 104)]
        return client

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "create_public_market_client",
                               return_value=self._client()), \
                mock.patch.object(cli.time, "time", return_value=3000.0):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def _argv(self, *extra):
        return ["--governance-journal", self.journal_path,
                "--governance-earlier-at", "2000",
                "--governance-later-at", "3000"] + list(extra)

    def test_completed_comparison_writes_a_panel_readable_document(self):
        self._write_records(3)
        code, out, err = self._run(
            self._argv("--min-evaluation-sample", "2", "--save-governance", self.target))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status"], "governed")
        with open(self.target, encoding="utf-8") as handle:
            stored = json.load(handle)
        self.assertEqual(stored["execution_mode"], "paper_only")
        self.assertIs(stored["order_authorized"], False)
        self.assertEqual(stored["status"], "recorded")
        self.assertEqual(gov.validate_governance_document(stored)["generated_at"], 3000.0)

    def test_without_the_flag_nothing_is_written(self):
        self._write_records(3)
        code, _out, err = self._run(self._argv("--min-evaluation-sample", "2"))
        self.assertEqual(code, 0, err)
        self.assertFalse(os.path.exists(self.target))
        self.assertEqual(sorted(os.listdir(self.tmp)), ["forecasts.jsonl"])

    def test_refused_journal_writes_no_document(self):
        code, _out, err = self._run(["--governance-journal",
                                     os.path.join(self.tmp, "absent.jsonl"),
                                     "--governance-earlier-at", "2000",
                                     "--governance-later-at", "3000",
                                     "--save-governance", self.target])
        self.assertEqual(code, 4, err)
        self.assertFalse(os.path.exists(self.target))

    def test_flag_requires_the_governance_journal(self):
        with self.assertRaises(SystemExit):
            self._run(["--save-governance", self.target])

    def test_empty_path_is_rejected(self):
        self._write_records(3)
        with self.assertRaises(SystemExit):
            self._run(self._argv("--save-governance", "   "))


if __name__ == "__main__":
    unittest.main()
