"""Read-only aggregate evidence report over the paper-only staged fill ledger.

``bitpin.paper_fill_simulation.JsonlPaperFillLedger`` writes validated,
integrity-hashed paper-only fill records, and ``inspect()`` returns them as a flat
list. Nothing aggregated that evidence, so the paper broker's ledger was
write-only. This module is the read side: it never appends, never repairs, never
authorizes an order, and refuses to average incomplete evidence.

Four constraints are designed in rather than discovered later:

1. The ledger stores only ``filled`` and ``partial_fill`` records -- a refused
   intent cannot be written at all -- so no fill rate, refusal rate, or
   intent-level win rate is derivable and none is claimed.
2. The ledger records no benchmark price series and no wallet equity, so no
   excess return over a benchmark is claimed and no percentage return on capital
   is computed. What *is* computed is a return over the quote notional the
   records actually deployed, and it is named that way so it cannot be read as a
   portfolio return.
3. ``inspect()`` lists corrupt and truncated lines while excluding them from
   ``records``; a report that ignored that status would average an incomplete
   ledger. Every aggregate is therefore ``None`` whenever the ledger is not
   clean.
4. Records are stored as JSON floats; every aggregate is computed on
   ``Decimal(str(value))`` so no float addition leaks into a reported total.

The module imports no exchange client, broker, runner, wallet, notification,
network, or credential code and reads the ledger through a read-only handle.
"""
from decimal import Decimal, ROUND_HALF_UP, localcontext
import json

from .paper_fill_simulation import (
    STATUS_FILLED, STATUS_PARTIAL_FILL, JsonlPaperFillLedger, PaperFillLedgerError,
)

REPORT_SCHEMA_VERSION = 2

STATUS_OK = "ok"
STATUS_EMPTY = "empty"
STATUS_INSUFFICIENT_SAMPLE = "insufficient_sample"
STATUS_REFUSED_CORRUPT_LEDGER = "refused_corrupt_ledger"
STATUS_REFUSED_UNREADABLE_LEDGER = "refused_unreadable_ledger"
STATUSES = frozenset({
    STATUS_OK, STATUS_EMPTY, STATUS_INSUFFICIENT_SAMPLE,
    STATUS_REFUSED_CORRUPT_LEDGER, STATUS_REFUSED_UNREADABLE_LEDGER,
})

DEFAULT_MIN_RECORDS = 5
DEFAULT_CONFIDENCE_Z = "1.96"
CONFIDENCE_METHOD = "normal_approximation_z_times_sample_std_over_sqrt_n"

QUOTE_UNIT = "quote_asset_units"
COST_BPS_UNIT = "basis_points"

ECONOMIC_FIELDS = (
    "spent_quote", "received_quote", "entry_fee_quote", "exit_fee_quote", "net_quote",
)
COST_FIELD = "total_round_trip_cost_bps"
RECORD_FIELDS = (
    "fill_id", "symbol", "status", "partial_fill", "recorded_at", "decision_at",
    "target_notional_quote", "spent_quote", "received_quote", "entry_fee_quote",
    "exit_fee_quote", "net_quote", "total_round_trip_cost_bps",
)
_DECIMAL_FIELDS = ECONOMIC_FIELDS + (COST_FIELD, "target_notional_quote")

INTENT_OUTCOME_COVERAGE = "unavailable_from_ledger"
INTENT_OUTCOME_REASON = (
    "the ledger only accepts filled and partial_fill results, so gate refusals and "
    "unfilled intents are never written; a fill rate, a refusal rate, and a win rate "
    "over intents cannot be derived from it and are not reported"
)
BENCHMARK_COVERAGE = "unavailable_from_ledger"
BENCHMARK_REASON = (
    "the ledger records no benchmark price series and no wallet equity, so no excess "
    "return over a benchmark and no percentage return on capital are reported"
)

RETURN_BASIS = "deployed_notional_quote"
RETURN_UNAVAILABLE_REASON = (
    "sum(spent_quote) is not positive, so a ratio over deployed notional has no "
    "denominator; gross_return_ratio, net_return_ratio, and fee_share_ratio are "
    "reported as null rather than as zero, infinite, or NaN"
)

