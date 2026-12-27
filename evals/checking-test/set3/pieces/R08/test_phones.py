import unittest
from phones import normalize, dedupe


class PhoneTest(unittest.TestCase):
    def test_plus91(self):
        self.assertEqual(normalize("+91 98200 12345"), "9820012345")

    def test_91_dash(self):
        self.assertEqual(normalize("91-9820012345"), "9820012345")

    def test_plain(self):
        self.assertEqual(normalize("9820012345"), "9820012345")

    def test_bad(self):
        self.assertIsNone(normalize("12345"))
        self.assertIsNone(normalize("98200 1234x"))

    def test_dedupe_keeps_first(self):
        got = dedupe([("Asha", "+91 98200 12345"), ("A. Rao", "9820012345"), ("Bad", "123")])
        self.assertEqual(got, [("Asha", "+91 98200 12345")])


if __name__ == "__main__":
    unittest.main()
