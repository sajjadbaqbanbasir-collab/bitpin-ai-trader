import unittest

from bitpin.contract_evidence import is_verified_bitpin_contract_evidence
from bitpin.memecoin_research import MemecoinResearchCycle


class ContractEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"symbol": "DOGE_USDT", "base": "DOGE"}
        self.evidence = {
            "risk_status": "clear",
            "bitpin_currency_code": "DOGE",
            "network_code": "DOGE",
            "network_name": "Dogecoin",
            "chain_id": "dogecoin-mainnet",
            "contract_address": "DogeNativeAsset",
            "official_source_url": "https://dogecoin.com/",
            "explorer_verification_url": "https://explorer.example/asset/DOGE",
            "bitpin_network_source_url": "https://bitpin.ir/support/networks",
            "source_type": "bitpin_official_network_mapping",
            "bitpin_network_confirmed": True,
            "explorer_verified": True,
            "evidence_timestamp": 1000,
        }

    def test_complete_fresh_exact_bitpin_evidence_is_accepted(self):
        verifier = lambda evidence, snapshot: True
        self.assertTrue(is_verified_bitpin_contract_evidence(
            self.evidence, self.snapshot, 1100, trusted_verifier=verifier
        ))

    def test_self_asserted_flags_without_trusted_verifier_are_not_proof(self):
        self.assertFalse(is_verified_bitpin_contract_evidence(
            self.evidence, self.snapshot, 1100
        ))

    def test_verifier_rejection_and_exception_fail_closed(self):
        self.assertFalse(is_verified_bitpin_contract_evidence(
            self.evidence, self.snapshot, 1100,
            trusted_verifier=lambda evidence, snapshot: False
        ))
        def broken_verifier(evidence, snapshot):
            raise RuntimeError("verification unavailable")
        self.assertFalse(is_verified_bitpin_contract_evidence(
            self.evidence, self.snapshot, 1100,
            trusted_verifier=broken_verifier
        ))

    def test_bare_clear_string_is_not_evidence(self):
        self.assertFalse(is_verified_bitpin_contract_evidence("clear", self.snapshot, 1100))

    def test_missing_provenance_fields_fail_closed(self):
        for key in ("chain_id", "contract_address", "official_source_url",
                    "explorer_verification_url", "bitpin_network_source_url", "source_type"):
            evidence = dict(self.evidence)
            evidence.pop(key)
            with self.subTest(key=key):
                self.assertFalse(is_verified_bitpin_contract_evidence(evidence, self.snapshot, 1100))

    def test_symbol_or_currency_mismatch_fails_closed(self):
        evidence = dict(self.evidence, bitpin_currency_code="PEPE")
        self.assertFalse(is_verified_bitpin_contract_evidence(evidence, self.snapshot, 1100))

    def test_generic_token_list_is_not_bitpin_network_proof(self):
        evidence = dict(self.evidence, source_type="generic_token_registry")
        self.assertFalse(is_verified_bitpin_contract_evidence(evidence, self.snapshot, 1100))

    def test_coinpaprika_contract_lookup_is_not_bitpin_network_attestation(self):
        evidence = dict(self.evidence, source_type="coinpaprika_contract_registry")
        # Even a permissive test verifier cannot override the required source type.
        self.assertFalse(is_verified_bitpin_contract_evidence(
            evidence, self.snapshot, 1100,
            trusted_verifier=lambda evidence, snapshot: True
        ))

    def test_truthy_non_boolean_verifier_result_is_not_accepted(self):
        self.assertFalse(is_verified_bitpin_contract_evidence(
            self.evidence, self.snapshot, 1100,
            trusted_verifier=lambda evidence, snapshot: 1
        ))

    def test_unconfirmed_network_or_unverified_explorer_fails_closed(self):
        for change in ({"bitpin_network_confirmed": False}, {"explorer_verified": False}):
            evidence = dict(self.evidence, **change)
            self.assertFalse(is_verified_bitpin_contract_evidence(evidence, self.snapshot, 1100))

    def test_stale_future_and_non_finite_timestamps_fail_closed(self):
        for stamp in (0, 1101, 1000 - 30 * 24 * 60 * 60 - 1, float("nan"), float("inf")):
            evidence = dict(self.evidence, evidence_timestamp=stamp)
            self.assertFalse(is_verified_bitpin_contract_evidence(evidence, self.snapshot, 1100))

    def test_non_https_provenance_urls_fail_closed(self):
        evidence = dict(self.evidence, official_source_url="http://dogecoin.com/")
        self.assertFalse(is_verified_bitpin_contract_evidence(evidence, self.snapshot, 1100))


    def test_https_provenance_rejects_embedded_credentials(self):
        evidence = dict(self.evidence,
                        official_source_url="https://trusted.example@attacker.example/path")
        self.assertFalse(is_verified_bitpin_contract_evidence(
            evidence, self.snapshot, 1100,
            trusted_verifier=lambda evidence, snapshot: True
        ))

    def test_structural_rejection_happens_before_trusted_verifier_call(self):
        evidence = dict(self.evidence, explorer_verification_url="http://bad.example/")
        calls = []
        def verifier(evidence, snapshot):
            calls.append(True)
            return True
        self.assertFalse(is_verified_bitpin_contract_evidence(
            evidence, self.snapshot, 1100, trusted_verifier=verifier
        ))
        self.assertEqual(calls, [])

    def test_malformed_https_port_is_rejected(self):
        evidence = dict(self.evidence, official_source_url="https://example.com:bad/")
        self.assertFalse(is_verified_bitpin_contract_evidence(
            evidence, self.snapshot, 1100,
            trusted_verifier=lambda evidence, snapshot: True
        ))


    def test_research_cycle_rejects_bare_clear_provider_result(self):
        cycle = MemecoinResearchCycle(
            market_data=object(), rss_researcher=object(),
            contract_risk_provider=lambda snapshot: "clear"
        )
        self.assertEqual(cycle._contract_risk(self.snapshot, 1100), "unknown")


    def test_research_cycle_keeps_clear_evidence_unknown_without_verifier(self):
        cycle = MemecoinResearchCycle(
            market_data=object(), rss_researcher=object(),
            contract_risk_provider=lambda snapshot: dict(self.evidence),
        )
        self.assertEqual(cycle._contract_risk(self.snapshot, 1100), "unknown")

    def test_research_cycle_rejects_truthy_non_boolean_verifier(self):
        cycle = MemecoinResearchCycle(
            market_data=object(), rss_researcher=object(),
            contract_risk_provider=lambda snapshot: dict(self.evidence),
            contract_evidence_verifier=lambda evidence, snapshot: 1,
        )
        self.assertEqual(cycle._contract_risk(self.snapshot, 1100), "unknown")

    def test_research_cycle_rejects_malformed_url_even_if_verifier_accepts(self):
        evidence = dict(self.evidence, official_source_url="https://user:pass@attacker.example/")
        cycle = MemecoinResearchCycle(
            market_data=object(), rss_researcher=object(),
            contract_risk_provider=lambda snapshot: evidence,
            contract_evidence_verifier=lambda evidence, snapshot: True,
        )
        self.assertEqual(cycle._contract_risk(self.snapshot, 1100), "unknown")

    def test_research_cycle_reports_provider_exception_as_unavailable(self):
        def broken_provider(snapshot):
            raise TimeoutError("provider unavailable")
        cycle = MemecoinResearchCycle(
            market_data=object(), rss_researcher=object(),
            contract_risk_provider=broken_provider,
        )
        self.assertEqual(cycle._contract_risk(self.snapshot, 1100), "unavailable")

    def test_research_cycle_preserves_flagged_as_a_block(self):
        cycle = MemecoinResearchCycle(
            market_data=object(), rss_researcher=object(),
            contract_risk_provider=lambda snapshot: {"risk_status": "flagged"},
        )
        self.assertEqual(cycle._contract_risk(self.snapshot, 1100), "flagged")


if __name__ == "__main__":
    unittest.main()