LIMITATIONS = (
    "counts and every aggregate cover only the fills present in this ledger; the "
    "ledger is not a population of attempted intents",
    "no fill rate, refusal rate, or win rate over intents is derivable or claimed",
    "no benchmark series is recorded, so no benchmark-relative return is claimed",
    "quote amounts are in each symbol's quote-asset units; the ledger stores no "
    "currency identity, so totals across symbols of different quote assets would be "
    "meaningless and are reported only as raw sums of the stored field",
    "drawdown is the maximum peak-to-trough decline of the cumulative realized "
    "net_quote curve starting at zero; it is not an equity-curve drawdown and "
    "ignores unrealized positions",
    "gross_return_ratio is (sum(received_quote) - sum(spent_quote)) / sum(spent_quote) "
    "and net_return_ratio is sum(net_quote) / sum(spent_quote); both are returns over "
    "the quote notional these records deployed, not a portfolio or capital return, so "
    "undeployed capital, unrealized positions, and any benchmark comparison are "
    "excluded",
    "gross_return_ratio - net_return_ratio is the modeled round-trip fee share of "
    "deployed notional, which fee_share_ratio reports directly; the identity holds on "
    "unquantized sums and each ratio is quantized independently",
    "a return ratio is null, never zero and never infinite, whenever "
    "sum(spent_quote) is not positive",
    "the confidence interval is a declared normal approximation (z * s / sqrt(n)) "
    "over per-record net_quote, is not a significance test, and is None below "
    "min_records",
    "each partial_fill record counts as one observation at its simulated filled "
    "size; it is not scaled to the target notional and no unfilled remainder is "
    "inferred",
    "the ledger stores no strategy or model promotion signal; nothing here changes "
    "paper eligibility, risk limits, or order routing",
    "quote-denominated and ratio values are decimal strings; recorded_at and "
    "decision_at are passed through as the JSON numbers the ledger stored",
)

ASSUMPTIONS = (
    "aggregation order is (recorded_at, fill_id, content_hash) so file order cannot "
    "change any aggregate, including the drawdown curve",
    "the realized net_quote curve starts at zero before the first recorded fill",
    "median of an even-sized sample is the mean of the two middle values",
    "profit_to_loss_ratio is gross_profit / gross_loss and is None when gross_loss "
    "is zero, never an infinite value",
    "win_ratio is the count of records with net_quote > 0 divided by the sample size",
    "return ratios are computed over sum(spent_quote), not over target_notional_quote "
    "and not over any equity figure; the ledger's identity net_quote = "
    "received_quote - exit_fee_quote - spent_quote - entry_fee_quote is what makes the "
    "gross and net ratios differ by exactly the modeled fee share",
)

_RATIO_QUANTUM = Decimal(1).scaleb(-12)


def _fixed(value):
    """Quantize a derived Decimal to a stable scale without losing the sign."""
    with localcontext() as context:
        context.prec = 60
        return value.quantize(_RATIO_QUANTUM, rounding=ROUND_HALF_UP)


def _text(value):
    """Render a Decimal without exponent notation or scale-only trailing zeros."""
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        return "0"
    return text


def _ratio(numerator, denominator):
    if denominator == 0:
        return None
    with localcontext() as context:
        context.prec = 60
        return _fixed(numerator / denominator)


def _order_key(row):
    record = row["record"]
    return (record["recorded_at"], record["fill_id"], record["content_hash"])


def _row(record):
    decimals = {name: Decimal(str(record[name])) for name in _DECIMAL_FIELDS}
    view = {name: record[name] for name in RECORD_FIELDS if name not in _DECIMAL_FIELDS}
    for name in _DECIMAL_FIELDS:
        view[name] = _text(decimals[name])
    return {"record": record, "decimals": decimals, "view": view}


def _cost_statistics(rows):
    values = sorted(row["decimals"][COST_FIELD] for row in rows)
    count = len(values)
    middle = count // 2
    with localcontext() as context:
        context.prec = 60
        if count % 2:
            median = values[middle]
        else:
            median = (values[middle - 1] + values[middle]) / 2
        total = Decimal(0)
        for value in values:
            total += value
        mean = total / Decimal(count)
    return {
        "min": _text(values[0]),
        "median": _text(_fixed(median)),
        "max": _text(values[-1]),
        "mean": _text(_fixed(mean)),
    }


def _drawdown(rows):
    cumulative = Decimal(0)
    peak = Decimal(0)
    peak_fill_id = None
    worst = Decimal(0)
    worst_peak_fill_id = None
    worst_trough_fill_id = None
    for row in rows:
        cumulative += row["decimals"]["net_quote"]
        if cumulative > peak:
            peak = cumulative
            peak_fill_id = row["record"]["fill_id"]
        decline = peak - cumulative
        if decline > worst:
            worst = decline
            worst_peak_fill_id = peak_fill_id
            worst_trough_fill_id = row["record"]["fill_id"]
    return {
        "max_drawdown_quote": _text(_fixed(worst)),
        "max_drawdown_ratio": _text(_ratio(worst, peak)) if peak > 0 else None,
        "peak_fill_id": worst_peak_fill_id,
        "trough_fill_id": worst_trough_fill_id,
    }


