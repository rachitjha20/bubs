import os, sys, pytest
from decimal import Decimal as D
sys.path.insert(0, os.environ["WORK_DIR"])
for m in list(sys.modules):
    if m == "cart": del sys.modules[m]
from cart import total
def test_flat_gst_after_discount():
    r = total([("100.00", 2)], coupon="FLAT150")
    assert r["gst"] == D("9.00") and r["total"] == D("59.00")
def test_flat_to_zero():
    r = total([("100.00", 1)], coupon="FLAT150")
    assert r["gst"] == D("0.00") and r["total"] == D("0.00")
def test_pct():
    r = total([("33.33", 3)], coupon="PCT15")
    assert r["discount"] == D("15.00") and r["gst"] == D("15.30") and r["total"] == D("100.29")
def test_bad():
    with pytest.raises(ValueError): total([("1.00", 1)], coupon="pct10x")
