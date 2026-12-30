import unittest
from dataclasses import asdict
from types import SimpleNamespace
from decimal import Decimal
from unittest import mock

from bitpin import memecoin_research as research_module
from bitpin.memecoin_research import (
    MemecoinResearchCycle, _build_paper_candidate_shortlist,
    _fair_rotating_symbol_window,
)
from scripts import memecoin_research as research_cli


class PublicResearchClientConfigurationTests(unittest.TestCase):
    def test_cli_uses_bounded_retries_without_credentials(self):
        class FakeClient:
            has_credentials = False

        with mock.patch.object(research_cli, "BitpinClient", return_value=FakeClient()) as factory:
            wrapped = research_cli.create_public_market_client()

        factory.assert_called_once_with(
            timeout=research_cli.PUBLIC_API_TIMEOUT,
            max_retries=research_cli.PUBLIC_API_RETRIES,
            backoff_base=1.0,
            backoff_max=1.0,
        )
        self.assertIsInstance(wrapped, research_cli._PublicMarketClient)
        self.assertEqual(research_cli.PUBLIC_API_TIMEOUT, 5)
        self.assertEqual(research_cli.PUBLIC_API_RETRIES, 1)


class FakeMarketData:
    def __init__(self):
        self.snapshots = []
    def active_symbols(self):
        return ("DOGE_USDT", "PEPE_USDT", "BTC_IRT")
    def candidate_snapshot(self, symbol):
        self.snapshots.append(symbol)
        if symbol == "PEPE_USDT":
            return {
                "symbol": symbol, "observed_at": 995, "fetched_at": 1000,
                "spread_bps": Decimal("20"), "quote_volume_24h": None,
                "bid_depth_quote": Decimal("10000"), "ask_depth_quote": Decimal("12000"),
                "execution_mode": "paper_only", "order_authorized": False,
            }
        return {
            "symbol": symbol, "observed_at": 995, "fetched_at": 1000,
            "spread_bps": Decimal("20"), "quote_volume_24h": Decimal("50000"),
            "bid_depth_quote": Decimal("10000"), "ask_depth_quote": Decimal("12000"),
            "execution_mode": "paper_only", "order_authorized": False,
        }


class FakeRSS:
    def __init__(self, ok=True, headline="Markets open with mixed trading"):
        self.ok, self.headline = ok, headline
    def research(self, now=None):
        if not self.ok:
            return SimpleNamespace(ok=False, degraded=True, status="unavailable",
                                   mode="rss_only", fetched_at=now, items=())
        return SimpleNamespace(ok=True, degraded=True, status="headlines_only",
            mode="rss_only", fetched_at=now,
            items=({"headline": self.headline, "published_at": now - 5},))


