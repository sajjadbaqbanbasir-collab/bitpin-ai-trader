#!/usr/bin/env python3
"""Read-only live Bitpin public-schema audit. Emits keys/types only, never raw values."""
import json
import sys
import time
import urllib.parse
import urllib.request

BASE = "https://api.bitpin.org"
TIMEOUT = 8
MAX_BYTES = 2_000_000
CANDIDATES = ("DOGE_USDT", "SHIB_USDT", "PEPE_USDT")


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
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        if response.status != 200:
            raise RuntimeError("HTTP_%s" % response.status)
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise RuntimeError("response_too_large")
    return json.loads(raw.decode("utf-8"))


def rows(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        return payload["results"]
    return []


def endpoint_report(path, params=None, symbol_fields=()):
    try:
        payload = get_json(path, params)
        result = {"status": "ok", "shape": shape(payload)}
        items = rows(payload)
        if items and isinstance(items[0], dict):
            result["first_item_keys"] = sorted(str(k) for k in items[0])[:100]
        if symbol_fields:
            matched = []
            for item in items:
                if isinstance(item, dict) and str(item.get("symbol", "")).upper() in CANDIDATES:
                    matched.append({"symbol": item.get("symbol"), "keys": sorted(str(k) for k in item)[:100],
                                    "field_types": {str(k): shape(v)["type"] for k, v in item.items()}})
            result["candidate_items"] = matched[:3]
        return result
    except Exception as exc:
        return {"status": "error", "error_type": type(exc).__name__, "detail": str(exc)[:160]}


def main():
    report = {
        "generated_at": int(time.time()),
        "mode": "public_read_only_schema_audit",
        "credentials_used": False,
        "orders_submitted": False,
        "endpoints": {
            "markets": endpoint_report("/api/v1/mkt/markets/", symbol_fields=("symbol",)),
            "tickers": endpoint_report("/api/v1/mkt/tickers/", symbol_fields=("symbol",)),
            "currencies": endpoint_report("/api/v1/mkt/currencies/"),
            "networks": endpoint_report("/api/v1/mkt/networks/"),
        },
    }
    markets = report["endpoints"]["markets"]
    market_rows = []
    try:
        payload = get_json("/api/v1/mkt/markets/")
        market_rows = rows(payload)
    except Exception:
        pass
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
        candles = endpoint_report(
            "/api/v1/mkt/candles/",
            {"symbol": chosen, "res": "1m", "from": now - 86400, "to": now},
        )
        candles["requested_window_seconds"] = 86400
        candles["requested_resolution"] = "1m"
        candles["note"] = (
            "OHLCV volume semantics must be verified before treating it as quote turnover."
        )
        report["endpoints"]["candles_1m_24h"] = candles
    else:
        report["sample_symbol"] = None
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    required = ("markets", "tickers", "currencies", "networks")
    return 0 if all(report["endpoints"][k]["status"] == "ok" for k in required) else 2


if __name__ == "__main__":
    sys.exit(main())
