import os, sys
sys.path.insert(0, os.environ["WORK_DIR"])
for m in list(sys.modules):
    if m == "limiter": del sys.modules[m]
from limiter import RateLimiter
class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t
def test_exact_boundary():
    c = Clock(); r = RateLimiter(1, 10, clock=c)
    assert r.allow("a"); c.t = 9.999; assert not r.allow("a")
    c.t = 10.0; assert r.allow("a")
def test_rolling():
    c = Clock(); r = RateLimiter(2, 10, clock=c)
    c.t = 9; assert r.allow("a") and r.allow("a")
    c.t = 18.9; assert not r.allow("a")
    c.t = 19; assert r.allow("a") and r.allow("a") and not r.allow("a")
def test_refused():
    c = Clock(); r = RateLimiter(1, 10, clock=c)
    assert r.allow("k"); c.t = 5; assert not r.allow("k"); c.t = 10; assert r.allow("k")
