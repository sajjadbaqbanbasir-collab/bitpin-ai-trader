"""Run 7a: the research snapshot is allowlist-only, bounded, and atomic."""
import contextlib
import copy
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.research_snapshot import (  # noqa: E402
    MAX_IDENTIFIER_CHARS, MAX_SNAPSHOT_BYTES, SAVE_EXIT_CODE, SCHEMA_VERSION,
    SUPPORTED_SCHEMA_VERSIONS, ResearchSnapshotError, SnapshotInvariantError,
    SnapshotTargetError, build_research_snapshot, credential_keys_in,
    is_credential_key, render_snapshot, save_research_snapshot,
    write_snapshot_atomic,
)
from bitpin.candle_analysis import (  # noqa: E402
    TREND_WEIGHT_SET_ID, WEIGHT_SCHEMA_VERSION,
)
import scripts.memecoin_research as research_cli  # noqa: E402


def sample_payload():
    return {
        "generated_at": 1700000000.0,
        "status": "completed_with_candidates",
        "execution_mode": "paper_only",
        "order_authorized": False,
        "active_symbols": ("DOGE_USDT", "SHIB_USDT", "BTC_IRT"),
        "catalogue_symbol_count": 3,
        "scanned_symbol_count": 3,
        "unscanned_symbol_count": 0,
        "scan_coverage_pct": 100.0,
        "screened_count": 2,
        "eligible_for_paper_count": 1,
        "rejected_count": 1,
        "error_count": 0,
        "quote_scan_coverage": {
            "USDT": {
                "catalogue_symbol_count": 2,
                "scanned_symbol_count": 2,
                "unscanned_symbol_count": 0,
                "scan_coverage_pct": 100.0,
                "snapshot_attempt_count": 2,
                "snapshot_success_count": 2,
                "snapshot_fetch_error_count": 0,
                "snapshot_success_coverage_pct": 100.0,
            }
        },
        "news_status": "headlines_only",
        "news_headline_count": 4,
        "news_source_count": 2,
        "news_feeds_tried": 2,
        "news_feeds_ok": 2,
        "news_feeds_failed": 0,
        "news_feed_results": (
            {
                "site": "reuters.com",
                "url": "https://feeds.example.invalid/reuters?token=decoy",
                "ok": True,
                "status": 200,
                "error": "",
                "route": "proxy",
                "entry_count": 3,
            },
        ),
        "candidates": (
            {
                "symbol": "DOGE_USDT",
                "screening": {
                    "status": "eligible_for_paper_review",
                    "eligible_for_paper": True,
                    "score": 80,
                    "reasons": (),
                    "order_authorized": False,
                },
                "research_priority_rank": 1,
                "quote_volume_status": "available",
                "contract_risk_status": "clear",
                "token_risk": {"status": "no_flags_detected", "api_key": "sk-decoy"},
                "market_integrity": {"status": "ok"},
                "technical_analysis": {
                    "technical_opportunity": {
                        "score": 71.5,
                        "data_coverage_pct": 92.0,
                    }
                },
                "technical_diagnostics": {"momentum_alignment": "bullish"},
                "execution_feasibility": {
                    "status": "simulated",
                    "reason": "simulated",
                    "model_version": "cost-floor-v1",
                    "total_round_trip_cost_bps": Decimal("12.5"),
                    "order_authorized": False,
                },
                "news_risk": {"status": "headlines_only"},
                "api_key": "sk-candidate-decoy",
            },
            {
                "symbol": "SHIB_USDT",
                "screening": {
                    "status": "rejected",
                    "eligible_for_paper": False,
                    "score": 20,
                    "reasons": ("stale_market_data", "contract_risk_unknown"),
                    "order_authorized": False,
                },
                "research_priority_rank": 2,
                "quote_volume_status": "unknown",
                "contract_risk_status": "unknown",
                "token_risk": {"status": "not_assessed"},
                "market_integrity": {"status": "stale"},
                "technical_analysis": {"technical_opportunity": {}},
                "execution_feasibility": {
                    "status": "not_simulated",
                    "reason": "no target notional configured",
                    "model_version": "cost-floor-v1",
                    "total_round_trip_cost_bps": None,
                    "order_authorized": False,
                },
                "news_risk": {"status": "headlines_only"},
            },
        ),
        "paper_candidate_shortlist": (
            {
                "symbol": "DOGE_USDT",
                "research_priority_rank": 1,
                "technical_score": 71.5,
                "data_coverage_pct": 92.0,
                "momentum_alignment": "bullish",
                "hourly_confirmation": True,
                "paper_eligible": True,
                "order_authorized": False,
            },
        ),
        "rejection_reason_counts": {
            "stale_market_data": 1,
            "contract_risk_unknown": 1,
        },
        "execution_feasibility_status_counts": {"simulated": 1, "not_simulated": 1},
        "execution_feasibility_config": {
            "execution_notional_quote": "250000.5",
            "configured_depth_levels": 10,
            "execution_mode": "paper_only",
            "order_authorized": False,
        },
        "forecast_journal": {
            "status": "ok",
            "run_id": "run-abc123",
            "horizon_seconds": 900,
            "baseline_rule": "momentum-baseline-v1",
            "forecast_count": 2,
            "issued_count": 1,
            "not_issued_count": 1,
            "appended_count": 1,
            "duplicate_count": 0,
            "write_error_count": 0,
            "refusal_reason_counts": {"insufficient_history": 1},
            "write_errors": (),
            "execution_mode": "paper_only",
            "order_authorized": False,
        },
        "api_key": "sk-top-level-decoy",
        "authorization": "Bearer top-level-decoy",
        "secret": "top-level-secret-decoy",
        "unknown_field": "must be dropped",
    }


