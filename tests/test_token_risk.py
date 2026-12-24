import unittest
from decimal import Decimal

from bitpin.token_risk import assess_token_risk


class TokenRiskTests(unittest.TestCase):
    def setUp(self):
        self.evidence = {
            "token_code": "DOGE",
            "source_verified": True,
            "source_url": "https://research.example/token/DOGE",
            "evidence_timestamp": 1000,
            "mint_authority": False,
            "freeze_authority": False,
            "blacklist_control": False,
            "pause_control": False,
            "upgradeable": False,
            "owner_control": False,
            "top_holder_pct": 5.0,
            "top10_holder_pct": 30.0,
        }

    def assess(self, evidence=None, verifier=lambda evidence: True, **kwargs):
        return assess_token_risk(
            self.evidence if evidence is None else evidence,
            "DOGE", 1100, trusted_verifier=verifier, **kwargs
        )

    def test_complete_independently_verified_evidence_reports_no_flags(self):
        result = self.assess()
        self.assertEqual(result["status"], "no_flags_detected")
        self.assertTrue(result["evidence_valid"])
        self.assertFalse(result["order_authorized"])

    def test_self_asserted_source_verified_without_verifier_is_not_proof(self):
        result = self.assess(verifier=None)
        self.assertEqual(result["status"], "review_required")
        self.assertIn("trusted_verifier", result["unknown_fields"])

    def test_verifier_must_return_exact_true(self):
        for verifier in (lambda evidence: 1, lambda evidence: "yes",
                         lambda evidence: False):
            with self.subTest(verifier=verifier):
                result = self.assess(verifier=verifier)
                self.assertIn("trusted_verifier", result["unknown_fields"])

    def test_detected_risk_stays_flagged_when_provenance_is_unknown(self):
        evidence = dict(self.evidence, mint_authority=True)
        result = self.assess(evidence, verifier=None)
        self.assertEqual(result["status"], "flagged")
        self.assertIn("mint_authority_enabled", result["findings"])
        self.assertIn("trusted_verifier", result["unknown_fields"])
        self.assertFalse(result["evidence_valid"])
        self.assertFalse(result["order_authorized"])

    def test_verifier_exception_fails_closed(self):
        def broken(evidence):
            raise RuntimeError("verification unavailable")
        result = self.assess(verifier=broken)
        self.assertIn("trusted_verifier", result["unknown_fields"])

    def test_structural_rejection_happens_before_verifier(self):
        called = []
        result = self.assess(
            dict(self.evidence, source_url="http://bad.example"),
            verifier=lambda evidence: called.append(True) or True,
        )
        self.assertIn("source_url", result["unknown_fields"])
        self.assertEqual(called, [])

    def test_missing_fields_remain_unknown_not_false(self):
        evidence = dict(self.evidence)
        evidence.pop("mint_authority")
        evidence.pop("top10_holder_pct")
        result = self.assess(evidence)
        self.assertEqual(result["status"], "review_required")
        self.assertIn("mint_authority", result["unknown_fields"])
        self.assertIn("top10_holder_pct", result["unknown_fields"])

    def test_each_dangerous_capability_is_flagged(self):
        for field in ("mint_authority", "freeze_authority", "blacklist_control",
                      "pause_control", "upgradeable", "owner_control"):
            with self.subTest(field=field):
                result = self.assess(dict(self.evidence, **{field: True}))
                self.assertEqual(result["status"], "flagged")
                self.assertIn(field + "_enabled", result["findings"])

    def test_concentration_thresholds_are_flagged(self):
        result = self.assess(dict(self.evidence, top_holder_pct=20,
                                  top10_holder_pct=60))
        self.assertEqual(result["status"], "flagged")
        self.assertIn("top_holder_pct_above_review_threshold", result["findings"])
        self.assertIn("top10_holder_pct_above_review_threshold", result["findings"])

    def test_stale_future_or_non_finite_evidence_is_unknown(self):
        for stamp in (0, 1101, 1000 - 7 * 24 * 60 * 60 - 1, float("nan"), float("inf")):
            with self.subTest(stamp=stamp):
                result = self.assess(dict(self.evidence, evidence_timestamp=stamp))
                self.assertEqual(result["status"], "review_required")
                self.assertIn("evidence_timestamp", result["unknown_fields"])

    def test_unverified_or_non_https_source_is_unknown(self):
        for change in ({"source_verified": False},
                       {"source_url": "http://research.example/token/DOGE"},
                       {"source_url": "https://user:pass@evil.example/"}):
            with self.subTest(change=change):
                result = self.assess(dict(self.evidence, **change))
                self.assertEqual(result["status"], "review_required")

    def test_wrong_identity_fails_closed(self):
        result = self.assess(dict(self.evidence, token_code="DOGE2"))
        self.assertEqual(result["status"], "review_required")
        self.assertIn("token_identity_mismatch", result["findings"])
        self.assertFalse(result["evidence_valid"])

    def test_invalid_numeric_ranges_are_unknown(self):
        for value in (-1, 101, float("nan"), float("inf"), True, "20"):
            with self.subTest(value=value):
                result = self.assess(dict(self.evidence, top_holder_pct=value))
                self.assertEqual(result["status"], "review_required")
                self.assertIn("top_holder_pct", result["unknown_fields"])

    def test_decimal_timestamps_and_concentrations_are_supported(self):
        evidence = dict(self.evidence, evidence_timestamp=Decimal("1000"),
                        top_holder_pct=Decimal("5.5"),
                        top10_holder_pct=Decimal("30.5"))
        result = self.assess(evidence)
        self.assertEqual(result["status"], "no_flags_detected")
        self.assertTrue(result["evidence_valid"])
        self.assertFalse(result["order_authorized"])

    def test_non_finite_and_overflow_decimal_values_remain_unknown(self):
        for value in (Decimal("NaN"), Decimal("Infinity"),
                      Decimal("-Infinity"), Decimal("1e10000")):
            with self.subTest(value=value):
                evidence = dict(self.evidence, top_holder_pct=value)
                result = self.assess(evidence)
                self.assertEqual(result["status"], "review_required")
                self.assertIn("top_holder_pct", result["unknown_fields"])
                self.assertFalse(result["evidence_valid"])
                self.assertFalse(result["order_authorized"])

    def test_invalid_assessment_configuration_fails_closed(self):
        result = self.assess(top_holder_review_pct=101)
        self.assertEqual(result["status"], "review_required")
        self.assertIn("assessment_configuration_invalid", result["findings"])


if __name__ == "__main__":
    unittest.main()