class MemecoinResearchCycleTests(unittest.TestCase):
    def test_fair_rotation_covers_full_irt_and_usdt_catalogue_within_12_runs(self):
        # Mirrors the current public-market catalogue size and 100-symbol
        # scheduled scan cap (50 slots per quote asset per 15-minute run).
        symbols = tuple("IRT%04d_IRT" % i for i in range(569)) + tuple(
            "USDT%04d_USDT" % i for i in range(566)
        )
        start_window = 1_998_101
        covered = set()

        for cycle_index in range(12):
            now = (start_window + cycle_index) * 15 * 60
            batch = _fair_rotating_symbol_window(
                symbols, max_symbols=100, now=now, interval_seconds=15 * 60
            )
            with self.subTest(cycle=cycle_index):
                self.assertEqual(len(batch), 100)
                self.assertEqual(len(set(batch)), 100)
                self.assertEqual(sum(symbol.endswith("_IRT") for symbol in batch), 50)
                self.assertEqual(sum(symbol.endswith("_USDT") for symbol in batch), 50)
            covered.update(batch)

        self.assertEqual(covered, set(symbols))

    def test_constructor_rejects_unbounded_or_malformed_asset_filters(self):
        for quote_assets in ("USDT", None, (), ("USDT", 1), ("USDT", "")):
            with self.subTest(quote_assets=repr(quote_assets)):
                with self.assertRaises(ValueError):
                    MemecoinResearchCycle(
                        FakeMarketData(), FakeRSS(), quote_assets=quote_assets
                    )
        for candidate_bases in ("DOGE", (), (None,), ("",)):
            with self.subTest(candidate_bases=repr(candidate_bases)):
                with self.assertRaises(ValueError):
                    MemecoinResearchCycle(
                        FakeMarketData(), FakeRSS(), candidate_bases=candidate_bases
                    )

    def test_run_rejects_non_positive_non_finite_and_non_numeric_timestamps(self):
        cycle = MemecoinResearchCycle(FakeMarketData(), FakeRSS(), clock=lambda: 1000)
        for invalid in (True, False, 0, -1, float("nan"), float("inf"),
                        float("-inf"), "1000", 10 ** 400):
            with self.subTest(invalid=repr(invalid)):
                with self.assertRaises(ValueError):
                    cycle.run(now=invalid)

    def test_run_rejects_invalid_clock_timestamp(self):
        for invalid in (0, -1, float("nan"), float("inf")):
            with self.subTest(invalid=repr(invalid)):
                cycle = MemecoinResearchCycle(
                    FakeMarketData(), FakeRSS(), clock=lambda value=invalid: value
                )
                with self.assertRaises(ValueError):
                    cycle.run()

    def test_max_symbols_caps_snapshots_but_keeps_full_active_catalogue(self):
        market = FakeMarketData()
        report = MemecoinResearchCycle(
            market, FakeRSS(), clock=lambda: 1000, max_symbols=1
        ).run()
        self.assertEqual(report.active_symbols, ("DOGE_USDT", "PEPE_USDT", "BTC_IRT"))
        self.assertEqual(report.scanned_symbols, ("DOGE_USDT",))
        self.assertEqual(tuple(market.snapshots), ("DOGE_USDT",))
        self.assertEqual(report.catalogue_symbol_count, 2)
        self.assertEqual(report.scanned_symbol_count, 1)
        self.assertEqual(report.unscanned_symbol_count, 1)
        self.assertEqual(report.scan_coverage_pct, 50.0)

    def test_quote_scan_coverage_is_reported_independently_for_each_quote_asset(self):
        class MultiQuoteMarketData(FakeMarketData):
            def active_symbols(self):
                return ("DOGE_USDT", "PEPE_USDT", "BTC_IRT", "ETH_IRT")

        report = MemecoinResearchCycle(
            MultiQuoteMarketData(), FakeRSS(), clock=lambda: 1100,
            quote_assets=("IRT", "USDT"), max_symbols=2,
            rotation_interval_seconds=100,
        ).run()
        self.assertEqual(report.quote_scan_coverage, {
            "IRT": {
                "catalogue_symbol_count": 2,
                "scanned_symbol_count": 1,
                "unscanned_symbol_count": 1,
                "scan_coverage_pct": 50.0,
                "snapshot_attempt_count": 1,
                "snapshot_success_count": 1,
                "snapshot_fetch_error_count": 0,
                "snapshot_success_coverage_pct": 50.0,
            },
            "USDT": {
                "catalogue_symbol_count": 2,
                "scanned_symbol_count": 1,
                "unscanned_symbol_count": 1,
                "scan_coverage_pct": 50.0,
                "snapshot_attempt_count": 1,
                "snapshot_success_count": 1,
                "snapshot_fetch_error_count": 0,
                "snapshot_success_coverage_pct": 50.0,
            },
        })
        self.assertEqual(report.scan_coverage_pct, 50.0)
        self.assertEqual({symbol.rsplit("_", 1)[-1] for symbol in report.scanned_symbols}, {"IRT", "USDT"})

    def test_scan_cap_rotates_starting_quote_when_capacity_is_smaller_than_quote_count(self):
        class MultiQuoteMarketData(FakeMarketData):
            def active_symbols(self):
                return ("DOGE_USDT", "PEPE_USDT", "BTC_IRT")

        first = MemecoinResearchCycle(
            MultiQuoteMarketData(), FakeRSS(), clock=lambda: 1000,
            quote_assets=("IRT", "USDT"), max_symbols=1,
            rotation_interval_seconds=100,
        ).run()
        second = MemecoinResearchCycle(
            MultiQuoteMarketData(), FakeRSS(), clock=lambda: 1100,
            quote_assets=("IRT", "USDT"), max_symbols=1,
            rotation_interval_seconds=100,
        ).run()
        self.assertEqual(len(first.scanned_symbols), 1)
        self.assertEqual(len(second.scanned_symbols), 1)
        self.assertNotEqual(first.scanned_symbols[0].rsplit("_", 1)[-1],
                            second.scanned_symbols[0].rsplit("_", 1)[-1])

    def test_unbalanced_quote_catalogue_uses_each_quote_before_extra_slots(self):
        class UnbalancedMarketData(FakeMarketData):
            def active_symbols(self):
                return (
                    "A_USDT", "B_USDT", "C_USDT", "D_USDT",
                    "E_USDT", "F_USDT", "G_USDT", "H_USDT",
                    "X_IRT",
                )

            def candidate_snapshot(self, symbol):
                self.snapshots.append(symbol)
                return {
                    "symbol": symbol, "observed_at": 995, "fetched_at": 1000,
                    "spread_bps": Decimal("20"), "quote_volume_24h": Decimal("50000"),
                    "bid_depth_quote": Decimal("10000"), "ask_depth_quote": Decimal("12000"),
                }

        market = UnbalancedMarketData()
        report = MemecoinResearchCycle(
            market, FakeRSS(), clock=lambda: 1000,
            quote_assets=("IRT", "USDT"), max_symbols=3,
            rotation_interval_seconds=100,
        ).run()
        scanned_quotes = [symbol.rsplit("_", 1)[-1] for symbol in report.scanned_symbols]
        self.assertEqual(scanned_quotes.count("IRT"), 1)
        self.assertEqual(scanned_quotes.count("USDT"), 2)
        self.assertEqual(set(market.snapshots), set(report.scanned_symbols))
        self.assertFalse(report.order_authorized)

    def test_quote_coverage_distinguishes_snapshot_attempts_from_successes(self):
        class PartialFailureMarketData(FakeMarketData):
            def candidate_snapshot(self, symbol):
                if symbol == "DOGE_USDT":
                    self.snapshots.append(symbol)
                    raise TimeoutError("public snapshot timed out")
                return super().candidate_snapshot(symbol)

        report = MemecoinResearchCycle(
            PartialFailureMarketData(), FakeRSS(), clock=lambda: 1000,
            quote_assets=("IRT", "USDT"),
        ).run()
        usdt = report.quote_scan_coverage["USDT"]
        self.assertEqual(usdt["catalogue_symbol_count"], 2)
        self.assertEqual(usdt["scanned_symbol_count"], 2)
        self.assertEqual(usdt["snapshot_attempt_count"], 2)
        self.assertEqual(usdt["snapshot_success_count"], 1)
        self.assertEqual(usdt["snapshot_fetch_error_count"], 1)
        self.assertEqual(usdt["snapshot_success_coverage_pct"], 50.0)
        self.assertEqual(report.quote_scan_coverage["IRT"]["snapshot_success_count"], 1)
        self.assertEqual(report.error_count, 1)
        self.assertFalse(report.order_authorized)

    def test_quote_coverage_uses_curated_catalogue_before_scan_cap(self):
        class MultiQuoteMarketData(FakeMarketData):
            def active_symbols(self):
                return ("DOGE_USDT", "PEPE_USDT", "BTC_IRT", "ETH_IRT")

        report = MemecoinResearchCycle(
            MultiQuoteMarketData(), FakeRSS(), clock=lambda: 1000,
            quote_assets=("IRT", "USDT"),
            candidate_bases=("PEPE", "DOGE", "BTC"),
            max_symbols=2,
        ).run()
        self.assertEqual(report.catalogue_symbol_count, 3)
        self.assertEqual(report.scanned_symbol_count, 2)
        self.assertEqual(report.quote_scan_coverage["USDT"]["catalogue_symbol_count"], 2)
        self.assertEqual(report.quote_scan_coverage["IRT"]["catalogue_symbol_count"], 1)
        self.assertEqual(
            sum(row["catalogue_symbol_count"] for row in report.quote_scan_coverage.values()),
            report.catalogue_symbol_count,
        )
        self.assertEqual(
            sum(row["scanned_symbol_count"] for row in report.quote_scan_coverage.values()),
            report.scanned_symbol_count,
        )
        self.assertEqual(
            sum(row["unscanned_symbol_count"] for row in report.quote_scan_coverage.values()),
            report.unscanned_symbol_count,
        )

    def test_quote_coverage_reports_zero_denominators_for_empty_quotes(self):
        class EmptyMarketData(FakeMarketData):
            def active_symbols(self):
                return ()

        report = MemecoinResearchCycle(
            EmptyMarketData(), FakeRSS(), clock=lambda: 1000,
            quote_assets=("IRT", "USDT"),
        ).run()
        self.assertEqual(report.catalogue_symbol_count, 0)
        self.assertEqual(report.scanned_symbol_count, 0)
        self.assertEqual(report.unscanned_symbol_count, 0)
        self.assertIsNone(report.scan_coverage_pct)
        self.assertEqual(report.quote_scan_coverage, {
            "IRT": {
                "catalogue_symbol_count": 0,
                "scanned_symbol_count": 0,
                "unscanned_symbol_count": 0,
                "scan_coverage_pct": None,
                "snapshot_attempt_count": 0,
                "snapshot_success_count": 0,
                "snapshot_fetch_error_count": 0,
                "snapshot_success_coverage_pct": None,
            },
            "USDT": {
                "catalogue_symbol_count": 0,
                "scanned_symbol_count": 0,
                "unscanned_symbol_count": 0,
                "scan_coverage_pct": None,
                "snapshot_attempt_count": 0,
                "snapshot_success_count": 0,
                "snapshot_fetch_error_count": 0,
                "snapshot_success_coverage_pct": None,
            },
        })

    def test_candidate_base_allowlist_prioritises_meme_assets_before_scan_cap(self):
        market = FakeMarketData()
        report = MemecoinResearchCycle(
            market, FakeRSS(), clock=lambda: 1000,
            candidate_bases=("PEPE", "DOGE"), max_symbols=1
        ).run()
        self.assertEqual(report.active_symbols, ("DOGE_USDT", "PEPE_USDT", "BTC_IRT"))
        self.assertEqual(report.scanned_symbols, ("PEPE_USDT",))
        self.assertEqual(tuple(market.snapshots), ("PEPE_USDT",))
        self.assertEqual(report.catalogue_symbol_count, 2)
        self.assertEqual(report.scanned_symbol_count, 1)
        self.assertEqual(report.unscanned_symbol_count, 1)
        self.assertEqual(report.scan_coverage_pct, 50.0)

    def test_future_adapter_timestamps_cannot_advance_screening_clock(self):
        class FutureTimestampMarketData(FakeMarketData):
            def candidate_snapshot(self, symbol):
                row = super().candidate_snapshot(symbol)
                row["observed_at"] = 2000
                row["fetched_at"] = 2000
                return row

        report = MemecoinResearchCycle(
            FutureTimestampMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        for row in report.candidates:
            self.assertIn("timestamp_in_future", row["screening"].reasons)
            self.assertFalse(row["screening"].eligible_for_paper)
            self.assertFalse(row["screening"].order_authorized)

    def test_scans_only_active_markets_in_configured_quote_assets(self):
        market = FakeMarketData()
        report = MemecoinResearchCycle(market, FakeRSS(), clock=lambda: 1000).run()
        self.assertEqual(report.scanned_symbols, ("DOGE_USDT", "PEPE_USDT"))
        self.assertEqual(tuple(market.snapshots), ("DOGE_USDT", "PEPE_USDT"))
        self.assertEqual(report.catalogue_symbol_count, 2)
        self.assertEqual(report.scanned_symbol_count, 2)
        self.assertEqual(report.unscanned_symbol_count, 0)
        self.assertEqual(report.scan_coverage_pct, 100.0)
        self.assertFalse(report.order_authorized)
        self.assertEqual(report.execution_mode, "paper_only")
        self.assertEqual(report.candidates[0]["market_integrity"]["status"], "insufficient_recent_trade_data")
        self.assertEqual(report.candidates[0]["market_integrity"]["source_status"], "unavailable")
        self.assertNotIn("recent_trades", report.candidates[0]["snapshot"])

    def test_candle_features_never_change_paper_eligibility(self):
        class CandleMarketData(FakeMarketData):
            def candidate_snapshot(self, symbol):
                row = super().candidate_snapshot(symbol)
                rows = {}
                for timeframe, seconds in (("1m", 60), ("5m", 300), ("15m", 900), ("1h", 3600)):
                    rows[timeframe] = [
                        {"ts": 1000000 - (60 - index) * seconds, "resolution": timeframe, "open": 100 + index,
                         "high": 102 + index, "low": 99 + index,
                         "close": 101 + index, "volume": 10}
                        for index in range(60)
                    ]
                row["candles_by_timeframe"] = rows
                return row

        baseline = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000000
        ).run()
        with_candles = MemecoinResearchCycle(
            CandleMarketData(), FakeRSS(), clock=lambda: 1000000
        ).run()
        self.assertEqual(
            [row["screening"].reasons for row in baseline.candidates],
            [row["screening"].reasons for row in with_candles.candidates],
        )
        self.assertEqual(with_candles.eligible_for_paper_count,
                         baseline.eligible_for_paper_count)
        self.assertEqual(with_candles.eligible_for_paper_count, 0)
        self.assertFalse(any(row["screening"].order_authorized
                             for row in with_candles.candidates))
        self.assertEqual(with_candles.candidates[0]["technical_analysis"]["status"], "available")
        opportunity = with_candles.candidates[0]["technical_analysis"]["technical_opportunity"]
        self.assertEqual(opportunity["data_coverage_pct"], 100)
        self.assertEqual(opportunity["confidence_pct"], 100)  # legacy alias
        for row in with_candles.candidates:
            diagnostics = row["technical_diagnostics"]
            self.assertEqual(diagnostics["momentum_alignment"], "positive")
            self.assertEqual(diagnostics["hourly_trend"], "bullish")
            self.assertTrue(diagnostics["hourly_confirms_intraday_direction"])
            self.assertEqual(
                diagnostics["volatility_by_timeframe"]["1h"]["status"],
                "available",
            )
            self.assertIn("do not alter paper eligibility", diagnostics["meaning"])
        self.assertEqual(
            sorted(row["research_priority_rank"] for row in with_candles.candidates),
            [1, 2],
        )
        summary = with_candles.research_priority_summary
        self.assertEqual(summary["scored_candidate_count"], 2)
        self.assertIsNotNone(summary["score_min"])
        self.assertEqual(summary["score_min"], summary["score_max"])
        self.assertEqual(summary["momentum_alignment_counts"], {"positive": 2})
        self.assertEqual(summary["hourly_confirmation_counts"]["confirmed"], 2)
        self.assertEqual(summary["top_ranked_symbols"], [
            row["symbol"] for row in with_candles.candidates[:2]
        ])
        self.assertIn("not a return forecast", summary["meaning"])
        for row in with_candles.candidates:
            priority = row["research_priority"]
            self.assertEqual(priority["rank"], row["research_priority_rank"])
            self.assertEqual(priority["technical_score"], opportunity["score"])
            self.assertEqual(priority["data_coverage_pct"], 100)
            self.assertEqual(priority["momentum_alignment"], "positive")
            self.assertFalse(priority["paper_eligible"])
            self.assertIn("eligibility is an independent gate", priority["ranking_policy"])
        self.assertTrue(all(not row["screening"].eligible_for_paper
                            for row in with_candles.candidates))

    def test_report_output_forces_paper_only_when_snapshot_claims_live(self):
        class UnsafeSnapshotMarketData(FakeMarketData):
            def candidate_snapshot(self, symbol):
                row = super().candidate_snapshot(symbol)
                row["execution_mode"] = "live"
                row["order_authorized"] = True
                return row

        report = MemecoinResearchCycle(
            UnsafeSnapshotMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        self.assertEqual(report.execution_mode, "paper_only")
        self.assertFalse(report.order_authorized)
        for candidate in report.candidates:
            self.assertEqual(candidate["snapshot"]["execution_mode"], "paper_only")
            self.assertFalse(candidate["snapshot"]["order_authorized"])
            self.assertEqual(candidate["screening"].execution_mode, "paper_only")
            self.assertFalse(candidate["screening"].order_authorized)

    def test_paper_candidate_shortlist_requires_independent_eligibility(self):
        rows = [
            {
                "symbol": "RANKED_BUT_REJECTED_USDT",
                "research_priority_rank": 1,
                "screening": SimpleNamespace(
                    eligible_for_paper=False, order_authorized=False
                ),
                "technical_analysis": {"technical_opportunity": {"score": 80}},
            },
            {
                "symbol": "ELIGIBLE_USDT",
                "research_priority_rank": 2,
                "screening": SimpleNamespace(
                    eligible_for_paper=True, order_authorized=False
                ),
                "technical_analysis": {
                    "technical_opportunity": {
                        "score": 65, "data_coverage_pct": 100
                    }
                },
                "technical_diagnostics": {
                    "momentum_alignment": "positive",
                    "hourly_confirms_intraday_direction": True,
                },
            },
            {
                "symbol": "UNSAFE_AUTHORIZED_USDT",
                "research_priority_rank": 3,
                "screening": SimpleNamespace(
                    eligible_for_paper=True, order_authorized=True
                ),
                "technical_analysis": {"technical_opportunity": {"score": 90}},
            },
        ]
        shortlist = _build_paper_candidate_shortlist(rows)
        self.assertEqual(len(shortlist), 1)
        self.assertEqual(shortlist[0]["symbol"], "ELIGIBLE_USDT")
        self.assertTrue(shortlist[0]["paper_eligible"])
        self.assertEqual(shortlist[0]["execution_mode"], "paper_only")
        self.assertFalse(shortlist[0]["order_authorized"])
        self.assertEqual(shortlist[0]["technical_score"], 65)
        with self.assertRaises(ValueError):
            _build_paper_candidate_shortlist(rows, limit=True)

        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        self.assertEqual(report.paper_candidate_shortlist, ())
        self.assertEqual(report.eligible_for_paper_count, 0)

    def test_shortlist_rows_carry_the_scoring_weight_identity(self):
        def row(symbol, opportunity):
            return {
                "symbol": symbol,
                "research_priority_rank": 1,
                "screening": SimpleNamespace(
                    eligible_for_paper=True, order_authorized=False
                ),
                "technical_analysis": {"technical_opportunity": opportunity},
            }

        shortlist = _build_paper_candidate_shortlist([
            row("A_USDT", {"score": 60, "weight_set_id": "trend-weights-0123456789abcdef",
                           "weight_schema_version": 1}),
            row("B_USDT", {"score": 50}),
        ])
        self.assertEqual([item["symbol"] for item in shortlist], ["A_USDT", "B_USDT"])
        self.assertEqual(shortlist[0]["weight_set_id"], "trend-weights-0123456789abcdef")
        self.assertEqual(shortlist[0]["weight_schema_version"], 1)
        self.assertIsNone(shortlist[1]["weight_set_id"])
        self.assertIsNone(shortlist[1]["weight_schema_version"])
        self.assertFalse(any(item["order_authorized"] for item in shortlist))

    def test_report_counts_distinguish_scanned_results_from_paper_eligible(self):
        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        self.assertEqual(report.status, "completed_with_candidates")
        self.assertEqual(report.screened_count, 2)
        self.assertEqual(report.eligible_for_paper_count, 0)
        self.assertEqual(report.rejected_count, 2)
        self.assertEqual(report.error_count, 0)

    def test_report_exposes_rss_coverage_metrics_without_treating_them_as_clearance(self):
        class RSSWithStats(FakeRSS):
            def research(self, now=None):
                brief = super().research(now=now)
                return SimpleNamespace(
                    ok=brief.ok, degraded=brief.degraded, status=brief.status,
                    mode=brief.mode, fetched_at=brief.fetched_at, items=brief.items,
                    feeds={"tried": 26, "ok": 19, "failed_count": 7,
                           "sites": {"reuters.com": 2, "coindesk.com": 1}}
                )
        report = MemecoinResearchCycle(
            FakeMarketData(), RSSWithStats(), clock=lambda: 1000
        ).run()
        self.assertEqual(report.news_headline_count, 1)
        self.assertEqual(report.news_source_count, 2)
        self.assertEqual(report.news_feeds_tried, 26)
        self.assertEqual(report.news_feeds_ok, 19)
        self.assertEqual(report.news_feeds_failed, 7)
        self.assertEqual(report.news_status, "unknown")
        self.assertEqual(report.eligible_for_paper_count, 0)

    def test_report_preserves_per_feed_success_and_failure_diagnostics(self):
        class RSSWithFeedResults(FakeRSS):
            def research(self, now=None):
                brief = super().research(now=now)
                return SimpleNamespace(
                    ok=brief.ok, degraded=brief.degraded, status=brief.status,
                    mode=brief.mode, fetched_at=brief.fetched_at, items=brief.items,
                    feeds={"tried": 2, "ok": 1, "failed_count": 1, "sites": {},
                           "results": [
                               {"site": "reuters.com", "url": "https://example.com/feed.xml",
                                "ok": True, "status": 200, "error": "", "route": "proxy",
                                "entry_count": 10, "latest_entry_at": 999, "seconds": 0.4},
                               {"site": "example.net", "url": "https://example.net/rss",
                                "ok": False, "status": 503, "error": "HTTP 503", "route": "direct",
                                "entry_count": 0, "latest_entry_at": None, "seconds": 0.2},
                           ]}
                )
        report = MemecoinResearchCycle(
            FakeMarketData(), RSSWithFeedResults(), clock=lambda: 1000
        ).run()
        self.assertEqual(len(report.news_feed_results), 2)
        self.assertTrue(report.news_feed_results[0]["ok"])
        self.assertEqual(report.news_feed_results[1]["error"], "HTTP 503")
        self.assertEqual(report.news_feed_results[1]["status"], 503)
        self.assertEqual(report.eligible_for_paper_count, 0)
        self.assertEqual(report.news_status, "unknown")

    def test_malformed_optional_feed_metrics_are_normalized_to_zero(self):
        class RSSWithBadStats(FakeRSS):
            def research(self, now=None):
                brief = super().research(now=now)
                return SimpleNamespace(
                    ok=brief.ok, degraded=brief.degraded, status=brief.status,
                    mode=brief.mode, fetched_at=brief.fetched_at, items=brief.items,
                    feeds={"tried": True, "ok": -1, "failed_count": "7", "sites": []}
                )
        report = MemecoinResearchCycle(
            FakeMarketData(), RSSWithBadStats(), clock=lambda: 1000
        ).run()
        self.assertEqual(report.news_feeds_tried, 0)
        self.assertEqual(report.news_feeds_ok, 0)
        self.assertEqual(report.news_feeds_failed, 0)
        self.assertEqual(report.news_source_count, 0)

    def test_token_risk_is_a_fail_closed_paper_eligibility_gate(self):
        baseline = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        for row in baseline.candidates:
            self.assertIn("token_risk_not_assessed", row["screening"].reasons)
            self.assertFalse(row["screening"].eligible_for_paper)

        def evidence(snapshot):
            return {
                "token_code": snapshot["symbol"].split("_", 1)[0],
                "source_verified": True,
                "source_url": "https://example.org/token-evidence",
                "evidence_timestamp": 995,
                "mint_authority": True,
                "freeze_authority": False,
                "blacklist_control": False,
                "pause_control": False,
                "upgradeable": False,
                "owner_control": False,
                "top_holder_pct": 1,
                "top10_holder_pct": 10,
            }

        flagged = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            token_risk_provider=evidence,
        ).run()
        for row in flagged.candidates:
            self.assertEqual(row["token_risk"]["status"], "flagged")
            self.assertIn("mint_authority_enabled", row["token_risk"]["findings"])
            self.assertIn("trusted_verifier", row["token_risk"]["unknown_fields"])
            self.assertIn("token_risk_flagged", row["screening"].reasons)
            self.assertFalse(row["token_risk"]["evidence_valid"])
            self.assertFalse(row["token_risk"]["order_authorized"])
            self.assertFalse(row["screening"].eligible_for_paper)
            self.assertFalse(row["screening"].order_authorized)

    def test_token_risk_annotation_survives_cli_json_serialization(self):
        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        payload = research_cli.asdict(report)
        encoded = research_cli.json.dumps(
            payload, ensure_ascii=False, indent=2, default=str
        )
        decoded = research_cli.json.loads(encoded)
        self.assertEqual(len(decoded["candidates"]), report.screened_count)
        self.assertEqual(decoded["token_risk_not_assessed_count"], report.screened_count)
        self.assertEqual(decoded["token_risk_flagged_count"], 0)
        self.assertEqual(decoded["token_risk_review_required_count"], 0)
        self.assertEqual(decoded["token_risk_unavailable_count"], 0)
        self.assertEqual(decoded["token_risk_no_flags_detected_count"], 0)
        self.assertFalse(decoded["order_authorized"])
        for candidate in decoded["candidates"]:
            self.assertEqual(candidate["token_risk"]["status"], "not_assessed")
            self.assertIn(
                "provider_not_configured",
                candidate["token_risk"]["unknown_fields"],
            )
            self.assertFalse(candidate["token_risk"]["order_authorized"])
            self.assertFalse(candidate["screening"]["order_authorized"])

    def test_verified_no_flags_token_risk_does_not_clear_other_paper_gates(self):
        def evidence(snapshot):
            return {
                "token_code": snapshot["symbol"].split("_", 1)[0],
                "source_verified": True,
                "source_url": "https://example.org/token-evidence",
                "evidence_timestamp": 995,
                "mint_authority": False,
                "freeze_authority": False,
                "blacklist_control": False,
                "pause_control": False,
                "upgradeable": False,
                "owner_control": False,
                "top_holder_pct": 1,
                "top10_holder_pct": 10,
            }

        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            token_risk_provider=evidence,
            token_risk_verifier=lambda item: True,
        ).run()
        for row in report.candidates:
            self.assertEqual(row["token_risk"]["status"], "no_flags_detected")
            self.assertTrue(row["token_risk"]["evidence_valid"])
            self.assertNotIn("token_risk_unknown", row["screening"].reasons)
            self.assertIn("contract_risk_unknown", row["screening"].reasons)
            self.assertFalse(row["screening"].eligible_for_paper)
            self.assertFalse(row["screening"].order_authorized)

    def test_token_risk_without_provider_is_explicitly_not_assessed(self):
        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        for row in report.candidates:
            self.assertEqual(row["token_risk"]["status"], "not_assessed")
            self.assertIn("provider_not_configured",
                          row["token_risk"]["unknown_fields"])
            self.assertFalse(row["token_risk"]["order_authorized"])

    def test_token_risk_status_totals_are_reported_without_clearing_unknowns(self):
        unassessed = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        self.assertEqual(unassessed.token_risk_not_assessed_count, 2)
        self.assertEqual(unassessed.token_risk_flagged_count, 0)
        self.assertEqual(unassessed.token_risk_review_required_count, 0)
        self.assertEqual(unassessed.token_risk_unavailable_count, 0)
        self.assertEqual(unassessed.token_risk_no_flags_detected_count, 0)

        flagged = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            token_risk_provider=lambda snapshot: {
                "token_code": snapshot["symbol"].split("_", 1)[0],
                "source_verified": True,
                "source_url": "https://example.org/evidence",
                "evidence_timestamp": 995,
                "mint_authority": True,
                "freeze_authority": False,
                "blacklist_control": False,
                "pause_control": False,
                "upgradeable": False,
                "owner_control": False,
                "top_holder_pct": 1,
                "top10_holder_pct": 10,
            },
        ).run()
        self.assertEqual(flagged.token_risk_flagged_count, 2)
        self.assertEqual(flagged.token_risk_not_assessed_count, 0)
        self.assertEqual(flagged.token_risk_review_required_count, 0)
        self.assertEqual(flagged.eligible_for_paper_count, 0)
        self.assertTrue(all(not row["screening"].order_authorized
                            for row in flagged.candidates))

    def test_token_risk_aggregate_counts_cover_mixed_candidate_statuses(self):
        def provider(snapshot):
            if snapshot["symbol"] == "PEPE_USDT":
                return None
            return {
                "token_code": "DOGE",
                "source_verified": True,
                "source_url": "https://example.org/evidence",
                "evidence_timestamp": 995,
                "mint_authority": True,
                "freeze_authority": False,
                "blacklist_control": False,
                "pause_control": False,
                "upgradeable": False,
                "owner_control": False,
                "top_holder_pct": 1,
                "top10_holder_pct": 10,
            }

        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            token_risk_provider=provider,
        ).run()
        self.assertEqual(report.token_risk_flagged_count, 1)
        self.assertEqual(report.token_risk_review_required_count, 1)
        self.assertEqual(report.token_risk_unavailable_count, 0)
        self.assertEqual(report.token_risk_not_assessed_count, 0)
        self.assertEqual(report.token_risk_no_flags_detected_count, 0)
        status_total = (
            report.token_risk_flagged_count
            + report.token_risk_review_required_count
            + report.token_risk_unavailable_count
            + report.token_risk_not_assessed_count
            + report.token_risk_no_flags_detected_count
        )
        self.assertEqual(status_total, report.screened_count)
        self.assertEqual(report.eligible_for_paper_count, 0)
        self.assertTrue(all(not row["screening"].order_authorized
                            for row in report.candidates))

    def test_malformed_token_risk_evidence_is_reported_without_aborting_research(self):
        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            token_risk_provider=lambda snapshot: None,
        ).run()
        self.assertEqual(report.screened_count, 2)
        for row in report.candidates:
            self.assertEqual(row["token_risk"]["status"], "review_required")
            self.assertIn(
                "evidence_missing_or_invalid",
                row["token_risk"]["findings"],
            )
            self.assertFalse(row["token_risk"]["evidence_valid"])
            self.assertFalse(row["token_risk"]["order_authorized"])
            self.assertFalse(row["screening"].order_authorized)

    def test_non_mapping_token_risk_evidence_is_reported_without_aborting_research(self):
        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            token_risk_provider=lambda snapshot: ["untrusted", "payload"],
        ).run()
        self.assertEqual(report.screened_count, 2)
        for row in report.candidates:
            self.assertEqual(row["token_risk"]["status"], "review_required")
            self.assertIn(
                "evidence_missing_or_invalid",
                row["token_risk"]["findings"],
            )
            self.assertFalse(row["token_risk"]["evidence_valid"])
            self.assertFalse(row["token_risk"]["order_authorized"])
            self.assertFalse(row["screening"].order_authorized)

    def test_token_risk_provider_exception_is_reported_without_aborting_research(self):
        def broken_provider(snapshot):
            raise RuntimeError("provider unavailable")

        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            token_risk_provider=broken_provider,
        ).run()
        self.assertEqual(report.screened_count, 2)
        for row in report.candidates:
            self.assertEqual(row["token_risk"]["status"], "unavailable")
            self.assertIn("provider_error", row["token_risk"]["unknown_fields"])
            self.assertFalse(row["token_risk"]["order_authorized"])
            self.assertFalse(row["screening"].order_authorized)

    def test_unknown_contract_risk_and_rss_only_never_auto_clear(self):
        report = MemecoinResearchCycle(FakeMarketData(), FakeRSS(),
                                       clock=lambda: 1000).run()
        for row in report.candidates:
            self.assertFalse(row["screening"].eligible_for_paper)
            self.assertFalse(row["screening"].order_authorized)
            self.assertEqual(row["contract_risk_status"], "unknown")
            self.assertIn("contract_risk_unknown", row["screening"].reasons)
            self.assertIn("rss_only_requires_manual_review", row["screening"].reasons)

    def test_missing_quote_volume_is_explicit_and_fails_closed(self):
        report = MemecoinResearchCycle(FakeMarketData(), FakeRSS(),
                                       clock=lambda: 1000).run()
        pepe = next(row for row in report.candidates if row["symbol"] == "PEPE_USDT")
        self.assertEqual(pepe["quote_volume_status"], "unknown")
        self.assertIn("quote_volume_unknown", pepe["screening"].reasons)
        self.assertFalse(pepe["screening"].eligible_for_paper)

    def test_high_impact_news_is_recorded_and_vetoes(self):
        report = MemecoinResearchCycle(
            FakeMarketData(),
            FakeRSS(headline="Major exchange hacked; withdrawals suspended"),
            clock=lambda: 1000).run()
        self.assertEqual(report.news_status, "high")
        for row in report.candidates:
            self.assertIn("high_impact_news_risk", row["screening"].reasons)
            self.assertFalse(row["screening"].eligible_for_paper)

    def test_unavailable_news_fails_closed(self):
        report = MemecoinResearchCycle(FakeMarketData(), FakeRSS(ok=False),
                                       clock=lambda: 1000).run()
        self.assertEqual(report.news_status, "severe")
        for row in report.candidates:
            self.assertFalse(row["screening"].eligible_for_paper)


    def test_report_aggregates_rejection_and_data_quality_statuses(self):
        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()

        expected_reasons = {}
        for candidate in report.candidates:
            for reason in candidate["screening"].reasons:
                expected_reasons[reason] = expected_reasons.get(reason, 0) + 1
        self.assertEqual(report.rejection_reason_counts, expected_reasons)
        self.assertEqual(
            sum(report.market_integrity_status_counts.values()),
            report.screened_count,
        )
        self.assertEqual(
            report.market_integrity_status_counts,
            {"insufficient_recent_trade_data": report.screened_count},
        )
        for timeframe in ("1m", "5m", "1h"):
            counts = report.technical_timeframe_status_counts[timeframe]
            self.assertEqual(sum(counts.values()), report.screened_count)
            self.assertEqual(counts, {"unavailable": report.screened_count})
        self.assertEqual(report.eligible_for_paper_count, 0)
        self.assertFalse(report.order_authorized)

        # The CLI's dataclass-to-JSON path must preserve all aggregate summaries.
        payload = asdict(report)
        self.assertEqual(payload["rejection_reason_counts"], expected_reasons)
        self.assertEqual(
            payload["market_integrity_status_counts"],
            report.market_integrity_status_counts,
        )
        self.assertEqual(
            payload["technical_timeframe_status_counts"],
            report.technical_timeframe_status_counts,
        )
        self.assertEqual(payload["execution_mode"], "paper_only")
        self.assertFalse(payload["order_authorized"])