def cli_payload():
    payload = sample_payload()
    payload.pop("api_key")
    payload.pop("authorization")
    payload.pop("secret")
    payload.pop("unknown_field")
    return payload


class SnapshotSchemaTests(unittest.TestCase):
    def test_versioned_paper_only_schema(self):
        snapshot = build_research_snapshot(sample_payload())
        self.assertEqual(snapshot["schema_version"], SCHEMA_VERSION)
        self.assertEqual(snapshot["execution_mode"], "paper_only")
        self.assertIs(snapshot["order_authorized"], False)
        self.assertEqual(snapshot["generated_at"], 1700000000.0)
        universe = snapshot["universe"]
        self.assertEqual(universe["active_symbol_count"], 3)
        self.assertEqual(universe["screened_count"], 2)
        self.assertEqual(universe["eligible_for_paper_count"], 1)
        self.assertEqual(universe["rejected_count"], 1)
        self.assertEqual(universe["quote_scan_coverage"]["USDT"]["scan_coverage_pct"], 100.0)

    def test_candidates_carry_named_rejection_reasons(self):
        snapshot = build_research_snapshot(sample_payload())
        candidates = snapshot["screened_candidates"]
        self.assertEqual([row["symbol"] for row in candidates],
                         ["DOGE_USDT", "SHIB_USDT"])
        self.assertEqual(candidates[1]["rejection_reasons"],
                         ["stale_market_data", "contract_risk_unknown"])
        self.assertEqual(snapshot["rejection_reason_counts"],
                         {"contract_risk_unknown": 1, "stale_market_data": 1})

    def test_forecast_and_cost_floor_summaries_are_included_when_present(self):
        snapshot = build_research_snapshot(sample_payload())
        self.assertEqual(snapshot["forecast_journal"]["forecast_count"], 2)
        self.assertEqual(snapshot["forecast_journal"]["appended_count"], 1)
        self.assertIs(snapshot["forecast_journal"]["order_authorized"], False)
        cost = snapshot["execution_cost_floor"]
        self.assertEqual(cost["configured_notional_quote"], "250000.5")
        self.assertEqual(cost["configured_depth_levels"], 10)
        self.assertEqual(cost["model_version"], "cost-floor-v1")
        self.assertIs(cost["order_authorized"], False)

    def test_optional_sections_are_absent_when_payload_lacks_them(self):
        payload = cli_payload()
        payload.pop("forecast_journal")
        payload.pop("execution_feasibility_config")
        payload.pop("execution_feasibility_status_counts")
        for row in payload["candidates"]:
            row.pop("execution_feasibility")
        snapshot = build_research_snapshot(payload)
        self.assertNotIn("forecast_journal", snapshot)
        self.assertNotIn("execution_cost_floor", snapshot)


