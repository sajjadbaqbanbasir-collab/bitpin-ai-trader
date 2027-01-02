"""Run a zero-credential, read-only Bitpin market research report.

Usage: python scripts/memecoin_research.py [--quote IRT] [--quote USDT]
       [--max-symbols 100] [--depth-levels 10] [--require-rss-proxy]
       [--journal PATH] [--forecast-horizon-seconds 900]
       [--evaluate-journal PATH]
       [--governance-journal PATH --governance-earlier-at EPOCH
        --governance-later-at EPOCH] [--save-governance PATH]
This command scans active Bitpin markets across supported quote assets. It reads
public market data and trusted RSS headlines only; it never loads credentials
or imports an order/broker/runner path. With ``--journal`` it also appends the
deterministic research-baseline forecast for each candidate to a local JSONL
evidence file; that file is research evidence, not an order authorization.
With ``--evaluate-journal`` it instead resolves already journaled forecasts
against later public candle closes and prints a calibration report. That mode
performs no research scan, writes nothing, and authorizes no order.
With ``--governance-journal`` plus ``--governance-earlier-at`` and
``--governance-later-at`` it compares the same journal at two earlier/later
point-in-time windows and prints a descriptive drift block. That mode also runs
no research scan and authorizes no order; a corrupt, unreadable or absent journal
is refused explicitly rather than being compared as empty. Adding
``--save-governance PATH`` opts in to persisting that block as a versioned,
paper-only document for the operator panel; without it the mode writes nothing.
"""
import argparse
import json
from itertools import islice
import math
from decimal import Decimal
import os
import sys
import time
from dataclasses import asdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.api import BitpinClient  # noqa: E402
from bitpin.execution_feasibility import parse_notional  # noqa: E402
from bitpin.forecast_evaluation import (  # noqa: E402
    MAX_MIN_SAMPLE, MIN_SAMPLE_FOR_VERDICT, TIMEFRAME_SECONDS, evaluate_forecasts,
)
from bitpin.forecast_governance import (  # noqa: E402
    GOVERNANCE_MEANING, SCHEMA_VERSION as GOVERNANCE_SCHEMA_VERSION,
    compare_windows, promotion_gate,
)
from bitpin.forecast_governance_snapshot import (  # noqa: E402
    GovernanceSnapshotError, save_governance_snapshot,
)
from bitpin.memecoin_market_data import (  # noqa: E402
    BitpinReadOnlyMarketData, MarketDataUnavailable,
)
from bitpin.memecoin_research import MemecoinResearchCycle  # noqa: E402
from bitpin.news_rss_only import RSSOnlyResearcher  # noqa: E402
from bitpin.research_forecast import (  # noqa: E402
    DEFAULT_HORIZON_SECONDS, MAX_HORIZON_SECONDS, MIN_HORIZON_SECONDS,
    emit_report_forecasts,
)
from bitpin.research_forecast_journal import (  # noqa: E402
    ForecastJournalError, JsonlResearchForecastJournal,
)
from bitpin.research_snapshot import (  # noqa: E402
    SAVE_EXIT_CODE, ResearchSnapshotError, save_research_snapshot,
)


MEMECOIN_BASES = ["DOGE","SHIB","PEPE","BONK","FLOKI","WIF","TURBO","POPCAT","BRETT","BOME","PNUT","PENGU","MEW","MOG","GOAT","FARTCOIN","BABYDOGE","DOGS","ELON","MEME","NOT","MOODENG","CHEEMS","CHILLGUY","PONKE","TOSHI","USELESS","MUBARAK","PIPPIN","NEIROCTO","BANANA","BROCCOLI","SPX","ACT","CATI","WHY"]

# Conservative retry settings for idempotent public GETs only. The CLI facade
# below exposes no order methods and the client is constructed without credentials.
PUBLIC_API_TIMEOUT = 5
PUBLIC_API_RETRIES = 1
PUBLIC_TRADE_STREAM_TIMEOUT = 45.0
# The official SDK exposes a dedicated market domain; probe its public WS
# endpoint independently from the org-domain REST client.
PUBLIC_WS_DOMAIN = "market"
PUBLIC_REST_POLL_ROUNDS = 3
PUBLIC_REST_POLL_INTERVAL = 5.0


class _PublicMarketClient:
    """Narrow facade exposing only unauthenticated public market reads."""

    def __init__(self, client):
        if getattr(client, "has_credentials", None) is not False:
            raise ValueError("research client must be explicitly unauthenticated")
        self.__client = client
        self.__markets_cache = None
        self.__tickers_cache = None

    def markets(self):
        if self.__markets_cache is None:
            self.__markets_cache = self.__client.markets()
        return self.__markets_cache

    def tickers(self):
        if self.__tickers_cache is None:
            self.__tickers_cache = self.__client.tickers()
        return self.__tickers_cache

    def orderbook(self, symbol):
        return self.__client.orderbook(symbol)

    def matches(self, symbol):
        return self.__client.matches(symbol)

    def candles(self, symbol, timeframe="1h", limit=120):
        return self.__client.candles(symbol, timeframe=timeframe, limit=limit)


def create_public_market_client():
    """Create an unauthenticated public-data client with bounded GET retry resilience."""
    client = BitpinClient(
        timeout=PUBLIC_API_TIMEOUT,
        max_retries=PUBLIC_API_RETRIES,
        backoff_base=1.0,
        backoff_max=1.0,
    )
    return _PublicMarketClient(client)


def _trade_timestamp(row):
    """Parse a public trade timestamp without assuming one Bitpin wire format."""
    if not isinstance(row, dict):
        return None
    value = None
    for key in ("time", "timestamp", "ts", "created_at", "createdAt", "date"):
        candidate = row.get(key)
        if candidate not in (None, "") and not isinstance(candidate, bool):
            value = candidate
            break
    if isinstance(value, bool) or value is None:
        return None
    try:
        if isinstance(value, (int, float, Decimal)):
            stamp = float(value)
            if stamp > 100000000000:
                stamp /= 1000.0
            return stamp if stamp > 0 and stamp < float("inf") else None
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            # Bitpin public REST may serialize epoch timestamps as numeric text.
            try:
                stamp = float(text)
                if stamp > 100000000000:
                    stamp /= 1000.0
                return stamp if stamp > 0 and stamp < float("inf") else None
            except ValueError:
                pass
            from datetime import datetime
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                return None
            return parsed.timestamp()
    except (ValueError, TypeError, OverflowError):
        return None
    return None


