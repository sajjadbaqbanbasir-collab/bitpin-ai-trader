"""HTTPS RSS transport that validates every DNS answer and pins the TCP peer IP.

The URL hostname remains the HTTP Host and TLS SNI/certificate name. Only the
TCP destination is replaced with an IP from the validated A/AAAA answer set.
Redirects are returned to the caller and are never followed here.
"""
import http.client
import queue
import socket
import ssl
import threading
import time
import urllib.parse

from .egress_policy import EgressPolicyError, validate_public_egress_addresses


_DNS_WORKER_SLOTS = threading.BoundedSemaphore(8)


class PinnedHTTPSError(ValueError):
    """The URL, DNS answer set, or response violates the pinned HTTPS policy."""


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection whose TCP connection goes to one validated IP, not a DNS name."""

    def __init__(self, host, port, pinned_ip, timeout, context=None):
        super().__init__(host, port, timeout=timeout, context=context or ssl.create_default_context())
        self._pinned_ip = pinned_ip
        self._create_connection = self._create_pinned_connection

    def _create_pinned_connection(self, _address, timeout, source_address):
        return socket.create_connection((self._pinned_ip, self.port), timeout, source_address)


def _resolve_before_deadline(resolve, host, port, deadline):
    """Run a potentially blocking system resolver behind a bounded caller wait.

    The daemon worker may outlive a timeout if the platform resolver itself
    hangs; it cannot open sockets or affect the pinned connection.
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise socket.timeout("pinned HTTPS DNS deadline exceeded")

    if not _DNS_WORKER_SLOTS.acquire(timeout=remaining):
        raise socket.timeout("pinned HTTPS DNS worker capacity exhausted")

    result_queue = queue.Queue(maxsize=1)

    def run_resolver():
        try:
            try:
                result_queue.put((True, resolve(host, port, type=socket.SOCK_STREAM)))
            except Exception as exc:
                result_queue.put((False, exc))
        finally:
            _DNS_WORKER_SLOTS.release()

    worker = threading.Thread(
        target=run_resolver,
        name="bitpin-rss-dns",
        daemon=True,
    )
    try:
        worker.start()
    except Exception:
        _DNS_WORKER_SLOTS.release()
        raise
    try:
        succeeded, result = result_queue.get(timeout=remaining)
    except queue.Empty:
        raise socket.timeout("pinned HTTPS DNS deadline exceeded")
    if not succeeded:
        raise result
    return result


def make_pinned_https_transport(resolver=None, connection_factory=None):
    """Return a transport(method,url,headers,body,timeout,max_bytes)->(status,body).

    Every A/AAAA answer is checked; one unsafe answer rejects the whole hostname.
    Each attempt connects to the exact checked IP while TLS verification and SNI
    continue to use the original hostname. Only HTTPS on standard port 443 is
    accepted. No proxy is used by this transport. DNS waiting is bounded by the
    same monotonic request deadline; a stuck platform resolver worker is daemonized.
    """
    resolve = resolver or socket.getaddrinfo
    factory = connection_factory or _PinnedHTTPSConnection

    def transport(method, url, headers, body, timeout, max_bytes=3 * 1024 * 1024):
        try:
            parsed = urllib.parse.urlsplit(url)
            host = parsed.hostname
            port = parsed.port or 443
        except ValueError:
            raise PinnedHTTPSError("invalid HTTPS feed URL")
        if (parsed.scheme.lower() != "https" or not host or port != 443
                or parsed.username is not None or parsed.password is not None
                or parsed.fragment):
            raise PinnedHTTPSError("only credential-free HTTPS URLs on port 443 are allowed")

        deadline = time.monotonic() + max(0.1, float(timeout))
        try:
            answers = _resolve_before_deadline(resolve, host, port, deadline)
            raw_ips = []
            for answer in answers:
                sockaddr = answer[4]
                if not isinstance(sockaddr, tuple) or not sockaddr:
                    raise PinnedHTTPSError("DNS answer is malformed")
                raw_ips.append(sockaddr[0])
            pinned_ips = validate_public_egress_addresses(raw_ips)
        except (PinnedHTTPSError, EgressPolicyError, socket.timeout):
            raise
        except Exception as exc:
            raise PinnedHTTPSError("DNS resolution failed (%s)" % type(exc).__name__)

        target = urllib.parse.urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
        last_error = None
        for ip in pinned_ips:
            left = deadline - time.monotonic()
            if left <= 0:
                raise socket.timeout("pinned HTTPS request deadline exceeded")
            conn = factory(host, port, ip, left)
            try:
                conn.timeout = left
                conn.request(method, target, body=body, headers=dict(headers or {}))
                response = conn.getresponse()
                chunks, size = [], 0
                while True:
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise socket.timeout("pinned HTTPS response deadline exceeded")
                    if getattr(conn, "sock", None) is not None:
                        conn.sock.settimeout(max(0.05, left))
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > int(max_bytes):
                        raise PinnedHTTPSError("HTTPS response exceeds the configured size limit")
                    chunks.append(chunk)
                return int(response.status), b"".join(chunks)
            except (OSError, http.client.HTTPException, ssl.SSLError, PinnedHTTPSError) as exc:
                last_error = exc
                if isinstance(exc, PinnedHTTPSError):
                    raise
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        if last_error is not None:
            raise last_error
        raise PinnedHTTPSError("DNS returned no usable public addresses")

    return transport
