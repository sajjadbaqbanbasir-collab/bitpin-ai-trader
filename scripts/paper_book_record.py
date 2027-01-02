"""Record public Bitpin order books for offline paper-fill replay.

Example:
  python scripts/paper_book_record.py --symbols DOGE_USDT,BTC_IRT --journal data/books.jsonl
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.api import BitpinClient  # noqa: E402
from bitpin.market_journal import JsonlMarketJournal  # noqa: E402
from bitpin.public_book_record import record_public_books  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", required=True,
                        help="comma-separated active Bitpin symbols (IRT/USDT)")
    parser.add_argument("--journal", required=True, metavar="PATH",
                        help="local append-only JSONL market journal")
    parser.add_argument("--depth-levels", type=int, default=20)
    parser.add_argument("--max-symbols", type=int, default=100)
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    try:
        # No credentials are accepted or loaded; this client is used only for public GETs.
        client = BitpinClient(timeout=5, max_retries=1, backoff_base=1.0, backoff_max=1.0)
        journal = JsonlMarketJournal(args.journal, clock=time.time)
        result = record_public_books(
            client, journal, symbols, depth_levels=args.depth_levels,
            max_symbols=args.max_symbols, clock=time.time)
    except Exception as exc:
        result = {
            "status": "no_records",
            "error": type(exc).__name__,
            "recorded_symbols": [],
            "refusals": [],
            "recorded_count": 0,
            "refused_count": len(symbols),
            "execution_mode": "paper_only",
            "order_authorized": False,
            "profitability_claim": False,
        }
    if args.format == "text":
        print("paper book recorder: status=%s recorded=%d refused=%d" %
              (result["status"], result["recorded_count"], result["refused_count"]))
        for row in result["refusals"]:
            print("refused: %s %s" % (row.get("symbol") or "unknown", row["status"]))
        print("execution_mode=paper_only order_authorized=False profitability_claim=False")
    else:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if result["recorded_count"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