class SnapshotAllowlistTests(unittest.TestCase):
    def test_credential_keys_and_decoys_never_appear(self):
        snapshot = build_research_snapshot(sample_payload())
        self.assertEqual(credential_keys_in(snapshot), set())
        text = render_snapshot(snapshot)
        for decoy in ("sk-top-level-decoy", "Bearer top-level-decoy",
                      "top-level-secret-decoy", "sk-candidate-decoy",
                      "sk-decoy", "token=decoy"):
            with self.subTest(decoy=decoy):
                self.assertNotIn(decoy, text)

    def test_unknown_fields_are_dropped(self):
        snapshot = build_research_snapshot(sample_payload())
        self.assertNotIn("unknown_field", snapshot)
        self.assertNotIn("must be dropped", render_snapshot(snapshot))
        self.assertNotIn("api_key", render_snapshot(snapshot))

    def test_credential_key_classifier_spares_research_domain_names(self):
        for key in ("api_key", "apikey", "api-key", "secret", "secret_key",
                    "token", "access_token", "password", "passwd",
                    "authorization", "client_secret", "private_key"):
            with self.subTest(key=key):
                self.assertTrue(is_credential_key(key))
        for key in ("token_risk_status", "news_token_count", "execution_mode",
                    "order_authorized", "rejection_reason_counts"):
            with self.subTest(key=key):
                self.assertFalse(is_credential_key(key))

    def test_rss_headline_text_and_urls_are_not_copied(self):
        payload = sample_payload()
        payload["candidates"][0]["news_risk"]["headline"] = "RAW RSS HEADLINE MUST NOT LEAK"
        snapshot = build_research_snapshot(payload)
        text = render_snapshot(snapshot)
        self.assertNotIn("RAW RSS HEADLINE", text)
        self.assertNotIn("https://", text)
        self.assertNotIn("decoy", text)
        self.assertEqual(snapshot["news"]["headline_count"], 4)
        self.assertEqual(snapshot["news"]["feeds"][0]["site"], "reuters.com")

    def test_text_fields_are_length_bounded(self):
        payload = sample_payload()
        payload["candidates"][0]["symbol"] = "A" * 500
        payload["candidates"][1]["screening"]["reasons"] = ("r" * 500,)
        snapshot = build_research_snapshot(payload)
        self.assertLessEqual(len(snapshot["screened_candidates"][0]["symbol"]),
                             MAX_IDENTIFIER_CHARS)
        self.assertLessEqual(
            len(snapshot["screened_candidates"][1]["rejection_reasons"][0]), 64
        )


class SnapshotDeterminismTests(unittest.TestCase):
    def test_equal_input_renders_identical_bytes(self):
        first = render_snapshot(build_research_snapshot(sample_payload()))
        second = render_snapshot(build_research_snapshot(sample_payload()))
        self.assertEqual(first, second)

    def test_mapping_insertion_order_does_not_change_output(self):
        first_payload = sample_payload()
        second_payload = copy.deepcopy(first_payload)
        second_payload["rejection_reason_counts"] = {
            "contract_risk_unknown": 1, "stale_market_data": 1,
        }
        second_payload["quote_scan_coverage"] = {
            "USDT": dict(reversed(list(
                first_payload["quote_scan_coverage"]["USDT"].items()
            )))
        }
        self.assertEqual(
            render_snapshot(build_research_snapshot(first_payload)),
            render_snapshot(build_research_snapshot(second_payload)),
        )

    def test_saving_cannot_change_eligibility_reasons_or_order(self):
        payload = sample_payload()
        snapshot = build_research_snapshot(payload)
        before = render_snapshot(snapshot)
        self.assertEqual(
            [row["symbol"] for row in snapshot["screened_candidates"]],
            [row["symbol"] for row in payload["candidates"]],
        )
        self.assertEqual(
            [row["symbol"] for row in snapshot["shortlist"]],
            [row["symbol"] for row in payload["paper_candidate_shortlist"]],
        )
        for projected, source in zip(snapshot["screened_candidates"],
                                     payload["candidates"]):
            self.assertEqual(projected["eligible_for_paper"],
                             source["screening"]["eligible_for_paper"] is True)
            self.assertEqual(projected["rejection_reasons"],
                             list(source["screening"]["reasons"]))
            self.assertIs(projected["order_authorized"], False)
        self.assertEqual(render_snapshot(build_research_snapshot(payload)), before)

    def test_order_authorization_claim_is_refused_not_rewritten(self):
        payload = sample_payload()
        payload["order_authorized"] = True
        with self.assertRaises(SnapshotInvariantError):
            build_research_snapshot(payload)

    def test_candidate_order_authorization_claim_is_refused(self):
        payload = sample_payload()
        payload["candidates"][0]["screening"]["order_authorized"] = True
        with self.assertRaises(SnapshotInvariantError):
            build_research_snapshot(payload)

    def test_non_paper_execution_mode_is_refused(self):
        payload = sample_payload()
        payload["execution_mode"] = "live"
        with self.assertRaises(SnapshotInvariantError):
            build_research_snapshot(payload)


class SnapshotSaveTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def _temp_leftovers(self):
        return [name for name in os.listdir(self.directory)
                if name.startswith(".research-snapshot-")]

    def test_atomic_replace_overwrites_existing_file(self):
        target = os.path.join(self.directory, "research.json")
        with open(target, "wb") as handle:
            handle.write(b"old")
        written = save_research_snapshot(cli_payload(), target)
        with open(target, "rb") as handle:
            data = handle.read()
        self.assertEqual(data.decode("utf-8"),
                         render_snapshot(build_research_snapshot(cli_payload())))
        self.assertEqual(written, len(data))
        self.assertEqual(self._temp_leftovers(), [])

    def test_existing_file_is_replaced_even_when_read_only(self):
        target = os.path.join(self.directory, "research.json")
        with open(target, "wb") as handle:
            handle.write(b"old")
        os.chmod(target, stat.S_IRUSR)
        self.addCleanup(os.chmod, target, stat.S_IRUSR | stat.S_IWUSR)
        save_research_snapshot(cli_payload(), target)
        with open(target, "rb") as handle:
            self.assertIn(b"schema_version", handle.read())

    def test_refuses_a_symlink_target(self):
        real = os.path.join(self.directory, "real.json")
        with open(real, "wb") as handle:
            handle.write(b"real")
        link = os.path.join(self.directory, "link.json")
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("symlinks unavailable: %s" % type(exc).__name__)
        with self.assertRaises(SnapshotTargetError):
            save_research_snapshot(cli_payload(), link)
        with open(real, "rb") as handle:
            self.assertEqual(handle.read(), b"real")
        self.assertTrue(os.path.islink(link))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs unavailable on this platform")
    def test_refuses_a_non_regular_target(self):
        fifo = os.path.join(self.directory, "fifo")
        os.mkfifo(fifo)
        with self.assertRaises(SnapshotTargetError):
            save_research_snapshot(cli_payload(), fifo)

    def test_refuses_a_directory_target(self):
        target = os.path.join(self.directory, "subdir")
        os.mkdir(target)
        with self.assertRaises(SnapshotTargetError):
            save_research_snapshot(cli_payload(), target)

    def test_missing_directory_is_refused(self):
        target = os.path.join(self.directory, "missing", "research.json")
        with self.assertRaises(SnapshotTargetError):
            save_research_snapshot(cli_payload(), target)

    def test_incomplete_report_is_not_saved(self):
        target = os.path.join(self.directory, "research.json")
        payload = cli_payload()
        payload["status"] = "research_unavailable"
        with self.assertRaises(ResearchSnapshotError):
            save_research_snapshot(payload, target)
        self.assertFalse(os.path.exists(target))
        self.assertEqual(self._temp_leftovers(), [])

    def test_oversized_snapshot_is_refused(self):
        massive = {"payload": "x" * (MAX_SNAPSHOT_BYTES + 1)}
        target = os.path.join(self.directory, "research.json")
        with self.assertRaises(ResearchSnapshotError):
            write_snapshot_atomic(
                json.dumps(massive).encode("utf-8"), target
            )
        self.assertFalse(os.path.exists(target))

    def test_bytes_are_written_and_parse_as_json(self):
        target = os.path.join(self.directory, "research.json")
        save_research_snapshot(cli_payload(), target)
        with open(target, encoding="utf-8") as handle:
            parsed = json.load(handle)
        self.assertEqual(parsed["schema_version"], SCHEMA_VERSION)
        self.assertEqual(parsed["execution_mode"], "paper_only")


class CliSaveOptionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(self._cleanup)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(mock.patch.dict(os.environ, {}, clear=True))
        self.stack.enter_context(mock.patch(
            "scripts.memecoin_research.create_public_market_client"
        ))
        rss = self.stack.enter_context(mock.patch(
            "scripts.memecoin_research.RSSOnlyResearcher"
        ))
        rss.return_value.research.return_value = SimpleNamespace(
            ok=True, degraded=True, status="headlines_only", mode="rss_only",
            fetched_at=1000, items=(),
        )
        stream = self.stack.enter_context(mock.patch(
            "scripts.memecoin_research.collect_public_trade_stream"
        ))
        stream.return_value = SimpleNamespace(
            selected_symbols=("DOGE_USDT",), selection_diagnostics=(),
        )
        poll = self.stack.enter_context(mock.patch(
            "scripts.memecoin_research.collect_public_rest_poll"
        ))
        poll.return_value = SimpleNamespace(diagnostics={})
        report = self.stack.enter_context(mock.patch(
            "scripts.memecoin_research.build_report"
        ))
        report.return_value = SimpleNamespace(status="completed_with_candidates")
        asdict_mock = self.stack.enter_context(mock.patch(
            "scripts.memecoin_research.asdict"
        ))

        def fresh_payload():
            return copy.deepcopy(cli_payload())

        asdict_mock.side_effect = lambda _report: fresh_payload()

    def _cleanup(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def _run(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = research_cli.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_without_flag_no_file_is_written_and_stdout_is_stable(self):
        first = self._run([])
        second = self._run([])
        self.assertEqual(first[0], 0)
        self.assertEqual(first[1], second[1])
        self.assertEqual(first[2], "")
        self.assertEqual(os.listdir(self.directory), [])

    def test_save_writes_snapshot_and_keeps_stdout_identical(self):
        baseline = self._run([])
        target = os.path.join(self.directory, "research.json")
        saved = self._run(["--save", target])
        self.assertEqual(saved[0], 0)
        self.assertEqual(saved[1], baseline[1])
        self.assertEqual(saved[2], "")
        with open(target, encoding="utf-8") as handle:
            snapshot = json.load(handle)
        self.assertEqual(snapshot["schema_version"], SCHEMA_VERSION)
        self.assertIs(snapshot["order_authorized"], False)
        self.assertIn("completed_with_candidates", saved[1])

    def test_save_failure_prints_report_and_returns_distinct_code(self):
        target = os.path.join(self.directory, "subdir")
        os.mkdir(target)
        code, stdout, stderr = self._run(["--save", target])
        self.assertEqual(code, SAVE_EXIT_CODE)
        self.assertNotIn(code, (0, 2, 3))
        self.assertIn('"status": "completed_with_candidates"', stdout)
        self.assertIn("research snapshot error: invalid_target", stderr)
        self.assertEqual(os.listdir(self.directory), ["subdir"])
        self.assertEqual(os.listdir(target), [])

    def test_incomplete_report_is_not_saved_but_still_printed(self):
        report = self.stack.enter_context(mock.patch(
            "scripts.memecoin_research.asdict"
        ))
        payload = cli_payload()
        payload["status"] = "research_unavailable"
        report.side_effect = lambda _report: copy.deepcopy(payload)
        target = os.path.join(self.directory, "research.json")
        code, stdout, stderr = self._run(["--save", target])
        self.assertEqual(code, SAVE_EXIT_CODE)
        self.assertFalse(os.path.exists(target))
        self.assertIn('"status": "research_unavailable"', stdout)
        self.assertIn("report did not complete", stderr)


class WorkflowTriggerTests(unittest.TestCase):
    """N26/N28: the read-only smoke sees research code; schedule claims stay honest."""

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_research_workflow_push_paths_cover_research_modules(self):
        path = os.path.join(
            self.ROOT, ".github", "workflows", "memecoin-research-manual.yml"
        )
        with open(path, encoding="utf-8") as handle:
            workflow = handle.read()
        for expected in (
            '"bitpin/research_snapshot.py"',
            '"bitpin/research_forecast.py"',
            '"bitpin/research_forecast_journal.py"',
            '"bitpin/forecast_evaluation.py"',
            '"bitpin/execution_feasibility.py"',
            '"bitpin/paper_fill_simulation.py"',
            '"scripts/paper_fill_sim.py"',
        ):
            with self.subTest(path=expected):
                self.assertIn(expected, workflow)
        self.assertIn("permissions:\n  contents: read", workflow)

    def test_supervisor_doc_does_not_claim_an_active_schedule(self):
        path = os.path.join(self.ROOT, "docs", "AUTONOMOUS_DEVELOPMENT_ENGINE.md")
        with open(path, encoding="utf-8") as handle:
            document = handle.read()
        self.assertNotIn("every 12 hours", document)
        self.assertIn("inert", document)
        self.assertIn("default branch", document)


def scoring_payload(weight_set_id=TREND_WEIGHT_SET_ID,
                    weight_schema_version=WEIGHT_SCHEMA_VERSION):
    payload = cli_payload()
    for row in payload["candidates"]:
        row["technical_analysis"].setdefault("technical_opportunity", {}).update({
            "weight_set_id": weight_set_id,
            "weight_schema_version": weight_schema_version,
        })
    payload["paper_candidate_shortlist"][0].update({
        "weight_set_id": weight_set_id,
        "weight_schema_version": weight_schema_version,
    })
    return payload


class SnapshotTechnicalScoringTests(unittest.TestCase):
    def test_block_carries_the_identity_every_reporting_row_agrees_on(self):
        block = build_research_snapshot(scoring_payload())["technical_scoring"]
        self.assertEqual(block["weight_set_id"], TREND_WEIGHT_SET_ID)
        self.assertEqual(block["weight_schema_version"], WEIGHT_SCHEMA_VERSION)
        self.assertIs(block["consistent"], True)
        self.assertEqual(block["reporting_row_count"], 3)
        self.assertEqual(block["execution_mode"], "paper_only")
        self.assertIs(block["order_authorized"], False)

    def test_block_is_null_when_no_row_reports_an_identity(self):
        block = build_research_snapshot(cli_payload())["technical_scoring"]
        self.assertIsNone(block["weight_set_id"])
        self.assertIsNone(block["weight_schema_version"])
        self.assertIs(block["consistent"], False)
        self.assertEqual(block["reporting_row_count"], 0)

    def test_identity_is_projected_once_per_report_and_not_per_row(self):
        snapshot = build_research_snapshot(scoring_payload())
        self.assertNotIn("weight_set_id", snapshot["screened_candidates"][0])
        self.assertNotIn("weight_set_id", snapshot["shortlist"][0])

    def test_disagreeing_ids_are_not_resolved_to_one_row(self):
        payload = scoring_payload()
        payload["candidates"][1]["technical_analysis"]["technical_opportunity"][
            "weight_set_id"] = "trend-weights-0000000000000000"
        block = build_research_snapshot(payload)["technical_scoring"]
        self.assertIsNone(block["weight_set_id"])
        self.assertIs(block["consistent"], False)
        self.assertEqual(block["reporting_row_count"], 3)

    def test_disagreement_with_the_shortlist_is_visible(self):
        payload = scoring_payload()
        payload["paper_candidate_shortlist"][0]["weight_set_id"] = (
            "trend-weights-ffffffffffffffff"
        )
        block = build_research_snapshot(payload)["technical_scoring"]
        self.assertIsNone(block["weight_set_id"])
        self.assertIs(block["consistent"], False)

    def test_disagreeing_version_hides_the_version(self):
        payload = scoring_payload()
        payload["candidates"][1]["technical_analysis"]["technical_opportunity"][
            "weight_schema_version"] = WEIGHT_SCHEMA_VERSION + 1
        block = build_research_snapshot(payload)["technical_scoring"]
        self.assertEqual(block["weight_set_id"], TREND_WEIGHT_SET_ID)
        self.assertIsNone(block["weight_schema_version"])
        self.assertIs(block["consistent"], False)

    def test_malformed_or_over_long_ids_are_dropped_not_forwarded(self):
        for hostile in ("trend weights with spaces", "x" * (MAX_IDENTIFIER_CHARS + 1),
                        "<script>alert(1)</script>", "tok$en"):
            with self.subTest(hostile=hostile):
                snapshot = build_research_snapshot(scoring_payload(weight_set_id=hostile))
                block = snapshot["technical_scoring"]
                self.assertIsNone(block["weight_set_id"])
                self.assertIs(block["consistent"], False)
                self.assertNotIn(hostile, render_snapshot(snapshot))

    def test_schema_version_is_two_with_version_one_still_supported(self):
        self.assertEqual(SCHEMA_VERSION, 2)
        self.assertEqual(SUPPORTED_SCHEMA_VERSIONS, frozenset({1, 2}))
        self.assertIn(SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS)

    def test_identity_does_not_change_computed_values(self):
        snapshot = build_research_snapshot(scoring_payload())
        baseline = build_research_snapshot(cli_payload())
        for key in ("universe", "screened_candidates", "shortlist",
                    "rejection_reason_counts"):
            with self.subTest(key=key):
                self.assertEqual(snapshot[key], baseline[key])
        self.assertIs(snapshot["order_authorized"], False)

    def test_rendered_bytes_stay_deterministic(self):
        first = render_snapshot(build_research_snapshot(scoring_payload()))
        second = render_snapshot(build_research_snapshot(scoring_payload()))
        self.assertEqual(first, second)
        self.assertIn(TREND_WEIGHT_SET_ID, first)


if __name__ == "__main__":
    unittest.main()
