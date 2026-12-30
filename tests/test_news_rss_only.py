import unittest
from unittest.mock import patch

from bitpin import news_feeds
from bitpin.news_rss_only import RSSOnlyResearcher


NOW = 1798113600.0  # 2026-12-24 UTC


class RSSOnlyTests(unittest.TestCase):
    def test_default_direct_transport_uses_dns_pinned_https(self):
        calls = []
        def pinned_factory():
            def transport(method, url, headers, body, timeout, max_bytes=0):
                calls.append((method, url, headers, body, timeout, max_bytes))
                return 200, b"<rss/>"
            return transport

        with patch("bitpin.news_rss_only.make_pinned_https_transport", side_effect=pinned_factory) as factory:
            researcher = RSSOnlyResearcher()
            feed_url = news_feeds.FEED_TABLE[0][1]
            result = researcher._default_fetch(feed_url, "direct", 3)
        factory.assert_called_once_with()
        self.assertEqual(result, (200, b"<rss/>"))
        self.assertEqual(calls[0][0:2], ("GET", feed_url))

    def test_configured_proxy_uses_matching_transport_and_route(self):
        calls = []

        def transport(label):
            def send(method, url, headers, body, timeout, max_bytes=0):
                calls.append((label, method, url))
                return 200, b"<rss/>"
            return send

        with patch("bitpin.news_rss_only.make_pinned_https_transport", return_value=transport("pinned")):
            with patch("bitpin.news_rss_only.make_news_transport", return_value=transport("proxy")):
                researcher = RSSOnlyResearcher(proxy="http://127.0.0.1:8080")
                direct_url = next(url for _, url, route in news_feeds.FEED_TABLE if route == "direct")
                proxy_url = next(url for _, url, route in news_feeds.FEED_TABLE if route == "proxy")
                researcher._fetch_allowed(direct_url, "direct", 3)
                researcher._fetch_allowed(proxy_url, "proxy", 3)

        self.assertEqual(calls, [
            ("pinned", "GET", direct_url),
            ("proxy", "GET", proxy_url),
        ])

    def test_proxy_configured_fetcher_reports_actual_per_feed_routes(self):
        calls = []
        def fetch(url, route, timeout):
            calls.append((url, route))
            return 503, b""
        researcher = RSSOnlyResearcher(
            fetch=fetch, proxy="http://127.0.0.1:8080",
            clock=lambda: NOW, deadline=5,
        )
        researcher.research()
        route_by_url = {url: route for url, route in calls}
        for _, url, configured_route in news_feeds.FEED_TABLE:
            self.assertEqual(route_by_url[url], configured_route)

    def test_collects_dated_headlines_without_model_calls(self):
        from bitpin import news_feeds
        calls = []

        def fetch(url, route, timeout):
            calls.append((url, route, timeout))
            body = (b'<?xml version="1.0"?><rss version="2.0"><channel>'
                    b'<item><title>Fed emergency rate hike</title>'
                    b'<link>https://www.reuters.com/world/example-story/</link>'
                    b'<pubDate>Thu, 24 Dec 2026 12:00:00 +0000</pubDate></item>'
                    b'</channel></rss>')
            return 200, body

        researcher = RSSOnlyResearcher(fetch=fetch, clock=lambda: NOW, deadline=5)
        result = researcher.research()
        self.assertTrue(result.ok)
        self.assertTrue(result.degraded)
        self.assertEqual(result.status, "headlines_only")
        self.assertTrue(result.items)
        self.assertTrue(calls)
        self.assertTrue(all(url in {u for _, u, _ in news_feeds.FEED_TABLE} for url, _, _ in calls))
        self.assertTrue(all(route == "direct" for _, route, _ in calls))
        self.assertTrue(all(item["untrusted_content"] for item in result.items))

    def test_every_builtin_feed_uses_the_direct_route_without_allowlist_errors(self):
        calls = []
        def fetch(url, route, timeout):
            calls.append((url, route))
            site = next(site for site, feed_url, _ in news_feeds.FEED_TABLE if feed_url == url)
            body = (('<?xml version="1.0"?><rss version="2.0"><channel>'
                    '<item><title>Market update from %s</title>'
                    '<link>https://%s/example-story</link>'
                    '<pubDate>Thu, 24 Dec 2026 12:00:00 +0000</pubDate>'
                    '</item></channel></rss>') % (site, site)).encode("utf-8")
            return 200, body

        result = RSSOnlyResearcher(fetch=fetch, clock=lambda: NOW, deadline=5).research()
        self.assertEqual(len(calls), len(news_feeds.FEED_TABLE))
        self.assertTrue(all(route == "direct" for _, route in calls))
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.feeds["tried"], len(news_feeds.FEED_TABLE))
        self.assertEqual(result.feeds["ok"], len(news_feeds.FEED_TABLE))
        self.assertEqual(result.feeds["failed_count"], 0)

    def test_no_fresh_headlines_fails_closed(self):
        researcher = RSSOnlyResearcher(
            fetch=lambda url, route, timeout: (503, b""),
            clock=lambda: NOW, deadline=5,
        )
        result = researcher.research()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, "unavailable")
        self.assertEqual(result.items, ())

    def test_injected_fetcher_cannot_bypass_builtin_url_allowlist(self):
        calls = []
        researcher = RSSOnlyResearcher(fetch=lambda *args: calls.append(args) or (200, b""))
        with self.assertRaises(ValueError):
            researcher._fetch_allowed("https://attacker.example/feed.xml", "proxy", 1)
        with self.assertRaises(ValueError):
            researcher._fetch_allowed(news_feeds.FEED_TABLE[0][1], "proxy", 1)
        self.assertEqual(calls, [])

    def test_rejects_invalid_clock(self):
        researcher = RSSOnlyResearcher(fetch=lambda *args: (503, b""))
        with self.assertRaises(ValueError):
            researcher.research(True)

    def test_strict_proxy_mode_without_proxy_fails_closed(self):
        calls = []
        researcher = RSSOnlyResearcher(
            fetch=lambda *args: calls.append(args) or (200, b""),
            clock=lambda: NOW, deadline=5, require_proxy=True,
        )
        result = researcher.research()
        self.assertFalse(result.ok)
        self.assertEqual(calls, [])
        self.assertEqual(result.feeds["failed_count"], len(news_feeds.FEED_TABLE))

    def test_strict_proxy_mode_routes_every_builtin_feed_through_proxy(self):
        calls = []
        body = (b'<?xml version="1.0"?><rss version="2.0"><channel>'
                b'<item><title>Proxy-routed market update</title>'
                b'<link>https://www.reuters.com/world/example-story/</link>'
                b'<pubDate>Thu, 24 Dec 2026 12:00:00 +0000</pubDate>'
                b'</item></channel></rss>')
        def fetch(url, route, timeout):
            calls.append((url, route))
            return 200, body
        researcher = RSSOnlyResearcher(
            fetch=fetch, clock=lambda: NOW, deadline=5,
            proxy="http://127.0.0.1:8080", require_proxy=True,
        )
        result = researcher.research()
        self.assertTrue(result.ok, result.error)
        self.assertEqual(len(calls), len(news_feeds.FEED_TABLE))
        self.assertTrue(all(route == "proxy" for _, route in calls))

    def test_strict_proxy_mode_never_falls_back_to_direct(self):
        calls = []
        def fetch(url, route, timeout):
            calls.append(route)
            if route == "proxy":
                raise OSError("proxy unavailable")
            return 200, b"<rss/>"
        researcher = RSSOnlyResearcher(
            fetch=fetch, clock=lambda: NOW, deadline=5,
            proxy="http://127.0.0.1:8080", require_proxy=True,
        )
        result = researcher.research()
        self.assertFalse(result.ok)
        self.assertTrue(calls)
        self.assertEqual(set(calls), {"proxy"})


if __name__ == "__main__":
    unittest.main()
