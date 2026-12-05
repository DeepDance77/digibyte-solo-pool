import unittest
from dgbcommon.units import COIN, CENT, format_dgb, parse_dgb


class UnitsTest(unittest.TestCase):
    def test_constants_are_eight_decimals(self):
        self.assertEqual(COIN, 100_000_000)      # consensus/amount.h
        self.assertEqual(CENT, 1_000_000)

    def test_format(self):
        self.assertEqual(format_dgb(50 * COIN), "50")
        self.assertEqual(format_dgb(150_000_000), "1.5")
        self.assertEqual(format_dgb(1), "0.00000001")
        self.assertEqual(format_dgb(0), "0")
        self.assertEqual(format_dgb(-225_000_000), "-2.25")
        self.assertEqual(format_dgb(7_200_000_000_000), "72000")   # Regtest-Belohnung, gegen echten Core gemessen

    def test_parse_roundtrip(self):
        for units in (0, 1, 99_999_999, 100_000_000, 5_000_000_000, 12_345_678_901):
            self.assertEqual(parse_dgb(format_dgb(units)), units)

    def test_parse_rejects_bad_input(self):
        for bad in ("", "abc", "1.2.3", "0.000000001", "1e6"):
            with self.assertRaises(ValueError):
                parse_dgb(bad)

    def test_format_rejects_float(self):
        with self.assertRaises(TypeError):
            format_dgb(1.5)


if __name__ == "__main__":
    unittest.main()
