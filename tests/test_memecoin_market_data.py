import unittest
from decimal import Decimal

from bitpin.memecoin_market_data import BitpinReadOnlyMarketData, MarketDataUnavailable


class FakePublicClient:
    def __init__(self):
        self.calls = []
        self.market_rows = [
            {"symbol": "DOGE_USDT", "tradable": True, "suspended": False},
            {"symbol": "SCAM_USDT", "tradable": False, "suspended": False},
            {"symbol": "PEPE_IRT", "active": True, "suspended": False},
        ]
        self.ticker_rows = [
            {"symbol": "DOGE_USDT", "quote_volume_24h": "125000", "timestamp": 1790000000000},
            {"symbol": "PEPE_IRT", "volume": "999999"},
        ]
        self.books = {
            "DOGE_USDT": {"bids": [["0.100", "1000"], ["0.099", "2000"]],
                          "asks": [["0.101", "1500"], ["0.102", "2500"]]},
            "PEPE_IRT": {"bids": [["10", "100"]], "asks": [["11", "100"]]},
        }

    def markets(self):
        self.calls.append("markets")
        return self.market_rows

    def tickers(self):
        self.calls.append("tickers")
        return self.ticker_rows

    def orderbook(self, symbol):
        self.calls.append(("orderbook", symbol))
        return self.books[symbol]


