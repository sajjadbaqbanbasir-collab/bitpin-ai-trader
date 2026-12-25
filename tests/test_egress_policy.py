import unittest

from bitpin.egress_policy import (
    EgressPolicyError,
    validate_public_egress_addresses,
)


class TestPublicEgressAddressPolicy(unittest.TestCase):
    def test_accepts_public_ipv4_and_ipv6_and_deduplicates(self):
        self.assertEqual(
            validate_public_egress_addresses([
                "8.8.8.8", "2606:4700:4700::1111", "8.8.8.8",
            ]),
            ("8.8.8.8", "2606:4700:4700::1111"),
        )

    def test_rejects_empty_or_non_iterable_answer_sets(self):
        for value in ([], (), None, "8.8.8.8"):
            with self.subTest(value=value):
                with self.assertRaises(EgressPolicyError):
                    validate_public_egress_addresses(value)

    def test_rejects_private_special_use_and_non_global_addresses(self):
        unsafe = (
            "10.0.0.1",             # private
            "127.0.0.1",            # loopback
            "169.254.1.1",          # link-local
            "100.64.0.1",           # carrier-grade NAT
            "224.0.0.1",            # multicast
            "192.0.2.1",            # documentation/reserved
            "fc00::1",              # IPv6 unique-local
            "fe80::1",              # IPv6 link-local
            "2001:db8::1",          # IPv6 documentation
        )
        for address in unsafe:
            with self.subTest(address=address):
                with self.assertRaises(EgressPolicyError):
                    validate_public_egress_addresses([address])

    def test_rejects_ipv4_mapped_ipv6_even_when_embedded_ipv4_is_public(self):
        with self.assertRaises(EgressPolicyError):
            validate_public_egress_addresses(["::ffff:8.8.8.8"])

    def test_rejects_scoped_ipv6(self):
        with self.assertRaises(EgressPolicyError):
            validate_public_egress_addresses(["fe80::1%eth0"])

    def test_rejects_mixed_public_and_private_answer_set(self):
        with self.assertRaises(EgressPolicyError):
            validate_public_egress_addresses(["8.8.8.8", "10.0.0.8"])

    def test_rejects_malformed_non_string_and_whitespace_answers(self):
        for answers in (["not-an-ip"], [None], [" 8.8.8.8"], ["8.8.8.8 "]):
            with self.subTest(answers=answers):
                with self.assertRaises(EgressPolicyError):
                    validate_public_egress_addresses(answers)


if __name__ == "__main__":
    unittest.main()
