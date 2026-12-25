"""Export a completed paper portfolio replay JSON report to spreadsheet-safe CSV."""
import argparse
import json
import sys
from pathlib import Path

# Support direct execution as ``python scripts/export_portfolio_replay.py``.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bitpin.portfolio_replay import (
    PortfolioReplayError,
    portfolio_replay_report_to_csv,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="path to a JSON report produced by build_portfolio_replay_report")
    parser.add_argument("-o", "--output", default="-",
                        help="CSV destination (default: stdout; use '-' for stdout)")
    parser.add_argument("--overwrite", action="store_true",
                        help="allow replacing an existing output file")
    args = parser.parse_args(argv)

    try:
        input_path = Path(args.input).expanduser().resolve(strict=True)
        if not input_path.is_file():
            raise ValueError("input must be a regular file")
        with input_path.open("r", encoding="utf-8") as source:
            report = json.load(source)
        rendered = portfolio_replay_report_to_csv(report)

        if args.output == "-":
            sys.stdout.write(rendered)
            return 0

        output_path = Path(args.output).expanduser().resolve()
        if output_path == input_path:
            raise ValueError("input and output paths must be different")
        if output_path.exists() and not args.overwrite:
            raise FileExistsError("output exists; pass --overwrite to replace it")
        if not output_path.parent.is_dir():
            raise ValueError("output directory does not exist")
        with output_path.open("w", encoding="utf-8", newline="") as destination:
            destination.write(rendered)
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError,
            PortfolioReplayError) as exc:
        print("portfolio CSV export failed: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
