"""Independent, read-only memecoin research cycle for Bitpin.

This workflow intentionally does not import Runner, Broker, LiveBroker, or any
order API. It discovers active Bitpin markets, snapshots public market data,
collects zero-model-cost RSS headlines, and produces a fail-closed research
report. Contract-risk status remains unknown until a separately audited provider
is configured; no candidate is auto-cleared on RSS-only news.
"""
from dataclasses import dataclass, field, replace
import math
from typing import Any, Dict, Iterable, Optional, Tuple
import time

from .memecoin_policy import ScreeningConfig, screen_candidate
from .news_risk import evaluate_rss_only_brief, apply_rss_only_news_risk
from .market_integrity import analyze_market_integrity
from .candle_analysis import analyze_multi_timeframe_candles
from .contract_evidence import is_verified_bitpin_contract_evidence
from .token_risk import assess_token_risk
from .execution_feasibility import (
    not_simulated_feasibility, parse_notional, simulate_round_trip,
)


@dataclass(frozen=True)
class MemecoinResearchReport:
    generated_at: float
    status: str
    active_symbols: Tuple[str, ...]
    scanned_symbols: Tuple[str, ...]
    candidates: Tuple[Dict[str, Any], ...]
    errors: Tuple[Dict[str, str], ...]
    news_status: str
    screened_count: int = 0
    eligible_for_paper_count: int = 0
    rejected_count: int = 0
    error_count: int = 0
    news_headline_count: int = 0
    news_source_count: int = 0
    news_feeds_tried: int = 0
    news_feeds_ok: int = 0
    news_feeds_failed: int = 0
    news_feed_results: Tuple[Dict[str, Any], ...] = ()
    token_risk_flagged_count: int = 0
    token_risk_review_required_count: int = 0
    token_risk_unavailable_count: int = 0
    token_risk_not_assessed_count: int = 0
    token_risk_no_flags_detected_count: int = 0
    rejection_reason_counts: Dict[str, int] = field(default_factory=dict)
    market_integrity_status_counts: Dict[str, int] = field(default_factory=dict)
    technical_timeframe_status_counts: Dict[str, Dict[str, int]] = field(default_factory=dict)
    research_priority_summary: Dict[str, Any] = field(default_factory=dict)
    paper_candidate_shortlist: Tuple[Dict[str, Any], ...] = ()
    catalogue_symbol_count: int = 0
    scanned_symbol_count: int = 0
    unscanned_symbol_count: int = 0
    scan_coverage_pct: Optional[float] = None
    quote_scan_coverage: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    execution_notional_quote: Optional[str] = None
    execution_feasibility_status_counts: Dict[str, int] = field(default_factory=dict)
    execution_mode: str = "paper_only"
    order_authorized: bool = False


def _apply_token_risk_gate(screening, token_risk):
    """Only independently verified, no-flags token evidence may pass the paper gate."""
    if (isinstance(token_risk, dict)
            and token_risk.get("status") == "no_flags_detected"
            and token_risk.get("evidence_valid") is True):
        return screening
    status = token_risk.get("status") if isinstance(token_risk, dict) else None
    reason = {
        "flagged": "token_risk_flagged",
        "review_required": "token_risk_review_required",
        "unavailable": "token_risk_unavailable",
        "not_assessed": "token_risk_not_assessed",
    }.get(status, "token_risk_unknown")
    reasons = tuple(screening.reasons)
    if reason not in reasons:
        reasons += (reason,)
    return replace(
        screening,
        status="rejected",
        eligible_for_paper=False,
        score=max(0, screening.score - 20),
        reasons=reasons,
        order_authorized=False,
    )

