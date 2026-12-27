"""Score a bank-reconcile answer out of 10: 6 points for the share of the 21 problems found (type and id),
2 for the share of reported problems that are real, 1 for the mismatch differences and 1 for their total.
python3 grade.py answer.md -> prints JSON."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit"))
from blocks import last_json  # noqa: E402

KEY = json.load(open(os.path.join(HERE, "key.json")))


def grade(text):
    data = last_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
        return {"score": 0.0, "max": 10, "detail": "no JSON block with issues"}
    key = {(k["type"], k["id"]): k.get("difference") for k in KEY["issues"]}
    got = {}
    for it in data["issues"]:
        if isinstance(it, dict):
            got[(str(it.get("type", "")).strip().lower(), str(it.get("id", "")).strip().upper())] = it.get("difference")
    hit = [k for k in key if k in got]
    mism = [k for k in key if k[0] == "amount_mismatch"]
    diffs = 0
    for k in mism:
        try:
            diffs += k in got and abs(float(got[k]) - key[k]) <= 0.01
        except (TypeError, ValueError):
            pass
    try:
        total_ok = abs(float(data.get("mismatch_total")) - KEY["mismatch_total"]) <= 0.01
    except (TypeError, ValueError):
        total_ok = False
    recall, precision = len(hit) / len(key), (len(hit) / len(got) if got else 0)
    score = 6 * recall + 2 * precision + diffs / len(mism) + total_ok
    return {"score": round(score, 2), "max": 10, "found": len(hit), "of": len(key),
            "false_issues": sorted("%s:%s" % k for k in got if k not in key),
            "missed": sorted("%s:%s" % k for k in key if k not in got), "differences_right": diffs,
            "total_ok": total_ok}


if __name__ == "__main__":
    print(json.dumps(grade(open(sys.argv[1], encoding="utf-8").read())))
