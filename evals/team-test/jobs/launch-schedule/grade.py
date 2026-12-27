"""Score a launch-schedule answer out of 10. python3 grade.py answer.md -> prints JSON.
Nine rule checks are worth 1 point each; the last point is the plan's optional value as a share of the best
value any valid plan can reach (found by search below)."""
import csv
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit"))
from blocks import last_json  # noqa: E402

WEEKS, BUDGET, LAUNCH = 7, 360000, "T18"


def load():
    people = {}
    for r in csv.DictReader(open(os.path.join(HERE, "files", "people.csv"))):
        people[r["person"]] = {"skills": set(r["skills"].split(";")), "hours": int(r["hours_per_week"]),
                               "leave": {int(w) for w in r["on_leave_weeks"].split(";") if w}}
    tasks = {}
    for r in csv.DictReader(open(os.path.join(HERE, "files", "tasks.csv"))):
        deps = [d for d in r["depends_on"].split(";") if d.startswith("T")]
        tasks[r["task"]] = {"skill": r["skill"], "hours": int(r["hours"]), "cost": int(r["cost_inr"]), "deps": deps,
                            "required": r["required"] == "yes", "value": int(r["value"] or 0)}
    return people, tasks


PEOPLE, TASKS = load()


def deps_of(t, chosen):
    if t == LAUNCH:
        return [x for x in chosen if x != LAUNCH]
    return TASKS[t]["deps"]


def feasible(chosen):
    """True if the chosen tasks can be scheduled under every rule (backtracking)."""
    chosen = list(chosen)
    if any(d not in chosen for t in chosen for d in deps_of(t, chosen)):
        return False
    order, seen = [], set()
    def visit(t):
        if t in seen:
            return
        seen.add(t)
        for d in deps_of(t, chosen):
            visit(d)
        order.append(t)
    for t in chosen:
        visit(t)
    used = {(p, w): 0 for p in PEOPLE for w in range(1, WEEKS + 1)}
    week, owner = {}, {}
    def place(i):
        if i == len(order):
            return True
        t = order[i]
        lo = max([week[d] for d in deps_of(t, chosen)] + [0]) + 1
        for w in range(lo, WEEKS + 1):
            for p, info in PEOPLE.items():
                if TASKS[t]["skill"] not in info["skills"] or w in info["leave"]:
                    continue
                if used[(p, w)] + TASKS[t]["hours"] > info["hours"]:
                    continue
                if t == "T7" and owner.get("T6") == p:
                    continue
                if t == "T6" and owner.get("T7") == p:
                    continue
                used[(p, w)] += TASKS[t]["hours"]
                week[t], owner[t] = w, p
                if place(i + 1):
                    return True
                used[(p, w)] -= TASKS[t]["hours"]
                del week[t], owner[t]
        return False
    return place(0)


def best_value():
    req = [t for t, i in TASKS.items() if i["required"]]
    opt = [t for t, i in TASKS.items() if not i["required"]]
    best = 0
    for n in range(len(opt) + 1):
        for combo in itertools.combinations(opt, n):
            chosen = req + list(combo)
            if sum(TASKS[t]["cost"] for t in chosen) > BUDGET:
                continue
            v = sum(TASKS[t]["value"] for t in combo)
            if v > best and feasible(chosen):
                best = v
    return best


BEST = 37   # best_value(), cached; the kit self-test checks it still matches


def grade(text):
    data = last_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("schedule"), list):
        return {"score": 0.0, "max": 10, "detail": "no JSON block with schedule"}
    sched = {}
    for row in data["schedule"]:
        try:
            t = str(row["task"]).strip().upper()
            sched[t] = (int(row["week"]), str(row["owner"]).strip().title())
        except (KeyError, TypeError, ValueError):
            continue
    sched = {t: v for t, v in sched.items() if t in TASKS}
    chosen = list(sched)
    checks = {}
    checks["must_haves"] = all(t in sched for t, i in TASKS.items() if i["required"])
    checks["skills"] = all(p in PEOPLE and TASKS[t]["skill"] in PEOPLE[p]["skills"] for t, (w, p) in sched.items())
    checks["leave_and_weeks"] = all(1 <= w <= WEEKS and (p not in PEOPLE or w not in PEOPLE[p]["leave"])
                                    for t, (w, p) in sched.items())
    hours = {}
    for t, (w, p) in sched.items():
        hours[(p, w)] = hours.get((p, w), 0) + TASKS[t]["hours"]
    checks["hours"] = all(p in PEOPLE and h <= PEOPLE[p]["hours"] for (p, w), h in hours.items())
    checks["order"] = all(d in sched and sched[d][0] < sched[t][0] for t in sched for d in TASKS[t]["deps"])
    checks["four_eyes"] = "T6" in sched and "T7" in sched and sched["T6"][1] != sched["T7"][1]
    checks["launch"] = LAUNCH in sched and sched[LAUNCH][0] <= WEEKS and all(
        sched[t][0] < sched[LAUNCH][0] for t in sched if t != LAUNCH)
    cost = sum(TASKS[t]["cost"] for t in sched)
    checks["budget"] = cost <= BUDGET
    try:
        checks["cost_reported"] = int(round(float(data.get("total_cost")))) == cost
    except (TypeError, ValueError):
        checks["cost_reported"] = False
    value = sum(TASKS[t]["value"] for t in sched if not TASKS[t]["required"])
    valid = all(checks.values())
    value_point = min(1.0, value / BEST) if valid else 0.0
    score = sum(checks.values()) + value_point
    return {"score": round(score, 2), "max": 10, "valid_plan": valid, "value": value, "best_value": BEST,
            "cost": cost, "failed_checks": [k for k, v in checks.items() if not v]}


if __name__ == "__main__":
    print(json.dumps(grade(open(sys.argv[1], encoding="utf-8").read())))
