"""Create paper-only JSONL intents from a saved memecoin research JSON report."""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.research_paper_intents import (  # noqa: E402
    ResearchPaperIntentError, build_research_paper_intents,
)

MAX_REPORT_BYTES = 64 * 1024 * 1024


def _positive_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("expected a positive finite number")
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("expected a positive finite number")
    return number


def _read_report(path):
    try:
        if os.path.getsize(path) > MAX_REPORT_BYTES:
            raise ValueError("report exceeds input size bound")
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ResearchPaperIntentError("cannot read research report: %s" % type(exc).__name__)


def _write_new_file(path, content):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", help="saved JSON from memecoin_research.py --format json")
    parser.add_argument("--quote-asset", required=True, help="quote asset, e.g. IRT or USDT")
    parser.add_argument("--quote-cash", required=True, type=_positive_number,
                        help="explicit virtual quote-cash budget; never reads an account")
    parser.add_argument("--max-positions", type=int, default=5)
    parser.add_argument("--allocation-pct", type=_positive_number, default=0.10)
    parser.add_argument("--fee", type=_positive_number, default=0.0035)
    parser.add_argument("--output", help="new JSONL path; omitted means stdout")
    args = parser.parse_args(argv)
    try:
        report = _read_report(args.report)
        intents = build_research_paper_intents(
            report, args.quote_asset, args.quote_cash,
            max_positions=args.max_positions,
            allocation_pct=args.allocation_pct, fee=args.fee,
        )
        content = "".join(
            json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n"
            for row in intents
        )
        if args.output:
            _write_new_file(args.output, content)
        else:
            sys.stdout.write(content)
        return 0
    except (ResearchPaperIntentError, OSError, ValueError) as exc:
        print("paper intent projection refused: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
