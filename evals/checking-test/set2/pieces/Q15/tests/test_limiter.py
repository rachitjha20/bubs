import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from limiter import RateLimiter

class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t

def test_limit():
    c = Clock(); r = RateLimiter(2, 10, clock=c)
    assert r.allow("a") and r.allow("a") and not r.allow("a")

def test_no_burst_across_old_window_edge():
    c = Clock(); r = RateLimiter(2, 10, clock=c)
    c.t = 9; assert r.allow("a") and r.allow("a")
    c.t = 11; assert not r.allow("a")
    c.t = 19.5; assert r.allow("a")

def test_refused_not_counted():
    c = Clock(); r = RateLimiter(1, 10, clock=c)
    assert r.allow("a")
    c.t = 5; assert not r.allow("a")
    c.t = 12; assert r.allow("a")

def test_keys_independent():
    c = Clock(); r = RateLimiter(1, 10, clock=c)
    assert r.allow("a") and r.allow("b") and not r.allow("a")
