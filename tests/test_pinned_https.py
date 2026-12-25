import socket
import ssl
import threading
import unittest
from unittest.mock import Mock, patch

from bitpin.egress_policy import EgressPolicyError
from bitpin.pinned_https import (
    PinnedHTTPSError,
    _PinnedHTTPSConnection,
    make_pinned_https_transport,
)


class _Response:
    status = 200

    def __init__(self, chunks):
        self.chunks = list(chunks)

    def read(self, _size):
        return self.chunks.pop(0) if self.chunks else b""


class _Connection:
    def __init__(self, host, port, ip, timeout):
        self.host, self.port, self.ip, self.timeout = host, port, ip, timeout
        self.sock = None
        self.closed = False
        self.request_args = None

    def request(self, method, target, body=None, headers=None):
        self.request_args = (method, target, body, headers)

    def getresponse(self):
        return _Response([b"feed", b"-body", b""])

    def close(self):
        self.closed = True


class PinnedHTTPSTests(unittest.TestCase):
    def setUp(self):
        self.answers = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 443)),
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:4700:4700::1111", 443, 0, 0)),
        ]

    def test_resolves_all_answers_and_connects_only_to_validated_ip(self):
        made = []
        def factory(host, port, ip, timeout):
            conn = _Connection(host, port, ip, timeout)
            made.append(conn)
            return conn

        transport = make_pinned_https_transport(
            resolver=lambda host, port, type: self.answers,
            connection_factory=factory,
        )
        status, body = transport(
            "GET", "https://feeds.example.net/rss?q=1",
            {"Accept": "application/rss+xml"}, None, 5, 1024,
        )
        self.assertEqual((status, body), (200, b"feed-body"))
        self.assertEqual(made[0].host, "feeds.example.net")
        self.assertEqual(made[0].ip, "1.1.1.1")
        self.assertEqual(made[0].request_args, (
            "GET", "/rss?q=1", None, {"Accept": "application/rss+xml"}
        ))
        self.assertTrue(made[0].closed)

    def test_dns_resolution_is_bounded_by_request_deadline(self):
        started = threading.Event()
        release = threading.Event()
        finished = threading.Event()
        connections = []

        def slow_resolver(host, port, type):
            started.set()
            try:
                release.wait(2)
                return self.answers
            finally:
                finished.set()

        transport = make_pinned_https_transport(
            resolver=slow_resolver,
            connection_factory=lambda *args: connections.append(args),
        )
        with self.assertRaises(socket.timeout):
            transport("GET", "https://feeds.example.net/rss", {}, None, 0.1)
        self.assertTrue(started.is_set())
        self.assertEqual(connections, [])
        release.set()
        self.assertTrue(finished.wait(1))

    def test_dns_worker_capacity_is_bounded(self):
        started = threading.Event()
        release = threading.Event()
        count_lock = threading.Lock()
        started_count = [0]

        def slow_resolver(host, port, type):
            with count_lock:
                started_count[0] += 1
                if started_count[0] == 8:
                    started.set()
            release.wait(2)
            return self.answers[:1]

        transport = make_pinned_https_transport(
            resolver=slow_resolver,
            connection_factory=lambda *args: _Connection(*args),
        )

        def invoke():
            try:
                transport("GET", "https://feeds.example.net/rss", {}, None, 1)
            except Exception as exc:
                errors.append(exc)

        workers = [threading.Thread(target=invoke) for _ in range(8)]
        try:
            for worker in workers:
                worker.start()
            self.assertTrue(started.wait(1))
            with self.assertRaises(socket.timeout):
                transport("GET", "https://feeds.example.net/rss", {}, None, 0.1)
        finally:
            release.set()
            for worker in workers:
                worker.join(2)
        self.assertFalse(any(worker.is_alive() for worker in workers))

    def test_mixed_public_and_private_dns_answers_reject_before_connect(self):
        answers = self.answers + [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))
        ]
        calls = []
        transport = make_pinned_https_transport(
            resolver=lambda host, port, type: answers,
            connection_factory=lambda *args: calls.append(args),
        )
        with self.assertRaises(EgressPolicyError):
            transport("GET", "https://feeds.example.net/rss", {}, None, 5)
        self.assertEqual(calls, [])

    def test_empty_dns_answer_set_fails_closed(self):
        transport = make_pinned_https_transport(
            resolver=lambda host, port, type: [],
            connection_factory=lambda *args: self.fail("must not connect"),
        )
        with self.assertRaises(EgressPolicyError):
            transport("GET", "https://feeds.example.net/rss", {}, None, 5)

    def test_rejects_non_https_credentials_nonstandard_port_and_fragment(self):
        transport = make_pinned_https_transport(
            resolver=lambda *args, **kwargs: self.answers,
            connection_factory=lambda *args: self.fail("must not connect"),
        )
        for url in (
            "http://feeds.example.net/rss",
            "https://user:pass@feeds.example.net/rss",
            "https://feeds.example.net:8443/rss",
            "https://feeds.example.net/rss#fragment",
        ):
            with self.subTest(url=url), self.assertRaises(PinnedHTTPSError):
                transport("GET", url, {}, None, 5)

    def test_response_size_limit_is_enforced(self):
        transport = make_pinned_https_transport(
            resolver=lambda host, port, type: self.answers[:1],
            connection_factory=lambda *args: _Connection(*args),
        )
        with self.assertRaises(PinnedHTTPSError):
            transport("GET", "https://feeds.example.net/rss", {}, None, 5, 3)

    def test_tcp_destination_is_pinned_but_tls_hostname_is_preserved(self):
        raw_socket = Mock()
        wrapped = Mock()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        conn = _PinnedHTTPSConnection("feeds.example.net", 443, "1.1.1.1", 5, context)
        with patch("bitpin.pinned_https.socket.create_connection", return_value=raw_socket) as create:
            with patch.object(ssl.SSLContext, "wrap_socket", return_value=wrapped) as wrap:
                conn.connect()
        create.assert_called_once_with(("1.1.1.1", 443), 5, None)
        wrap.assert_called_once_with(raw_socket, server_hostname="feeds.example.net")
        self.assertIs(conn.sock, wrapped)


if __name__ == "__main__":
    unittest.main()
