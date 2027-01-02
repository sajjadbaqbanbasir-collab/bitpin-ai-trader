"""Project a memecoin research report onto the paper fill simulator's intent schema.

The paper chain had one missing link: ``scripts/paper_fill_sim.py`` requires
``--intents PATH``, but nothing in the product wrote that file, so a user had to
hand-author JSONL to exercise the simulator. This module is the pure, offline
projection that closes that link.

``build_paper_buy_decisions`` already performs the independent gating — a row
must pass the report shortlist *and* its original screening gate, and both must
carry ``order_authorized is False``. This module adds only what the simulator's
schema needs and nothing else:

* ``notional_quote`` is the decision's own ``budget_quote``, converted to a
  ``Decimal`` string because ``bitpin.execution_feasibility.parse_notional``
  rejects floats on purpose. The conversion is exact-then-truncated to
  :data:`NOTIONAL_PLACES`, so a projected notional can never exceed the budget
  the caller authorized.
* ``decision_at`` is the report's real ``generated_at``. A report without a
  usable timestamp is refused by name; no time is fabricated.

Every emitted row carries exactly
:data:`bitpin.paper_fill_simulation.INTENT_FIELDS` and nothing more, so the
simulator's ``refused_unknown_intent_field`` guard stays untouched. Rows are
emitted in report order, which makes the projection byte-identical for identical
input.

The module imports no exchange client, broker, runner, wallet, credential, or
network code, performs no I/O, and never authorizes an order.
"""
from decimal import Decimal, InvalidOperation
import json

from .paper_fill_simulation import INTENT_FIELDS
from .portfolio_replay import PortfolioReplayError, build_paper_buy_decisions

SCHEMA_VERSION = 1

STATUS_PROJECTED = "projected"
STATUS_REFUSED_INVALID_QUOTE_ASSET = "refused_invalid_quote_asset"
STATUS_REFUSED_INVALID_BUDGET = "refused_invalid_budget"
STATUS_REFUSED_MISSING_GENERATED_AT = "refused_missing_generated_at"
STATUS_REFUSED_INVALID_REPORT = "refused_invalid_report"
STATUS_REFUSED_NOTIONAL_UNPROJECTABLE = "refused_notional_unprojectable"

REFUSAL_STATUSES = (
    STATUS_REFUSED_INVALID_QUOTE_ASSET,
    STATUS_REFUSED_INVALID_BUDGET,
    STATUS_REFUSED_MISSING_GENERATED_AT,
    STATUS_REFUSED_INVALID_REPORT,
    STATUS_REFUSED_NOTIONAL_UNPROJECTABLE,
)

# Quote notionals are truncated, never rounded up, so the projected budget can
# only ever be smaller than the budget the caller named.
NOTIONAL_PLACES = Decimal("0.00000001")

DEFAULT_MAX_POSITIONS = 5
DEFAULT_ALLOCATION_PCT = Decimal("0.10")

LIMITATIONS = (
    "A projection is a planning artifact, not a fill, a profit estimate, or an order authorization.",
    "Only rows that already passed the report shortlist and screening gates can be projected.",
)


class PaperIntentProjectionError(ValueError):
    """Raised when a projection would emit a row outside the intent schema."""


def _positive_decimal(value):
    """Return a positive finite Decimal for a str/int/Decimal input, else None."""
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        return None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ArithmeticError, ValueError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    return number


