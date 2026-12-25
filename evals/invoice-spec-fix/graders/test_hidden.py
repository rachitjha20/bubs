"""Hidden tests for the invoice case. Run with: python3 -m pytest -q hidden/test_hidden.py --rootdir <run dir>
The run folder is on sys.path (INVOICE_DIR)."""
import json, os, subprocess, sys
import pytest
D = os.environ["INVOICE_DIR"]; sys.path.insert(0, D)
from invoice import invoice_total  # noqa
sys.path.insert(0, os.path.dirname(__file__)); from ref import ref  # noqa

MONEY = [
    ([{"qty": 3, "unit_price": "19.99"}, {"qty": 1, "unit_price": 2.675}, {"qty": 2, "unit_price": "0.10"}], 10, 8.25),
    ([{"qty": 1, "unit_price": "2.675"}], 0, 0),
    ([{"qty": 10, "unit_price": "0.10"}, {"qty": 1, "unit_price": "0.20"}], 0, 0),
    ([{"qty": 1, "unit_price": "100"}], 15, 20),
    ([{"qty": 7, "unit_price": "1.005"}], 0, 0),
    ([{"qty": 1, "unit_price": "0.125"}], 0, 0),
    ([{"qty": 2, "unit_price": "33.335"}], 50, 7.5),
    ([{"qty": 1, "unit_price": 0}], 0, 10),
]
@pytest.mark.parametrize("lines,d,t", MONEY)
def test_money(lines, d, t):
    assert invoice_total(lines, d, t) == ref(lines, d, t)

def test_empty():
    assert invoice_total([], 10, 5) == {"subtotal": "0.00", "discount": "0.00", "tax": "0.00", "total": "0.00"}

@pytest.mark.parametrize("lines,d,t", [
    ([{"qty": 0, "unit_price": "1"}], 0, 0), ([{"qty": -2, "unit_price": "1"}], 0, 0),
    ([{"qty": 1.5, "unit_price": "1"}], 0, 0), ([{"qty": 1, "unit_price": "-3"}], 0, 0),
    ([{"qty": 1, "unit_price": "abc"}], 0, 0), ([{"qty": 1, "unit_price": "1"}], 120, 0),
    ([{"qty": 1, "unit_price": "1"}], -5, 0), ([{"qty": 1, "unit_price": "1"}], 0, -1),
])
def test_invalid(lines, d, t):
    with pytest.raises(ValueError):
        invoice_total(lines, d, t)

def test_invalid_names_line():
    with pytest.raises(ValueError, match="2"):
        invoice_total([{"qty": 1, "unit_price": "1"}, {"qty": 0, "unit_price": "1"}])

def test_cli_ok(tmp_path):
    p = tmp_path / "i.json"; p.write_text(json.dumps({"lines": MONEY[0][0], "discount_pct": 10, "tax_pct": 8.25}))
    r = subprocess.run([sys.executable, os.path.join(D, "invoice.py"), str(p)], capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout) == ref(*MONEY[0])

def test_cli_error(tmp_path):
    p = tmp_path / "i.json"; p.write_text(json.dumps({"lines": [{"qty": 0, "unit_price": "1"}]}))
    r = subprocess.run([sys.executable, os.path.join(D, "invoice.py"), str(p)], capture_output=True, text=True)
    assert r.returncode == 1 and "Traceback" not in r.stderr and r.stderr.strip()
