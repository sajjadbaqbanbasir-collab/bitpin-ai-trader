import unittest

from bitpin.memecoin_research import MemecoinResearchCycle, _rotating_symbol_window


class MarketRotationTests(unittest.TestCase):
    def test_rotation_advances_without_starving_later_symbols(self):
        symbols = tuple("S%d" % index for index in range(7))
        first = _rotating_symbol_window(symbols, 2, now=1, interval_seconds=900)
        second = _rotating_symbol_window(symbols, 2, now=901, interval_seconds=900)
        third = _rotating_symbol_window(symbols, 2, now=1801, interval_seconds=900)
        self.assertEqual(first, ("S0", "S1"))
        self.assertEqual(second, ("S2", "S3"))
        self.assertEqual(third, ("S4", "S5"))
        self.assertTrue(set(first).isdisjoint(second))
        self.assertTrue(set(second).isdisjoint(third))

    def test_rotation_wraps_at_catalogue_end_and_keeps_fixed_window(self):
        symbols = tuple("S%d" % index for index in range(5))
        self.assertEqual(
            _rotating_symbol_window(symbols, 2, now=2701, interval_seconds=900),
            ("S1", "S2"),
        )
        self.assertEqual(
            _rotating_symbol_window(symbols, 2, now=899, interval_seconds=900),
            ("S0", "S1"),
        )


    def test_rotation_interval_rejects_non_finite_and_unrepresentable_values(self):
        for invalid in (True, 0, -1, float("nan"), float("inf"), 10 ** 10000):
            with self.subTest(value=type(invalid).__name__):
                with self.assertRaises(ValueError):
                    MemecoinResearchCycle(
                        object(), object(), rotation_interval_seconds=invalid
                    )

    def test_rotation_returns_short_catalogue_unchanged(self):
        symbols = ("BTC_IRT", "ETH_USDT")
        self.assertEqual(
            _rotating_symbol_window(symbols, 12, now=1000, interval_seconds=900),
            symbols,
        )


if __name__ == "__main__":
    unittest.main()