def _build_paper_candidate_shortlist(results, limit=5):
    """Return a ranked shortlist only from independently paper-eligible candidates."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("shortlist limit must be an integer between 1 and 100")
    shortlist = []
    for row in results:
        screening = row.get("screening")
        if getattr(screening, "eligible_for_paper", False) is not True:
            continue
        if getattr(screening, "order_authorized", False) is not False:
            continue
        opportunity = row.get("technical_analysis", {}).get(
            "technical_opportunity", {}
        )
        score = opportunity.get("score")
        if (isinstance(score, bool) or not isinstance(score, (int, float))
                or not math.isfinite(float(score))):
            continue
        shortlist.append({
            "symbol": row.get("symbol"),
            "research_priority_rank": row.get("research_priority_rank"),
            "technical_score": score,
            "data_coverage_pct": opportunity.get(
                "data_coverage_pct", opportunity.get("confidence_pct", 0)
            ),
            "momentum_alignment": row.get("technical_diagnostics", {}).get(
                "momentum_alignment", "unavailable"
            ),
            "hourly_confirmation": row.get("technical_diagnostics", {}).get(
                "hourly_confirms_intraday_direction"
            ),
            "weight_set_id": opportunity.get("weight_set_id"),
            "weight_schema_version": opportunity.get("weight_schema_version"),
            "paper_eligible": True,
            "execution_mode": "paper_only",
            "order_authorized": False,
        })
        if len(shortlist) >= limit:
            break
    return tuple(shortlist)


def _safe_count(value):
    """Normalize an optional non-negative integer metric from an external feed report."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return value



