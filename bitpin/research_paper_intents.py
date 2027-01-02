"""Pure projection from a saved research report to strict paper-only intents."""
from decimal import Decimal, InvalidOperation

from .paper_fill_simulation import INTENT_FIELDS, gate_intent
from .portfolio_replay import PortfolioReplayError, build_paper_buy_decisions


class ResearchPaperIntentError(ValueError):
    """Unsafe or incomplete research input."""


def _positive_finite(value, name):
    if isinstance(value, bool):
        raise ResearchPaperIntentError("%s must be positive and finite" % name)
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError, AttributeError):
        raise ResearchPaperIntentError("%s must be positive and finite" % name)
    if not number.is_finite() or number <= 0:
        raise ResearchPaperIntentError("%s must be positive and finite" % name)
    return number


def build_research_paper_intents(report, quote_asset, quote_cash,
                                 max_positions=5, allocation_pct=0.10,
                                 fee=0.0035):
    """Build exact INTENT_FIELDS rows using only report time and explicit virtual cash."""
    if not isinstance(report, dict):
        raise ResearchPaperIntentError("research report must be a JSON object")
    if report.get("execution_mode") != "paper_only":
        raise ResearchPaperIntentError("research report must declare paper_only mode")
    if report.get("order_authorized") is not False:
        raise ResearchPaperIntentError("research report must declare order_authorized=false")
    generated_at = _positive_finite(report.get("generated_at"), "generated_at")
    cash = _positive_finite(quote_cash, "quote_cash")
    if not isinstance(quote_asset, str) or not quote_asset.strip():
        raise ResearchPaperIntentError("quote_asset must be a non-empty asset code")
    if not isinstance(report.get("paper_candidate_shortlist"), (list, tuple)):
        raise ResearchPaperIntentError("research report has no valid paper shortlist")
    if not isinstance(report.get("candidates"), (list, tuple)):
        raise ResearchPaperIntentError("research report has no valid candidate list")
    try:
        decisions = build_paper_buy_decisions(
            report, quote_asset, str(cash), max_positions=max_positions,
            allocation_pct=allocation_pct, fee=fee,
        )
    except (PortfolioReplayError, TypeError, ValueError) as exc:
        raise ResearchPaperIntentError(str(exc))
    intents = []
    for decision in decisions:
        intent = {
            "symbol": decision["symbol"],
            "notional_quote": str(_positive_finite(decision.get("budget_quote"), "planned budget")),
            "decision_at": float(generated_at),
            "side": "buy",
            "execution_mode": "paper_only",
            "order_authorized": False,
        }
        if set(intent) != INTENT_FIELDS:
            raise ResearchPaperIntentError("projected intent does not match strict paper schema")
        _, parsed = gate_intent(intent)
        if parsed is None:
            raise ResearchPaperIntentError("projected intent failed existing paper-only gate")
        intents.append(intent)
    return tuple(intents)