class LevelSnapshotMarketData:
    """Public-data adapter double with real two-sided levels for feasibility tests."""

    def __init__(self, ask_levels=(("100", "10"), ("101", "20")),
                 bid_levels=(("99", "10"), ("98", "20")), mid_price="99.5"):
        self.ask_levels, self.bid_levels, self.mid_price = (
            ask_levels, bid_levels, mid_price
        )

    def active_symbols(self):
        return ("DOGE_USDT",)

    def candidate_snapshot(self, symbol):
        return {
            "symbol": symbol, "base": "DOGE", "quote": "USDT",
            "observed_at": 995.0, "fetched_at": 1000.0, "ticker_age_seconds": 5.0,
            "spread_bps": Decimal("20"), "quote_volume_24h": Decimal("50000"),
            "bid_depth_quote": Decimal("10000"), "ask_depth_quote": Decimal("12000"),
            "best_bid": Decimal("99"), "best_ask": Decimal("100"),
            "mid_price": Decimal(self.mid_price),
            "bid_levels": tuple(self.bid_levels),
            "ask_levels": tuple(self.ask_levels),
            "recent_trades": (), "candles_by_timeframe": {}, "depth_levels": 10,
            "execution_mode": "paper_only", "order_authorized": False,
        }


def _clear_contract_provider(snapshot):
    return {
        "risk_status": "clear", "bitpin_currency_code": snapshot["base"],
        "network_code": "dogecoin", "network_name": "Dogecoin", "chain_id": "1",
        "contract_address": "0xabcdef1234567890",
        "official_source_url": "https://example.org/official",
        "explorer_verification_url": "https://example.org/explorer",
        "bitpin_network_source_url": "https://example.org/bitpin-network",
        "source_type": "bitpin_official_network_mapping",
        "bitpin_network_confirmed": True, "explorer_verified": True,
        "evidence_timestamp": 995,
    }


