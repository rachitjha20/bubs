import sys, os, pytest
sys.path.insert(0, os.environ["WORK_SRC"])
from duration import parse_duration

@pytest.mark.parametrize("t,v", [("1h30m", 5400), ("90s", 90), ("1.5h", 5400), ("2d4h", 187200),
    ("1H", 3600), ("1h 30m", 5400), ("  45s ", 45), ("0.5m", 30), ("30m1h", 5400), ("0.25m", 15), ("1d", 86400)])
def test_ok(t, v):
    r = parse_duration(t)
    assert r == v and isinstance(r, int)

@pytest.mark.parametrize("t", ["", "   ", "banana", "1h-30m", "h1", "1x", "1h2h", "0.3s", "1.h", "h", "1h30", "--1h", "1h1H"])
def test_bad(t):
    with pytest.raises(ValueError):
        parse_duration(t)
