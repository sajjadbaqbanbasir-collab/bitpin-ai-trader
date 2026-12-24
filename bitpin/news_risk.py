"""Deterministic, research-only news risk overlay for Bitpin candidates.

This module consumes normalized headlines from the existing bitpin.news /
bitpin.news_feeds pipeline. It does not fetch the network or call paid AI APIs.
Headline matching is a conservative heuristic, not proof of an event or a price
forecast. All results remain paper-only.
"""
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional, Tuple


class NewsRiskValidationError(ValueError):
    pass


@dataclass(frozen=True)
class NewsRiskResult:
    status: str
    risk_score: int
    matched_categories: Tuple[str, ...]
    matched_headlines: Tuple[str, ...]
    stale_items: int
    execution_mode: str = "paper_only"
    order_authorized: bool = False


_RULES = {
    "exchange_or_custody_incident": (
        "exchange hacked", "exchange hack", "exchange exploit", "withdrawals suspended",
        "صرافی هک", "هک صرافی", "توقف برداشت", "سرقت دارایی",
    ),
    "protocol_or_security_incident": (
        "protocol exploit", "bridge exploit", "smart contract exploit", "security breach",
        "هک قرارداد", "آسیب‌پذیری", "اکسپلویت", "حمله سایبری",
    ),
    "regulatory_shock": (
        "ban crypto", "crypto ban", "regulatory crackdown", "sec enforcement",
        "ممنوعیت رمزارز", "ممنوعیت ارز دیجیتال", "سرکوب مقرراتی",
    ),
    "geopolitical_shock": (
        "military escalation", "declares war", "missile strike", "sanctions announced",
        "تشدید درگیری", "اعلام جنگ", "حمله موشکی", "تحریم جدید",
    ),
    "macro_shock": (
        "emergency rate hike", "emergency rate cut", "bank failure", "market-wide halt",
        "افزایش اضطراری نرخ بهره", "ورشکستگی بانک", "توقف معاملات",
    ),
}
_SEVERITY = {
    "exchange_or_custody_incident": 35,
    "protocol_or_security_incident": 30,
    "regulatory_shock": 25,
    "geopolitical_shock": 20,
    "macro_shock": 20,
}


def evaluate_news_risk(items: Iterable[Dict[str, Any]], now_ts: Any,
                       max_age_seconds: int = 86400) -> NewsRiskResult:
    """Score recent normalized headlines; timestamps are Unix seconds."""
    if isinstance(now_ts, bool) or not isinstance(now_ts, (int, float)):
        raise NewsRiskValidationError("now_ts must be a Unix timestamp")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds <= 0:
        raise NewsRiskValidationError("max_age_seconds must be a positive integer")
    if items is None:
        raise NewsRiskValidationError("items must be an iterable of mappings")

    score = 0
    stale = 0
    categories = set()
    headlines = []
    for item in items:
        if not isinstance(item, dict):
            raise NewsRiskValidationError("each news item must be a mapping")
        headline = item.get("headline")
        published_at = item.get("published_at")
        if not isinstance(headline, str) or not headline.strip():
            raise NewsRiskValidationError("headline must be a non-empty string")
        if isinstance(published_at, bool) or not isinstance(published_at, (int, float)):
            raise NewsRiskValidationError("published_at must be a Unix timestamp")
        age = now_ts - published_at
        if age < 0:
            stale += 1
            continue
        if age > max_age_seconds:
            stale += 1
            continue
        folded = headline.casefold()
        for category, phrases in _RULES.items():
            if any(phrase.casefold() in folded for phrase in phrases):
                categories.add(category)
                if headline not in headlines:
                    headlines.append(headline)
                break

    for category in categories:
        score += _SEVERITY[category]
    score = min(100, score)
    status = "severe" if score >= 60 else "high" if score >= 30 else "moderate" if score else "low"
    return NewsRiskResult(status, score, tuple(sorted(categories)), tuple(headlines), stale)


