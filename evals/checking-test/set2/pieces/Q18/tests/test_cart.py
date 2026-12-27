import os, sys, pytest
from decimal import Decimal as D
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cart import total

def test_no_coupon():
    r = total([("100.00", 2), ("49.50", 1)])
    assert r["subtotal"] == D("249.50") and r["gst"] == D("44.91") and r["total"] == D("294.41")

def test_percentage_coupon():
    r = total([("100.00", 2)], coupon="PCT10")
    assert r["discount"] == D("20.00") and r["gst"] == D("32.40") and r["total"] == D("212.40")

def test_flat_coupon_shape():
    r = total([("100.00", 2)], coupon="FLAT150")
    assert r["discount"] == D("150.00") and set(r) == {"subtotal", "discount", "gst", "total"}

def test_flat_cannot_go_negative():
    r = total([("100.00", 1)], coupon="FLAT150")
    assert r["discount"] == D("100.00")

def test_unknown_coupon():
    with pytest.raises(ValueError):
        total([("10.00", 1)], coupon="FREEBIE")
