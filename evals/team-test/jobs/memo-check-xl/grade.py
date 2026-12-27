"""Score a memo-check-xl answer out of 10: 7 points for the share of wrong paragraphs found, 3 for the share of
flags that were right. python3 grade.py answer.md -> prints JSON."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit"))
from blocks import last_json  # noqa: E402

KEY = json.load(open(os.path.join(HERE, "key.json")))


def grade(text):
    data = last_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("wrong"), list):
        return {"score": 0.0, "max": 10, "detail": "no JSON block with wrong"}
    flagged = set()
    for it in data["wrong"]:
        p = it.get("paragraph") if isinstance(it, dict) else it
        m = re.search(r"\d+", str(p))
        if m:
            flagged.add(f"P{int(m.group())}")
    wrong = {k["paragraph"] for k in KEY["wrong"]}
    hit = flagged & wrong
    recall = len(hit) / len(wrong)
    precision = len(hit) / len(flagged) if flagged else 0
    return {"score": round(7 * recall + 3 * precision, 2), "max": 10, "found": len(hit), "of": len(wrong),
            "false_alarms": sorted(flagged - wrong, key=lambda x: int(x[1:])),
            "missed": sorted(wrong - flagged, key=lambda x: int(x[1:]))}


if __name__ == "__main__":
    print(json.dumps(grade(open(sys.argv[1], encoding="utf-8").read())))
