"""Zero-model-cost RSS headline collector.

This module only fetches the repository's built-in trusted feed URLs. It never
calls a language-model endpoint. Headline-only output is explicitly degraded:
it is suitable for human research, not an automatic all-clear for a candidate.
"""
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple
import time

from . import news_feeds
from .news import make_news_transport, parse_proxy_url
from .pinned_https import make_pinned_https_transport


@dataclass(frozen=True)
class RSSOnlyBrief:
    ok: bool
    degraded: bool
    status: str
    fetched_at: float
    items: Tuple[Dict[str, Any], ...]
    feeds: Dict[str, Any]
    error: str = ""
    mode: str = "rss_only"
    source_kind: str = "trusted_rss_headlines"


class RSSOnlyResearcher:
    """Collect trusted RSS headlines without a model/API key.

    fetch is injectable for tests and deployments. The default transport is the
    hardened news transport (hard timeout, response-size cap, no redirects).
    Only exact built-in FEED_TABLE URLs are accepted; user-supplied feed URLs are
    intentionally unsupported in this zero-cost mode.
    """

    def __init__(self, fetch: Optional[Callable] = None, clock=time.time,
                 deadline: float = news_feeds.FEED_DEADLINE, proxy: Optional[str] = None,
                 require_proxy: bool = False):
        self.clock = clock
        self.deadline = max(5.0, min(float(deadline), news_feeds.FEED_DEADLINE))
        if not isinstance(require_proxy, bool):
            raise ValueError("require_proxy must be a boolean")
        self.proxy = parse_proxy_url(proxy, "RSS-only proxy") if proxy else None
        self.require_proxy = require_proxy
        if self.require_proxy and not self.proxy:
            # Keep construction possible for offline/degraded operation; research fails closed.
            self._transport = None
        elif self.proxy:
            self._transport = make_news_transport(self.proxy, max_bytes=news_feeds.FEED_MAX_BYTES)
        else:
            # Direct RSS-only requests use DNS validation plus a pinned TCP destination.
            self._transport = make_pinned_https_transport()
        self._allowed = {url for _, url, _ in news_feeds.FEED_TABLE}
        self._fetch_impl = fetch or self._default_fetch
        route = "proxy" if self.require_proxy else "direct"
        self._routes = {url: route for _, url, _ in news_feeds.FEED_TABLE}

    def _fetch_allowed(self, url, route, timeout):
        # Validate before invoking even an injected fetcher: dependency injection
        # must not become a path for arbitrary URLs or route confusion.
        if (url not in self._allowed or not isinstance(url, str)
                or not url.startswith("https://") or self._routes.get(url) != route):
            raise ValueError("feed URL or route is not in the built-in trusted allowlist")
        return self._fetch_impl(url, route, timeout)

    def _default_fetch(self, url, route, timeout):
        if url not in self._allowed or self._routes.get(url) != route:
            raise ValueError("feed URL or route is not in the built-in trusted allowlist")
        # The transport's opener rejects redirects; only HTTPS URLs from FEED_TABLE
        # can reach this point. Strict mode routes only through the explicitly supplied proxy.
        if self._transport is None:
            raise RuntimeError("required RSS proxy is not configured")
        return self._transport(
            "GET", url,
            {"User-Agent": news_feeds.FEED_USER_AGENT, "Accept": news_feeds.FEED_ACCEPT},
            None, timeout,
        )

    def research(self, now: Optional[float] = None) -> RSSOnlyBrief:
        stamp = self.clock() if now is None else now
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
            raise ValueError("now must be a Unix timestamp")
        feeds = news_feeds.feeds_for([], extra=None)
        # Defence in depth: the built-in feed table itself is the only permitted source.
        feeds = [f for f in feeds if f.url in self._allowed and f.url.startswith("https://")]
        if not feeds:
            return RSSOnlyBrief(False, True, "unavailable", float(stamp), (), {},
                                 "no built-in trusted feeds are configured")
        try:
            results = news_feeds.fetch_feeds(
                feeds, self._fetch_allowed, bool(self.proxy), deadline=self.deadline,
                require_proxy=self.require_proxy,
            )
            headlines = news_feeds.select_headlines(results, [], float(stamp))
            stats = news_feeds.feed_stats(results, headlines)
            items = tuple({
                "headline": h.title,
                "source": h.site,
                "source_url": h.link,
                "published_at": float(h.published),
                "fetched_at": float(stamp),
                "summary": h.summary or "",
                "untrusted_content": True,
            } for h in headlines)
            if not items:
                return RSSOnlyBrief(False, True, "unavailable", float(stamp), (), stats,
                                    "no fresh, dated headline from trusted feeds")
            return RSSOnlyBrief(True, True, "headlines_only", float(stamp), items, stats,
                                "model analysis intentionally skipped")
        except Exception as exc:
            return RSSOnlyBrief(False, True, "unavailable", float(stamp), (), {},
                                "RSS collection failed: %s" % type(exc).__name__)
