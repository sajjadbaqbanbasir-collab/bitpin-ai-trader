"""Aggregate one paper-only intent-outcome journal into a read-only evidence report.

Usage: python scripts/paper_intent_report.py --journal PATH [--format json|text]

The command is fully offline and read-only. It opens the append-only JSONL
journal written by ``scripts/paper_fill_sim.py --intent-journal`` through
``bitpin.paper_intent_journal.read_intent_journal`` and reports the fill,
partial-fill and refusal rates that ``aggregate_intent_outcomes`` already
computes over the attempted-intent denominator. Without this reader the journal
was write-only evidence: the rates existed in code but no command could produce
them.

Every rate carries its ``denominator`` and an ``unavailable_reason``. An
existing journal with no rows reports ``null`` rates with
``unavailable_reason="no_attempted_intents"`` -- never ``0``, because a zero rate
over an empty population would claim a measurement that was never made.

A journal that cannot be opened, is not a regular single-link file, or exceeds
the journal size cap is refused as ``refused_unreadable_journal``. A journal
whose rows disagree with their own schema, hash, or attempt identity -- including
a truncated final line, a tampered record, and a duplicated attempt id -- is
refused as ``refused_corrupt_journal``. A refusal prints the reader's exact
``refused_journal_*`` name and no rate at all, so incomplete evidence can never
be read as a complete measurement.

Exit codes: 0 = ok, 4 = empty journal (not measured), 5 = refused (unreadable or
corrupt). Nothing here contacts an exchange, loads credentials, mutates the
journal, or authorizes an order. Every output keeps
``execution_mode="paper_only"``, ``order_authorized=false``, and
``profitability_claim=false``.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bitpin.paper_intent_journal import (  # noqa: E402
    IntentJournalError, report_from_path,
)

REPORT_SCHEMA_VERSION = 1

STATUS_OK = "ok"
STATUS_EMPTY = "empty"
STATUS_REFUSED_UNREADABLE_JOURNAL = "refused_unreadable_journal"
STATUS_REFUSED_CORRUPT_JOURNAL = "refused_corrupt_journal"

EXIT_OK = 0
EXIT_NOT_MEASURED = 4
EXIT_REFUSED = 5

STATUS_EXIT_CODES = {
    STATUS_OK: EXIT_OK,
    STATUS_EMPTY: EXIT_NOT_MEASURED,
    STATUS_REFUSED_UNREADABLE_JOURNAL: EXIT_REFUSED,
    STATUS_REFUSED_CORRUPT_JOURNAL: EXIT_REFUSED,
}

RATE_KEYS = ("fill_rate", "refusal_rate", "partial_fill_rate")
COUNT_KEYS = ("attempted", "filled", "partial_fill", "refused")

# A journal that cannot be opened, is not a regular single-link file, or exceeds
# the size cap is missing evidence. Every other reader refusal means a row on
# disk contradicts its own recorded schema or hash.
UNREADABLE_ERROR_PREFIXES = (
    "refused_journal_read:",
    "refused_journal_path_type",
    "refused_journal_size_limit",
)

LIMITATIONS = [
    "Rates describe recorded simulator outcomes under recorded snapshot and cost assumptions.",
    "They are not live-market fill rates, a profit estimate, or an order authorization.",
]


def _unavailable_rate(reason):
    return {"value": None, "denominator": None, "unavailable_reason": reason}


def _classify(name):
    return (STATUS_REFUSED_UNREADABLE_JOURNAL
            if name.startswith(UNREADABLE_ERROR_PREFIXES)
            else STATUS_REFUSED_CORRUPT_JOURNAL)


def _envelope(path):
    return {
        "report_schema_version": REPORT_SCHEMA_VERSION,
        "journal_path": os.fspath(path),
        "status": None,
        "status_reason": None,
        "error": None,
        "attempted": None,
        "filled": None,
        "partial_fill": None,
        "refused": None,
        "refused_by_status": None,
        "fill_rate": None,
        "refusal_rate": None,
        "partial_fill_rate": None,
        "basis": "attempted_intents",
        "partial_fill_counts_as_filled": True,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "profitability_claim": False,
        "limitations": list(LIMITATIONS),
    }


def build_report(path):
    """Read and aggregate one journal; a refusal carries no count and no rate."""
    report = _envelope(path)
    try:
        aggregate = report_from_path(path)
    except IntentJournalError as exc:
        name = str(exc)
        report.update({
            "status": _classify(name),
            "status_reason": "journal_refused",
            "error": name,
        })
        for key in RATE_KEYS:
            report[key] = _unavailable_rate("journal_refused")
        return report
    report.update({
        "status": STATUS_OK if aggregate["attempted"] else STATUS_EMPTY,
        "status_reason": ("recorded_attempted_intents" if aggregate["attempted"]
                          else "no_attempted_intents"),
        "refused_by_status": dict(aggregate["refused_by_status"]),
        "partial_fill_counts_as_filled": aggregate["partial_fill_counts_as_filled"],
        "limitations": list(aggregate["limitations"]),
    })
    for key in COUNT_KEYS:
        report[key] = aggregate[key]
    for key in RATE_KEYS:
        report[key] = dict(aggregate[key])
    return report


def render_json(report):
    return json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2)


def _format_rate(block):
    if block["value"] is None:
        return "unavailable(%s)" % block["unavailable_reason"]
    return "%.6f (n=%s)" % (block["value"], block["denominator"])


def render_text(report):
    """Render the same report as short human-readable lines."""
    lines = [
        "paper intent journal report: status=%s" % report["status"],
        "reason: %s" % report["status_reason"],
        "journal=%s" % report["journal_path"],
        "basis=%s execution_mode=%s order_authorized=%s profitability_claim=%s" % (
            report["basis"], report["execution_mode"], report["order_authorized"],
            report["profitability_claim"]),
    ]
    if report["error"] is not None:
        lines.append("error: %s" % report["error"])
    else:
        lines.append("attempted=%s filled=%s partial_fill=%s refused=%s" % tuple(
            report[key] for key in COUNT_KEYS))
        for key in RATE_KEYS:
            lines.append("%s=%s" % (key, _format_rate(report[key])))
        refused = report["refused_by_status"]
        if refused:
            lines.append("refused_by_status: " + " ".join(
                "%s=%s" % (status, refused[status]) for status in sorted(refused)))
        else:
            lines.append("refused_by_status: none")
    lines.append("limitations:")
    lines.extend("  - " + item for item in report["limitations"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", required=True, metavar="PATH",
                        help="append-only JSONL journal of paper intent outcomes")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)

    report = build_report(args.journal)
    print(render_text(report) if args.format == "text" else render_json(report))
    return STATUS_EXIT_CODES[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
