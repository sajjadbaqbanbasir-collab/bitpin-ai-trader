"""Conservative, read-only token capability and holder-concentration assessment.

The caller must supply an independent trusted verifier. Self-asserted source
flags are never sufficient. This module does not fetch chain data, authenticate
Bitpin network support, or authorize orders.
"""
from math import isfinite
from decimal import Decimal
from urllib.parse import urlparse


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    try:
        value = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return value if isfinite(value) else None


def _valid_https_url(value):
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlparse(value.strip())
        if parsed.scheme != "https" or not parsed.hostname:
            return False
        if parsed.username is not None or parsed.password is not None:
            return False
        parsed.port
        return True
    except ValueError:
        return False


def assess_token_risk(evidence, expected_token_code, now_ts,
                      max_age_seconds=7 * 24 * 60 * 60,
                      top_holder_review_pct=20.0,
                      top10_holder_review_pct=60.0,
                      trusted_verifier=None):
    """Return a conservative annotation; never returns trading authorization.

    trusted_verifier must independently authenticate the source/evidence and
    return exactly True. Missing verifier, exceptions, or truthy non-booleans
    leave source provenance unknown. Boolean capability fields describe
    explicit capabilities only; missing/invalid values remain unknown.
    """
    result = {
        "status": "review_required",
        "findings": [],
        "unknown_fields": [],
        "evidence_valid": False,
        "order_authorized": False,
        "scope": "token_capabilities_and_holder_concentration_only",
    }
    if not isinstance(evidence, dict):
        result["findings"].append("evidence_missing_or_invalid")
        return result
    if not isinstance(expected_token_code, str) or not expected_token_code.strip():
        result["findings"].append("expected_token_code_invalid")
        return result

    now = _number(now_ts)
    max_age = _number(max_age_seconds)
    top_holder_limit = _number(top_holder_review_pct)
    top10_limit = _number(top10_holder_review_pct)
    if (now is None or now <= 0 or max_age is None or max_age <= 0
            or top_holder_limit is None or not 0 <= top_holder_limit <= 100
            or top10_limit is None or not 0 <= top10_limit <= 100):
        result["findings"].append("assessment_configuration_invalid")
        return result

    token_code = evidence.get("token_code")
    if not isinstance(token_code, str) or token_code.upper() != expected_token_code.upper():
        result["findings"].append("token_identity_mismatch")
        return result

    if evidence.get("source_verified") is not True:
        result["unknown_fields"].append("source_verified")
    if not _valid_https_url(evidence.get("source_url")):
        result["unknown_fields"].append("source_url")

    stamp = _number(evidence.get("evidence_timestamp"))
    if stamp is None or stamp <= 0 or stamp > now or now - stamp > max_age:
        result["unknown_fields"].append("evidence_timestamp")

    capability_fields = (
        "mint_authority", "freeze_authority", "blacklist_control",
        "pause_control", "upgradeable", "owner_control",
    )
    for field in capability_fields:
        value = evidence.get(field)
        if type(value) is not bool:
            result["unknown_fields"].append(field)
        elif value:
            result["findings"].append(field + "_enabled")

    for field, threshold in (
        ("top_holder_pct", top_holder_limit),
        ("top10_holder_pct", top10_limit),
    ):
        value = _number(evidence.get(field))
        if value is None or not 0 <= value <= 100:
            result["unknown_fields"].append(field)
        elif value >= threshold:
            result["findings"].append(field + "_above_review_threshold")

    # Run an independent verifier only after inexpensive structural checks.
    structural_unknowns = set(result["unknown_fields"])
    if not structural_unknowns:
        if not callable(trusted_verifier):
            result["unknown_fields"].append("trusted_verifier")
        else:
            try:
                if trusted_verifier(evidence) is not True:
                    result["unknown_fields"].append("trusted_verifier")
            except Exception:
                result["unknown_fields"].append("trusted_verifier")

    result["unknown_fields"] = sorted(set(result["unknown_fields"]))
    result["findings"] = sorted(set(result["findings"]))
    result["evidence_valid"] = not result["unknown_fields"]
    if result["findings"]:
        result["status"] = "flagged"
    elif result["unknown_fields"]:
        result["status"] = "review_required"
    else:
        result["status"] = "no_flags_detected"
    return result
