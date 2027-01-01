"""Aggregate one paper-only staged-fill ledger into a read-only evidence report.

Usage: python scripts/paper_ledger_report.py --ledger PATH [--format json|text]
       [--min-records N] [--confidence-z Z]

The command is fully offline and read-only. It opens the append-only JSONL ledger
written by ``scripts/paper_fill_sim.py --ledger`` through
``bitpin.paper_fill_simulation.JsonlPaperFillLedger.inspect()`` and aggregates the
economic fields the ledger actually stores: ``spent_quote``, ``received_quote``,
``entry_fee_quote``, ``exit_fee_quote``, ``net_quote``, and
``total_round_trip_cost_bps``. Derived evidence is reported where the ledger can
support it: gross traded turnover (``sum(spent_quote) + sum(received_quote)``),
gross and net percentage returns over deployed notional
(``gross_return_ratio``, ``net_return_ratio``, and their difference
``fee_share_ratio``), the maximum peak-to-trough decline of the cumulative
realized ``net_quote`` curve, win/loss counts with the profit-to-loss ratio, and a
declared normal-approximation confidence interval over per-record ``net_quote``.

Two metrics are deliberately not reported, because the ledger cannot express
them: a fill rate (the ledger only accepts ``filled`` and ``partial_fill``
records, so no attempted or refused intent population exists) and a benchmark
excess return (no benchmark series is recorded). The return ratios are returns
over the quote notional the records deployed -- they are not a return on capital,
which would need wallet equity the ledger does not hold.

Every aggregate is ``None`` rather than zero when the ledger is empty, when the
sample is below ``--min-records``, and when the ledger is corrupt or truncated.
Corrupt lines are excluded from the record list by ``inspect()``, so aggregating
what remains would describe incomplete evidence; the command therefore refuses.
A return ratio is also ``None``, never zero or infinite, whenever
``sum(spent_quote)`` is not positive.

Exit codes: 0 = ok, 2 = invalid input, 4 = empty or insufficient sample,
5 = refused (corrupt, truncated, or unreadable ledger). Nothing here contacts an
exchange, loads credentials, mutates the ledger, or authorizes an order. Every
output keeps ``execution_mode="paper_only"``, ``order_authorized=false``, and
``profitability_claim=false``.
"""
import argparse
import json
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.paper_ledger_report import (  # noqa: E402
    DEFAULT_CONFIDENCE_Z, DEFAULT_MIN_RECORDS, STATUS_EMPTY,
    STATUS_INSUFFICIENT_SAMPLE, STATUS_OK, STATUS_REFUSED_CORRUPT_LEDGER,
    STATUS_REFUSED_UNREADABLE_LEDGER, build_report, render_text,
)

EXIT_OK = 0
EXIT_INVALID_INPUT = 2
EXIT_NOT_MEASURED = 4
EXIT_REFUSED = 5

STATUS_EXIT_CODES = {
    STATUS_OK: EXIT_OK,
    STATUS_EMPTY: EXIT_NOT_MEASURED,
    STATUS_INSUFFICIENT_SAMPLE: EXIT_NOT_MEASURED,
    STATUS_REFUSED_CORRUPT_LEDGER: EXIT_REFUSED,
    STATUS_REFUSED_UNREADABLE_LEDGER: EXIT_REFUSED,
}


def _decimal_arg(text):
    try:
        value = Decimal(text.strip())
    except Exception:
        raise argparse.ArgumentTypeError("expected a decimal string")
    if not value.is_finite():
        raise argparse.ArgumentTypeError("expected a finite decimal string")
    return value


def _positive_int(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("expected an integer")
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return value


def _confidence_z_arg(text):
    value = _decimal_arg(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("expected a positive decimal")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True, metavar="PATH",
                        help="append-only JSONL ledger of simulated paper fills")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    parser.add_argument("--min-records", type=_positive_int,
                        default=DEFAULT_MIN_RECORDS, metavar="N",
                        help="minimum sample size before an aggregate is reported")
    parser.add_argument("--confidence-z", type=_confidence_z_arg,
                        default=Decimal(DEFAULT_CONFIDENCE_Z), metavar="Z",
                        help="z multiplier for the declared confidence interval")
    args = parser.parse_args(argv)

    try:
        report = build_report(args.ledger, min_records=args.min_records,
                              confidence_z=args.confidence_z)
    except ValueError as exc:
        print(json.dumps({
            "status": "invalid_input", "error": str(exc),
            "execution_mode": "paper_only", "order_authorized": False,
        }, ensure_ascii=False, indent=2))
        return EXIT_INVALID_INPUT

    if args.format == "text":
        print(render_text(report))
    else:
        print(json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2))
    return STATUS_EXIT_CODES[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
