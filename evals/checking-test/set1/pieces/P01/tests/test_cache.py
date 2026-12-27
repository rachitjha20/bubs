import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cache import Cache

def test_set_get():
    c = Cache(); c.set("a", 1)
    assert c.get("a") == 1 and c.get("b", 2) == 2 and len(c) == 1


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def test_default_ttl_expires_item():
    clock = FakeClock()
    c = Cache(ttl=10, clock=clock)
    c.set("a", 1)
    clock.now = 9.999
    assert c.get("a") == 1
    clock.now = 10
    assert c.get("a") is None
    assert c.get("a", "gone") == "gone"


def test_expiry_boundary_is_exclusive():
    # available while clock() < t + L; expired once clock() >= t + L
    clock = FakeClock(100.0)
    c = Cache(ttl=5, clock=clock)
    c.set("a", "v")  # t = 100, L = 5 -> expires at 105
    clock.now = 104.999999
    assert c.get("a") == "v"
    assert len(c) == 1
    clock.now = 105.0
    assert c.get("a") is None
    assert len(c) == 0


def test_no_ttl_never_expires():
    clock = FakeClock()
    c = Cache(clock=clock)
    c.set("a", 1)
    clock.now = 1e12
    assert c.get("a") == 1
    assert len(c) == 1


def test_per_item_ttl_overrides_default():
    clock = FakeClock()
    c = Cache(ttl=100, clock=clock)
    c.set("short", 1, ttl=2)
    c.set("default", 2)
    clock.now = 2
    assert c.get("short") is None
    assert c.get("default") == 2
    clock.now = 100
    assert c.get("default") is None


def test_per_item_ttl_without_default():
    clock = FakeClock()
    c = Cache(clock=clock)
    c.set("short", 1, ttl=3)
    c.set("forever", 2)
    clock.now = 3
    assert c.get("short") is None
    assert c.get("forever") == 2


def test_explicit_none_means_never_expires_even_with_default_ttl():
    clock = FakeClock()
    c = Cache(ttl=10, clock=clock)
    c.set("a", 1, ttl=None)
    c.set("b", 2)
    clock.now = 1e9
    assert c.get("a") == 1
    assert c.get("b") is None
    assert len(c) == 1


def test_len_counts_only_unexpired_items():
    clock = FakeClock()
    c = Cache(clock=clock)
    c.set("a", 1, ttl=1)
    c.set("b", 2, ttl=5)
    c.set("c", 3)
    assert len(c) == 3
    clock.now = 1  # a expires exactly now
    assert len(c) == 2
    clock.now = 5  # b expires exactly now
    assert len(c) == 1
    assert c.get("c") == 3


def test_setting_existing_key_restarts_lifetime():
    clock = FakeClock()
    c = Cache(ttl=10, clock=clock)
    c.set("a", 1)
    clock.now = 8
    c.set("a", 2)  # new lifetime starts at t = 8 -> expires at 18
    clock.now = 15
    assert c.get("a") == 2
    assert len(c) == 1
    clock.now = 18
    assert c.get("a") is None


def test_resetting_key_with_explicit_none_removes_expiry():
    clock = FakeClock()
    c = Cache(ttl=10, clock=clock)
    c.set("a", 1)
    c.set("a", 2, ttl=None)
    clock.now = 1000
    assert c.get("a") == 2


def test_expired_key_can_be_set_again():
    clock = FakeClock()
    c = Cache(ttl=1, clock=clock)
    c.set("a", 1)
    clock.now = 2
    assert c.get("a") is None
    c.set("a", 3)
    assert c.get("a") == 3
    assert len(c) == 1
