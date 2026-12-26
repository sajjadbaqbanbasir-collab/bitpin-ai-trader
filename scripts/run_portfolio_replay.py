"""Run an offline paper portfolio replay from a validated Bitpin JSONL journal."""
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
    build_portfolio_replay_report,
    simulate_portfolio_replay,
)


def _load_json(path):
    source_path = Path(path).expanduser().resolve(strict=True)
    if not source_path.is_file():
        raise ValueError("input must be a regular file")
    with source_path.open("r", encoding="utf-8") as source:
        return json.load(source), source_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", help="validated public Bitpin market JSONL journal")
    parser.add_argument("decisions", help="JSON array of historical paper intents")
    parser.add_argument("--quote", required=True, help="single quote asset, e.g. IRT or USDT")
    parser.add_argument("--initial-cash", required=True, type=float,
                        help="starting cash in the selected quote asset")
    parser.add_argument("--latency-seconds", type=float, default=0)
    parser.add_argument("--max-book-age-seconds", type=float, default=5)
    parser.add_argument("--fee", type=float, default=0.0035)
    parser.add_argument("-o", "--output", default="-",
                        help="JSON report destination (default: stdout)")
    parser.add_argument("--panel-report",
                        help="also save the dashboard-compatible report to this path")
    parser.add_argument("--overwrite", action="store_true",
                        help="allow replacing an existing output file")
    args = parser.parse_args(argv)

    try:
        quote = args.quote.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{2,12}", quote):
            raise ValueError("quote asset is invalid")
        decisions, decisions_path = _load_json(args.decisions)
        if not isinstance(decisions, list) or not decisions:
            raise ValueError("decisions must be a non-empty JSON array")
        for index, decision in enumerate(decisions):
            if not isinstance(decision, dict):
                raise ValueError("decision %d must be an object" % index)
            symbol = decision.get("symbol")
            if not isinstance(symbol, str) or not symbol.endswith("_" + quote):
                raise ValueError(
                    "decision %d does not belong to quote asset %s" % (index, quote)
                )

        journal_path = Path(args.journal).expanduser().resolve(strict=True)
        if not journal_path.is_file():
            raise ValueError("journal must be a regular file")
        if journal_path == decisions_path:
            raise ValueError("journal and decisions paths must be different")

        replay_source = JournalReplayReader(str(journal_path)).read()
        replay = simulate_portfolio_replay(
            replay_source.events, decisions, args.initial_cash,
            latency_seconds=args.latency_seconds,
            max_book_age_seconds=args.max_book_age_seconds,
            fee=args.fee,
        )
        report = build_portfolio_replay_report(replay)
        report["quote_asset"] = quote
        report["journal_records_read"] = replay_source.records_read
        report["duplicate_trade_records"] = replay_source.duplicate_trade_records
        report["journal_continuity"] = replay_source.continuity
        rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"

        if args.output == "-":
            sys.stdout.write(rendered)
        destinations = []
        if args.output != "-":
            destinations.append(Path(args.output).expanduser().resolve())
        if args.panel_report:
            destinations.append(Path(args.panel_report).expanduser().resolve())
        if len(set(destinations)) != len(destinations):
            raise ValueError("output and panel report paths must be different")
        for output_path in destinations:
            if output_path in (journal_path, decisions_path):
                raise ValueError("output must not overwrite an input file")
            if output_path.exists() and not args.overwrite:
                raise FileExistsError("output exists; pass --overwrite to replace it")
            if not output_path.parent.is_dir():
                raise ValueError("output directory does not exist")
        for output_path in destinations:
            with output_path.open("w", encoding="utf-8", newline="") as destination:
                destination.write(rendered)
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError,
            ReplayError, PortfolioReplayError) as exc:
        print("paper portfolio replay failed: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
