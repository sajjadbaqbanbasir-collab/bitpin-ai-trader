"""Fail-closed IP screening primitives for an egress proxy implementation.

This module is a validation building block only. It does NOT resolve DNS, pin a
socket destination, control a proxy, or protect a request unless the egress
proxy calls it on every A/AAAA answer and connects to the exact validated IPs.
"""
import ipaddress
from typing import Iterable, Tuple


class EgressPolicyError(ValueError):
    """A DNS answer set is empty, malformed, or contains a non-public address."""


def validate_public_egress_addresses(addresses: Iterable[str]) -> Tuple[str, ...]:
    """Return canonical public IPs, rejecting the entire set if any member is unsafe.

    All A and AAAA answers must be supplied together. A mixed public/private
    answer set is rejected rather than silently selecting the public member.
    IPv4-mapped IPv6 and scoped IPv6 literals are rejected explicitly.
    """
    if isinstance(addresses, (str, bytes)):
        raise EgressPolicyError("DNS answers must be an iterable of address strings")

    try:
        raw_addresses = list(addresses)
    except (TypeError, ValueError):
        raise EgressPolicyError("DNS answer set is invalid")

    if not raw_addresses:
        raise EgressPolicyError("DNS answer set is empty")

    validated = []
    seen = set()
    for raw in raw_addresses:
        if not isinstance(raw, str) or not raw or raw != raw.strip():
            raise EgressPolicyError("DNS answer contains an invalid address")
        try:
            address = ipaddress.ip_address(raw)
        except ValueError:
            raise EgressPolicyError("DNS answer contains an invalid address")

        if getattr(address, "scope_id", None) is not None:
            raise EgressPolicyError("Scoped IPv6 addresses are not allowed")
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
            raise EgressPolicyError("IPv4-mapped IPv6 addresses are not allowed")
        if not address.is_global:
            raise EgressPolicyError("DNS answer contains a non-public address")

        canonical = str(address)
        if canonical not in seen:
            seen.add(canonical)
            validated.append(canonical)

    return tuple(validated)