def _rotating_symbol_window(symbols, max_symbols, now, interval_seconds):
    """Backward-compatible single-catalogue rotation helper."""
    if isinstance(max_symbols, bool) or not isinstance(max_symbols, int) or max_symbols < 1:
        raise ValueError("max_symbols must be a positive integer")
    if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, (int, float)):
        raise ValueError("interval_seconds must be positive and finite")
    if isinstance(now, bool) or not isinstance(now, (int, float)):
        raise ValueError("now must be a finite timestamp")
    try:
        stamp = float(now)
        interval = float(interval_seconds)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("now and interval_seconds must be finite")
    if not math.isfinite(stamp) or not math.isfinite(interval) or interval <= 0:
        raise ValueError("now and interval_seconds must be finite")
    catalogue = tuple(symbols)
    if len(catalogue) <= max_symbols:
        return catalogue
    window = int(stamp // interval)
    start = (window * max_symbols) % len(catalogue)
    return tuple(
        catalogue[(start + offset) % len(catalogue)]
        for offset in range(max_symbols)
    )


def _fair_rotating_symbol_window(symbols, max_symbols, now, interval_seconds):
    """Select a bounded, quote-balanced window and rotate symbols between cycles.

    Each quote asset receives one slot per round while capacity remains. When the
    cap is smaller than the number of quotes, the starting quote rotates by time
    window so a quote cannot be starved. Larger quote buckets receive remaining
    slots after every other non-empty bucket has had a turn.
    """
    catalogue = tuple(symbols)
    if len(catalogue) <= max_symbols:
        return catalogue
    window = int(float(now) // interval_seconds)
    buckets = {}
    for symbol in catalogue:
        quote = symbol.rsplit("_", 1)[-1].upper()
        buckets.setdefault(quote, []).append(symbol)
    quotes = sorted(buckets)
    if not quotes:
        return ()
    start = window % len(quotes)
    ordered_quotes = quotes[start:] + quotes[:start]
    per_quote_window = max(1, (max_symbols + len(quotes) - 1) // len(quotes))
    starts = {
        quote: (window * per_quote_window) % len(buckets[quote])
        for quote in quotes
    }
    selected_counts = {quote: 0 for quote in quotes}
    selected = []
    while len(selected) < max_symbols:
        added = False
        for quote in ordered_quotes:
            bucket = buckets[quote]
            # Wrap within each quote catalogue, but never select the same market
            # twice in one run. If a small bucket is exhausted, remaining slots
            # are naturally redistributed to the other quote assets.
            if selected_counts[quote] >= len(bucket):
                continue
            index = (starts[quote] + selected_counts[quote]) % len(bucket)
            selected.append(bucket[index])
            selected_counts[quote] += 1
            added = True
            if len(selected) >= max_symbols:
                break
        if not added:
            break
    return tuple(selected)


class MemecoinResearchCycle:
    """One read-only research pass over active Bitpin USDT markets by default."""

    def __init__(self, market_data, rss_researcher, clock=time.time,
                 quote_assets=("USDT",), screening_config=None,
                 contract_risk_provider=None, max_symbols=None, candidate_bases=None,
                 contract_evidence_verifier=None, token_risk_provider=None,
                 token_risk_verifier=None, rotation_interval_seconds=None,
                 execution_notional_quote=None):
        if market_data is None or rss_researcher is None:
            raise ValueError("market_data and rss_researcher are required")
        if (not isinstance(quote_assets, (list, tuple, set, frozenset))
                or not quote_assets
                or any(not isinstance(q, str) or not q.strip()
                       or not q.strip().isalnum() for q in quote_assets)):
            raise ValueError("quote_assets must be a non-empty finite collection of asset codes")
        quotes = tuple(sorted({q.strip().upper() for q in quote_assets}))
        self.market_data = market_data
        self.rss_researcher = rss_researcher
        self.clock = clock
        self.quote_assets = frozenset(quotes)
        self.screening_config = screening_config or ScreeningConfig()
        self.contract_risk_provider = contract_risk_provider
        self.contract_evidence_verifier = contract_evidence_verifier
        self.token_risk_provider = token_risk_provider
        self.token_risk_verifier = token_risk_verifier
        if max_symbols is not None and (isinstance(max_symbols, bool) or not isinstance(max_symbols, int) or max_symbols < 1):
            raise ValueError("max_symbols must be a positive integer or None")
        self.max_symbols = max_symbols
        if rotation_interval_seconds is None:
            self.rotation_interval_seconds = None
        else:
            if isinstance(rotation_interval_seconds, bool) or not isinstance(rotation_interval_seconds, (int, float)):
                raise ValueError("rotation_interval_seconds must be positive and finite")
            try:
                rotation_interval = float(rotation_interval_seconds)
            except (OverflowError, TypeError, ValueError):
                raise ValueError("rotation_interval_seconds must be positive and finite")
            if not math.isfinite(rotation_interval) or rotation_interval <= 0:
                raise ValueError("rotation_interval_seconds must be positive and finite")
            self.rotation_interval_seconds = rotation_interval
        if candidate_bases is not None:
            if (not isinstance(candidate_bases, (list, tuple, set, frozenset))
                    or not candidate_bases
                    or any(not isinstance(x, str) or not x.strip()
                           or not x.strip().isalnum() for x in candidate_bases)):
                raise ValueError("candidate_bases must be a non-empty finite collection of asset codes")
            self.candidate_bases = tuple(dict.fromkeys(x.strip().upper() for x in candidate_bases))
        else:
            self.candidate_bases = None
        if execution_notional_quote is None:
            self.execution_notional_quote = None
        else:
            # Paper-only feasibility input: str/Decimal only, never a binary float.
            notional = parse_notional(execution_notional_quote)
            if notional is None:
                raise ValueError(
                    "execution_notional_quote must be a positive finite str/Decimal value"
                )
            self.execution_notional_quote = notional

    def _contract_risk(self, snapshot, now_ts):
        if self.contract_risk_provider is None:
            return "unknown"
        try:
            evidence = self.contract_risk_provider(snapshot)
        except Exception:
            return "unavailable"
        if not isinstance(evidence, dict):
            # A bare clear string is deliberately insufficient: every clear
            # result must carry verifiable Bitpin/network/contract provenance.
            return "unknown"
        status = evidence.get("risk_status")
        if status == "flagged":
            return "flagged"
        if status != "clear":
            return "unknown" if status not in ("unavailable",) else "unavailable"
        return ("clear" if is_verified_bitpin_contract_evidence(
            evidence, snapshot, now_ts,
            trusted_verifier=self.contract_evidence_verifier
        ) else "unknown")

    def _token_risk(self, snapshot, now_ts):
        """Return a verified token-risk assessment used by the paper eligibility gate."""
        if self.token_risk_provider is None:
            return {
                "status": "not_assessed",
                "findings": [],
                "unknown_fields": ["provider_not_configured"],
                "evidence_valid": False,
                "order_authorized": False,
                "scope": "token_capabilities_and_holder_concentration_only",
            }
        try:
            evidence = self.token_risk_provider(snapshot)
        except Exception:
            return {
                "status": "unavailable",
                "findings": [],
                "unknown_fields": ["provider_error"],
                "evidence_valid": False,
                "order_authorized": False,
                "scope": "token_capabilities_and_holder_concentration_only",
            }
        symbol = snapshot.get("symbol")
        token_code = symbol.rsplit("_", 1)[0] if isinstance(symbol, str) and "_" in symbol else ""
        return assess_token_risk(
            evidence, token_code, now_ts,
            trusted_verifier=self.token_risk_verifier,
        )

    def run(self, now=None):
        stamp = self.clock() if now is None else now
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
            raise ValueError("now must be a positive finite Unix timestamp")
        try:
            stamp = float(stamp)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("now must be a positive finite Unix timestamp")
        if not math.isfinite(stamp) or stamp <= 0:
            raise ValueError("now must be a positive finite Unix timestamp")
        active = tuple(self.market_data.active_symbols())
        selected = tuple(s for s in active
                         if isinstance(s, str) and s.rsplit("_", 1)[-1].upper() in self.quote_assets)
        # When configured, scan only the curated meme-coin universe, in priority order.
        if self.candidate_bases is not None:
            active_set = set(selected)
            selected = tuple(
                f"{base}_{quote}"
                for base in self.candidate_bases
                for quote in sorted(self.quote_assets)
                if f"{base}_{quote}" in active_set
            )
        # Preserve the complete target catalogue before applying the per-cycle cap.
        # Coverage metrics distinguish the catalogue from the bounded sample actually
        # fetched in this run; a partial sample is never presented as full coverage.
        catalogue_symbol_count = len(selected)
        catalogue_by_quote = {quote: 0 for quote in self.quote_assets}
        for market_symbol in selected:
            quote = market_symbol.rsplit("_", 1)[-1].upper()
            catalogue_by_quote[quote] = catalogue_by_quote.get(quote, 0) + 1
        # Bound public REST calls per run. With rotation enabled, allocate
        # capacity fairly across quote assets and advance through each bucket.
        if self.max_symbols is not None:
            if self.rotation_interval_seconds is not None:
                selected = _fair_rotating_symbol_window(
                    selected, self.max_symbols, stamp,
                    float(self.rotation_interval_seconds),
                )
            else:
                selected = selected[:self.max_symbols]
        try:
            news = self.rss_researcher.research(now=stamp)
            news_risk = evaluate_rss_only_brief(news, stamp)
        except Exception:
            news = None
            news_risk = evaluate_rss_only_brief(None, stamp)

        # Expose RSS coverage separately from the news-risk verdict. Feed counts
        # describe transport/recency availability, not source credibility or clearance.
        feed_stats = getattr(news, "feeds", {})
        if not isinstance(feed_stats, dict):
            feed_stats = {}
        news_items = getattr(news, "items", ())
        if not isinstance(news_items, (list, tuple)):
            news_items = ()
        news_sites = feed_stats.get("sites", {})
        if not isinstance(news_sites, dict):
            news_sites = {}

        results, errors = [], []
        snapshot_attempt_counts = {quote: 0 for quote in self.quote_assets}
        snapshot_success_counts = {quote: 0 for quote in self.quote_assets}
        snapshot_fetch_error_counts = {quote: 0 for quote in self.quote_assets}
        for symbol in selected:
            quote = symbol.rsplit("_", 1)[-1].upper()
            snapshot_attempt_counts[quote] = snapshot_attempt_counts.get(quote, 0) + 1
            snapshot_received = False
            try:
                snapshot = self.market_data.candidate_snapshot(symbol)
                if not isinstance(snapshot, dict):
                    raise ValueError("candidate_snapshot must return a mapping")
                snapshot_received = True
                snapshot_success_counts[quote] = snapshot_success_counts.get(quote, 0) + 1
                # Use the cycle's own clock after collection. An injected adapter's
                # fetched_at field is diagnostic data, not authority to advance time
                # and make future-dated market observations appear current.
                screen_clock = self.clock()
                if isinstance(screen_clock, bool) or not isinstance(screen_clock, (int, float)):
                    raise ValueError("clock must return a positive finite Unix timestamp")
                try:
                    screen_clock = float(screen_clock)
                except (OverflowError, TypeError, ValueError):
                    raise ValueError("clock must return a positive finite Unix timestamp")
                if not math.isfinite(screen_clock) or screen_clock <= 0:
                    raise ValueError("clock must return a positive finite Unix timestamp")
                screen_now = max(float(stamp), screen_clock)
                risk_status = self._contract_risk(snapshot, screen_now)
                token_risk = self._token_risk(snapshot, screen_now)
                volume_known = snapshot.get("quote_volume_24h") is not None
                candidate = dict(snapshot)
                # The policy requires a numeric field. Zero is used only as a
                # conservative screening sentinel; unknown remains explicit below.
                candidate["quote_volume_24h"] = snapshot.get("quote_volume_24h") or 0
                candidate["contract_risk_status"] = risk_status
                base = screen_candidate(candidate, set(active), screen_now, self.screening_config)
                screened = apply_rss_only_news_risk(base, news_risk)
                screened = _apply_token_risk_gate(screened, token_risk)
                if not volume_known:
                    reasons = tuple(screened.reasons) + ("quote_volume_unknown",)
                    screened = replace(screened, status="rejected", eligible_for_paper=False,
                                        reasons=reasons, order_authorized=False)
                technical = analyze_multi_timeframe_candles(
                    snapshot.get("candles_by_timeframe", {}),
                    screen_now,
                )
                integrity = analyze_market_integrity(
                    snapshot.get("recent_trades", ()),
                    snapshot.get("bid_levels", ()),
                    snapshot.get("ask_levels", ()),
                    screen_now,
                )
                # Descriptive paper-only cost model over the collected snapshot. It is
                # computed after the screening gate and never feeds back into it.
                if self.execution_notional_quote is None:
                    execution_feasibility = not_simulated_feasibility()
                else:
                    execution_feasibility = simulate_round_trip(
                        snapshot, self.execution_notional_quote, screen_now,
                        max_age_seconds=self.screening_config.max_data_age_seconds,
                    )
                public_snapshot = {
                    key: value for key, value in snapshot.items()
                    if key not in ("recent_trades", "bid_levels", "ask_levels",
                                   "candles_by_timeframe")
                }
                # Enforce the research report's safety contract at the output
                # boundary, even if an injected market-data adapter is malformed.
                public_snapshot["execution_mode"] = "paper_only"
                public_snapshot["order_authorized"] = False
                integrity["source_status"] = snapshot.get("matches_status", "unavailable")
                results.append({
                    "symbol": symbol,
                    "snapshot": public_snapshot,
                    "contract_risk_status": risk_status,
                    "token_risk": token_risk,
                    "quote_volume_status": "available" if volume_known else "unknown",
                    "screening": screened,
                    "news_risk": news_risk,
                    "market_integrity": integrity,
                    "execution_feasibility": execution_feasibility,
                    "technical_analysis": technical,
                    # Surface the new diagnostics in the candidate report so downstream
                    # dashboards need not reinterpret raw indicator fields. These are
                    # descriptive only and never participate in paper eligibility.
                    "technical_diagnostics": {
                        "momentum_alignment": technical.get("momentum_context", {}).get(
                            "alignment", "unavailable"
                        ),
                        "hourly_trend": technical.get("higher_timeframe_context", {}).get(
                            "trend", "unknown"
                        ),
                        "hourly_confirms_intraday_direction": technical.get(
                            "higher_timeframe_context", {}
                        ).get("confirms_intraday_direction"),
                        "volatility_by_timeframe": technical.get(
                            "volatility_context", {}
                        ).get("timeframes", {}),
                        "meaning": (
                            "descriptive RSI, hourly context, and ATR diagnostics; "
                            "not a trade signal and do not alter paper eligibility"
                        ),
                    },
                    "research_priority_rank": None,
                })
            except Exception as exc:
                if not snapshot_received:
                    snapshot_fetch_error_counts[quote] = (
                        snapshot_fetch_error_counts.get(quote, 0) + 1
                    )
                errors.append({"symbol": symbol, "error": type(exc).__name__})

        # Rank the research queue using only validated multi-timeframe trend observations.
        # This ranking never changes the independent paper-eligibility gates.
        results.sort(key=lambda row: (
            row["technical_analysis"].get("technical_opportunity", {}).get("score")
            if row["technical_analysis"].get("technical_opportunity", {}).get("score") is not None
            else -1,
            row["technical_analysis"].get("technical_opportunity", {}).get(
                "data_coverage_pct",
                row["technical_analysis"].get("technical_opportunity", {}).get("confidence_pct", 0),
            ),
            getattr(row["screening"], "score", 0),
            row["symbol"],
        ), reverse=True)
        for rank, row in enumerate(results, 1):
            row["research_priority_rank"] = rank
            technical = row["technical_analysis"]
            opportunity = technical.get("technical_opportunity", {})
            hourly = technical.get("higher_timeframe_context", {})
            momentum = technical.get("momentum_context", {})
            row["research_priority"] = {
                "rank": rank,
                "technical_score": opportunity.get("score"),
                "data_coverage_pct": opportunity.get(
                    "data_coverage_pct", opportunity.get("confidence_pct", 0)
                ),
                "screening_score": getattr(row["screening"], "score", 0),
                "hourly_confirmation": hourly.get("confirms_intraday_direction"),
                "momentum_alignment": momentum.get("alignment", "unavailable"),
                "paper_eligible": bool(row["screening"].eligible_for_paper),
                "ranking_policy": (
                    "technical score, data coverage, screening score, then symbol; "
                    "eligibility is an independent gate and is not inferred from rank"
                ),
            }

        status = "completed_with_candidates" if results else (
            "completed_no_markets" if not selected else "completed_with_errors")

        # Compact aggregate diagnostics make the report auditable without
        # requiring consumers to reconstruct counts from every candidate.
        # These summaries are descriptive only and never alter eligibility.
        rejection_reason_counts = {}
        market_integrity_status_counts = {}
        technical_timeframe_status_counts = {}
        execution_feasibility_status_counts = {}
        for row in results:
            for reason in getattr(row["screening"], "reasons", ()):
                key = str(reason)
                rejection_reason_counts[key] = rejection_reason_counts.get(key, 0) + 1
            integrity_status = str(row["market_integrity"].get("status", "unknown"))
            market_integrity_status_counts[integrity_status] = (
                market_integrity_status_counts.get(integrity_status, 0) + 1
            )
            feasibility_status = str(
                row["execution_feasibility"].get("status", "unknown")
            )
            execution_feasibility_status_counts[feasibility_status] = (
                execution_feasibility_status_counts.get(feasibility_status, 0) + 1
            )
            timeframes = row["technical_analysis"].get("timeframes", {})
            if isinstance(timeframes, dict):
                for timeframe, details in timeframes.items():
                    if not isinstance(details, dict):
                        continue
                    status_key = str(details.get("status", "unknown"))
                    counts = technical_timeframe_status_counts.setdefault(
                        str(timeframe), {}
                    )
                    counts[status_key] = counts.get(status_key, 0) + 1

        priority_scores = []
        momentum_alignment_counts = {}
        hourly_confirmation_counts = {
            "confirmed": 0, "not_confirmed": 0, "unknown": 0
        }
        for row in results:
            technical = row["technical_analysis"]
            opportunity = technical.get("technical_opportunity", {})
            score = opportunity.get("score")
            if isinstance(score, (int, float)) and not isinstance(score, bool) and math.isfinite(float(score)):
                priority_scores.append(float(score))
            alignment = row.get("technical_diagnostics", {}).get(
                "momentum_alignment", "unavailable"
            )
            momentum_alignment_counts[alignment] = (
                momentum_alignment_counts.get(alignment, 0) + 1
            )
            confirmation = row.get("technical_diagnostics", {}).get(
                "hourly_confirms_intraday_direction"
            )
            confirmation_key = (
                "confirmed" if confirmation is True else
                "not_confirmed" if confirmation is False else "unknown"
            )
            hourly_confirmation_counts[confirmation_key] += 1
        research_priority_summary = {
            "scored_candidate_count": len(priority_scores),
            "score_min": min(priority_scores) if priority_scores else None,
            "score_max": max(priority_scores) if priority_scores else None,
            "score_mean": (
                round(sum(priority_scores) / len(priority_scores), 2)
                if priority_scores else None
            ),
            "momentum_alignment_counts": momentum_alignment_counts,
            "hourly_confirmation_counts": hourly_confirmation_counts,
            "top_ranked_symbols": [
                row["symbol"] for row in results[:5]
            ],
            "meaning": (
                "descriptive summary of research ranking; not a return forecast, "
                "trade signal, or paper-eligibility decision"
            ),
        }

        return MemecoinResearchReport(
            generated_at=max(float(stamp), float(self.clock())),
            status=status,
            active_symbols=active,
            scanned_symbols=selected,
            candidates=tuple(results),
            errors=tuple(errors),
            news_status=news_risk.status,
            screened_count=len(results),
            eligible_for_paper_count=sum(
                1 for row in results if row["screening"].eligible_for_paper
            ),
            rejected_count=sum(
                1 for row in results if not row["screening"].eligible_for_paper
            ),
            error_count=len(errors),
            news_headline_count=len(news_items),
            news_source_count=len(news_sites),
            news_feeds_tried=_safe_count(feed_stats.get("tried")),
            news_feeds_ok=_safe_count(feed_stats.get("ok")),
            news_feeds_failed=_safe_count(feed_stats.get("failed_count")),
            news_feed_results=tuple(
                row for row in feed_stats.get("results", ())
                if isinstance(row, dict)
            ) if isinstance(feed_stats.get("results", ()), (list, tuple)) else (),
            token_risk_flagged_count=sum(
                1 for row in results if row["token_risk"]["status"] == "flagged"
            ),
            token_risk_review_required_count=sum(
                1 for row in results if row["token_risk"]["status"] == "review_required"
            ),
            token_risk_unavailable_count=sum(
                1 for row in results if row["token_risk"]["status"] == "unavailable"
            ),
            token_risk_not_assessed_count=sum(
                1 for row in results if row["token_risk"]["status"] == "not_assessed"
            ),
            token_risk_no_flags_detected_count=sum(
                1 for row in results if row["token_risk"]["status"] == "no_flags_detected"
            ),
            rejection_reason_counts=rejection_reason_counts,
            market_integrity_status_counts=market_integrity_status_counts,
            technical_timeframe_status_counts=technical_timeframe_status_counts,
            research_priority_summary=research_priority_summary,
            paper_candidate_shortlist=_build_paper_candidate_shortlist(results),
            catalogue_symbol_count=catalogue_symbol_count,
            scanned_symbol_count=len(selected),
            unscanned_symbol_count=max(0, catalogue_symbol_count - len(selected)),
            scan_coverage_pct=(
                round(100.0 * len(selected) / catalogue_symbol_count, 2)
                if catalogue_symbol_count else None
            ),
            quote_scan_coverage={
                quote: {
                    "catalogue_symbol_count": total,
                    "scanned_symbol_count": sum(
                        1 for market_symbol in selected
                        if market_symbol.rsplit("_", 1)[-1].upper() == quote
                    ),
                    "unscanned_symbol_count": max(
                        0, total - sum(
                            1 for market_symbol in selected
                            if market_symbol.rsplit("_", 1)[-1].upper() == quote
                        )
                    ),
                    "scan_coverage_pct": round(
                        100.0 * sum(
                            1 for market_symbol in selected
                            if market_symbol.rsplit("_", 1)[-1].upper() == quote
                        ) / total, 2
                    ) if total else None,
                    "snapshot_attempt_count": snapshot_attempt_counts.get(quote, 0),
                    "snapshot_success_count": snapshot_success_counts.get(quote, 0),
                    "snapshot_fetch_error_count": snapshot_fetch_error_counts.get(quote, 0),
                    "snapshot_success_coverage_pct": round(
                        100.0 * snapshot_success_counts.get(quote, 0) / total, 2
                    ) if total else None,
                }
                for quote, total in sorted(catalogue_by_quote.items())
            },
            execution_notional_quote=(
                str(self.execution_notional_quote)
                if self.execution_notional_quote is not None else None
            ),
            execution_feasibility_status_counts=execution_feasibility_status_counts,
        )
