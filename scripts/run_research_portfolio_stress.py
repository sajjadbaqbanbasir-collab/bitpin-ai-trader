"""Run research-report-driven portfolio stress analysis offline and paper-only."""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bitpin.market_replay import JournalReplayReader, ReplayError
from bitpin.portfolio_replay import (
    PortfolioReplayError,
    run_research_report_portfolio_stress_suite,
)


def _load_json(path, label):
    source_path = Path(path).expanduser().resolve(strict=True)
    if not source_path.is_file():
        raise ValueError("%s must be a regular file" % label)
    if source_path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("%s exceeds the 4 MiB input limit" % label)
    with source_path.open("r", encoding="utf-8") as source:
        return json.load(source), source_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", help="validated public Bitpin market JSONL journal")
    parser.add_argument("research_report", help="JSON research report with paper shortlist")
    parser.add_argument("scenarios", help="JSON array of named stress scenarios")
    parser.add_argument("--quote", required=True, help="single quote asset, e.g. IRT or USDT")
    parser.add_argument("--initial-cash", required=True, type=float)
    parser.add_argument("--max-positions", type=int, default=5)
    parser.add_argument("--allocation-pct", type=float, default=0.10)
    parser.add_argument("--latency-seconds", type=float, default=0)
    parser.add_argument("--max-book-age-seconds", type=float, default=5)
    parser.add_argument("--fee", type=float, default=0.0035)
    parser.add_argument("-o", "--output", default="-")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)

    try:
        quote = args.quote.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{2,12}", quote):
            raise ValueError("quote asset is invalid")
        report, report_path = _load_json(args.research_report, "research report")
        scenarios, scenarios_path = _load_json(args.scenarios, "scenarios")
        if not isinstance(report, dict):
            raise ValueError("research report must be a JSON object")
        if not isinstance(scenarios, list) or not scenarios:
            raise ValueError("scenarios must be a non-empty JSON array")
        journal_path = Path(args.journal).expanduser().resolve(strict=True)
        if not journal_path.is_file():
            raise ValueError("journal must be a regular file")
        if len({journal_path, report_path, scenarios_path}) != 3:
            raise ValueError("journal, report and scenarios must be different files")

        replay_source = JournalReplayReader(str(journal_path)).read()
        result = run_research_report_portfolio_stress_suite(
            report, replay_source.events, quote, args.initial_cash, scenarios,
            max_positions=args.max_positions, allocation_pct=args.allocation_pct,
            latency_seconds=args.latency_seconds,
            max_book_age_seconds=args.max_book_age_seconds, fee=args.fee,
        )
        result["journal_records_read"] = replay_source.records_read
        result["duplicate_trade_records"] = replay_source.duplicate_trade_records
        result["journal_continuity"] = replay_source.continuity
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"

        if args.output == "-":
            sys.stdout.write(rendered)
            return 0
        output_path = Path(args.output).expanduser().resolve()
        if output_path in (journal_path, report_path, scenarios_path):
            raise ValueError("output must not overwrite an input file")
        if output_path.exists() and not args.overwrite:
            raise FileExistsError("output exists; pass --overwrite to replace it")
        if not output_path.parent.is_dir():
            raise ValueError("output directory does not exist")
        with output_path.open("w", encoding="utf-8", newline="") as destination:
            destination.write(rendered)
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError,
            ReplayError, PortfolioReplayError) as exc:
        print("research portfolio stress failed: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