def _profit_to_loss(rows):
    with localcontext() as context:
        context.prec = 60
        gross_profit, gross_loss = _gross_profit_and_loss(rows)
        wins = sum(1 for row in rows if row["decimals"]["net_quote"] > 0)
        losses = sum(1 for row in rows if row["decimals"]["net_quote"] < 0)
        zeros = len(rows) - wins - losses
    return {
        "positive_count": wins,
        "zero_count": zeros,
        "negative_count": losses,
        "win_ratio": _text(_ratio(Decimal(wins), Decimal(len(rows)))),
        "gross_profit_quote": _text(_fixed(gross_profit)),
        "gross_loss_quote": _text(_fixed(gross_loss)),
        "profit_to_loss_ratio": _text(_ratio(gross_profit, gross_loss)),
    }


def _gross_profit_and_loss(rows):
    gross_profit = Decimal(0)
    gross_loss = Decimal(0)
    for row in rows:
        net = row["decimals"]["net_quote"]
        if net > 0:
            gross_profit += net
        elif net < 0:
            gross_loss -= net
    return gross_profit, gross_loss


def _confidence_interval(rows, min_records, z):
    count = len(rows)
    if count < max(2, min_records):
        return None
    with localcontext() as context:
        context.prec = 60
        total = Decimal(0)
        for row in rows:
            total += row["decimals"]["net_quote"]
        mean = total / Decimal(count)
        squared = Decimal(0)
        for row in rows:
            delta = row["decimals"]["net_quote"] - mean
            squared += delta * delta
        variance = squared / Decimal(count - 1)
        deviation = variance.sqrt()
        half_width = z * deviation / Decimal(count).sqrt()
    return {
        "method": CONFIDENCE_METHOD,
        "z": _text(z),
        "sample_size": count,
        "mean_quote": _text(_fixed(mean)),
        "sample_std_quote": _text(_fixed(deviation)),
        "lower_quote": _text(_fixed(mean - half_width)),
        "upper_quote": _text(_fixed(mean + half_width)),
    }


def _return_ratios(sums):
    """Percentage return over the deployed quote notional, or null with no denominator."""
    deployed = sums["spent_quote"]
    if deployed <= 0:
        return {
            "basis": RETURN_BASIS,
            "deployed_notional_quote": _text(deployed),
            "gross_return_ratio": None,
            "net_return_ratio": None,
            "fee_share_ratio": None,
            "unavailable_reason": RETURN_UNAVAILABLE_REASON,
        }
    with localcontext() as context:
        context.prec = 60
        gross = _fixed((sums["received_quote"] - deployed) / deployed)
        net = _fixed(sums["net_quote"] / deployed)
        fee_share = _fixed(
            (sums["entry_fee_quote"] + sums["exit_fee_quote"]) / deployed)
    return {
        "basis": RETURN_BASIS,
        "deployed_notional_quote": _text(deployed),
        "gross_return_ratio": _text(gross),
        "net_return_ratio": _text(net),
        "fee_share_ratio": _text(fee_share),
        "unavailable_reason": None,
    }


def _block(rows, min_records, z):
    with localcontext() as context:
        context.prec = 60
        sums = {}
        for name in ECONOMIC_FIELDS:
            total = Decimal(0)
            for row in rows:
                total += row["decimals"][name]
            sums[name] = total
        turnover = sums["spent_quote"] + sums["received_quote"]
    return {
        "record_count": len(rows),
        "filled_count": sum(
            1 for row in rows if row["record"]["status"] == STATUS_FILLED),
        "partial_fill_count": sum(
            1 for row in rows if row["record"]["status"] == STATUS_PARTIAL_FILL),
        "first_recorded_at": _text(Decimal(str(rows[0]["record"]["recorded_at"]))),
        "last_recorded_at": _text(Decimal(str(rows[-1]["record"]["recorded_at"]))),
        "sums": {name: _text(value) for name, value in sums.items()},
        "turnover": {"gross_traded_quote": _text(turnover)},
        "return_ratios": _return_ratios(sums),
        "round_trip_cost_bps": _cost_statistics(rows),
        "net_quote_distribution": _profit_to_loss(rows),
        "drawdown": _drawdown(rows),
        "confidence_interval": _confidence_interval(rows, min_records, z),
    }


