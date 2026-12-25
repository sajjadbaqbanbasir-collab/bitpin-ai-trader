"""Fail-closed screening policy for memecoin candidates.

This module is deliberately research-only. It does not import a broker, API client,
runner, wallet, or order function. A positive result means only that a candidate
may enter a separate PAPER research queue; it is never an instruction to trade.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, Optional, Tuple


class CandidateValidationError(ValueError):
    """Candidate data is malformed or cannot be safely interpreted."""


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise CandidateValidationError("%s must be a finite non-negative number" % field)
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise CandidateValidationError("%s must be a finite non-negative number" % field)
    if not result.is_finite() or result < 0:
        raise CandidateValidationError("%s must be a finite non-negative number" % field)
    # Screening thresholds must not accept astronomically large values that
    # later consumers cannot represent consistently, nor tiny positive values
    # that silently underflow to zero in float-based integrations.
    try:
        converted = float(result)
    except (OverflowError, TypeError, ValueError):
        raise CandidateValidationError("%s is outside the supported numeric range" % field)
    import math
    if not math.isfinite(converted) or (result != 0 and converted == 0.0):
        raise CandidateValidationError("%s is outside the supported numeric range" % field)
    return result


@dataclass(frozen=True)
class ScreeningConfig:
    """Conservative, configurable data-quality gates; thresholds are not alpha claims."""

    max_data_age_seconds: int = 120
    max_spread_bps: Decimal = Decimal("300")
    min_quote_volume_24h: Decimal = Decimal("0")
    min_bid_depth_quote: Decimal = Decimal("0")
    min_ask_depth_quote: Decimal = Decimal("0")
    reject_unknown_contract_risk: bool = True

    def __post_init__(self) -> None:
        if (isinstance(self.max_data_age_seconds, bool)
                or not isinstance(self.max_data_age_seconds, int)
                or self.max_data_age_seconds <= 0):
            raise ValueError("max_data_age_seconds must be a positive integer")
        for name in ("max_spread_bps", "min_quote_volume_24h",
                     "min_bid_depth_quote", "min_ask_depth_quote"):
            value = _decimal(getattr(self, name), name)
            object.__setattr__(self, name, value)


@dataclass(frozen=True)
class ScreeningResult:
    status: str
    eligible_for_paper: bool
    score: int
    reasons: Tuple[str, ...]
    symbol: Optional[str]
    execution_mode: str = "paper_only"
    order_authorized: bool = False


def screen_candidate(candidate: Dict[str, Any],
                     active_bitpin_symbols: Iterable[str],
                     now_ts: Any,
                     config: ScreeningConfig = ScreeningConfig()) -> ScreeningResult:
    """Screen one research candidate; malformed or unknown critical fields fail closed.

    Required candidate fields:
      symbol, observed_at, spread_bps, quote_volume_24h,
      bid_depth_quote, ask_depth_quote, contract_risk_status

    contract_risk_status is one of: clear, flagged, unknown, unavailable.
    The caller must supply the current active Bitpin market symbols from the
    exchange's market catalogue, not from a third-party token list.
    """
    if not isinstance(candidate, dict):
        raise CandidateValidationError("candidate must be a mapping")

    reasons = []
    symbol = candidate.get("symbol")
    if not isinstance(symbol, str) or not symbol.strip() or symbol.strip() != symbol:
        return ScreeningResult("rejected", False, 0, ("invalid_symbol",), None)
    symbol = symbol.upper()

    if not isinstance(active_bitpin_symbols, (set, frozenset, list, tuple)):
        raise CandidateValidationError("active_bitpin_symbols must be a finite collection")
    active = {s.upper() for s in active_bitpin_symbols if isinstance(s, str)}
    if symbol not in active:
        reasons.append("not_an_active_bitpin_market")

    observed_at = _decimal(candidate.get("observed_at"), "observed_at")
    now = _decimal(now_ts, "now_ts")
    if observed_at > now:
        reasons.append("timestamp_in_future")
        age = Decimal("Infinity")
    else:
        age = now - observed_at
    if age > self_age_limit(config):
        reasons.append("stale_market_data")

    spread = _decimal(candidate.get("spread_bps"), "spread_bps")
    volume = _decimal(candidate.get("quote_volume_24h"), "quote_volume_24h")
    bid_depth = _decimal(candidate.get("bid_depth_quote"), "bid_depth_quote")
    ask_depth = _decimal(candidate.get("ask_depth_quote"), "ask_depth_quote")

    if spread > config.max_spread_bps:
        reasons.append("spread_too_wide")
    if volume <= 0 or volume < config.min_quote_volume_24h:
        reasons.append("insufficient_24h_quote_volume")
    if bid_depth < config.min_bid_depth_quote:
        reasons.append("insufficient_bid_depth")
    if ask_depth < config.min_ask_depth_quote:
        reasons.append("insufficient_ask_depth")

    risk_status = candidate.get("contract_risk_status")
    if risk_status not in ("clear", "flagged", "unknown", "unavailable"):
        reasons.append("invalid_contract_risk_status")
    elif risk_status == "flagged":
        reasons.append("contract_risk_flagged")
    elif risk_status in ("unknown", "unavailable") and config.reject_unknown_contract_risk:
        reasons.append("contract_risk_unknown")

    # A transparent research-quality score, not a return probability.
    score = 100
    if age > config.max_data_age_seconds:
        score -= 25
    if spread > config.max_spread_bps:
        score -= 25
    if volume <= 0 or volume < config.min_quote_volume_24h:
        score -= 15
    if bid_depth < config.min_bid_depth_quote or ask_depth < config.min_ask_depth_quote:
        score -= 15
    if risk_status != "clear":
        score -= 20
    if "not_an_active_bitpin_market" in reasons:
        score = 0
    score = max(0, min(100, score))

    eligible = not reasons
    return ScreeningResult(
        status="eligible_for_paper_review" if eligible else "rejected",
        eligible_for_paper=eligible,
        score=score,
        reasons=tuple(reasons),
        symbol=symbol,
    )


def self_age_limit(config: ScreeningConfig) -> Decimal:
    return Decimal(config.max_data_age_seconds)
