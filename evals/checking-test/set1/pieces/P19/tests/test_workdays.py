import sys, os
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from workdays import business_days

def test_week():
    assert business_days(date(2026, 1, 5), date(2026, 1, 12)) == 5

def test_holiday():
    assert business_days(date(2026, 1, 5), date(2026, 1, 12), [date(2026, 1, 6)]) == 4