def _report_base(status, reason, min_records, z):
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "status": status,
        "status_reason": reason,
        "ledger_schema_versions": None,
        "record_count": None,
        "filled_count": None,
        "partial_fill_count": None,
        "corrupt_lines": [],
        "truncated_final_line": False,
        "records": [],
        "symbols": None,
        "totals": None,
        "quote_unit": QUOTE_UNIT,
        "cost_bps_unit": COST_BPS_UNIT,
        "config": {
            "min_records": min_records,
            "confidence_z": _text(z),
            "confidence_method": CONFIDENCE_METHOD,
        },
        "intent_outcome_coverage": INTENT_OUTCOME_COVERAGE,
        "intent_outcome_reason": INTENT_OUTCOME_REASON,
        "benchmark_coverage": BENCHMARK_COVERAGE,
        "benchmark_reason": BENCHMARK_REASON,
        "limitations": list(LIMITATIONS),
        "assumptions": list(ASSUMPTIONS),
        "execution_mode": "paper_only",
        "order_authorized": False,
        "profitability_claim": False,
    }


def _validate_options(min_records, confidence_z):
    if type(min_records) is not int or min_records < 1:
        raise ValueError("min_records must be a positive integer")
    try:
        z = Decimal(str(confidence_z))
    except (ValueError, TypeError, ArithmeticError):
        raise ValueError("confidence_z must be a decimal string")
    if not z.is_finite() or z <= 0:
        raise ValueError("confidence_z must be a positive finite decimal")
    return min_records, z


def build_report(path, min_records=DEFAULT_MIN_RECORDS,
                 confidence_z=DEFAULT_CONFIDENCE_Z):
    """Aggregate one paper-fill ledger into a read-only, paper-only evidence report."""
    min_records, z = _validate_options(min_records, confidence_z)
    try:
        state = JsonlPaperFillLedger(path).inspect()
    except PaperFillLedgerError as exc:
        return _report_base(
            STATUS_REFUSED_UNREADABLE_LEDGER,
            "the ledger could not be read safely, so no aggregate is reported: %s"
            % exc, min_records, z)

    report = _report_base(STATUS_OK, "aggregate over clean ledger records",
                          min_records, z)
    report["corrupt_lines"] = list(state["corrupt_lines"])
    report["truncated_final_line"] = bool(state["truncated_final_line"])

    if state["status"] == "corrupt" or state["corrupt_lines"] or \
            state["truncated_final_line"]:
        report["status"] = STATUS_REFUSED_CORRUPT_LEDGER
        report["status_reason"] = (
            "the ledger contains %d corrupt line(s) and truncated_final_line=%s; "
            "corrupt lines are excluded from the record list by inspect(), so any "
            "average over the remaining records would describe incomplete evidence "
            "and every aggregate is refused" % (
                len(state["corrupt_lines"]), str(report["truncated_final_line"]).lower())
        )
        return report

    seen, duplicates = set(), []
    for record in state["records"]:
        if record["fill_id"] in seen:
            duplicates.append(record["fill_id"])
        seen.add(record["fill_id"])
    if duplicates:
        report["status"] = STATUS_REFUSED_CORRUPT_LEDGER
        report["status_reason"] = (
            "%d fill_id value(s) appear more than once, so counting every line would "
            "double-count the same simulated fill; every aggregate is refused until "
            "the duplicate is resolved by hand" % len(set(duplicates)))
        return report

    if not state["records"]:
        report["status"] = STATUS_EMPTY
        report["status_reason"] = (
            "the ledger holds no fill records, so no aggregate exists; counts are "
            "reported as zero and every aggregate stays None")
        report["record_count"] = 0
        report["filled_count"] = 0
        report["partial_fill_count"] = 0
        report["symbols"] = {}
        return report

    rows = sorted((_row(record) for record in state["records"]), key=_order_key)
    report["ledger_schema_versions"] = sorted(
        {row["record"]["schema_version"] for row in rows})
    report["record_count"] = len(rows)
    report["filled_count"] = sum(
        1 for row in rows if row["record"]["status"] == STATUS_FILLED)
    report["partial_fill_count"] = sum(
        1 for row in rows if row["record"]["status"] == STATUS_PARTIAL_FILL)
    report["records"] = [row["view"] for row in rows]

    if len(rows) < min_records:
        report["status"] = STATUS_INSUFFICIENT_SAMPLE
        report["status_reason"] = (
            "%d record(s) is below min_records=%d, so no aggregate is presented as a "
            "measurement; counts are reported and every aggregate stays None"
            % (len(rows), min_records))
        return report

    grouped = {}
    for row in rows:
        grouped.setdefault(row["record"]["symbol"], []).append(row)
    report["symbols"] = {
        symbol: dict(_block(grouped[symbol], min_records, z), symbol=symbol)
        for symbol in sorted(grouped)
    }
    report["totals"] = _block(rows, min_records, z)
    return report


