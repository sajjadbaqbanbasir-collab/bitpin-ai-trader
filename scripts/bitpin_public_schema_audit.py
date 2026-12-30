#!/usr/bin/env python3
"""Read-only Bitpin schema audit; emits keys/types and a small public-field allowlist."""
import json
import sys
import time
from decimal import Decimal, InvalidOperation
from datetime import datetime
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.bitpin.org"
TIMEOUT = 20
RETRIES = 2
MAX_BYTES = 2_000_000
CANDIDATES = ("DOGE_USDT", "SHIB_USDT", "PEPE_USDT")
CANDIDATE_BASES = {symbol.split("_", 1)[0] for symbol in CANDIDATES}
CURRENCY_ID_FIELDS = ("code", "symbol", "currency", "currency_code", "asset", "asset_code")


def shape(value):
    if isinstance(value, dict):
        return {"type": "object", "keys": sorted(str(k) for k in value)[:100]}
    if isinstance(value, list):
        first = value[0] if value else None
        return {"type": "array", "length_sample": min(len(value), 10000),
                "item": shape(first) if first is not None else None}
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, (int, float)):
        return {"type": "number"}
    return {"type": "string"}


def get_json(path, params=None):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "bitpin-public-schema-audit/1.0",
    })
    raw = None
    for attempt in range(RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
                if response.status != 200:
                    raise RuntimeError("HTTP_%s" % response.status)
                raw = response.read(MAX_BYTES + 1)
            break
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500 or attempt >= RETRIES:
                raise
        except (TimeoutError, urllib.error.URLError, ConnectionError):
            if attempt >= RETRIES:
                raise
        time.sleep(1 + attempt)
    if raw is None:
        raise RuntimeError("request_failed_without_response")
    if len(raw) > MAX_BYTES:
        raise RuntimeError("response_too_large")
    return json.loads(raw.decode("utf-8"))


def rows(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        return payload["results"]
    return []


def endpoint_report(path, params=None, candidate_fields=(), safe_fields=(), payload=None):
    try:
        if payload is None:
            payload = get_json(path, params)
        result = {"status": "ok", "shape": shape(payload)}
        items = rows(payload)
        if items and isinstance(items[0], dict):
            result["first_item_keys"] = sorted(str(k) for k in items[0])[:100]
        if candidate_fields:
            matched = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                matched_bases = set()
                for field in candidate_fields:
                    value = item.get(field)
                    values = [value]
                    if isinstance(value, dict):
                        values.extend(value.get(key) for key in ("code", "symbol", "currency_code", "asset_code"))
                    for candidate_value in values:
                        if isinstance(candidate_value, str):
                            normalized = candidate_value.upper().strip()
                            if normalized in CANDIDATE_BASES:
                                matched_bases.add(normalized)
                if matched_bases:
                    matched.append({
                        "candidate_bases": sorted(matched_bases),
                        "keys": sorted(str(k) for k in item)[:100],
                        "field_types": {str(k): shape(v)["type"] for k, v in item.items()},
                        "public_metadata": {
                            field: item[field]
                            for field in safe_fields
                            if field in item and isinstance(item[field], (str, bool, int, float))
                        },
                    })
            result["candidate_items"] = matched[:12]
        return result
    except Exception as exc:
        return {"status": "error", "error_type": type(exc).__name__, "detail": str(exc)[:160]}


def as_seconds(value):
    try:
        number = float(value)
        return number / 1000 if number > 10_000_000_000 else number
    except (TypeError, ValueError):
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
            except ValueError:
                return None
    return None


def decimal_value(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def candle_trade_crosscheck(symbol, now):
    """Diagnostic only: compare latest closed 1m candle with returned trade sample."""
    try:
        candle_payload = get_json("/api/v1/mkt/candles/", {
            "symbol": symbol, "res": "1m", "from": now - 86400, "to": now,
        })
        match_payload = get_json("/api/v1/mth/matches/%s/" % symbol)
        candle_rows = rows(candle_payload)
        trade_rows = rows(match_payload)
        normalized = []
        for candle in candle_rows:
            if isinstance(candle, dict):
                ts = as_seconds(candle.get("ts", candle.get("time")))
                if ts is not None:
                    normalized.append((ts, candle))
        normalized.sort(key=lambda pair: pair[0])
        if not normalized:
            return {"status": "unavailable", "reason": "no_timestamped_candles"}
        closed = [(ts, row) for ts, row in normalized if ts + 60 <= now]
        if not closed:
            return {"status": "unavailable", "reason": "no_closed_candle"}
        candle_ts, candle = closed[-1]
        base_total = Decimal("0")
        quote_total = Decimal("0")
        count = 0
        for trade in trade_rows:
            if not isinstance(trade, dict):
                continue
            trade_ts = as_seconds(trade.get("time"))
            if trade_ts is None or not (candle_ts <= trade_ts < candle_ts + 60):
                continue
            base = decimal_value(trade.get("base_amount"))
            quote = decimal_value(trade.get("quote_amount"))
            if base is not None and quote is not None:
                base_total += base
                quote_total += quote
                count += 1
        candle_volume = decimal_value(candle.get("volume"))
        def rel_error(left, right):
            if left is None or right is None or left == 0:
                return None
            return float(abs(left - right) / abs(left))
        return {
            "status": "diagnostic",
            "candle_timestamp": int(candle_ts),
            "trade_sample_count_in_candle": count,
            "endpoint_trade_sample_size": len(trade_rows),
            "candle_volume_type": "number" if candle_volume is not None else "unknown",
            "candle_volume": str(candle_volume) if candle_volume is not None else None,
            "sampled_base_amount_sum": str(base_total),
            "sampled_quote_amount_sum": str(quote_total),
            "relative_error_vs_sampled_base_amount": rel_error(candle_volume, base_total),
            "relative_error_vs_sampled_quote_amount": rel_error(candle_volume, quote_total),
            "warning": "Recent matches are capped samples; a match does not prove complete trade coverage or volume units.",
        }
    except Exception as exc:
        return {"status": "error", "error_type": type(exc).__name__, "detail": str(exc)[:160]}



def candle_resolution_report(symbol, timeframe, now, limit=120):
    """Record requested vs returned candle resolution and timestamp cadence."""
    seconds = {"1m": 60, "5m": 300, "1h": 3600}[timeframe]
    try:
        payload = get_json("/api/v1/mkt/candles/", {
            "symbol": symbol, "res": timeframe,
            "from": now - limit * seconds, "to": now,
        })
        items = rows(payload)
        timestamps, resolutions = [], {}
        for item in items:
            if not isinstance(item, dict):
                continue
            stamp = as_seconds(item.get("ts", item.get("time")))
            if stamp is not None:
                timestamps.append(stamp)
            value = item.get("resolution")
            key = str(value) if value is not None else "missing"
            resolutions[key] = resolutions.get(key, 0) + 1
        timestamps = sorted(set(timestamps))
        intervals = [b - a for a, b in zip(timestamps, timestamps[1:])]
        ordered = sorted(intervals)
        median = (ordered[len(ordered) // 2] if ordered else None)
        return {
            "status": "ok", "requested_resolution": timeframe,
            "expected_interval_seconds": seconds, "requested_limit": limit,
            "returned_count": len(items), "timestamped_unique_count": len(timestamps),
            "returned_resolution_counts": resolutions,
            "first_timestamp": timestamps[0] if timestamps else None,
            "latest_timestamp": timestamps[-1] if timestamps else None,
            "median_observed_interval_seconds": median,
            "max_observed_interval_seconds": max(intervals) if intervals else None,
            "median_cadence_ratio": median / seconds if median is not None else None,
            "gap_count_over_1_5x": sum(1 for value in intervals if value > seconds * 1.5),
            "item_keys": sorted(str(k) for k in items[0])[:100]
                if items and isinstance(items[0], dict) else [],
        }
    except Exception as exc:
        return {"status": "error", "requested_resolution": timeframe,
                "error_type": type(exc).__name__, "detail": str(exc)[:160]}

def main():
    endpoints = {}
    try:
        markets_payload = get_json("/api/v1/mkt/markets/")
        endpoints["markets"] = endpoint_report(
            "/api/v1/mkt/markets/", candidate_fields=("base",),
            safe_fields=("base", "quote", "symbol", "tradable", "suspended"),
            payload=markets_payload
        )
        market_rows = rows(markets_payload)
    except Exception as exc:
        endpoints["markets"] = {
            "status": "error", "error_type": type(exc).__name__, "detail": str(exc)[:160]
        }
        market_rows = []
    for key, path, candidate_fields, safe_fields in (
        ("tickers", "/api/v1/mkt/tickers/", (), ()),
        ("currencies", "/api/v1/mkt/currencies/", CURRENCY_ID_FIELDS,
         ("currency", "name", "tradable")),
        ("networks", "/api/v1/mkt/networks/", CURRENCY_ID_FIELDS,
         ("code", "title", "title_fa", "can_deposit", "can_withdraw")),
    ):
        endpoints[key] = endpoint_report(
            path, candidate_fields=candidate_fields, safe_fields=safe_fields
        )
    report = {
        "generated_at": int(time.time()),
        "mode": "public_read_only_schema_audit",
        "credentials_used": False,
        "orders_submitted": False,
        "endpoints": endpoints,
    }
    active = {str(r.get("symbol", "")).upper() for r in market_rows if isinstance(r, dict)}
    chosen = next((s for s in CANDIDATES if s in active), None)
    if chosen:
        report["sample_symbol"] = chosen
        report["endpoints"]["recent_matches"] = endpoint_report(
            "/api/v1/mth/matches/%s/" % chosen
        )
        report["endpoints"]["recent_matches"]["note"] = (
            "Endpoint sample only; not evidence of complete 24h trade coverage."
        )
        now = int(time.time())
        for timeframe in ("1m", "5m", "1h"):
            report["endpoints"]["candles_" + timeframe] = candle_resolution_report(
                chosen, timeframe, now, limit=120
            )
        report["endpoints"]["candles_note"] = (
            "Returned resolution labels and timestamp cadence are diagnostic only. "
            "OHLCV volume semantics are unverified and are not quote turnover."
        )
        report["volume_semantics_crosscheck"] = candle_trade_crosscheck(chosen, now)
    else:
        report["sample_symbol"] = None
    required = ("markets", "tickers", "currencies", "networks")
    report["coverage_status"] = (
        "complete"
        if all(report["endpoints"][k]["status"] == "ok" for k in required)
        else "partial"
    )
    # This audit is diagnostic, not a gate for the independent read-only research
    # CLI. Preserve endpoint errors in the artifact but do not prevent research
    # from running when one public endpoint is temporarily unavailable.
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
