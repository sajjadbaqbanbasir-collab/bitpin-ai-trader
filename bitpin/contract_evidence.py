"""Fail-closed validation for Bitpin-listed token contract evidence.

A contract can be marked clear only when the evidence binds the exact Bitpin
currency code to an explicitly supported network and a verified contract.
Symbol-only matching and bare provider strings are never sufficient.
"""
from urllib.parse import urlparse
from math import isfinite

_REQUIRED_TEXT = (
    "bitpin_currency_code", "network_code", "network_name", "chain_id",
    "contract_address", "official_source_url", "explorer_verification_url",
    "bitpin_network_source_url", "source_type",
)

def _https_url(value):
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        parsed.port  # Accessing port validates malformed/out-of-range port values.
    except ValueError:
        return False
    return True

def is_verified_bitpin_contract_evidence(evidence, snapshot, now_ts,
                                         max_age_seconds=30 * 24 * 60 * 60,
                                         trusted_verifier=None):
    """Return True only when a separately trusted verifier authenticates evidence.

    Structural fields and self-asserted booleans are not proof. The verifier
    must independently authenticate the source/attestation (for example via
    pinned keys or a controlled allowlisted fetch). No verifier is configured
    in the default research runtime, so contract risk stays unknown.
    """
    if not isinstance(evidence, dict) or not isinstance(snapshot, dict):
        return False
    if (isinstance(now_ts, bool) or not isinstance(now_ts, (int, float))
            or not isfinite(now_ts)):
        return False
    if (isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int)
            or max_age_seconds <= 0):
        return False
    if any(not isinstance(evidence.get(key), str) or not evidence[key].strip()
           for key in _REQUIRED_TEXT):
        return False
    expected_currency = snapshot.get("base")
    if (not isinstance(expected_currency, str)
            or evidence["bitpin_currency_code"].upper() != expected_currency.upper()):
        return False
    if evidence["source_type"] != "bitpin_official_network_mapping":
        return False
    if evidence.get("bitpin_network_confirmed") is not True:
        return False
    if evidence.get("explorer_verified") is not True:
        return False
    if evidence.get("risk_status") != "clear":
        return False
    if not callable(trusted_verifier):
        return False
    if not all(_https_url(evidence.get(key)) for key in (
        "official_source_url", "explorer_verification_url",
        "bitpin_network_source_url",
    )):
        return False
    chain_id = evidence.get("chain_id")
    if isinstance(chain_id, bool) or not str(chain_id).strip():
        return False
    address = evidence.get("contract_address", "").strip()
    if len(address) < 8:
        return False
    stamp = evidence.get("evidence_timestamp")
    if (isinstance(stamp, bool) or not isinstance(stamp, (int, float))
            or not isfinite(stamp)):
        return False
    if stamp <= 0 or stamp > now_ts or now_ts - stamp > max_age_seconds:
        return False
    # Invoke an external verifier only after all cheap structural checks pass.
    try:
        if trusted_verifier(evidence, snapshot) is not True:
            return False
    except Exception:
        return False
    return True