def render_json(report):
    """Serialize a report deterministically so equal ledger bytes give equal output."""
    return json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2)


def render_text(report):
    """Render the same report as short human-readable lines."""
    lines = [
        "paper ledger report: status=%s" % report["status"],
        "reason: %s" % report["status_reason"],
        "execution_mode=%s order_authorized=%s profitability_claim=%s" % (
            report["execution_mode"], report["order_authorized"],
            report["profitability_claim"]),
        "records=%s filled=%s partial_fill=%s min_records=%s" % (
            report["record_count"], report["filled_count"],
            report["partial_fill_count"], report["config"]["min_records"]),
        "intent_outcome_coverage=%s benchmark_coverage=%s" % (
            report["intent_outcome_coverage"], report["benchmark_coverage"]),
    ]
    totals = report["totals"]
    if totals is not None:
        sums = totals["sums"]
        lines.append(
            "totals: spent_quote=%s received_quote=%s entry_fee_quote=%s "
            "exit_fee_quote=%s net_quote=%s" % (
                sums["spent_quote"], sums["received_quote"],
                sums["entry_fee_quote"], sums["exit_fee_quote"], sums["net_quote"]))
        lines.append("turnover gross_traded_quote=%s (in %s)" % (
            totals["turnover"]["gross_traded_quote"], report["quote_unit"]))
        returns = totals["return_ratios"]
        lines.append(
            "return_ratios basis=%s deployed_notional_quote=%s "
            "gross_return_ratio=%s net_return_ratio=%s fee_share_ratio=%s" % (
                returns["basis"], returns["deployed_notional_quote"],
                returns["gross_return_ratio"], returns["net_return_ratio"],
                returns["fee_share_ratio"]))
        cost = totals["round_trip_cost_bps"]
        lines.append("round_trip_cost_bps min=%s median=%s max=%s mean=%s" % (
            cost["min"], cost["median"], cost["max"], cost["mean"]))
        distribution = totals["net_quote_distribution"]
        lines.append(
            "net_quote wins=%s zeros=%s losses=%s win_ratio=%s "
            "profit_to_loss_ratio=%s" % (
                distribution["positive_count"], distribution["zero_count"],
                distribution["negative_count"], distribution["win_ratio"],
                distribution["profit_to_loss_ratio"]))
        drawdown = totals["drawdown"]
        lines.append("drawdown max_drawdown_quote=%s max_drawdown_ratio=%s" % (
            drawdown["max_drawdown_quote"], drawdown["max_drawdown_ratio"]))
        interval = totals["confidence_interval"]
        if interval is None:
            lines.append("confidence_interval: none (below min_records)")
        else:
            lines.append("confidence_interval %s: mean=%s lower=%s upper=%s" % (
                interval["method"], interval["mean_quote"],
                interval["lower_quote"], interval["upper_quote"]))
        for symbol in sorted(report["symbols"]):
            block = report["symbols"][symbol]
            lines.append("%s: records=%s net_quote=%s cost_bps_mean=%s" % (
                symbol, block["record_count"], block["sums"]["net_quote"],
                block["round_trip_cost_bps"]["mean"]))
            symbol_returns = block["return_ratios"]
            lines.append(
                "%s: gross_return_ratio=%s net_return_ratio=%s "
                "deployed_notional_quote=%s" % (
                    symbol, symbol_returns["gross_return_ratio"],
                    symbol_returns["net_return_ratio"],
                    symbol_returns["deployed_notional_quote"]))
    else:
        lines.append("totals: none (no aggregate is presented for this status)")
    if report["corrupt_lines"]:
        lines.append("corrupt_lines=%s truncated_final_line=%s" % (
            report["corrupt_lines"], report["truncated_final_line"]))
    lines.append("limitations:")
    lines.extend("- %s" % item for item in report["limitations"])
    return "\n".join(lines)
