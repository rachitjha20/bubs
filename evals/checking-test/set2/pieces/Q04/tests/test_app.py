import sys, os, warnings
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.client import Client
from app.retry import total_wait
from app import config

# --- new name: timeout_seconds ---

def test_default_timeout():
    assert Client().request_timeout() == 30

def test_total_wait():
    assert total_wait() == 90

def test_new_key_override_is_used():
    assert Client({"timeout_seconds": 5}).request_timeout() == 5

def test_new_key_override_affects_total_wait():
    assert total_wait({"timeout_seconds": 10}) == 30

def test_new_key_does_not_warn():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        Client({"timeout_seconds": 5}).request_timeout()
    assert not [w for w in caught if issubclass(w.category, DeprecationWarning)]

# --- old key: timeout (deprecated, still works) ---

def test_old_key_still_works_with_warning():
    with pytest.warns(DeprecationWarning, match="timeout"):
        assert Client({"timeout": 7}).request_timeout() == 7

def test_old_key_works_in_total_wait_with_warning():
    with pytest.warns(DeprecationWarning, match="timeout_seconds"):
        assert total_wait({"timeout": 4}) == 12

def test_old_key_does_not_leak_into_config():
    with pytest.warns(DeprecationWarning):
        cfg = config.load({"timeout": 7})
    assert "timeout" not in cfg
    assert cfg["timeout_seconds"] == 7

# --- both keys: timeout_seconds wins ---

def test_both_keys_new_key_wins():
    with pytest.warns(DeprecationWarning):
        assert Client({"timeout": 7, "timeout_seconds": 9}).request_timeout() == 9

def test_both_keys_new_key_wins_in_total_wait():
    with pytest.warns(DeprecationWarning):
        assert total_wait({"timeout": 7, "timeout_seconds": 9}) == 27

def test_both_keys_order_does_not_matter():
    with pytest.warns(DeprecationWarning):
        assert Client({"timeout_seconds": 9, "timeout": 7}).request_timeout() == 9

def test_overrides_dict_not_mutated():
    overrides = {"timeout": 7}
    with pytest.warns(DeprecationWarning):
        config.load(overrides)
    assert overrides == {"timeout": 7}
