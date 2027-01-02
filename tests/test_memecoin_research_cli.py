import os
import sys
import unittest
from decimal import Decimal
from unittest import mock
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.memecoin_research import (build_report, _PublicMarketClient, MEMECOIN_BASES,
                                      rank_active_memecoin_symbols, _trade_timestamp,
                                      _install_bitpin_sdk_iso_timestamp_compat,
                                      collect_public_rest_poll, main)


class PublicOnlyClient:
    def __init__(self):
        self.calls = []
    def markets(self):
        self.calls.append("markets")
        return [{"symbol": "DOGE_USDT", "tradable": True},
                {"symbol": "BTC_IRT", "tradable": True}]
    def tickers(self):
        self.calls.append("tickers")
        return [{"symbol": "DOGE_USDT", "quote_volume_24h": "250000"}]
    def orderbook(self, symbol):
        self.calls.append(("orderbook", symbol))
        return {"bids": [["0.1", "1000"]], "asks": [["0.101", "1000"]]}
    def matches(self, symbol):
        self.calls.append(("matches", symbol))
        return []


class QuietRSS:
    def research(self, now=None):
        from types import SimpleNamespace
        return SimpleNamespace(
            ok=True, degraded=True, status="headlines_only", mode="rss_only",
            fetched_at=now,
            items=({"headline": "Markets trade steadily", "published_at": now - 1},)
        )


