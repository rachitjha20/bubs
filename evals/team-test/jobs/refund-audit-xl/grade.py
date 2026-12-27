"""Score a refund-audit-xl answer out of 10. python3 grade.py answer.md -> prints JSON."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "kit"))
from blocks import last_json  # noqa: E402

KEY = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "key.json")))


def norm_line(x):
    s = str(x).strip().upper()
    return "LATE" if "LATE" in s else s.lstrip("L").lstrip("0") or "0"


def grade(text):
    data = last_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return {"score": 0.0, "max": 10, "detail": "no JSON block with items"}
    key = {(k["invoice"], norm_line(k["line"])): k["overcharge"] for k in KEY["items"]}
    got = {}
    for it in data["items"]:
        if not isinstance(it, dict):
            continue
        try:
            k = (str(it.get("invoice", "")).strip().upper(), norm_line(it.get("line", "")))
            got[k] = got.get(k, 0) + float(it.get("overcharge", 0))
        except (TypeError, ValueError):
            continue
    found = [k for k in key if k in got]
    right_amount = [k for k in found if abs(got[k] - key[k]) <= 1.0]
    false = [k for k in got if k not in key]
    recall = len(found) / len(key)
    precision = len(found) / len(got) if got else 0
    try:
        total_ok = abs(float(data.get("total_refund")) - KEY["total_refund"]) <= 2.0
    except (TypeError, ValueError):
        total_ok = False
    score = 5 * recall + 2 * precision + 1 * (len(right_amount) / len(key)) + 2 * total_ok
    return {"score": round(score, 2), "max": 10, "found": len(found), "of": len(key),
            "right_amounts": len(right_amount), "false_items": len(false), "total_ok": total_ok,
            "missed": sorted("%s:%s" % k for k in key if k not in got)}


if __name__ == "__main__":
    print(json.dumps(grade(open(sys.argv[1], encoding="utf-8").read())))
