"""Project a saved memecoin research report onto paper fill intents.

Usage: python scripts/paper_intent_project.py --report PATH --quote-asset IRT \
           --budget-quote DECIMAL [--out PATH] [--max-positions N] \
           [--allocation-pct FRACTION] [--format json|text]

The command is fully offline and read-only: it reads one JSON research report
written by ``scripts/memecoin_research.py --format json`` and writes the JSONL
intent file that ``scripts/paper_fill_sim.py --intents`` requires. Before this
adapter existed, the simulator demanded a hand-authored file that no product
command produced.

``--budget-quote`` is mandatory. The per-row notional is the decision's own
``budget_quote`` truncated to eight decimal places, so a projection can never
spend more than the caller named, and ``decision_at`` is the report's real
``generated_at``. A report with no usable timestamp, a non-positive budget, or an
invalid quote asset is refused by name and ``--out`` is not written -- a refusal
never leaves a partial intent file behind.

Every emitted row carries exactly ``INTENT_FIELDS`` from
``bitpin.paper_fill_simulation`` and declares ``execution_mode="paper_only"`` and
``order_authorized=false``. Nothing here contacts an exchange, loads credentials,
or authorizes an order.

Exit codes: 0 = intents written, 2 = invalid input, 4 = nothing to project,
5 = refused.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.paper_intent_projection import (  # noqa: E402
    REFUSAL_STATUSES, STATUS_PROJECTED, intents_to_jsonl, project_paper_intents,
)

EXIT_OK = 0
EXIT_INVALID_INPUT = 2
EXIT_NOTHING_TO_PROJECT = 4
EXIT_REFUSED = 5

MAX_REPORT_BYTES = 32 * 1024 * 1024


class InputError(Exception):
    """Raised when the report or an argument cannot be used."""


def read_report(path):
    """Read one research report JSON document, bounded in size."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_REPORT_BYTES + 1)
    except OSError as exc:
        raise InputError("cannot read report: %s" % exc.strerror)
    if len(raw) > MAX_REPORT_BYTES:
        raise InputError("report exceeds the %d byte bound" % MAX_REPORT_BYTES)
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise InputError("report is not valid UTF-8 JSON")
    if not isinstance(document, dict):
        raise InputError("report JSON is not an object")
    return document


def write_intents(path, intents):
    """Write the intent JSONL atomically, so a refusal never leaves a partial file."""
    payload = intents_to_jsonl(intents).encode("utf-8")
    temporary = path + ".tmp"
    with open(temporary, "wb") as handle:
        handle.write(payload)
    os.replace(temporary, path)


def render_text(projection):
    lines = [
        "paper intent projection: status=%s" % projection["status"],
        "reason: %s" % projection["reason"],
        "quote_asset=%s budget_quote=%s decision_at=%s" % (
            projection["quote_asset"], projection["budget_quote"],
            projection["decision_at"]),
        "shortlist_rows=%s emitted_count=%s max_positions=%s allocation_pct=%s" % (
            projection["shortlist_rows"], projection["emitted_count"],
            projection["max_positions"], projection["allocation_pct"]),
    ]
    for row in projection["intents"]:
        lines.append("intent: %s notional_quote=%s" % (row["symbol"], row["notional_quote"]))
    for row in projection["skipped"]:
        lines.append("skipped: %s reason=%s" % (row["symbol"], row["reason"]))
    lines.append("execution_mode=%s order_authorized=%s profitability_claim=%s" % (
        projection["execution_mode"], projection["order_authorized"],
        projection["profitability_claim"]))
    lines.append("limitations:")
    lines.extend("  - " + item for item in projection["limitations"])
    return "\n".join(lines)


def _positive_fraction(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("allocation must be a number")
    if not 0 < value <= 1:
        raise argparse.ArgumentTypeError("allocation must be in (0, 1]")
    return text


def _positive_int(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("must be an integer")
    if not 1 <= value <= 100:
        raise argparse.ArgumentTypeError("must be between 1 and 100")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, metavar="PATH",
                        help="saved memecoin research report JSON")
    parser.add_argument("--quote-asset", required=True, metavar="ASSET",
                        help="quote asset selecting one paper cash pool, e.g. IRT")
    parser.add_argument("--budget-quote", required=True, metavar="DECIMAL",
                        help="explicit positive quote budget; never invented")
    parser.add_argument("--out", default=None, metavar="PATH",
                        help="write the intents JSONL here for --intents")
    parser.add_argument("--max-positions", type=_positive_int, default=5, metavar="N")
    parser.add_argument("--allocation-pct", type=_positive_fraction,
                        default="0.10", metavar="FRACTION")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)

    try:
        report = read_report(args.report)
    except InputError as exc:
        sys.stderr.write("invalid input: %s\n" % exc)
        return EXIT_INVALID_INPUT

    projection = project_paper_intents(
        report, args.quote_asset, args.budget_quote,
        max_positions=args.max_positions, allocation_pct=args.allocation_pct)

    if projection["status"] in REFUSAL_STATUSES:
        print(render_text(projection) if args.format == "text"
              else json.dumps(projection, sort_keys=True, ensure_ascii=False, indent=2))
        return EXIT_REFUSED

    if args.out is not None:
        try:
            write_intents(args.out, projection["intents"])
        except OSError as exc:
            sys.stderr.write("invalid input: cannot write intents: %s\n" % exc.strerror)
            return EXIT_INVALID_INPUT

    print(render_text(projection) if args.format == "text"
          else json.dumps(projection, sort_keys=True, ensure_ascii=False, indent=2))
    return EXIT_OK if projection["status"] == STATUS_PROJECTED and projection["intents"] \
        else EXIT_NOTHING_TO_PROJECT


if __name__ == "__main__":
    raise SystemExit(main())