class ReadOnlyMarketDataTests(unittest.TestCase):
    def test_active_symbols_use_only_active_tradable_bitpin_markets(self):
        client = FakePublicClient()
        adapter = BitpinReadOnlyMarketData(client, clock=lambda: 1790000000)
        self.assertEqual(adapter.active_symbols(), ("DOGE_USDT", "PEPE_IRT"))
        self.assertEqual(client.calls, ["markets"])

    def test_snapshot_collects_six_bounded_candle_timeframes(self):
        class CandleClient(FakePublicClient):
            def candles(self, symbol, timeframe="1h", limit=120):
                self.calls.append(("candles", symbol, timeframe, limit))
                return [{"ts": 1789999940, "open": "1", "high": "2",
                         "low": "0.5", "close": "1.5", "volume": "10"}]

        client = CandleClient()
        row = BitpinReadOnlyMarketData(
            client, clock=lambda: 1790000000
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(set(row["candles_by_timeframe"]), {"1m", "5m", "15m", "1h", "4h", "1d"})
        self.assertEqual(row["candle_fetch_status"], {
            "1m": "available", "5m": "available", "15m": "available", "1h": "available",
            "4h": "available", "1d": "available"
        })
        calls = [call for call in client.calls if isinstance(call, tuple) and call[0] == "candles"]
        self.assertEqual(calls, [
            ("candles", "DOGE_USDT", "1m", 120),
            ("candles", "DOGE_USDT", "5m", 120),
            ("candles", "DOGE_USDT", "15m", 120),
            ("candles", "DOGE_USDT", "1h", 120),
            ("candles", "DOGE_USDT", "4h", 120),
            ("candles", "DOGE_USDT", "1d", 120),
        ])

    def test_snapshot_normalizes_book_volume_and_source_timestamp(self):
        client = FakePublicClient()
        adapter = BitpinReadOnlyMarketData(client, clock=lambda: 1790000000, depth_levels=2)
        row = adapter.candidate_snapshot("doge_usdt")
        self.assertAlmostEqual(float(row["spread_bps"]), 99.50248756218905)
        self.assertEqual(row["quote_volume_24h"], Decimal("125000"))
        self.assertEqual(row["bid_depth_quote"], Decimal("298.000"))
        self.assertEqual(row["ask_depth_quote"], Decimal("406.500"))
        self.assertEqual(row["observed_at"], 1790000000.0)
        self.assertEqual(row["timestamp_kind"], "local_fetch_time")
        self.assertEqual(row["ticker_observed_at"], 1790000000.0)
        self.assertEqual(row["ticker_age_seconds"], 0.0)
        self.assertEqual(row["source"], "bitpin_public_rest")
        self.assertFalse(row["order_authorized"])
        self.assertEqual(client.calls, ["markets", "tickers", ("orderbook", "DOGE_USDT")])

    def test_snapshot_fetch_time_is_recorded_after_public_requests(self):
        client = FakePublicClient()
        times = iter((1790000000.0, 1790000005.0))
        row = BitpinReadOnlyMarketData(
            client, clock=lambda: next(times)
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["fetched_at"], 1790000005.0)
        self.assertEqual(row["observed_at"], 1790000005.0)
        self.assertEqual(row["ticker_age_seconds"], 5.0)

    def test_future_ticker_timestamp_rejects_the_snapshot(self):
        client = FakePublicClient()
        client.ticker_rows[0]["timestamp"] = 1790000001000
        with self.assertRaisesRegex(MarketDataUnavailable, "ticker timestamp is in the future"):
            BitpinReadOnlyMarketData(
                client, clock=lambda: 1790000000
            ).candidate_snapshot("DOGE_USDT")

    def test_old_ticker_trade_timestamp_does_not_make_fresh_book_stale(self):
        client = FakePublicClient()
        client.ticker_rows[0]["timestamp"] = 1789999000000
        row = BitpinReadOnlyMarketData(
            client, clock=lambda: 1790000000
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["observed_at"], 1790000000.0)
        self.assertEqual(row["ticker_observed_at"], 1789999000.0)
        self.assertEqual(row["ticker_age_seconds"], 1000.0)
        self.assertIsNone(row["quote_volume_24h"])
        self.assertEqual(row["volume_status"], "unknown")

    def test_untimestamped_quote_volume_is_reported_as_unknown(self):
        client = FakePublicClient()
        client.ticker_rows[0].pop("timestamp")
        row = BitpinReadOnlyMarketData(
            client, clock=lambda: 1790000000
        ).candidate_snapshot("DOGE_USDT")
        self.assertIsNone(row["quote_volume_24h"])
        self.assertEqual(row["volume_status"], "unknown")
        self.assertIsNone(row["ticker_age_seconds"])

    def test_base_volume_is_not_misrepresented_as_quote_volume(self):
        row = BitpinReadOnlyMarketData(FakePublicClient(), clock=lambda: 1790000000).candidate_snapshot("PEPE_IRT")
        self.assertIsNone(row["quote_volume_24h"])
        self.assertEqual(row["volume_status"], "unknown")
        self.assertEqual(row["timestamp_kind"], "local_fetch_time")
        self.assertIsNone(row["ticker_observed_at"])

    def test_ambiguous_volume_aliases_are_not_accepted_as_quote_turnover(self):
        client = FakePublicClient()
        client.ticker_rows[0] = {
            "symbol": "DOGE_USDT",
            "quoteVolume": "125000",
            "volumeQuote": "125000",
            "volume": "999999",
        }
        row = BitpinReadOnlyMarketData(
            client, clock=lambda: 1790000000
        ).candidate_snapshot("DOGE_USDT")
        self.assertIsNone(row["quote_volume_24h"])
        self.assertEqual(row["volume_status"], "unknown")

    def test_market_and_ticker_catalogue_rows_are_bounded(self):
        class OversizedMarketsClient(FakePublicClient):
            def markets(self):
                return self.market_rows * 5001

        with self.assertRaisesRegex(MarketDataUnavailable, "markets response exceeds"):
            BitpinReadOnlyMarketData(OversizedMarketsClient()).active_symbols()

        class OversizedTickersClient(FakePublicClient):
            def tickers(self):
                return self.ticker_rows * 5001

        with self.assertRaisesRegex(MarketDataUnavailable, "tickers response exceeds"):
            BitpinReadOnlyMarketData(
                OversizedTickersClient(), clock=lambda: 1790000000
            ).candidate_snapshot("DOGE_USDT")

    def test_malformed_market_catalogue_response_fails_closed(self):
        class InvalidMarketsClient(FakePublicClient):
            def markets(self):
                return {"results": self.market_rows}

        with self.assertRaisesRegex(MarketDataUnavailable, "markets response is not a row list"):
            BitpinReadOnlyMarketData(InvalidMarketsClient()).active_symbols()

    def test_inactive_or_unknown_markets_are_rejected_before_ticker_or_book(self):
        client = FakePublicClient()
        adapter = BitpinReadOnlyMarketData(client)
        with self.assertRaises(MarketDataUnavailable):
            adapter.candidate_snapshot("SCAM_USDT")
        with self.assertRaises(MarketDataUnavailable):
            adapter.candidate_snapshot("NOTLISTED_USDT")
        self.assertEqual(client.calls, ["markets", "markets"])

    def test_invalid_and_crossed_order_books_fail_closed(self):
        client = FakePublicClient()
        client.books["DOGE_USDT"] = {"bids": [["0.102", "100"]], "asks": [["0.101", "100"]]}
        with self.assertRaises(MarketDataUnavailable):
            BitpinReadOnlyMarketData(client).candidate_snapshot("DOGE_USDT")


    def test_public_matches_are_captured_when_supported(self):
        class MatchesClient(FakePublicClient):
            def matches(self, symbol):
                self.calls.append(("matches", symbol))
                return [{"id": "m1", "price": "0.1", "base_amount": "10",
                         "quote_amount": "1", "side": "buy", "time": 1789999990}]
        client = MatchesClient()
        row = BitpinReadOnlyMarketData(client, clock=lambda: 1790000000).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["matches_status"], "available")
        self.assertEqual(row["recent_trades"][0]["id"], "m1")
        self.assertEqual(row["bid_levels"][0], ("0.100", "1000"))
        self.assertIn(("matches", "DOGE_USDT"), client.calls)

    def test_public_websocket_trades_are_merged_and_deduplicated(self):
        class MatchesClient(FakePublicClient):
            def matches(self, symbol):
                return [{"id": "m1", "price": "0.1", "base_amount": "10",
                         "quote_amount": "1", "side": "buy", "time": 1789999990}]

        def stream(symbol, timeout):
            self.assertEqual(symbol, "DOGE_USDT")
            self.assertEqual(timeout, 2.0)
            return [
                {"id": "m1", "timestamp": 1789999990000, "price": "0.1",
                 "amount": "10", "cost": "1", "side": "buy",
                 "info": {"id": "m1", "price": "0.1", "base_amount": "10",
                          "quote_amount": "1", "side": "buy", "time": 1789999990}},
                {"id": "m2", "timestamp": 1789999999000, "price": "0.101",
                 "amount": "5", "cost": "0.505", "side": "sell",
                 "info": {"id": "m2", "price": "0.101", "base_amount": "5",
                          "quote_amount": "0.505", "side": "sell", "time": 1789999999}},
            ]

        row = BitpinReadOnlyMarketData(
            MatchesClient(), clock=lambda: 1790000000,
            trade_stream_provider=stream, trade_stream_timeout=2.0,
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["matches_rest_count"], 1)
        self.assertEqual(row["matches_websocket_count"], 2)
        self.assertEqual(row["matches_websocket_status"], "available")
        self.assertEqual(row["matches_status"], "available")
        self.assertEqual(row["source"], "bitpin_public_rest+websocket")
        self.assertEqual({x["id"] for x in row["recent_trades"]}, {"m1", "m2"})

    def test_websocket_timeout_preserves_rest_matches_and_diagnostic(self):
        class MatchesClient(FakePublicClient):
            def matches(self, symbol):
                return [{"id": "m1", "price": "0.1", "base_amount": "10",
                         "quote_amount": "1", "side": "buy", "time": 1789999990}]

        def timeout(symbol, timeout):
            raise TimeoutError("no public trade update")

        row = BitpinReadOnlyMarketData(
            MatchesClient(), clock=lambda: 1790000000,
            trade_stream_provider=timeout,
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["matches_websocket_status"], "timeout")
        self.assertEqual(row["matches_websocket_count"], 0)
        self.assertEqual(row["matches_rest_count"], 1)
        self.assertEqual(row["recent_trades"][0]["id"], "m1")

    def test_bounded_rest_poll_trades_are_merged_and_deduplicated(self):
        class MatchesClient(FakePublicClient):
            def matches(self, symbol):
                return [{"id": "m1", "price": "0.1", "base_amount": "10",
                         "quote_amount": "1", "side": "buy", "time": 1789999990}]

        def poll(symbol):
            self.assertEqual(symbol, "DOGE_USDT")
            return [
                {"id": "m1", "price": "0.1", "base_amount": "10",
                 "quote_amount": "1", "side": "buy", "time": 1789999990},
                {"id": "m2", "price": "0.101", "base_amount": "5",
                 "quote_amount": "0.505", "side": "sell", "time": 1789999999},
            ]

        row = BitpinReadOnlyMarketData(
            MatchesClient(), clock=lambda: 1790000000,
            trade_rest_poll_provider=poll,
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["matches_rest_count"], 1)
        self.assertEqual(row["matches_rest_poll_count"], 2)
        self.assertEqual(row["matches_rest_poll_new_count"], 1)
        self.assertEqual(row["matches_rest_poll_status"], "new_trades")
        self.assertEqual(row["source"], "bitpin_public_rest+rest_poll")
        self.assertEqual({x["id"] for x in row["recent_trades"]}, {"m1", "m2"})

    def test_rest_poll_repeated_snapshot_is_not_reported_as_new_data(self):
        class MatchesClient(FakePublicClient):
            def matches(self, symbol):
                return [{"id": "same", "price": "1", "base_amount": "1",
                         "quote_amount": "1", "side": "buy", "time": 1789999990}]

        row = BitpinReadOnlyMarketData(
            MatchesClient(), clock=lambda: 1790000000,
            trade_rest_poll_provider=lambda symbol: [
                {"id": "same", "price": "1", "base_amount": "1",
                 "quote_amount": "1", "side": "buy", "time": 1789999990},
            ],
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["matches_rest_poll_count"], 1)
        self.assertEqual(row["matches_rest_poll_new_count"], 0)
        self.assertEqual(row["matches_rest_poll_status"], "no_new_trades")
        self.assertEqual(row["source"], "bitpin_public_rest")


    def test_single_symbol_rest_poll_marks_other_markets_not_selected(self):
        class MatchesClient(FakePublicClient):
            def matches(self, symbol):
                return []

        calls = []
        def poll(symbol):
            calls.append(symbol)
            return [{"id": "m1", "time": 1789999990}]

        poll.selected_symbol = "DOGE_USDT"
        row = BitpinReadOnlyMarketData(
            MatchesClient(), clock=lambda: 1790000000,
            trade_rest_poll_provider=poll,
        ).candidate_snapshot("PEPE_IRT")
        self.assertEqual(row["matches_rest_poll_status"], "not_selected")
        self.assertEqual(row["matches_rest_poll_count"], 0)
        self.assertEqual(row["matches_rest_poll_new_count"], 0)
        self.assertEqual(calls, [])
        self.assertEqual(row["source"], "bitpin_public_rest")

    def test_out_of_range_ticker_timestamps_fail_closed_without_overflow(self):
        for timestamp in ("1e10000", "1e-10000"):
            with self.subTest(timestamp=timestamp):
                client = FakePublicClient()
                client.ticker_rows[0]["timestamp"] = timestamp
                row = BitpinReadOnlyMarketData(
                    client, clock=lambda: 1790000000
                ).candidate_snapshot("DOGE_USDT")
                self.assertIsNone(row["ticker_observed_at"])
                self.assertIsNone(row["ticker_age_seconds"])
                self.assertEqual(row["observed_at"], 1790000000.0)

    def test_invalid_injected_clock_values_fail_closed_without_overflow(self):
        invalid_values = (
            10 ** 10000, Decimal("1e10000"), True,
            float("nan"), float("inf"), float("-inf"), 0, -1,
        )
        for index, value in enumerate(invalid_values):
            with self.subTest(index=index, value_type=type(value).__name__):
                adapter = BitpinReadOnlyMarketData(
                    FakePublicClient(), clock=lambda value=value: value
                )
                with self.assertRaises(ValueError):
                    adapter.candidate_snapshot("DOGE_USDT")

    def test_invalid_second_clock_sample_fails_closed_without_overflow(self):
        values = iter((1790000000, 10 ** 10000))
        adapter = BitpinReadOnlyMarketData(
            FakePublicClient(), clock=lambda: next(values)
        )
        with self.assertRaises(ValueError):
            adapter.candidate_snapshot("DOGE_USDT")

    def test_provider_trade_and_candle_responses_are_capped(self):
        class OversizedClient(FakePublicClient):
            def candles(self, symbol, timeframe="1h", limit=120):
                return [{"ts": i, "open": "1", "high": "2", "low": "0.5",
                         "close": "1.5", "volume": "10"} for i in range(750)]

        trades = [{"id": "poll-%d" % i, "time": 1789999000 + i,
                   "price": "1", "base_amount": "1", "side": "buy"}
                  for i in range(750)]
        row = BitpinReadOnlyMarketData(
            OversizedClient(), clock=lambda: 1790000000,
            trade_rest_poll_provider=lambda symbol: trades,
        ).candidate_snapshot("DOGE_USDT")
        self.assertEqual(row["matches_rest_poll_count"], 500)
        self.assertEqual(row["matches_rest_poll_new_count"], 500)
        self.assertEqual(len(row["recent_trades"]), 500)
        self.assertEqual(len(row["candles_by_timeframe"]["1m"]), 120)
        self.assertEqual(len(row["candles_by_timeframe"]["5m"]), 120)
        self.assertEqual(len(row["candles_by_timeframe"]["15m"]), 120)
        self.assertEqual(len(row["candles_by_timeframe"]["1h"]), 120)
        self.assertEqual(len(row["candles_by_timeframe"]["4h"]), 120)
        self.assertEqual(len(row["candles_by_timeframe"]["1d"]), 120)

    def test_unrepresentable_order_book_quote_depth_fails_closed(self):
        client = FakePublicClient()
        client.books["DOGE_USDT"] = {
            "bids": [["1e308", "1e308"]],
            "asks": [["1.01e308", "1e308"]],
        }
        adapter = BitpinReadOnlyMarketData(client, clock=lambda: 1790000000)
        with self.assertRaises(MarketDataUnavailable):
            adapter.candidate_snapshot("DOGE_USDT")


    def test_out_of_range_quote_volume_is_reported_as_unknown(self):
        for value in ("1e10000", "1e-10000"):
            with self.subTest(value=value):
                client = FakePublicClient()
                client.ticker_rows[0]["quote_volume_24h"] = value
                row = BitpinReadOnlyMarketData(
                    client, clock=lambda: 1790000000
                ).candidate_snapshot("DOGE_USDT")
                self.assertIsNone(row["quote_volume_24h"])
                self.assertEqual(row["volume_status"], "unknown")

    def test_oversized_order_book_level_arrays_fail_closed_before_sorting(self):
        client = FakePublicClient()
        client.books["DOGE_USDT"] = {
            "bids": [["0.1", "1"]] * 5001,
            "asks": [["0.2", "1"]],
        }
        with self.assertRaises(MarketDataUnavailable):
            BitpinReadOnlyMarketData(
                client, clock=lambda: 1790000000
            ).candidate_snapshot("DOGE_USDT")

    def test_depth_levels_are_bounded(self):
        with self.assertRaises(ValueError):
            BitpinReadOnlyMarketData(FakePublicClient(), depth_levels=51)
        with self.assertRaises(ValueError):
            BitpinReadOnlyMarketData(FakePublicClient(), depth_levels=True)

    def test_public_candles_use_only_the_bounded_public_read(self):
        class CandleClient(FakePublicClient):
            def candles(self, symbol, timeframe="1m", limit=500):
                self.calls.append(("candles", symbol, timeframe, limit))
                return [{"ts": 1, "close": "1"}]

        client = CandleClient()
        adapter = BitpinReadOnlyMarketData(client, clock=lambda: 1790000000)
        self.assertEqual(adapter.public_candles("doge_usdt", timeframe="1m", limit=500),
                         ({"ts": 1, "close": "1"},))
        self.assertEqual(client.calls, [("candles", "DOGE_USDT", "1m", 500)])

    def test_public_candles_reject_invalid_arguments_without_calling_the_client(self):
        client = FakePublicClient()
        adapter = BitpinReadOnlyMarketData(client, clock=lambda: 1790000000)
        for kwargs in ({"timeframe": "7m"}, {"limit": 0}, {"limit": 501},
                       {"limit": True}):
            with self.subTest(**{key: str(value) for key, value in kwargs.items()}):
                with self.assertRaises(ValueError):
                    adapter.public_candles("DOGE_USDT", **kwargs)
        with self.assertRaises(ValueError):
            adapter.public_candles("not a symbol")
        self.assertEqual(client.calls, [])

    def test_public_candles_are_absent_when_the_client_has_no_read(self):
        adapter = BitpinReadOnlyMarketData(FakePublicClient(), clock=lambda: 1790000000)
        with self.assertRaises(MarketDataUnavailable):
            adapter.public_candles("DOGE_USDT")

    def test_public_candles_report_client_failures_and_bad_payloads(self):
        class Broken(FakePublicClient):
            def candles(self, symbol, timeframe="1m", limit=500):
                raise RuntimeError("network down")

        with self.assertRaises(MarketDataUnavailable):
            BitpinReadOnlyMarketData(
                Broken(), clock=lambda: 1790000000).public_candles("DOGE_USDT")

        class Garbage(FakePublicClient):
            def candles(self, symbol, timeframe="1m", limit=500):
                return "nope"

        with self.assertRaises(MarketDataUnavailable):
            BitpinReadOnlyMarketData(
                Garbage(), clock=lambda: 1790000000).public_candles("DOGE_USDT")

    def test_public_candles_normalize_a_results_envelope(self):
        class Enveloped(FakePublicClient):
            def candles(self, symbol, timeframe="1m", limit=500):
                return {"results": [{"ts": 1, "close": "2"}]}

        self.assertEqual(
            BitpinReadOnlyMarketData(
                Enveloped(), clock=lambda: 1790000000).public_candles("DOGE_USDT"),
            ({"ts": 1, "close": "2"},),
        )


if __name__ == "__main__":
    unittest.main()
