import unittest

from bitpin import news_feeds as nf


class ProxyOnlyPolicyTests(unittest.TestCase):
    def test_strict_mode_overrides_direct_feed_route(self):
        calls = []

        def fetch(url, route, timeout):
            calls.append(route)
            return 200, b"<rss><channel><item><title>Test</title><link>https://example.com/a</link><pubDate>Thu, 22 Sep 2026 10:30:00 GMT</pubDate></item></channel></rss>"

        feed = nf.Feed("example.com", "https://example.com/rss", "direct")
        result = nf.fetch_feeds([feed], fetch, has_proxy=True, require_proxy=True)

        self.assertEqual(calls, ["proxy"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].route, "proxy")

    def test_strict_mode_without_proxy_blocks_direct_feed(self):
        calls = []

        def fetch(url, route, timeout):
            calls.append(route)
            return 200, b"<rss/>"

        feed = nf.Feed("example.com", "https://example.com/rss", "direct")
        result = nf.fetch_feeds([feed], fetch, has_proxy=False, require_proxy=True)

        self.assertEqual(calls, [])
        self.assertFalse(result[0].ok)
        self.assertIn("required feed proxy", result[0].error)

    def test_proxy_failure_does_not_fall_back_for_direct_feed(self):
        calls = []

        def fetch(url, route, timeout):
            calls.append(route)
            if route == "proxy":
                raise OSError("proxy unavailable")
            return 200, b"<rss/>"

        feed = nf.Feed("example.com", "https://example.com/rss", "direct")
        result = nf.fetch_feeds([feed], fetch, has_proxy=True, require_proxy=True)

        self.assertEqual(calls, ["proxy"])
        self.assertFalse(result[0].ok)


if __name__ == "__main__":
    unittest.main()