def _clean_token_provider(snapshot):
    return {
        "token_code": snapshot["base"], "source_verified": True,
        "source_url": "https://example.org/token-evidence",
        "evidence_timestamp": 995, "mint_authority": False,
        "freeze_authority": False, "blacklist_control": False,
        "pause_control": False, "upgradeable": False, "owner_control": False,
        "top_holder_pct": 1, "top10_holder_pct": 10,
    }


def _eligible_baseline_report(market_data, **kwargs):
    """Run a cycle whose screening gate is genuinely paper-eligible.

    RSS headline coverage is `unknown` by design and can never clear a candidate
    (audit G4), so only that single news veto is neutralised to reach an eligible
    baseline. Every other gate — including contract and token verification — stays real.
    """
    with mock.patch.object(
        research_module, "apply_rss_only_news_risk",
        lambda screening, news_risk: screening,
    ):
        return MemecoinResearchCycle(
            market_data, FakeRSS(), clock=lambda: 1000,
            contract_risk_provider=_clear_contract_provider,
            contract_evidence_verifier=lambda evidence, snapshot: True,
            token_risk_provider=_clean_token_provider,
            token_risk_verifier=lambda item: True,
            **kwargs
        ).run()


class ExecutionFeasibilityIntegrationTests(unittest.TestCase):
    def test_notional_is_not_simulated_when_unset(self):
        report = MemecoinResearchCycle(
            LevelSnapshotMarketData(), FakeRSS(), clock=lambda: 1000
        ).run()
        for row in report.candidates:
            result = row["execution_feasibility"]
            self.assertEqual(result["status"], "not_simulated")
            self.assertIsNone(result["target_notional_quote"])
            self.assertEqual(result["execution_mode"], "paper_only")
            self.assertFalse(result["order_authorized"])

    def test_notional_produces_descriptive_round_trip_cost(self):
        report = MemecoinResearchCycle(
            LevelSnapshotMarketData(), FakeRSS(), clock=lambda: 1000,
            execution_notional_quote="50",
        ).run()
        row = report.candidates[0]
        result = row["execution_feasibility"]
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["target_notional_quote"], Decimal("50"))
        self.assertEqual(result["spent_quote"], Decimal("50"))
        self.assertGreater(result["total_round_trip_cost_bps"], 0)
        self.assertIsNotNone(result["entry_vwap"])
        self.assertIsNotNone(result["exit_vwap"])
        payload = research_cli.json.dumps(
            asdict(report), ensure_ascii=False, default=str
        )
        decoded = research_cli.json.loads(payload)
        self.assertEqual(decoded["candidates"][0]["execution_feasibility"]["status"], "ok")
        self.assertFalse(decoded["candidates"][0]["execution_feasibility"]["order_authorized"])

    def test_notional_and_depth_never_change_paper_eligibility(self):
        baseline = _eligible_baseline_report(LevelSnapshotMarketData())
        baseline_row = baseline.candidates[0]
        self.assertTrue(baseline_row["screening"].eligible_for_paper)
        baseline_screen = baseline_row["screening"]

        variants = {
            "small_notional": (LevelSnapshotMarketData(), "10"),
            "target_notional": (LevelSnapshotMarketData(), "50"),
            "depth_limited": (LevelSnapshotMarketData(), "100000"),
            "thin_entry_book": (
                LevelSnapshotMarketData(ask_levels=(("100", "0.25"),)), "50"
            ),
            "thin_exit_book": (
                LevelSnapshotMarketData(bid_levels=(("99", "0.25"),)), "50"
            ),
        }
        statuses = set()
        for label, (market_data, notional) in variants.items():
            with self.subTest(label=label):
                report = _eligible_baseline_report(
                    market_data, execution_notional_quote=notional
                )
                row = report.candidates[0]
                statuses.add(row["execution_feasibility"]["status"])
                self.assertEqual(row["screening"], baseline_screen)
                self.assertIs(row["screening"].eligible_for_paper, True)
                self.assertIs(row["screening"].order_authorized, False)
                self.assertEqual(report.eligible_for_paper_count, 1)
                self.assertFalse(report.order_authorized)
                self.assertEqual(report.paper_candidate_shortlist,
                                 baseline.paper_candidate_shortlist)
        # The sweep must actually reach different feasibility outcomes, otherwise
        # the invariance claim above would be vacuous.
        self.assertIn("ok", statuses)
        self.assertIn("insufficient_depth", statuses)

    def test_malformed_snapshot_levels_fail_closed_without_touching_eligibility(self):
        baseline = _eligible_baseline_report(LevelSnapshotMarketData())
        report = _eligible_baseline_report(
            LevelSnapshotMarketData(ask_levels=(("100",),)),
            execution_notional_quote="50",
        )
        result = report.candidates[0]["execution_feasibility"]
        self.assertEqual(result["status"], "invalid_book")
        self.assertIsNone(result["total_round_trip_cost_bps"])
        self.assertEqual(report.candidates[0]["screening"],
                         baseline.candidates[0]["screening"])

    def test_missing_levels_in_a_minimal_snapshot_fail_closed(self):
        report = MemecoinResearchCycle(
            FakeMarketData(), FakeRSS(), clock=lambda: 1000,
            execution_notional_quote="25",
        ).run()
        for row in report.candidates:
            self.assertEqual(row["execution_feasibility"]["status"], "invalid_book")
            self.assertFalse(row["screening"].order_authorized)

    def test_execution_notional_configuration_accepts_only_str_or_decimal(self):
        for value in (50.0, 50, True, "0", "-1", "NaN", "inf", ""):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    MemecoinResearchCycle(
                        LevelSnapshotMarketData(), FakeRSS(), clock=lambda: 1000,
                        execution_notional_quote=value,
                    )
        for value, expected in (("50", Decimal("50")), (Decimal("2.5"), Decimal("2.5"))):
            with self.subTest(value=value):
                cycle = MemecoinResearchCycle(
                    LevelSnapshotMarketData(), FakeRSS(), clock=lambda: 1000,
                    execution_notional_quote=value,
                )
                self.assertEqual(cycle.execution_notional_quote, expected)


if __name__ == "__main__":
    unittest.main()
