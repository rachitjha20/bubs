import sys, os, pytest
sys.path.insert(0, os.environ["WORK_DIR"])
for m in list(sys.modules):
    if m == "cache": del sys.modules[m]
from cache import Cache
class Clock:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t
def test_plain():
    c = Cache(); c.set("a", 1); assert c.get("a") == 1 and len(c) == 1
def test_boundary():
    k = Clock(); c = Cache(ttl=10, clock=k); c.set("a", 1)
    k.t = 109.999; assert c.get("a") == 1 and len(c) == 1
    k.t = 110.0; assert c.get("a") is None and c.get("a", 5) == 5 and len(c) == 0
def test_per_item_and_none():
    k = Clock(); c = Cache(ttl=10, clock=k)
    c.set("short", 1, ttl=1); c.set("forever", 2, ttl=None); c.set("dflt", 3)
    k.t = 101; assert c.get("short") is None and c.get("dflt") == 3
    k.t = 10**9; assert c.get("forever") == 2 and c.get("dflt") is None and len(c) == 1
def test_reset():
    k = Clock(); c = Cache(ttl=10, clock=k); c.set("a", 1); k.t = 105; c.set("a", 2)
    k.t = 112; assert c.get("a") == 2
    k.t = 115; assert c.get("a") is None