class MemecoinResearchCLITests(unittest.TestCase):
    def test_scheduled_research_workflow_scans_full_100_market_window(self):
        workflow_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            ".github", "workflows", "memecoin-research-manual.yml",
        )
        with open(workflow_path, encoding="utf-8") as handle:
            workflow = handle.read()
        self.assertIn("--max-symbols 100", workflow)
        self.assertIn("timeout-minutes: 15", workflow)
        self.assertIn("group: bitpin-public-market-research", workflow)

    def test_public_facade_exposes_no_order_or_account_methods(self):
        class Underlying:
            has_credentials = False
            def markets(self): return []
            def tickers(self): return []
            def orderbook(self, symbol): return {}
            def matches(self, symbol): return []
            def place_order(self, *args, **kwargs):
                raise AssertionError("order method must not be exposed")

        facade = _PublicMarketClient(Underlying())
        self.assertEqual(facade.markets(), [])
        self.assertEqual(facade.tickers(), [])
        self.assertFalse(hasattr(facade, "place_order"))
        self.assertFalse(hasattr(facade, "wallets"))
        self.assertFalse(hasattr(facade, "authenticate"))

    def test_public_facade_rejects_credentialed_client(self):
        class Credentialed:
            has_credentials = True
        with self.assertRaises(ValueError):
            _PublicMarketClient(Credentialed())

    def test_explicit_all_market_scan_includes_multiple_quote_assets(self):
        report = build_report(
            PublicOnlyClient(), QuietRSS(), now=1000,
            quote_assets=("IRT", "USDT"), max_symbols=100, candidate_bases=None,
        )
        self.assertEqual(report.scanned_symbols, ("BTC_IRT", "DOGE_USDT"))
        self.assertFalse(report.order_authorized)

    def test_build_report_uses_public_market_methods_only_and_never_authorizes_orders(self):
        client = PublicOnlyClient()
        report = build_report(client, QuietRSS(), now=1000)
        self.assertEqual(report.scanned_symbols, ("DOGE_USDT",))
        self.assertEqual(report.execution_mode, "paper_only")
        self.assertFalse(report.order_authorized)
        self.assertTrue(all(call in ("markets", "tickers") or
                            call[0] in ("orderbook", "matches")
                            for call in client.calls))

    def test_active_symbol_ranking_prioritizes_fresh_public_trade_activity(self):
        class ActivityClient(PublicOnlyClient):
            def markets(self):
                return [
                    {"symbol": symbol, "tradable": True}
                    for symbol in ("DOGE_USDT", "SHIB_USDT", "PEPE_USDT", "BONK_USDT")
                ]

            def matches(self, symbol):
                rows = {
                    "DOGE_USDT": [
                        {"time": 9998}, {"time": 9997},
                    ],
                    "SHIB_USDT": [{"time": 9999}],
                    "PEPE_USDT": [{"time": 1000}],
                    "BONK_USDT": [{"time": 9999}, {"time": 9998}, {"time": 9997}],
                }
                return rows.get(symbol, [])

        diagnostics = []
        ranked = rank_active_memecoin_symbols(
            ActivityClient(), now=10000, max_symbols=4,
            candidate_bases=("DOGE", "SHIB", "PEPE", "BONK", "FLOKI"),
            diagnostics_out=diagnostics,
        )
        self.assertEqual(
            ranked, ("BONK_USDT", "DOGE_USDT", "SHIB_USDT", "PEPE_USDT")
        )
        self.assertEqual(len(diagnostics), 5)
        by_symbol = {row["symbol"]: row for row in diagnostics}
        self.assertEqual(by_symbol["BONK_USDT"]["fresh_trades_15m"], 3)
        self.assertEqual(by_symbol["DOGE_USDT"]["valid_timestamps"], 2)
        self.assertEqual(by_symbol["PEPE_USDT"]["fresh_trades_15m"], 0)
        self.assertEqual(by_symbol["FLOKI_USDT"]["request_status"], "not_listed")
        self.assertEqual(by_symbol["SHIB_USDT"]["request_status"], "ok")

    def test_generic_market_ranking_includes_non_meme_assets(self):
        class GenericActivityClient(PublicOnlyClient):
            def markets(self):
                return [
                    {"symbol": "BTC_IRT", "tradable": True},
                    {"symbol": "DOGE_USDT", "tradable": True},
                    {"symbol": "ETH_USDT", "tradable": True},
                ]
            def matches(self, symbol):
                rows = {
                    "BTC_IRT": [{"time": 9999}, {"time": 9998}],
                    "DOGE_USDT": [{"time": 9999}],
                    "ETH_USDT": [],
                }
                return rows.get(symbol, [])

        diagnostics = []
        ranked = rank_active_memecoin_symbols(
            GenericActivityClient(), quote_assets=("IRT", "USDT"),
            now=10000, max_symbols=3, candidate_bases=None,
            diagnostics_out=diagnostics,
        )
        self.assertEqual(ranked, ("BTC_IRT", "DOGE_USDT", "ETH_USDT"))
        self.assertEqual(len(diagnostics), 3)
        self.assertEqual(
            {row["symbol"] for row in diagnostics},
            {"BTC_IRT", "DOGE_USDT", "ETH_USDT"},
        )

    def test_generic_market_sampling_rotates_across_large_catalogue(self):
        class LargeCatalogueClient(PublicOnlyClient):
            def markets(self):
                return [
                    {"symbol": f"COIN{i:02d}_USDT", "tradable": True}
                    for i in range(24)
                ]
            def matches(self, symbol):
                return [{"time": 9999}]

        first = rank_active_memecoin_symbols(
            LargeCatalogueClient(), now=900, max_symbols=6,
            candidate_bases=None,
        )
        next_window = rank_active_memecoin_symbols(
            LargeCatalogueClient(), now=1800, max_symbols=6,
            candidate_bases=None,
        )
        self.assertEqual(len(first), 6)
        self.assertEqual(len(next_window), 6)
        self.assertTrue(set(first).isdisjoint(set(next_window)))

    def test_public_trade_ranking_caps_rows_and_reports_truncation(self):
        class OversizedActivityClient(PublicOnlyClient):
            def markets(self):
                return [{"symbol": "DOGE_USDT", "tradable": True}]
            def matches(self, symbol):
                return [{"id": str(i), "time": 9999} for i in range(750)]

        diagnostics = []
        rank_active_memecoin_symbols(
            OversizedActivityClient(), now=10000, max_symbols=1,
            candidate_bases=("DOGE",), diagnostics_out=diagnostics,
        )
        row = diagnostics[0]
        self.assertEqual(row["rows_returned"], 750)
        self.assertEqual(row["rows_sampled"], 500)
        self.assertTrue(row["rows_truncated"])
        self.assertEqual(row["valid_timestamps"], 500)

    def test_public_trade_ranking_rejects_invalid_clock_and_limits(self):
        client = PublicOnlyClient()
        for now in (True, 0, -1, float("nan"), float("inf"), "bad"):
            with self.subTest(now=now):
                with self.assertRaises(ValueError):
                    rank_active_memecoin_symbols(client, now=now)
        for limit in (True, 0, -1, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    rank_active_memecoin_symbols(client, max_symbols=limit)

    def test_public_trade_ranking_marks_malformed_matches_response(self):
        class MalformedActivityClient(PublicOnlyClient):
            def markets(self):
                return [{"symbol": "DOGE_USDT", "tradable": True}]
            def matches(self, symbol):
                return {"results": "not-a-row-list"}

        diagnostics = []
        ranked = rank_active_memecoin_symbols(
            MalformedActivityClient(), now=10000, max_symbols=1,
            candidate_bases=("DOGE",), diagnostics_out=diagnostics,
        )
        self.assertEqual(ranked, ("DOGE_USDT",))
        self.assertEqual(diagnostics[0]["request_status"], "invalid_response")
        self.assertEqual(diagnostics[0]["rows_returned"], 0)
    def test_trade_timestamp_accepts_epoch_milliseconds_and_iso8601(self):
        self.assertEqual(_trade_timestamp({"time": 1700000000000}), 1700000000.0)
        self.assertEqual(_trade_timestamp({"time": Decimal("1798145942.024")}), 1798145942.024)
        self.assertEqual(_trade_timestamp({"time": Decimal("1798145942000")}), 1798145942.0)
        self.assertIsNone(_trade_timestamp({"time": Decimal("NaN")}))
        self.assertIsNone(_trade_timestamp({"time": Decimal("Infinity")}))
        self.assertEqual(
            _trade_timestamp({"timestamp": "2026-12-24T20:37:39.000Z"}),
            1798144659.0,
        )
        self.assertIsNone(_trade_timestamp({"time": "not-a-time"}))
        self.assertEqual(_trade_timestamp({"time": "1798144659000"}), 1798144659.0)
        self.assertEqual(_trade_timestamp({"time": "1798144659"}), 1798144659.0)
        self.assertEqual(_trade_timestamp({"time": "", "timestamp": "1798144659"}), 1798144659.0)
        self.assertEqual(_trade_timestamp({"ts": "1798144659"}), 1798144659.0)
        self.assertEqual(_trade_timestamp({"created_at": "2026-12-24T20:37:39.000Z"}), 1798144659.0)
        self.assertIsNone(_trade_timestamp({"time": True}))

    def test_sdk_websocket_timestamp_compat_accepts_iso_and_restores_parsers(self):
        def numeric_seconds(value):
            if isinstance(value, str) and "T" in value:
                raise ValueError("not a number")
            return int(float(value) * 1000)

        def numeric_ms(value):
            if isinstance(value, str) and "T" in value:
                raise ValueError("not a number")
            return int(float(value))

        core = SimpleNamespace(
            seconds_to_ms=numeric_seconds,
            iso_to_ms=lambda value: 1798144659000,
        )
        websocket = SimpleNamespace(_ms=numeric_ms)
        restore = _install_bitpin_sdk_iso_timestamp_compat(core, websocket)
        try:
            iso = "2026-12-24T20:37:39.000Z"
            self.assertEqual(core.seconds_to_ms(iso), 1798144659000)
            self.assertEqual(websocket._ms(iso), 1798144659000)
            self.assertEqual(core.seconds_to_ms("1798144659"), 1798144659000)
            self.assertEqual(websocket._ms("1798144659000"), 1798144659000)
        finally:
            restore()
        self.assertIs(core.seconds_to_ms, numeric_seconds)
        self.assertIs(websocket._ms, numeric_ms)

    def test_public_rest_poll_is_bounded_and_deduplicates_trade_ids(self):
        class PollClient(PublicOnlyClient):
            def matches(self, symbol):
                self.calls.append(("matches", symbol))
                return [{"id": f"m{len([x for x in self.calls if isinstance(x, tuple) and x[0] == 'matches'])}",
                         "time": 9999}]

        client = PollClient()
        sleeps = []
        provider = collect_public_rest_poll(
            client, ("DOGE_USDT", "PEPE_USDT"), rounds=3, interval=5,
            sleep=lambda seconds: sleeps.append(seconds),
        )
        self.assertEqual(provider.selected_symbol, "DOGE_USDT")
        self.assertEqual(provider.diagnostics["rounds_attempted"], 3)
        self.assertEqual(provider.diagnostics["rounds_ok"], 3)
        self.assertEqual(provider.diagnostics["unique_trade_count"], 3)
        self.assertFalse(provider.diagnostics["historical_backfill_supported"])
        self.assertEqual(provider.diagnostics["unique_trade_counts_by_round"], [1, 2, 3])
        self.assertEqual(provider.diagnostics["new_unique_trades_by_round"], [1, 1, 1])
        self.assertEqual(sleeps, [5.0, 5.0])
        self.assertEqual(provider("DOGE_USDT"), (
            {"id": "m1", "time": 9999},
            {"id": "m2", "time": 9999},
            {"id": "m3", "time": 9999},
        ))
        self.assertEqual(provider("PEPE_USDT"), ())

    def test_public_rest_poll_caps_oversized_responses_each_round(self):
        class OversizedPollClient(PublicOnlyClient):
            def matches(self, symbol):
                return [{"id": str(i), "time": 9999} for i in range(750)]

        provider = collect_public_rest_poll(
            OversizedPollClient(), ("DOGE_USDT",), rounds=3, interval=1,
            sleep=lambda seconds: None,
        )
        self.assertEqual(provider.diagnostics["raw_row_counts"], [750, 750, 750])
        self.assertEqual(provider.diagnostics["truncated_rounds"], [True, True, True])
        self.assertEqual(provider.diagnostics["unique_trade_count"], 500)
        self.assertEqual(len(provider("DOGE_USDT")), 500)

    def test_public_rest_poll_marks_malformed_response(self):
        class InvalidPollClient(PublicOnlyClient):
            def matches(self, symbol):
                return {"results": "not-a-row-list"}

        provider = collect_public_rest_poll(
            InvalidPollClient(), ("DOGE_USDT",), rounds=1, interval=1,
            sleep=lambda seconds: None,
        )
        self.assertEqual(provider.diagnostics["round_statuses"], ["invalid_response"])
        self.assertEqual(provider.diagnostics["rounds_ok"], 0)
        self.assertEqual(provider("DOGE_USDT"), ())
    def test_default_candidate_universe_is_curated_meme_assets(self):
        self.assertIn("DOGE", MEMECOIN_BASES)
        self.assertIn("PEPE", MEMECOIN_BASES)
        self.assertNotIn("BTC", MEMECOIN_BASES)

    def test_unknown_contract_risk_stays_blocked_in_read_only_report(self):
        report = build_report(PublicOnlyClient(), QuietRSS(), now=1000)
        row = report.candidates[0]
        self.assertEqual(row["contract_risk_status"], "unknown")
        self.assertFalse(row["screening"].eligible_for_paper)
        self.assertFalse(row["screening"].order_authorized)


    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("scripts.memecoin_research.print")
    @mock.patch("scripts.memecoin_research.asdict", return_value={"status": "completed_with_candidates"})
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.collect_public_rest_poll")
    @mock.patch("scripts.memecoin_research.collect_public_trade_stream")
    @mock.patch("scripts.memecoin_research.RSSOnlyResearcher")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_defaults_to_all_markets_in_irt_and_usdt(self, client_factory, rss_factory,
            stream_factory, poll_factory, report_factory, _asdict, _print):
        stream_factory.return_value = SimpleNamespace(
            selected_symbols=("DOGE_USDT", "DOGE_IRT", "BTC_IRT"),
            selection_diagnostics=(),
        )
        poll_factory.return_value = SimpleNamespace(diagnostics={})
        report_factory.return_value = SimpleNamespace(status="completed_with_candidates")
        self.assertEqual(main([]), 0)
        kwargs = report_factory.call_args.kwargs
        self.assertEqual(kwargs["quote_assets"], ("IRT", "USDT"))
        self.assertEqual(kwargs["max_symbols"], 100)
        self.assertIsNone(kwargs["candidate_bases"])
        selection = _asdict.return_value["collection_selection"]
        self.assertEqual(
            selection["selected_symbols"], ["DOGE_USDT", "DOGE_IRT", "BTC_IRT"]
        )
        self.assertEqual(selection["selected_base_assets"], ["DOGE", "BTC"])

    @mock.patch.dict(os.environ, {"KIMI_HTTPS_PROXY": "http://127.0.0.1:8080"})
    @mock.patch("scripts.memecoin_research.print")
    @mock.patch("scripts.memecoin_research.asdict", return_value={"status": "completed_with_candidates"})
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.collect_public_rest_poll")
    @mock.patch("scripts.memecoin_research.collect_public_trade_stream")
    @mock.patch("scripts.memecoin_research.RSSOnlyResearcher")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_wires_strict_rss_proxy_to_actual_researcher(
            self, client_factory, rss_factory, stream_factory, poll_factory,
            report_factory, _asdict, _print):
        stream_factory.return_value = SimpleNamespace(
            selected_symbols=("DOGE_USDT",), selection_diagnostics=()
        )
        poll_factory.return_value = SimpleNamespace(diagnostics={})
        report_factory.return_value = SimpleNamespace(status="completed_with_candidates")
        self.assertEqual(main(["--require-rss-proxy"]), 0)
        rss_factory.assert_called_once_with(
            proxy="http://127.0.0.1:8080", require_proxy=True
        )

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("scripts.memecoin_research.print")
    @mock.patch("scripts.memecoin_research.asdict", return_value={"status": "completed_with_candidates"})
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.collect_public_rest_poll")
    @mock.patch("scripts.memecoin_research.collect_public_trade_stream")
    @mock.patch("scripts.memecoin_research.RSSOnlyResearcher")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_strict_rss_proxy_without_environment_proxy_fails_closed(
            self, client_factory, rss_factory, stream_factory, poll_factory,
            report_factory, _asdict, _print):
        stream_factory.return_value = SimpleNamespace(
            selected_symbols=("DOGE_USDT",), selection_diagnostics=()
        )
        poll_factory.return_value = SimpleNamespace(diagnostics={})
        report_factory.return_value = SimpleNamespace(status="completed_with_candidates")
        self.assertEqual(main(["--require-rss-proxy"]), 0)
        rss_factory.assert_called_once_with(proxy=None, require_proxy=True)


    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("scripts.memecoin_research.print")
    @mock.patch("scripts.memecoin_research.asdict", return_value={})
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.collect_public_rest_poll")
    @mock.patch("scripts.memecoin_research.collect_public_trade_stream")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_strict_proxy_without_env_uses_real_rss_researcher_and_fails_closed(
            self, client_factory, stream_factory, poll_factory, report_factory,
            _asdict, _print):
        from bitpin.news_feeds import FEED_TABLE

        stream_factory.return_value = SimpleNamespace(
            selected_symbols=("DOGE_USDT",), selection_diagnostics=()
        )
        poll_factory.return_value = SimpleNamespace(diagnostics={})
        observed = {}

        def build_report_with_real_rss(client, researcher, **kwargs):
            observed["news_result"] = researcher.research()
            return SimpleNamespace(status="completed_with_candidates")

        report_factory.side_effect = build_report_with_real_rss
        self.assertEqual(main(["--require-rss-proxy"]), 0)
        result = observed["news_result"]
        self.assertFalse(result.ok)
        self.assertEqual(result.status, "unavailable")
        self.assertEqual(result.feeds["failed_count"], len(FEED_TABLE))
        self.assertEqual(result.items, ())


    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("scripts.memecoin_research.print")
    @mock.patch("scripts.memecoin_research.asdict")
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.collect_public_rest_poll")
    @mock.patch("scripts.memecoin_research.collect_public_trade_stream")
    @mock.patch("scripts.memecoin_research.RSSOnlyResearcher")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_text_format_reports_quote_coverage_without_conflating_successes(
            self, client_factory, rss_factory, stream_factory, poll_factory,
            report_factory, asdict_mock, print_mock):
        stream_factory.return_value = SimpleNamespace(
            selected_symbols=("BTC_IRT",), selection_diagnostics=()
        )
        poll_factory.return_value = SimpleNamespace(diagnostics={})
        report_factory.return_value = SimpleNamespace(status="completed_with_candidates")
        asdict_mock.return_value = {
            "status": "completed_with_candidates",
            "execution_mode": "paper_only",
            "order_authorized": False,
            "eligible_for_paper_count": 0,
            "research_priority_summary": {"top_ranked_symbols": ["BTC_IRT"]},
            "quote_scan_coverage": {
                "IRT": {
                    "catalogue_symbol_count": 10,
                    "scanned_symbol_count": 4,
                    "unscanned_symbol_count": 6,
                    "scan_coverage_pct": 40.0,
                    "snapshot_success_count": 3,
                    "snapshot_fetch_error_count": 1,
                }
            },
        }
        self.assertEqual(main(["--format", "text"]), 0)
        rendered = print_mock.call_args.args[0]
        self.assertIn("selected 4/10 (40.00%)", rendered)
        self.assertIn("snapshots succeeded 3; fetch errors 1; not selected 6", rendered)
        self.assertIn("orders authorized: False", rendered)
        self.assertIn("BTC_IRT", rendered)


class ExecutionNotionalOptionTests(unittest.TestCase):
    """N10: the cost-floor input is explicit, validated, and cannot authorize orders."""

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_rejects_an_unusable_notional_before_any_market_call(
            self, client_factory, report_factory):
        for value in ("0", "-5", "nan", "inf", "Infinity", "abc", "", "1e999",
                      "0.0", "  ", "1,5"):
            with self.subTest(value=value):
                with self.assertRaises(SystemExit) as raised:
                    main(["--execution-notional", value])
                self.assertEqual(raised.exception.code, 2)
        client_factory.assert_not_called()
        report_factory.assert_not_called()

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("scripts.memecoin_research.print")
    @mock.patch("scripts.memecoin_research.asdict", return_value={"status": "completed_with_candidates"})
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.collect_public_rest_poll")
    @mock.patch("scripts.memecoin_research.collect_public_trade_stream")
    @mock.patch("scripts.memecoin_research.RSSOnlyResearcher")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_passes_a_decimal_notional_to_the_report_builder(
            self, client_factory, rss_factory, stream_factory, poll_factory,
            report_factory, asdict_mock, _print):
        stream_factory.return_value = SimpleNamespace(
            selected_symbols=("DOGE_USDT",), selection_diagnostics=()
        )
        poll_factory.return_value = SimpleNamespace(diagnostics={})
        report_factory.return_value = SimpleNamespace(status="completed_with_candidates")
        self.assertEqual(main(["--execution-notional", "250000.5"]), 0)
        self.assertEqual(
            report_factory.call_args.kwargs["execution_notional_quote"],
            Decimal("250000.5"),
        )
        config = asdict_mock.return_value["execution_feasibility_config"]
        self.assertEqual(config["execution_notional_quote"], "250000.5")
        self.assertEqual(config["execution_mode"], "paper_only")
        self.assertIs(config["order_authorized"], False)

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("scripts.memecoin_research.print")
    @mock.patch("scripts.memecoin_research.asdict", return_value={"status": "completed_with_candidates"})
    @mock.patch("scripts.memecoin_research.build_report")
    @mock.patch("scripts.memecoin_research.collect_public_rest_poll")
    @mock.patch("scripts.memecoin_research.collect_public_trade_stream")
    @mock.patch("scripts.memecoin_research.RSSOnlyResearcher")
    @mock.patch("scripts.memecoin_research.create_public_market_client")
    def test_cli_without_the_option_records_no_notional(
            self, client_factory, rss_factory, stream_factory, poll_factory,
            report_factory, asdict_mock, _print):
        stream_factory.return_value = SimpleNamespace(
            selected_symbols=("DOGE_USDT",), selection_diagnostics=()
        )
        poll_factory.return_value = SimpleNamespace(diagnostics={})
        report_factory.return_value = SimpleNamespace(status="completed_with_candidates")
        self.assertEqual(main([]), 0)
        self.assertIsNone(
            report_factory.call_args.kwargs["execution_notional_quote"]
        )
        self.assertIsNone(
            asdict_mock.return_value["execution_feasibility_config"][
                "execution_notional_quote"
            ]
        )

    def test_build_report_with_a_notional_records_a_cost_floor_and_no_authorization(self):
        report = build_report(PublicOnlyClient(), QuietRSS(), now=1000,
                              execution_notional_quote="150")
        row = report.candidates[0]
        self.assertEqual(report.execution_notional_quote, "150")
        self.assertNotEqual(row["execution_feasibility"]["status"], "not_simulated")
        self.assertEqual(
            report.execution_feasibility_status_counts,
            {row["execution_feasibility"]["status"]: 1},
        )
        self.assertEqual(row["execution_feasibility"]["target_notional_quote"],
                         Decimal("150"))
        self.assertIs(row["execution_feasibility"]["order_authorized"], False)
        self.assertEqual(report.execution_mode, "paper_only")
        self.assertIs(report.order_authorized, False)
        self.assertEqual(report.eligible_for_paper_count, 0)

    def test_report_without_a_notional_stays_explicitly_not_simulated(self):
        report = build_report(PublicOnlyClient(), QuietRSS(), now=1000)
        self.assertIsNone(report.execution_notional_quote)
        self.assertEqual(report.candidates[0]["execution_feasibility"]["status"],
                         "not_simulated")
        self.assertEqual(report.execution_feasibility_status_counts,
                         {"not_simulated": 1})

    def test_notional_and_depth_cannot_change_eligibility_or_the_shortlist(self):
        class DeepBookClient(PublicOnlyClient):
            def orderbook(self, symbol):
                self.calls.append(("orderbook", symbol))
                return {
                    "bids": [["0.100", "1000"], ["0.099", "1000"], ["0.098", "1000"]],
                    "asks": [["0.101", "1000"], ["0.102", "1000"], ["0.103", "1000"]],
                }

        reports = [
            build_report(DeepBookClient(), QuietRSS(), now=1000),
            build_report(DeepBookClient(), QuietRSS(), now=1000,
                         execution_notional_quote="150"),
            build_report(DeepBookClient(), QuietRSS(), now=1000,
                         execution_notional_quote="250000", depth_levels=1),
        ]
        baseline = reports[0]
        simulated = reports[1].candidates[0]["execution_feasibility"]
        self.assertEqual(simulated["status"], "ok")
        self.assertLess(simulated["net_quote"], 0)
        for report in reports:
            self.assertEqual(report.eligible_for_paper_count,
                             baseline.eligible_for_paper_count)
            self.assertEqual(report.rejected_count, baseline.rejected_count)
            self.assertEqual(report.paper_candidate_shortlist,
                             baseline.paper_candidate_shortlist)
            self.assertIs(report.order_authorized, False)
            for row, base_row in zip(report.candidates, baseline.candidates):
                self.assertEqual(row["screening"].reasons, base_row["screening"].reasons)
                self.assertEqual(row["screening"].eligible_for_paper,
                                 base_row["screening"].eligible_for_paper)
                self.assertEqual(row["research_priority_rank"],
                                 base_row["research_priority_rank"])

    def test_cycle_rejects_a_float_or_unusable_notional(self):
        from bitpin.memecoin_research import MemecoinResearchCycle
        from bitpin.memecoin_market_data import BitpinReadOnlyMarketData
        market_data = BitpinReadOnlyMarketData(PublicOnlyClient())
        for value in (150.0, 0, -1, "0", "nan", "", True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    MemecoinResearchCycle(market_data, QuietRSS(),
                                          execution_notional_quote=value)

    def test_text_summary_reports_the_cost_floor_without_a_profit_claim(self):
        from scripts.memecoin_research import _render_human_summary
        rendered = _render_human_summary({
            "status": "completed_with_candidates",
            "execution_notional_quote": "150",
            "execution_feasibility_status_counts": {"ok": 2, "not_simulated": 1},
            "research_priority_summary": {"top_ranked_symbols": ["DOGE_USDT"]},
        })
        self.assertIn("not a return forecast", rendered)
        self.assertIn("notional=150", rendered)
        self.assertIn("ok=2", rendered)
        self.assertIn("not_simulated=1", rendered)

if __name__ == "__main__":
    unittest.main()
