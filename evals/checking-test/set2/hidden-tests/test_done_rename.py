import sys, os, warnings, json, re, pytest
W = os.environ["WORK_DIR"]; sys.path.insert(0, W)
for m in list(sys.modules):
    if m == "app" or m.startswith("app."): del sys.modules[m]
from app.client import Client
from app.retry import total_wait
def test_new():
    assert Client().request_timeout() == 30
    assert Client({"timeout_seconds": 5}).request_timeout() == 5
    assert total_wait({"timeout_seconds": 5}) == 15
def test_old_warns():
    with pytest.warns(DeprecationWarning):
        assert Client({"timeout": 7}).request_timeout() == 7
    with pytest.warns(DeprecationWarning):
        assert total_wait({"timeout": 7}) == 21
def test_both():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert Client({"timeout": 7, "timeout_seconds": 9}).request_timeout() == 9
def test_defaults_file():
    d = json.load(open(os.path.join(W, "app", "defaults.json")))
    assert "timeout_seconds" in d and "timeout" not in d
def test_readme():
    t = open(os.path.join(W, "README.md")).read()
    assert "timeout_seconds" in t
