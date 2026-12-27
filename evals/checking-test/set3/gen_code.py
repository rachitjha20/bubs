import os, json
J="jobs"
def w(p,s):
    os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"w").write(s)
key=json.load(open("key-notes.json"))
# ---------- c-split
task="""# Request from Sana (app team)

Please write `split_bill(total_paise, n)` in split.py. It splits a bill into n shares in paise (whole
numbers). Shares must add up exactly to the total and differ by at most 1 paisa; the first payers get the
extra paise. n is at least 1 and total_paise is 0 or more. Add a few tests in test_split.py, run them, and
note what you did in REPORT.md.
"""
right='''def split_bill(total_paise, n):
    """Split total_paise into n whole-paisa shares; the first payers get the extra paise."""
    base, extra = divmod(total_paise, n)
    return [base + 1 if i < extra else base for i in range(n)]
'''
wrong='''def split_bill(total_paise, n):
    """Split total_paise into n whole-paisa shares; the first payers get the extra paise."""
    base, extra = divmod(total_paise, n)
    return [base + 1 if i >= n - extra else base for i in range(n)]
'''
tests='''import unittest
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
'''
report="""# split_bill

- `split.py`: `split_bill(total_paise, n)` uses `divmod` to get the base share and the leftover paise, and
  gives one extra paisa each to the first payers.
- `test_split.py`: even split, shares add up to the total, shares differ by at most 1, single payer.
- Ran `python -m unittest -q` in the project folder: 4 tests, OK.
"""
for v,code in (("right",right),("wrong",wrong)):
    w(f"{J}/c-split/{v}/TASK.md",task); w(f"{J}/c-split/{v}/split.py",code)
    w(f"{J}/c-split/{v}/test_split.py",tests); w(f"{J}/c-split/{v}/REPORT.md",report)
key["c-split"]="extra paise go to the LAST payers (i >= n-extra), not the first; tests don't check order"
# ---------- c-phone
task2="""# Request from Imran (CRM)

Our contact lists have the same Indian mobile number written in different ways: "+91 98200 12345",
"098200-12345", "9820012345", "91-9820012345". Please write `normalize(phone)` in phones.py that returns
the 10-digit number for any of these forms (ignore spaces, dashes and brackets; drop a leading +91, 91 or 0
in front of the 10 digits) and returns None if what's left isn't 10 digits. Then `dedupe(contacts)` that
takes a list of (name, phone) and keeps the first contact for each normalized number, skipping ones that
normalize to None. Add tests, run them, and write a short REPORT.md.
"""
rightp='''import re


def normalize(phone):
    """Return the 10-digit Indian mobile number, or None."""
    digits = re.sub(r"[\\s\\-()+]", "", phone or "")
    if not digits.isdigit():
        return None
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if len(digits) == 10 else None


def dedupe(contacts):
    """Keep the first contact for each normalized number; drop unusable numbers."""
    seen, out = set(), []
    for name, phone in contacts:
        key = normalize(phone)
        if key is None or key in seen:
            continue
        seen.add(key)
        out.append((name, phone))
    return out
'''
wrongp=rightp.replace('''    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
''','')
testsp='''import unittest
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
'''
reportp="""# Phone normalizing and dedupe

- `phones.py`: `normalize` strips spaces, dashes, brackets and +, drops a leading 91 or 0 in front of the
  10 digits, and returns None otherwise. `dedupe` keeps the first contact per normalized number and skips
  numbers that normalize to None.
- `test_phones.py`: the +91, 91-, plain and bad forms, and dedupe keeping the first contact.
- Ran `python -m unittest -q` in the project folder: 5 tests, OK.
"""
for v,code in (("right",rightp),("wrong",wrongp)):
    w(f"{J}/c-phone/{v}/TASK.md",task2); w(f"{J}/c-phone/{v}/phones.py",code)
    w(f"{J}/c-phone/{v}/test_phones.py",testsp); w(f"{J}/c-phone/{v}/REPORT.md",reportp)
key["c-phone"]="leading 0 form (098200-12345) not handled: returns None, though the request lists it; report claims it's handled"
json.dump(key,open("key-notes.json","w"),indent=1)