def rank_active_memecoin_symbols(client, quote_assets=("USDT",), now=None,
                                  max_symbols=12, candidate_bases=MEMECOIN_BASES,
                                  diagnostics_out=None):
    """Rank a bounded sample of Bitpin markets by recent public-trade activity.

    Pass candidate_bases=None to sample the active market catalogue across the
    selected quote assets. The default remains the curated meme universe.
    Ranking is collection priority only, never a trade signal or eligibility decision.
    """
    if isinstance(max_symbols, bool) or not isinstance(max_symbols, int) or max_symbols < 1:
        raise ValueError("max_symbols must be a positive integer")
    if not isinstance(quote_assets, (list, tuple, set, frozenset)) or not quote_assets:
        raise ValueError("quote_assets must be a non-empty finite collection")
    quotes = tuple(sorted({str(q).upper() for q in quote_assets if isinstance(q, str) and q.strip()}))
    if not quotes:
        raise ValueError("quote_assets must contain valid asset codes")
    raw_now = time.time() if now is None else now
    if isinstance(raw_now, bool):
        raise ValueError("now must be a positive finite Unix timestamp")
    try:
        stamp = float(raw_now)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("now must be a positive finite Unix timestamp")
    if not math.isfinite(stamp) or stamp <= 0:
        raise ValueError("now must be a positive finite Unix timestamp")
    active_set = set(BitpinReadOnlyMarketData(client).active_symbols())
    ranked = []
    diagnostics = []
    if candidate_bases is None:
        # Generic all-market mode; request volume remains bounded by max_symbols.
        catalogue = tuple(sorted(
            symbol for symbol in active_set
            if symbol.rsplit("_", 1)[-1].upper() in quotes
        ))
        # Rotate the bounded sample every 15 minutes so a fixed alphabetical
        # prefix does not permanently starve later symbols in a large catalogue.
        if len(catalogue) > max_symbols:
            offset = (int(stamp // (15 * 60)) * max_symbols) % len(catalogue)
            candidates = tuple(
                catalogue[(offset + index) % len(catalogue)]
                for index in range(max_symbols)
            )
        else:
            candidates = catalogue
    else:
        candidates = tuple(
            f"{base}_{quote}" for base in candidate_bases for quote in quotes
        )
    for order, symbol in enumerate(candidates):
        if symbol not in active_set:
            diagnostics.append({
                "symbol": symbol, "active_on_bitpin": False,
                "request_status": "not_listed", "rows_returned": 0,
                "valid_timestamps": 0, "fresh_trades_15m": 0,
                "latest_trade_age_seconds": None, "error": "",
            })
            continue
        error = ""
        try:
            raw_rows = client.matches(symbol)
            if isinstance(raw_rows, dict):
                raw_rows = raw_rows.get("results", raw_rows.get("matches", ()))
            if isinstance(raw_rows, (list, tuple)):
                rows_returned = len(raw_rows)
                rows = tuple(islice(raw_rows, 500))
                request_status = "ok"
            else:
                rows_returned = 0
                rows = ()
                request_status = "invalid_response"
        except Exception as exc:
            rows_returned = 0
            rows = ()
            request_status = "error"
            error = f"{type(exc).__name__}: {str(exc)[:140]}"
        times = [value for row in rows
                 if (value := _trade_timestamp(row)) is not None
                 and value <= stamp]
        timestamp_samples = []
        for sample in rows[:3]:
            if isinstance(sample, dict):
                timestamp_samples.append({
                    "keys": sorted(str(key)[:40] for key in sample.keys())[:30],
                    "timestamp_fields": {
                        key: {"type": type(sample.get(key)).__name__,
                              "value": str(sample.get(key))[:80]}
                        for key in ("time", "timestamp", "ts", "created_at", "createdAt", "date")
                        if key in sample
                    },
                })
            else:
                timestamp_samples.append({"row_type": type(sample).__name__})
        fresh_count = sum(stamp - value <= 15 * 60 for value in times)
        latest = max(times, default=0.0)
        diagnostics.append({
            "symbol": symbol, "active_on_bitpin": True,
            "request_status": request_status, "rows_returned": rows_returned,
            "rows_sampled": len(rows), "rows_truncated": rows_returned > len(rows),
            "valid_timestamps": len(times), "fresh_trades_15m": fresh_count,
            "latest_trade_age_seconds": round(stamp - latest, 3) if latest else None,
            "timestamp_samples": timestamp_samples,
            "error": error,
        })
        ranked.append((symbol, fresh_count, len(times), latest, -order))
    ranked.sort(key=lambda item: (item[1], item[2], item[3], item[4]), reverse=True)
    if diagnostics_out is not None:
        diagnostics_out.extend(diagnostics)
    return tuple(item[0] for item in ranked[:max_symbols])


def _install_bitpin_sdk_iso_timestamp_compat(core_parse, websocket_parse):
    """Temporarily accept Bitpin ISO-8601 WebSocket timestamps in the official SDK.

    The SDK's REST trade schema uses numeric seconds, while public WebSocket
    publications may carry ISO-8601 strings. Keep the compatibility patch scoped
    to this read-only research collection and restore the SDK functions afterward.
    """
    original_seconds_to_ms = core_parse.seconds_to_ms
    original_ws_ms = websocket_parse._ms

    def iso_fallback(value):
        if isinstance(value, str):
            return core_parse.iso_to_ms(value)
        return None

    def seconds_to_ms_compatible(value):
        try:
            return original_seconds_to_ms(value)
        except (ValueError, TypeError):
            converted = iso_fallback(value)
            if converted is not None:
                return converted
            raise

    def websocket_ms_compatible(value):
        try:
            return original_ws_ms(value)
        except (ValueError, TypeError):
            converted = iso_fallback(value)
            if converted is not None:
                return converted
            raise

    core_parse.seconds_to_ms = seconds_to_ms_compatible
    websocket_parse._ms = websocket_ms_compatible

    def restore():
        core_parse.seconds_to_ms = original_seconds_to_ms
        websocket_parse._ms = original_ws_ms

    return restore


def collect_public_trade_stream(client, quote_assets=("USDT",), max_symbols=12,
                                 candidate_bases=MEMECOIN_BASES):
    """Subscribe to a bounded sample of active Bitpin markets concurrently.

    Ranking uses bounded public REST matches data; it only prioritizes data
    collection. The official SDK's public matches channels need no credentials.
    An outer timeout also bounds connect/subscribe, not just waiting for a trade.
    """
    try:
        import asyncio
        from bitpin_sdk import AsyncBitpin, Config
    except ImportError:
        return None

    selection_diagnostics = []
    try:
        selected = rank_active_memecoin_symbols(
            client, quote_assets=quote_assets, max_symbols=max_symbols,
            candidate_bases=candidate_bases,
            diagnostics_out=selection_diagnostics,
        )
    except Exception:
        return None
    if not selected:
        return None

    # Use a liquid BTC market as the connection-level ticker control where
    # Bitpin lists it. This avoids mistaking a quiet meme market for a broken
    # WebSocket connection.
    active_markets = set(BitpinReadOnlyMarketData(client).active_symbols())
    control_symbol = next(
        (symbol for symbol in ("BTC_USDT", "BTC_IRT", "ETH_USDT", "ETH_IRT")
         if symbol in active_markets),
        selected[0],
    )

    async def collect_all():
        async with AsyncBitpin(Config(domain=PUBLIC_WS_DOMAIN)) as stream:
            async def collect_one(symbol):
                try:
                    rows = await asyncio.wait_for(
                        stream.watch_trades(symbol, timeout=PUBLIC_TRADE_STREAM_TIMEOUT),
                        timeout=PUBLIC_TRADE_STREAM_TIMEOUT + 5.0,
                    )
                    rows = tuple(rows or ())
                    status = "available" if rows else "empty"
                    return symbol, rows, status, ""
                except asyncio.TimeoutError as exc:
                    return symbol, (), "timeout", f"{type(exc).__name__}: {str(exc)[:160]}"
                except Exception as exc:
                    status = "timeout" if type(exc).__name__ in ("RequestTimeout", "TimeoutError") else "unavailable"
                    return symbol, (), status, f"{type(exc).__name__}: {str(exc)[:160]}"

            async def ticker_control(symbol):
                # A ticker event on the same public WebSocket connection separates
                # a general connection/subscription problem from a matches-channel issue.
                try:
                    await asyncio.wait_for(
                        stream.watch_ticker(symbol, timeout=PUBLIC_TRADE_STREAM_TIMEOUT),
                        timeout=PUBLIC_TRADE_STREAM_TIMEOUT + 5.0,
                    )
                    return "available", ""
                except Exception as exc:
                    detail = f"{type(exc).__name__}: {str(exc)[:120]}"
                    # The SDK receives the raw ticker event before parse_ticker runs.
                    # Bitpin currently sends an ISO timestamp that this SDK parser
                    # attempts to coerce to a number; preserve that as evidence that
                    # the public market channel delivered an event.
                    if isinstance(exc, ValueError) and "not a number" in str(exc).lower():
                        return "received_unparsed", detail
                    status = "timeout" if type(exc).__name__ in ("RequestTimeout", "TimeoutError") else "unavailable"
                    return status, detail

            # Probe the most recently active selected market, not merely the
            # highest 15-minute count: an old last print is unlikely to produce
            # a WebSocket event during this short smoke-test window.
            latest_age = {
                row.get("symbol"): row.get("latest_trade_age_seconds")
                for row in selection_diagnostics
                if isinstance(row, dict)
            }
            probe_symbol = min(
                selected,
                key=lambda symbol: (
                    latest_age.get(symbol) is None,
                    latest_age.get(symbol) if latest_age.get(symbol) is not None else float("inf"),
                ),
            )
            probe_symbols = (probe_symbol,)
            trade_results, control = await asyncio.gather(
                asyncio.gather(*(collect_one(symbol) for symbol in probe_symbols)),
                ticker_control(control_symbol),
            )
            return trade_results, control

    # The official SDK currently assumes numeric WebSocket timestamps. Bitpin
    # public events can carry ISO-8601 timestamps, so adapt its two parsing
    # entrypoints only for this bounded research session and always restore them.
    from bitpin_sdk._core import parse as sdk_core_parse
    from bitpin_sdk.ws import parse as sdk_ws_parse
    restore_sdk_parsers = _install_bitpin_sdk_iso_timestamp_compat(
        sdk_core_parse, sdk_ws_parse
    )
    try:
        try:
            results, ticker_control_result = asyncio.run(asyncio.wait_for(
                collect_all(), timeout=PUBLIC_TRADE_STREAM_TIMEOUT + 10.0
            ))
        except Exception as exc:
            detail = f"{type(exc).__name__}: {str(exc)[:160]}"
            results = [(symbol, (), "unavailable", detail) for symbol in selected]
            ticker_control_result = ("unavailable", detail)
    finally:
        restore_sdk_parsers()
    cache = {
        symbol: ("not_probed", (), "bounded WebSocket smoke probe currently covers only the freshest selected symbol")
        for symbol in selected
    }
    cache.update({symbol: (status, rows, error) for symbol, rows, status, error in results})
    probe_symbol = results[0][0] if results else selected[0]
    control_status, control_error = ticker_control_result
    status, rows, error = cache[probe_symbol]
    control_detail = f"ticker_control[{control_symbol}]={control_status}"
    if control_error:
        control_detail += f" ({control_error[:120]})"
    cache[probe_symbol] = (status, rows, f"{error}; {control_detail}".strip("; "))

    def provider(symbol, timeout=None):
        status, rows, error = cache.get(symbol, ("not_probed", (), "no diagnostic available"))
        if status == "not_probed":
            return ()
        if status == "timeout":
            raise TimeoutError(error or "no public trade update received within the stream window")
        if status == "unavailable":
            raise RuntimeError(error or "public trade stream unavailable")
        return rows

    provider.diagnostics = {symbol: {"status": status, "error": error}
                            for symbol, (status, _rows, error) in cache.items()}
    provider.selected_symbols = selected
    provider.probed_symbols = tuple(symbol for symbol, _rows, _status, _error in results)
    provider.selection_diagnostics = tuple(selection_diagnostics)
    return provider

def collect_public_rest_poll(client, selected_symbols, rounds=PUBLIC_REST_POLL_ROUNDS,
                             interval=PUBLIC_REST_POLL_INTERVAL, sleep=time.sleep):
    """Poll one top-ranked market a few times via public REST, within rate limits.

    Bitpin's documented matches endpoint exposes a recent snapshot only. The
    SDK's since/limit filters are client-side, so this is novelty detection,
    not historical backfill; identical snapshots must not be called new data.
    """
    selected = tuple(selected_symbols or ())
    if not selected:
        return None
    if isinstance(rounds, bool) or not isinstance(rounds, int) or not 1 <= rounds <= 3:
        raise ValueError("REST poll rounds must be between 1 and 3")
    if isinstance(interval, bool) or not isinstance(interval, (int, float)) or not 1 <= interval <= 30:
        raise ValueError("REST poll interval must be between 1 and 30 seconds")
    symbol = selected[0]
    rows, statuses, errors = (), [], []
    unique_counts, new_unique_counts = [], []
    raw_counts, truncated_rounds = [], []
    for index in range(rounds):
        try:
            raw = client.matches(symbol)
            if isinstance(raw, dict):
                raw = raw.get("results", raw.get("matches", ()))
            if isinstance(raw, (list, tuple)):
                raw_counts.append(len(raw))
                batch = tuple(islice(raw, 500))
                truncated_rounds.append(len(raw) > len(batch))
                request_status = "ok" if batch else "empty"
            else:
                raw_counts.append(0)
                batch = ()
                truncated_rounds.append(False)
                request_status = "invalid_response"
            previous_count = len(rows)
            rows = BitpinReadOnlyMarketData._merge_trade_rows(rows, batch)
            unique_counts.append(len(rows))
            new_unique_counts.append(max(0, len(rows) - previous_count))
            statuses.append(request_status)
        except Exception as exc:
            raw_counts.append(0)
            truncated_rounds.append(False)
            statuses.append("error")
            unique_counts.append(len(rows))
            new_unique_counts.append(0)
            errors.append(f"{type(exc).__name__}: {str(exc)[:120]}")
        if index + 1 < rounds:
            sleep(float(interval))
    provider = lambda requested: rows if requested == symbol else ()
    provider.selected_symbol = symbol
    provider.diagnostics = {
        "symbol": symbol, "rounds_attempted": rounds,
        "rounds_ok": sum(status == "ok" for status in statuses),
        "round_statuses": statuses, "raw_row_counts": raw_counts,
        "truncated_rounds": truncated_rounds, "unique_trade_count": len(rows),
        "unique_trade_counts_by_round": unique_counts,
        "new_unique_trades_by_round": new_unique_counts,
        "error": "; ".join(errors)[:240],
        "historical_backfill_supported": False,
        "purpose": "read_only_freshness_observation_not_a_trading_signal",
    }
    return provider


def build_report(client, rss_researcher, quote_assets=("USDT",), depth_levels=10, now=None,
                 max_symbols=12, candidate_bases=MEMECOIN_BASES,
                 trade_stream_provider=None, trade_rest_poll_provider=None,
                 rotation_interval_seconds=None, execution_notional_quote=None):
    """Build a report using injected public-data dependencies (no credentials)."""
    market_data = BitpinReadOnlyMarketData(
        client, depth_levels=depth_levels,
        trade_stream_provider=trade_stream_provider,
        trade_stream_timeout=PUBLIC_TRADE_STREAM_TIMEOUT,
        trade_rest_poll_provider=trade_rest_poll_provider,
    )
    cycle = MemecoinResearchCycle(
        market_data, rss_researcher, quote_assets=quote_assets,
        max_symbols=max_symbols, candidate_bases=candidate_bases,
        rotation_interval_seconds=rotation_interval_seconds,
        execution_notional_quote=execution_notional_quote,
    )
    return cycle.run(now=now)


def _notional_argument(value):
    """argparse type: a positive finite decimal string, never a binary float."""
    notional = parse_notional(value)
    try:
        representable = notional is not None and math.isfinite(float(notional))
    except (OverflowError, ValueError):
        representable = False
    if not representable:
        raise argparse.ArgumentTypeError(
            "must be a positive finite decimal string such as 250000 or 5.5; "
            "zero, negative, NaN, and non-numeric values are rejected"
        )
    return notional


def _render_human_summary(payload):
    """Render a concise, explicitly descriptive CLI summary from a report payload."""
    lines = [
        "Bitpin read-only market research",
        f"Status: {payload.get('status', 'unknown')}",
        f"Execution: {payload.get('execution_mode', 'paper_only')} "
        f"(orders authorized: {bool(payload.get('order_authorized', False))})",
        "",
        "Quote coverage (selected scan window; not full-market completion):",
    ]
    coverage = payload.get("quote_scan_coverage", {})
    if isinstance(coverage, dict) and coverage:
        for quote, row in sorted(coverage.items()):
            if not isinstance(row, dict):
                continue
            total = row.get("catalogue_symbol_count", 0)
            selected = row.get("scanned_symbol_count", 0)
            success = row.get("snapshot_success_count", 0)
            errors = row.get("snapshot_fetch_error_count", 0)
            remaining = row.get("unscanned_symbol_count", 0)
            pct = row.get("scan_coverage_pct")
            pct_text = f"{pct:.2f}%" if isinstance(pct, (int, float)) else "n/a"
            lines.append(
                f"  {quote}: selected {selected}/{total} ({pct_text}); "
                f"snapshots succeeded {success}; fetch errors {errors}; "
                f"not selected {remaining}"
            )
    else:
        lines.append("  unavailable")
    lines.extend(["", "Research shortlist (ranking is not a trade signal):"])
    shortlist = payload.get("research_priority_summary", {})
    symbols = shortlist.get("top_ranked_symbols", []) if isinstance(shortlist, dict) else []
    lines.append("  " + (", ".join(str(x) for x in symbols) if symbols else "none"))
    lines.append(f"Paper-eligible candidates: {payload.get('eligible_for_paper_count', 'unknown')}")
    notional = payload.get("execution_notional_quote")
    status_counts = payload.get("execution_feasibility_status_counts")
    if isinstance(status_counts, dict) and status_counts:
        rendered = ", ".join(
            f"{status}={count}" for status, count in sorted(status_counts.items())
        )
        lines.append(
            f"Execution feasibility (paper-only cost floor, not a return forecast): "
            f"notional={notional or 'not configured'}; {rendered}"
        )
    lines.append(
        "Note: selected scan coverage measures this run's bounded window; "
        "successful snapshots are counted separately."
    )
    return "\n".join(lines)


def _append_forecasts(payload, report, journal_path, horizon_seconds):
    """Append research-baseline forecasts and surface failures on stderr.

    Returns ``True`` when the journal could not be opened or a write failed, so the
    caller can return a non-zero exit code while still emitting the report on stdout.
    """
    try:
        journal = JsonlResearchForecastJournal(journal_path)
        summary = emit_report_forecasts(report, horizon_seconds, journal)
    except ForecastJournalError as exc:
        print(
            "forecast journal error: %s: %s" % (type(exc).__name__, exc),
            file=sys.stderr,
        )
        payload["forecast_journal"] = {
            "status": "write_failed",
            "error": type(exc).__name__,
            "execution_mode": "paper_only",
            "order_authorized": False,
            "meaning": (
                "research baseline forecast evidence only; not a profit estimate, "
                "trade signal, or order authorization"
            ),
        }
        return True
    payload["forecast_journal"] = summary
    for failure in summary["write_errors"]:
        print(
            "forecast journal error: %s: %s" % (failure["error"], failure["symbol"]),
            file=sys.stderr,
        )
    return summary["status"] != "ok"


EVALUATION_EXIT_UNREADABLE_JOURNAL = 4
MAX_EVALUATION_SYMBOLS = 100


def _evaluation_failure(status, error):
    return {
        "status": status,
        "error": error,
        "resolved_count": 0,
        "record_count": 0,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "meaning": (
            "research calibration evidence only; not a profitability claim, "
            "trade signal, or order authorization"
        ),
    }


def _evaluate_journal(client, journal_path, timeframe, candle_limit,
                      min_sample, max_symbols, evaluated_at):
    """Resolve journaled forecasts against later public closes; write nothing.

    Returns ``(payload, exit_code)``. A corrupt or unreadable journal is refused
    instead of being partially evaluated, so evidence is never silently truncated.
    """
    try:
        inspection = JsonlResearchForecastJournal(journal_path).inspect()
    except ForecastJournalError as exc:
        return (_evaluation_failure("journal_unreadable", type(exc).__name__),
                EVALUATION_EXIT_UNREADABLE_JOURNAL)
    except ValueError as exc:
        return (_evaluation_failure("journal_unreadable", type(exc).__name__),
                EVALUATION_EXIT_UNREADABLE_JOURNAL)
    if inspection["status"] == "corrupt":
        payload = _evaluation_failure("journal_corrupt", "ForecastJournalError")
        payload["corrupt_lines"] = inspection["corrupt_lines"]
        payload["truncated_final_line"] = inspection["truncated_final_line"]
        return payload, EVALUATION_EXIT_UNREADABLE_JOURNAL

    records = inspection["records"]
    symbols = sorted({
        record["symbol"] for record in records
        if isinstance(record, dict) and isinstance(record.get("symbol"), str)
    })
    selected = symbols[:max_symbols]
    adapter = BitpinReadOnlyMarketData(client, depth_levels=1)
    candles_by_symbol, read_errors = {}, {}
    for symbol in selected:
        try:
            candles_by_symbol[symbol] = adapter.public_candles(
                symbol, timeframe=timeframe, limit=candle_limit)
        except (MarketDataUnavailable, ValueError) as exc:
            read_errors[symbol] = type(exc).__name__
    try:
        report = evaluate_forecasts(records, candles_by_symbol, evaluated_at,
                                    timeframe=timeframe, min_sample=min_sample)
    except ValueError as exc:
        return (_evaluation_failure("evaluation_unavailable", type(exc).__name__), 2)
    report["status"] = "evaluated"
    report["journal"] = {
        "inspect_status": inspection["status"],
        "symbols_evaluated": selected,
        "symbols_skipped_due_to_limit": max(0, len(symbols) - len(selected)),
        "candle_read_errors": read_errors,
        "candle_limit": candle_limit,
        "writes_performed": False,
    }
    return report, 0


def _render_evaluation_summary(payload):
    lines = ["Forecast calibration (research evidence only, not a profitability claim):"]
    lines.append("  status: %s" % payload.get("status"))
    if payload.get("status") != "evaluated":
        lines.append("  error: %s" % payload.get("error"))
        if payload.get("corrupt_lines"):
            lines.append("  corrupt lines: %s" % payload["corrupt_lines"])
        return "\n".join(lines)
    lines.append(
        "  timeframe=%s; evaluated_at=%s; rule=%s"
        % (payload.get("timeframe"), payload.get("evaluated_at"),
           payload.get("resolution_rule"))
    )
    lines.append(
        "  records=%s; resolved=%s; unresolved=%s; coverage=%.4f"
        % (payload.get("record_count"), payload.get("resolved_count"),
           payload.get("unresolved_count"), payload.get("coverage") or 0.0)
    )
    counts = payload.get("status_counts") or {}
    lines.append("  status counts: %s" % (
        ", ".join("%s=%s" % item for item in sorted(counts.items())) or "none"))
    lines.append(
        "  hit_rate=%s; median_forward_return=%s; rank_statistic=%s (%s)"
        % (payload.get("hit_rate"), payload.get("median_forward_return"),
           payload.get("rank_statistic"), payload.get("rank_statistic_status"))
    )
    lines.append(
        "  verdict=%s (%s)" % (payload.get("verdict"), payload.get("verdict_reason")))
    journal = payload.get("journal") or {}
    if journal.get("symbols_skipped_due_to_limit"):
        lines.append(
            "  symbols skipped by the per-run limit: %s"
            % journal["symbols_skipped_due_to_limit"])
    if journal.get("candle_read_errors"):
        lines.append(
            "  candle read errors: %s"
            % ", ".join(sorted(journal["candle_read_errors"])))
    lines.append(
        "Note: coverage is reported with every metric; an insufficient sample "
        "refuses a verdict.")
    return "\n".join(lines)


def _governance_failure(status, error):
    return {
        "status": status,
        "error": error,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "meaning": GOVERNANCE_MEANING,
    }


def _govern_forecast_journal(client, journal_path, earlier_at, later_at, timeframe,
                             candle_limit, min_sample, max_symbols):
    """Compare the same forecast journal at two point-in-time windows; write nothing.

    Returns ``(payload, exit_code)``. Corrupt or unreadable journals are refused,
    and an absent journal file is refused as ``journal_missing`` instead of being
    silently compared as empty (N52). An *existing but empty* journal still
    compares as ``insufficient_sample`` (records=0) with exit code 0 documented in
    ``docs/FORECAST_GOVERNANCE_FA.md``. No candidate, order, or shortlist field is
    ever produced here, so this block cannot change paper eligibility.
    """
    try:
        journal = JsonlResearchForecastJournal(journal_path)
        inspection = journal.inspect()
    except ForecastJournalError as exc:
        return (_governance_failure("journal_unreadable", type(exc).__name__),
                EVALUATION_EXIT_UNREADABLE_JOURNAL)
    except ValueError as exc:
        return (_governance_failure("journal_unreadable", type(exc).__name__),
                EVALUATION_EXIT_UNREADABLE_JOURNAL)
    if inspection["status"] == "corrupt":
        payload = _governance_failure("journal_corrupt", "ForecastJournalError")
        payload["corrupt_lines"] = inspection["corrupt_lines"]
        payload["truncated_final_line"] = inspection["truncated_final_line"]
        return payload, EVALUATION_EXIT_UNREADABLE_JOURNAL
    if inspection["status"] == "empty" and not os.path.exists(journal.path):
        return (_governance_failure("journal_missing", "FileNotFoundError"),
                EVALUATION_EXIT_UNREADABLE_JOURNAL)

    records = inspection["records"]
    symbols = sorted({
        record["symbol"] for record in records
        if isinstance(record, dict) and isinstance(record.get("symbol"), str)
    })
    selected = symbols[:max_symbols]
    adapter = BitpinReadOnlyMarketData(client, depth_levels=1)
    candles_by_symbol, read_errors = {}, {}
    for symbol in selected:
        try:
            candles_by_symbol[symbol] = adapter.public_candles(
                symbol, timeframe=timeframe, limit=candle_limit)
        except (MarketDataUnavailable, ValueError) as exc:
            read_errors[symbol] = type(exc).__name__
    try:
        comparison = compare_windows(
            records, candles_by_symbol, earlier_at, later_at,
            timeframe=timeframe, min_sample=min_sample)
    except ValueError as exc:
        return (_governance_failure("governance_unavailable", type(exc).__name__), 2)
    gate = promotion_gate(comparison)
    return {
        "status": "governed",
        "timeframe": timeframe,
        "schema_version": GOVERNANCE_SCHEMA_VERSION,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "governance": {
            "schema_version": GOVERNANCE_SCHEMA_VERSION,
            "execution_mode": "paper_only",
            "order_authorized": False,
            "meaning": GOVERNANCE_MEANING,
            "journal": {
                "inspect_status": inspection["status"],
                "symbols_evaluated": selected,
                "symbols_skipped_due_to_limit": max(0, len(symbols) - len(selected)),
                "candle_read_errors": read_errors,
                "candle_limit": candle_limit,
                "writes_performed": False,
            },
            "comparison": comparison,
            "promotion_gate": gate,
        },
    }, 0


def _render_governance_summary(payload):
    lines = ["Forecast governance drift (research evidence only, never promotion):"]
    lines.append("  status: %s" % payload.get("status"))
    if payload.get("status") != "governed":
        lines.append("  error: %s" % payload.get("error"))
        if payload.get("corrupt_lines"):
            lines.append("  corrupt lines: %s" % payload["corrupt_lines"])
        return "\n".join(lines)
    governance = payload.get("governance") or {}
    comparison = governance.get("comparison") or {}
    gate = governance.get("promotion_gate") or {}
    lines.append(
        "  timeframe=%s; earlier_at=%s; later_at=%s; min_sample=%s"
        % (payload.get("timeframe"), comparison.get("earlier_at"),
           comparison.get("later_at"), comparison.get("min_sample")))
    lines.append("  comparison=%s (%s)"
                 % (comparison.get("status"), comparison.get("reason")))
    for window in ("earlier", "later"):
        side = comparison.get(window) or {}
        lines.append(
            "  %s: verdict=%s; records=%s; resolved=%s; coverage=%.4f"
            % (window, side.get("verdict"), side.get("record_count"),
               side.get("resolved_count"), side.get("coverage") or 0.0))
    deltas = comparison.get("deltas") or {}
    lines.append("  deltas: %s" % (
        ", ".join("%s=%s" % item for item in sorted(deltas.items())) or "none"))
    lines.append("  promotion_gate=%s (%s)"
                 % (gate.get("status"), gate.get("reason")))
    lines.append(
        "Note: descriptive drift only; a delta requires descriptive_evidence_only "
        "on both windows and never authorizes an order.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quote", action="append", dest="quotes",
                        help="quote asset to scan; repeat to add another (defaults: IRT and USDT)")
    parser.add_argument("--max-symbols", type=int, default=100,
                        help="maximum active markets to snapshot per run (default: 100; hard cap: 100)")
    parser.add_argument("--depth-levels", type=int, default=10,
                        help="public order-book levels per side (1..50)")
    parser.add_argument("--format", choices=("json", "text"), default="json",
                        help="output format (default: json; text prints a concise human-readable summary)")
    parser.add_argument("--require-rss-proxy", action="store_true",
                        help="require RSS through KIMI_HTTPS_PROXY; fail closed if it is missing")
    parser.add_argument("--execution-notional", type=_notional_argument, default=None,
                        metavar="QUOTE_AMOUNT",
                        help="quote notional for the paper-only round-trip cost floor; "
                             "omit to record not_simulated")
    parser.add_argument("--journal", default=None, metavar="PATH",
                        help="opt in to appending research-baseline forecasts to this "
                             "local JSONL evidence file; omit to write nothing")
    parser.add_argument("--forecast-horizon-seconds", type=int,
                        default=DEFAULT_HORIZON_SECONDS, metavar="SECONDS",
                        help="forecast horizon recorded in the journal "
                             "(default: %d); requires --journal" % DEFAULT_HORIZON_SECONDS)
    parser.add_argument("--evaluate-journal", default=None, metavar="PATH",
                        help="resolve previously journaled forecasts against later public "
                             "candle closes and print a calibration report; runs no "
                             "research scan and writes nothing")
    parser.add_argument("--evaluation-timeframe", choices=tuple(TIMEFRAME_SECONDS),
                        default="1m",
                        help="public candle resolution used to resolve a horizon "
                             "(default: 1m)")
    parser.add_argument("--evaluation-candle-limit", type=int, default=500, metavar="N",
                        help="public candles requested per symbol while evaluating "
                             "(1..500; default: 500)")
    parser.add_argument("--evaluation-max-symbols", type=int, default=50, metavar="N",
                        help="maximum distinct journal symbols resolved per evaluation "
                             "(1..%d; default: 50)" % MAX_EVALUATION_SYMBOLS)
    parser.add_argument("--min-evaluation-sample", type=int,
                        default=MIN_SAMPLE_FOR_VERDICT, metavar="N",
                        help="resolved forecasts required before any verdict "
                             "(default: %d)" % MIN_SAMPLE_FOR_VERDICT)
    parser.add_argument("--save", default=None, metavar="PATH",
                        help="atomically write a validated, paper-only research "
                             "snapshot JSON to PATH after a completed report; "
                             "omit to write nothing")
    parser.add_argument("--governance-journal", default=None, metavar="PATH",
                        help="compare this local forecast journal at two point-in-time "
                             "windows; requires --governance-earlier-at and "
                             "--governance-later-at; runs no research scan and writes "
                             "nothing unless --save-governance is also given")
    parser.add_argument("--governance-earlier-at", type=float, default=None,
                        metavar="EPOCH",
                        help="earlier evaluation epoch in seconds for "
                             "--governance-journal")
    parser.add_argument("--governance-later-at", type=float, default=None,
                        metavar="EPOCH",
                        help="later evaluation epoch in seconds for "
                             "--governance-journal")
    parser.add_argument("--save-governance", default=None, metavar="PATH",
                        help="atomically write the paper-only governance document to "
                             "PATH; requires --governance-journal and a completed "
                             "comparison; omit to write nothing")
    args = parser.parse_args(argv)
    if args.max_symbols < 1 or args.max_symbols > 100:
        parser.error("--max-symbols must be between 1 and 100")
    if not 1 <= args.depth_levels <= 50:
        parser.error("--depth-levels must be between 1 and 50")
    if args.journal is None and args.forecast_horizon_seconds != DEFAULT_HORIZON_SECONDS:
        parser.error("--forecast-horizon-seconds requires --journal")
    if not MIN_HORIZON_SECONDS <= args.forecast_horizon_seconds <= MAX_HORIZON_SECONDS:
        parser.error(
            "--forecast-horizon-seconds must be between %d and %d"
            % (MIN_HORIZON_SECONDS, MAX_HORIZON_SECONDS)
        )
    if args.save is not None and not args.save.strip():
        parser.error("--save requires a non-empty path")
    if any(value is not None for value in (
            args.governance_journal, args.governance_earlier_at,
            args.governance_later_at)):
        if (args.governance_journal is None or args.governance_earlier_at is None
                or args.governance_later_at is None):
            parser.error(
                "--governance-journal, --governance-earlier-at and "
                "--governance-later-at must be provided together")
        if not args.governance_journal.strip():
            parser.error("--governance-journal requires a non-empty path")
        if args.journal is not None:
            parser.error("--governance-journal cannot be combined with --journal")
        if args.evaluate_journal is not None:
            parser.error(
                "--governance-journal cannot be combined with --evaluate-journal")
        if args.save is not None:
            parser.error("--governance-journal cannot be combined with --save")
        if args.execution_notional is not None:
            parser.error(
                "--governance-journal cannot be combined with --execution-notional")
        if not (math.isfinite(args.governance_earlier_at)
                and args.governance_earlier_at > 0):
            parser.error("--governance-earlier-at must be a positive finite epoch")
        if not (math.isfinite(args.governance_later_at)
                and args.governance_later_at > 0):
            parser.error("--governance-later-at must be a positive finite epoch")
        if args.governance_later_at <= args.governance_earlier_at:
            parser.error(
                "--governance-later-at must be greater than --governance-earlier-at")
        if args.save_governance is not None and not args.save_governance.strip():
            parser.error("--save-governance requires a non-empty path")
        if not 1 <= args.evaluation_candle_limit <= 500:
            parser.error("--evaluation-candle-limit must be between 1 and 500")
        if not 1 <= args.evaluation_max_symbols <= MAX_EVALUATION_SYMBOLS:
            parser.error(
                "--evaluation-max-symbols must be between 1 and %d"
                % MAX_EVALUATION_SYMBOLS)
        if not 1 <= args.min_evaluation_sample <= MAX_MIN_SAMPLE:
            parser.error(
                "--min-evaluation-sample must be between 1 and %d" % MAX_MIN_SAMPLE)
    elif args.save_governance is not None:
        parser.error("--save-governance requires --governance-journal")
    if args.evaluate_journal is not None:
        if args.journal is not None:
            parser.error("--evaluate-journal cannot be combined with --journal")
        if args.execution_notional is not None:
            parser.error("--evaluate-journal cannot be combined with --execution-notional")
        if args.save is not None:
            parser.error("--evaluate-journal cannot be combined with --save")
        if not 1 <= args.evaluation_candle_limit <= 500:
            parser.error("--evaluation-candle-limit must be between 1 and 500")
        if not 1 <= args.evaluation_max_symbols <= MAX_EVALUATION_SYMBOLS:
            parser.error(
                "--evaluation-max-symbols must be between 1 and %d"
                % MAX_EVALUATION_SYMBOLS
            )
        if not 1 <= args.min_evaluation_sample <= MAX_MIN_SAMPLE:
            parser.error(
                "--min-evaluation-sample must be between 1 and %d" % MAX_MIN_SAMPLE
            )

    # Deliberately instantiate without api_key, secret_key, or state_dir.
    client = create_public_market_client()
    if args.governance_journal is not None:
        payload, exit_code = _govern_forecast_journal(
            client, args.governance_journal, args.governance_earlier_at,
            args.governance_later_at, args.evaluation_timeframe,
            args.evaluation_candle_limit, args.min_evaluation_sample,
            args.evaluation_max_symbols,
        )
        if args.format == "text":
            print(_render_governance_summary(payload))
        else:
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        if args.save_governance is not None and exit_code == 0:
            try:
                save_governance_snapshot(payload, args.save_governance, time.time())
            except GovernanceSnapshotError as exc:
                print(
                    "governance snapshot error: %s: %s" % (exc.code, exc),
                    file=sys.stderr,
                )
                return SAVE_EXIT_CODE
        return exit_code
    if args.evaluate_journal is not None:
        payload, exit_code = _evaluate_journal(
            client, args.evaluate_journal, args.evaluation_timeframe,
            args.evaluation_candle_limit, args.min_evaluation_sample,
            args.evaluation_max_symbols, time.time(),
        )
        if args.format == "text":
            print(_render_evaluation_summary(payload))
        else:
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return exit_code
    # The standalone CLI does not load Kimi config or API credentials. It can
    # reuse only the explicit proxy environment variable; strict mode is opt-in.
    researcher = RSSOnlyResearcher(
        proxy=os.environ.get("KIMI_HTTPS_PROXY"),
        require_proxy=args.require_rss_proxy,
    )
    try:
        quotes = tuple(args.quotes or ("IRT", "USDT"))
        # Snapshot analysis covers up to args.max_symbols markets. Keep the
        # more expensive recent-trade ranking and WS smoke probe bounded.
        stream_provider = collect_public_trade_stream(
            client, quote_assets=quotes,
            max_symbols=min(args.max_symbols, 12), candidate_bases=None,
        )
        selected_symbols = tuple(getattr(stream_provider, "selected_symbols", ()))
        selected_base_assets = tuple(dict.fromkeys(
            symbol.rsplit("_", 1)[0]
            for symbol in selected_symbols
            if isinstance(symbol, str) and "_" in symbol
        ))
        rest_poll_provider = collect_public_rest_poll(client, selected_symbols)
        report = build_report(
            client, researcher, quote_assets=quotes,
            depth_levels=args.depth_levels, now=time.time(),
            max_symbols=args.max_symbols, candidate_bases=None,
            trade_stream_provider=stream_provider,
            trade_rest_poll_provider=rest_poll_provider,
            rotation_interval_seconds=15 * 60,
            execution_notional_quote=args.execution_notional,
        )
        payload = asdict(report)
        payload["collection_selection"] = {
            "method": "recent_public_trade_activity",
            # Preserve quote-pair identity (e.g. DOGE_IRT vs DOGE_USDT).
            "selected_symbols": list(selected_symbols),
            "selected_base_assets": list(selected_base_assets),
            "candidate_symbols_considered": len(
                getattr(stream_provider, "selection_diagnostics", ())
            ),
            "collection_sample_limit": min(args.max_symbols, 12),
            "research_scan_universe": "all_active_bitpin_markets_in_selected_quote_assets",
            "research_scan_limit": args.max_symbols,
            "research_rotation_interval_seconds": 15 * 60,
            "research_rotation_strategy": "15_minute_epoch_window",
            "max_symbols": args.max_symbols,
            # Ranking uses 15m only to prioritize data collection; market-integrity
            # analysis independently applies its stricter 5m freshness threshold.
            "freshness_window_seconds": 15 * 60,
            "purpose": "data_collection_priority_only_not_a_trading_signal",
            "ranking_diagnostics": list(
                getattr(stream_provider, "selection_diagnostics", ())
            ),
            "rest_polling": getattr(rest_poll_provider, "diagnostics", None),
        }
        payload["execution_feasibility_config"] = {
            "execution_notional_quote": (
                str(args.execution_notional) if args.execution_notional is not None else None
            ),
            "configured_depth_levels": args.depth_levels,
            "meaning": (
                "descriptive paper-only round-trip cost floor over the visible book; "
                "not a return forecast, trade signal, or order authorization"
            ),
            "execution_mode": "paper_only",
            "order_authorized": False,
        }
        journal_failed = False
        if args.journal is not None:
            journal_failed = _append_forecasts(
                payload, report, args.journal, args.forecast_horizon_seconds
            )
        if args.format == "text":
            print(_render_human_summary(payload))
        else:
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        if args.save is not None:
            try:
                save_research_snapshot(payload, args.save)
            except ResearchSnapshotError as exc:
                print(
                    "research snapshot error: %s: %s" % (exc.code, exc),
                    file=sys.stderr,
                )
                return SAVE_EXIT_CODE
        if journal_failed:
            return 3
        return 0 if report.status == "completed_with_candidates" else 2
    except Exception as exc:
        # Keep network/provider details out of the report; no secrets are read here.
        print(json.dumps({
            "status": "research_unavailable",
            "error": type(exc).__name__,
            "execution_mode": "paper_only",
            "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

# Public schema audit is a separate read-only workflow step; this CLI remains research-only.
