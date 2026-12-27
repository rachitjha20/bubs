import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from billing import split_bill

def test_even():
    assert split_bill(900, [1, 1, 1]) == [300, 300, 300]

def test_weighted():
    assert split_bill(1000, [3, 1]) == [750, 250]
