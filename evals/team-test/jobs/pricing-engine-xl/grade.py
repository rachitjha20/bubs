"""Score a pricing-engine-xl answer out of 10: the share of finance's test orders (53) it prices exactly.
python3 grade.py answer.md -> prints JSON. The answer's code runs in a subprocess, in a temporary folder,
with a 60-second limit."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit"))
sys.path.insert(0, HERE)
from blocks import last_block  # noqa: E402
import cases  # noqa: E402
import reference  # noqa: E402

FIELDS = ("goods", "discount", "shipping", "gift_wrap", "tax", "total", "cgst", "sgst", "igst")


def expected():
    exp = []
    for name, order in cases.CASES:
        try:
            exp.append({"ok": reference.price_order(order)})
        except ValueError:
            exp.append({"value_error": True})
    return exp


def grade(text):
    code = last_block(text, "python")
    if not code:
        return {"score": 0.0, "max": 10, "detail": "no python block"}
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "candidate.py"), "w", encoding="utf-8").write(code)
        try:
            p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "run_candidate.py"), d, HERE],
                               capture_output=True, text=True, timeout=60, cwd=d)
            got = json.loads(p.stdout.strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, ValueError, IndexError) as e:
            return {"score": 0.0, "max": 10, "detail": f"did not run: {e!r}"[:300]}
    if "load_error" in got:
        return {"score": 0.0, "max": 10, "detail": got["load_error"]}
    passed, failed = 0, []
    for (name, _), e, g in zip(cases.CASES, expected(), got["results"]):
        ok = False
        if "value_error" in e:
            ok = "value_error" in g
        elif "ok" in g and isinstance(g["ok"], dict):
            try:
                ok = all(abs(float(g["ok"][f]) - e["ok"][f]) < 0.005 for f in FIELDS)
            except (KeyError, TypeError, ValueError):
                ok = False
        passed += ok
        if not ok:
            failed.append(name)
    n = len(cases.CASES)
    return {"score": round(10 * passed / n, 2), "max": 10, "passed": passed, "of": n, "failed": failed}


if __name__ == "__main__":
    print(json.dumps(grade(open(sys.argv[1], encoding="utf-8").read())))
