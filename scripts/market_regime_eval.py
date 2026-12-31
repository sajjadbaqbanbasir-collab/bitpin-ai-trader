"""Evaluate the market regime classifier out of sample over recorded closed candles.

Usage: python scripts/market_regime_eval.py --candles PATH [--window 20]
       [--horizon 5] [--min-samples 5] [--min-regimes 2]
       [--discrimination-threshold-pct 0] [--max-candles 20000]
       [--format json|text]

The command is fully offline. It reads a JSONL of already-recorded closed candles
(one object per line with a numeric ``ts`` and a positive ``close``) and reports
whether the five-state regime label separates forward returns out of sample.
Each label window is classified from its own bars only and its outcome is measured
strictly after the window, so no label can see its own result.

Nothing here contacts an exchange, loads credentials, or imports a broker, runner,
or order path. The output is research evidence: it never authorizes wiring, model
promotion, or an order, and it makes no significance or profitability claim.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.market_regime_evaluation import (  # noqa: E402
    evaluate_regime_out_of_sample,
)

EXIT_OK = 0
EXIT_INVALID_INPUT = 2
DEFAULT_MAX_CANDLES = 20000


class InputError(Exception):
    """Recorded candle input is missing, malformed, or out of bounds."""


def load_candles(path, max_candles):
    """Read bounded JSONL candles; every malformed line fails closed."""
    if not isinstance(max_candles, int) or isinstance(max_candles, bool) or max_candles < 1:
        raise InputError("max-candles must be a positive integer")
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError as exc:
        raise InputError("cannot read candles file: %s" % exc.__class__.__name__)
    records = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            raise InputError("candles line %d is not valid JSON" % number)
        if not isinstance(record, dict):
            raise InputError("candles line %d is not a JSON object" % number)
        records.append(record)
        if len(records) > max_candles:
            raise InputError("candles file exceeds max-candles=%d" % max_candles)
    if not records:
        raise InputError("candles file contains no records")
    return records


def build_payload(candles_path, max_candles, options):
    candles = load_candles(candles_path, max_candles)
    payload = evaluate_regime_out_of_sample(candles, **options)
    payload["inputs"] = {"candles_path": candles_path, "candles_loaded": len(candles),
                         "max_candles": max_candles}
    return payload


def _render_text(payload):
    coverage, baseline = payload["coverage"], payload["baseline"]
    lines = [
        "Bitpin market regime out-of-sample evaluation (research only)",
        "Execution: research_only (orders authorized: %s)"
        % bool(payload["order_authorized"]),
        "Wiring decision: %s (promotion authorized: %s)"
        % (payload["wiring_decision"], bool(payload["promotion_authorized"])),
        "Candles: %d; windows evaluated: %d; windows dropped for an incomplete "
        "horizon: %d" % (coverage["candles"], coverage["windows_evaluated"],
                         coverage["windows_dropped_incomplete_horizon"]),
        "Baseline forward return: %s over %d windows"
        % (_pct(baseline["mean_forward_return_pct"]), baseline["windows"]),
        "Per-regime forward return:",
    ]
    for row in payload["regimes"]:
        lines.append(
            "  %-8s windows=%d sufficient=%s mean=%s lift=%s"
            % (row["regime"], row["windows"], row["sample_sufficient"],
               _pct(row["mean_forward_return_pct"]), _pct(row["lift_vs_baseline_pct"])))
    lines.append("")
    lines.append(
        "This report is research evidence over recorded candles. It is not a "
        "profit estimate, trade signal, or order authorization.")
    return "\n".join(lines)


def _pct(value):
    return "n/a" if value is None else "%.4f%%" % value


def _invalid(error):
    return {"status": "invalid_input", "error": error,
            "research_only": True, "order_authorized": False,
            "promotion_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candles", required=True,
                        help="JSONL of recorded closed candles (ts, close)")
    parser.add_argument("--window", type=int, default=20,
                        help="closed bars per label window (>= 3)")
    parser.add_argument("--horizon", type=int, default=5,
                        help="bars after the window used to measure the outcome (>= 1)")
    parser.add_argument("--min-samples", type=int, default=5,
                        help="evaluated windows a regime needs to be summarised (>= 1)")
    parser.add_argument("--min-regimes", type=int, default=2,
                        help="regimes with a sufficient sample before a decision (>= 2)")
    parser.add_argument("--discrimination-threshold-pct", type=float, default=0.0,
                        help="mean-return spread that counts as observed discrimination")
    parser.add_argument("--max-candles", type=int, default=DEFAULT_MAX_CANDLES,
                        help="hard bound on recorded candles read")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)

    options = {
        "window": args.window, "horizon": args.horizon,
        "min_samples": args.min_samples, "min_regimes": args.min_regimes,
        "discrimination_threshold_pct": args.discrimination_threshold_pct,
    }
    try:
        payload = build_payload(args.candles, args.max_candles, options)
    except (InputError, ValueError) as exc:
        print(json.dumps(_invalid(str(exc)), ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT

    if args.format == "text":
        print(_render_text(payload))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