def _positive_epoch(value):
    """Return a positive finite float for a numeric epoch input, else None."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ArithmeticError, ValueError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    try:
        stamp = float(number)
    except (OverflowError, ValueError):
        return None
    return stamp if stamp > 0 else None


def _field(source, name, default=None):
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


def _envelope(quote_asset, budget):
    return {
        "schema_version": SCHEMA_VERSION,
        "status": None,
        "reason": None,
        "quote_asset": quote_asset,
        "budget_quote": budget,
        "decision_at": None,
        "max_positions": None,
        "allocation_pct": None,
        "shortlist_rows": 0,
        "emitted_count": 0,
        "skipped": [],
        "intents": [],
        "execution_mode": "paper_only",
        "order_authorized": False,
        "profitability_claim": False,
        "limitations": list(LIMITATIONS),
    }


def _refuse(envelope, status, reason):
    envelope["status"] = status
    envelope["reason"] = reason
    envelope["intents"] = []
    envelope["emitted_count"] = 0
    return envelope


def _notional_text(budget_quote):
    """Exact-then-truncated Decimal text for a builder ``budget_quote``; None if unusable."""
    if isinstance(budget_quote, bool) or not isinstance(budget_quote, (int, float, Decimal)):
        return None
    try:
        exact = (Decimal(repr(budget_quote)) if isinstance(budget_quote, float)
                 else Decimal(budget_quote))
    except (InvalidOperation, ArithmeticError, ValueError):
        return None
    if not exact.is_finite() or exact <= 0:
        return None
    truncated = exact.quantize(NOTIONAL_PLACES, rounding="ROUND_DOWN")
    if truncated <= 0:
        return None
    return format(truncated, "f")


def _intent_row(symbol, notional_quote, decision_at):
    row = {
        "symbol": symbol,
        "notional_quote": notional_quote,
        "decision_at": decision_at,
        "side": "buy",
        "execution_mode": "paper_only",
        "order_authorized": False,
    }
    if frozenset(row) != INTENT_FIELDS:
        raise PaperIntentProjectionError(
            "projection produced a row outside INTENT_FIELDS: %s"
            % ", ".join(sorted(frozenset(row) ^ INTENT_FIELDS)))
    return row


def project_paper_intents(report, quote_asset, budget_quote,
                          max_positions=DEFAULT_MAX_POSITIONS,
                          allocation_pct=DEFAULT_ALLOCATION_PCT):
    """Project one research report onto paper-only fill intents.

    ``budget_quote`` is required and must be a positive amount: the per-row
    notional is never invented. It is taken as a ``str``/``int``/``Decimal`` --
    not a float -- so no binary floating-point error can enter the notional.
    ``quote_asset`` selects one cash pool, exactly as
    ``build_paper_buy_decisions`` does. Refusals return a named ``status`` with an
    empty ``intents`` list, so a caller cannot mistake a refusal for an empty
    projection.
    """
    quote = quote_asset.strip().upper() if isinstance(quote_asset, str) else ""
    budget = _positive_decimal(budget_quote)
    envelope = _envelope(quote or None, None if budget is None else str(budget))
    if not quote or not quote.isalnum():
        return _refuse(envelope, STATUS_REFUSED_INVALID_QUOTE_ASSET,
                       "quote_asset must be an asset code such as IRT or USDT")
    if budget is None:
        return _refuse(envelope, STATUS_REFUSED_INVALID_BUDGET,
                       "budget_quote must be a positive finite quote amount")

    generated_at = _positive_epoch(_field(report, "generated_at"))
    if generated_at is None:
        return _refuse(envelope, STATUS_REFUSED_MISSING_GENERATED_AT,
                       "report carries no usable generated_at timestamp")
    envelope["decision_at"] = generated_at

    try:
        decisions = build_paper_buy_decisions(
            report, quote, float(budget),
            max_positions=max_positions, allocation_pct=float(allocation_pct))
    except (PortfolioReplayError, TypeError, ValueError) as exc:
        return _refuse(envelope, STATUS_REFUSED_INVALID_REPORT, str(exc))

    shortlist = _field(report, "paper_candidate_shortlist", ())
    envelope["shortlist_rows"] = len(shortlist) if isinstance(shortlist, (list, tuple)) else 0
    envelope["max_positions"] = max_positions
    envelope["allocation_pct"] = str(allocation_pct)

    intents, skipped = [], []
    for decision in decisions:
        symbol = decision.get("symbol")
        notional = _notional_text(decision.get("budget_quote"))
        if notional is None:
            skipped.append({"symbol": symbol, "reason": STATUS_REFUSED_NOTIONAL_UNPROJECTABLE})
            continue
        intents.append(_intent_row(symbol, notional, generated_at))

    envelope["status"] = STATUS_PROJECTED
    envelope["reason"] = "paper_candidate_shortlist_projected_to_intents"
    envelope["skipped"] = skipped
    envelope["intents"] = intents
    envelope["emitted_count"] = len(intents)
    return envelope


def intents_to_jsonl(intents):
    """Serialise intents as JSONL with sorted keys; identical input, identical bytes."""
    return "".join(
        json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in intents)
