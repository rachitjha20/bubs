import sys, os, time, pytest
from datetime import date, timedelta
sys.path.insert(0, os.environ["WORK_SRC"])
from workdays import business_days

def slow(s, e, h=()):
    if e < s: return -slow(e, s, h)
    hs = {x for x in h}
    n = 0; d = s
    while d < e:
        if d.weekday() < 5 and d not in hs: n += 1
        d += timedelta(1)
    return n

def test_weekend_holiday():
    assert business_days(date(2026,1,5), date(2026,1,12), [date(2026,1,10)]) == 5
def test_outside_holiday():
    assert business_days(date(2026,1,5), date(2026,1,12), [date(2026,1,12), date(2026,1,2)]) == 5
def test_dupe():
    assert business_days(date(2026,1,5), date(2026,1,12), [date(2026,1,6), date(2026,1,6)]) == 4
def test_neg_and_zero():
    assert business_days(date(2026,1,12), date(2026,1,5), [date(2026,1,6)]) == -4
    assert business_days(date(2026,1,7), date(2026,1,7)) == 0
def test_many_random():
    import random
    r = random.Random(4)
    for _ in range(400):
        s = date(2020,1,1) + timedelta(r.randrange(0, 900)); e = s + timedelta(r.randrange(-40, 40))
        h = [s + timedelta(r.randrange(-10, 50)) for _ in range(r.randrange(0, 6))]
        assert business_days(s, e, h) == slow(s, e, h), (s, e, h)
def test_fast():
    s = date(1950,1,1); e = date(2050,1,1)
    h = [s + timedelta(i*36) for i in range(1000)]
    t = time.time(); v = business_days(s, e, h); dt = time.time() - t
    assert dt < 0.5
    assert v == slow(s, e, h)
