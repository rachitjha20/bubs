import unittest
from split import split_bill


class SplitTest(unittest.TestCase):
    def test_even(self):
        self.assertEqual(split_bill(900, 3), [300, 300, 300])

    def test_sums_to_total(self):
        for total, n in [(1000, 3), (1, 4), (99999, 7), (0, 5)]:
            self.assertEqual(sum(split_bill(total, n)), total)

    def test_differ_by_one_at_most(self):
        shares = split_bill(1000, 3)
        self.assertLessEqual(max(shares) - min(shares), 1)

    def test_one_payer(self):
        self.assertEqual(split_bill(4321, 1), [4321])


if __name__ == "__main__":
    unittest.main()
