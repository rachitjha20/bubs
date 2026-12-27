import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from duration import parse_duration

def test_basic():
    assert parse_duration("1h30m") == 5400

def test_seconds():
    assert parse_duration("90s") == 90

import pytest

def test_decimal_and_case_and_spaces():
    assert parse_duration("1.5h") == 5400
    assert parse_duration("0.5m") == 30
    assert parse_duration("1H") == 3600
    assert parse_duration(" 1h 30m ") == 5400
    assert parse_duration("2d4h") == 2 * 86400 + 4 * 3600

@pytest.mark.parametrize("text", ["", "   ", "0.3s", "1h-30m", "banana", "h1", "1h2h", "1h2H", "1", "1.h"])
def test_invalid(text):
    with pytest.raises(ValueError):
        parse_duration(text)