def apply_news_risk(screening_result: Any, news_risk: NewsRiskResult) -> Any:
    """Return a copy of ScreeningResult; high/severe news blocks Paper eligibility."""
    if not hasattr(screening_result, "eligible_for_paper") or not hasattr(screening_result, "reasons"):
        raise NewsRiskValidationError("screening_result is not a compatible screening result")
    if not isinstance(news_risk, NewsRiskResult):
        raise NewsRiskValidationError("news_risk must be NewsRiskResult")
    from dataclasses import replace
    reasons = tuple(screening_result.reasons)
    if news_risk.status in ("high", "severe"):
        reasons = reasons + ("high_impact_news_risk",)
        return replace(screening_result, status="rejected", eligible_for_paper=False,
                       score=min(screening_result.score, max(0, 100 - news_risk.risk_score)),
                       reasons=reasons, order_authorized=False)
    return screening_result


def evaluate_news_brief(news_brief: Any, now_ts: Any,
                        max_brief_age_seconds: int = 259200) -> NewsRiskResult:
    """Adapt the existing NewsBrief contract into this overlay.

    Missing, stale, failed, or undated news is treated as unavailable and receives
    a severe fail-closed result. Existing NewsBrief items carry a date in time_hint;
    item_age_days is reused so the adapter follows the repository's date policy.
    """
    if isinstance(now_ts, bool) or not isinstance(now_ts, (int, float)):
        raise NewsRiskValidationError("now_ts must be a Unix timestamp")
    if (isinstance(max_brief_age_seconds, bool)
            or not isinstance(max_brief_age_seconds, int)
            or max_brief_age_seconds <= 0):
        raise NewsRiskValidationError("max_brief_age_seconds must be a positive integer")
    if news_brief is None or getattr(news_brief, "ok", False) is not True:
        return NewsRiskResult("severe", 100, ("news_unavailable",), (), 0)
    if getattr(news_brief, "stale", False) or getattr(news_brief, "degraded", False):
        # Degraded briefs are useful for human review, but are not enough to clear a
        # candidate automatically because the model did not complete its source review.
        return NewsRiskResult("severe", 100, ("news_unavailable_or_degraded",), (), 0)
    fetched_at = getattr(news_brief, "fetched_at", None)
    if (isinstance(fetched_at, bool) or not isinstance(fetched_at, (int, float))
            or fetched_at > now_ts or now_ts - fetched_at > max_brief_age_seconds):
        return NewsRiskResult("severe", 100, ("news_brief_stale_or_undated",), (), 0)
    items = getattr(news_brief, "items", None)
    if not isinstance(items, (list, tuple)):
        raise NewsRiskValidationError("news_brief.items must be a list")
    from .news import item_age_days
    normalized = []
    stale = 0
    for item in items:
        if not isinstance(item, dict):
            raise NewsRiskValidationError("each NewsBrief item must be a mapping")
        headline = item.get("headline")
        time_hint = item.get("time_hint")
        if not isinstance(headline, str) or not headline.strip():
            raise NewsRiskValidationError("NewsBrief headline is missing")
        age_days = item_age_days(time_hint, now_ts)
        if age_days is None:
            # Never silently treat an undated headline as fresh.
            stale += 1
            continue
        if age_days < 0 or age_days > (max_brief_age_seconds / 86400.0):
            stale += 1
            continue
        normalized.append({"headline": headline, "published_at": now_ts - age_days * 86400})
    if items and stale == len(items):
        return NewsRiskResult("severe", 100, ("news_items_undated_or_stale",), (), stale)
    result = evaluate_news_risk(normalized, now_ts, max_age_seconds=max_brief_age_seconds)
    if stale:
        return NewsRiskResult(
            "high" if result.risk_score < 30 else result.status,
            max(30, result.risk_score),
            tuple(sorted(set(result.matched_categories) | {"news_items_undated_or_stale"})),
            result.matched_headlines, stale,
        )
    return result


def screen_candidate_with_news(candidate: Dict[str, Any],
                               active_bitpin_symbols: Iterable[str],
                               now_ts: Any,
                               news_brief: Any,
                               config: Any = None) -> Any:
    """Screen a candidate and apply NewsBrief risk; never authorizes live orders."""
    from .memecoin_policy import ScreeningConfig, screen_candidate
    base = screen_candidate(candidate, active_bitpin_symbols, now_ts,
                            config if config is not None else ScreeningConfig())
    news = evaluate_news_brief(news_brief, now_ts)
    return apply_news_risk(base, news)
