"""Score a launch-schedule-xl answer out of 10. python3 grade.py answer.md -> prints JSON.
Nine rule checks are worth 1 point each; the last point is the plan's optional value as a share of the best
value any valid plan can reach (BEST, found by best_value() below; the kit self-test re-checks it)."""
import csv
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit"))
from blocks import last_json  # noqa: E402

WEEKS, BUDGET, LAUNCH, MAX_TASKS = 7, 660000, "T28", 2
FOUR_EYES = {"T10": {"T7", "T8", "T9"}, "T11": {"T7"}}


def load():
    people = {}
    for r in csv.DictReader(open(os.path.join(HERE, "files", "people.csv"))):
        people[r["person"]] = {"skills": set(r["skills"].split(";")), "hours": int(r["hours_per_week"]),
                               "leave": {int(w) for w in r["on_leave_weeks"].split(";") if w}}
    tasks = {}
    for r in csv.DictReader(open(os.path.join(HERE, "files", "tasks.csv"))):
        tasks[r["task"]] = {"skill": r["skill"], "hours": int(r["hours"]), "cost": int(r["cost_inr"]),
                            "deps": [d for d in r["depends_on"].split(";") if d.startswith("T")],
                            "required": r["required"] == "yes", "value": int(r["value"] or 0),
                            "n": int(r["people_needed"])}
    return people, tasks


PEOPLE, TASKS = load()


def deps_of(t, chosen):
    return [x for x in chosen if x != LAUNCH] if t == LAUNCH else TASKS[t]["deps"]


def feasible(chosen):
    chosen = list(chosen)
    if any(d not in chosen for t in chosen for d in deps_of(t, chosen)):
        return False
    order, seen = [], set()
    def visit(t):
        if t not in seen:
            seen.add(t)
            for d in deps_of(t, chosen):
                visit(d)
            order.append(t)
    for t in sorted(chosen, key=lambda t: int(t[1:])):
        visit(t)
    hours = {(p, w): 0 for p in PEOPLE for w in range(1, WEEKS + 1)}
    count = dict.fromkeys(hours, 0)
    week, owners = {}, {}
    def ok_eyes(t, ps):
        for checker, built in FOUR_EYES.items():
            if t == checker and any(p in owners.get(b, ()) for b in built for p in ps):
                return False
            if t in built and any(p in owners.get(checker, ()) for p in ps):
                return False
        return True
    def place(i):
        if i == len(order):
            return True
        t = order[i]
        info = TASKS[t]
        lo = max([week[d] for d in deps_of(t, chosen)] + [0]) + 1
        for w in range(lo, WEEKS + 1):
            free = [p for p, pi in PEOPLE.items() if info["skill"] in pi["skills"] and w not in pi["leave"]
                    and hours[(p, w)] + info["hours"] <= pi["hours"] and count[(p, w)] < MAX_TASKS]
            for ps in itertools.combinations(free, info["n"]):
                if not ok_eyes(t, ps):
                    continue
                for p in ps:
                    hours[(p, w)] += info["hours"]
                    count[(p, w)] += 1
                week[t], owners[t] = w, ps
                if place(i + 1):
                    return True
                for p in ps:
                    hours[(p, w)] -= info["hours"]
                    count[(p, w)] -= 1
                del week[t], owners[t]
        return False
    return place(0)


def best_value():
    req = [t for t, i in TASKS.items() if i["required"]]
    opt = [t for t, i in TASKS.items() if not i["required"]]
    combos = []
    for n in range(len(opt) + 1):
        for c in itertools.combinations(opt, n):
            if sum(TASKS[t]["cost"] for t in req + list(c)) <= BUDGET:
                combos.append((sum(TASKS[t]["value"] for t in c), c))
    combos.sort(key=lambda x: -x[0])
    for v, c in combos:
        if feasible(req + list(c)):
            return v
    return 0


BEST = 59   # proved optimal by solve_cpsat.py (OR-Tools CP-SAT); best_plan.json is one such plan


def grade(text):
    data = last_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("schedule"), list):
        return {"score": 0.0, "max": 10, "detail": "no JSON block with schedule"}
    sched = {}
    for row in data["schedule"]:
        try:
            t = str(row["task"]).strip().upper()
            own = row.get("owners", row.get("owner"))
            own = own if isinstance(own, list) else str(own).replace("&", ",").replace(" and ", ",").split(",")
            sched[t] = (int(row["week"]), tuple(sorted(str(o).strip().title() for o in own if str(o).strip())))
        except (KeyError, TypeError, ValueError):
            continue
    sched = {t: v for t, v in sched.items() if t in TASKS}
    c = {}
    c["must_haves"] = all(t in sched for t, i in TASKS.items() if i["required"])
    c["people_and_skills"] = all(len(set(ps)) == TASKS[t]["n"] and all(p in PEOPLE and TASKS[t]["skill"] in PEOPLE[p]["skills"] for p in ps)
                                 for t, (w, ps) in sched.items())
    c["leave_and_weeks"] = all(1 <= w <= WEEKS and all(p not in PEOPLE or w not in PEOPLE[p]["leave"] for p in ps)
                               for t, (w, ps) in sched.items())
    load, cnt = {}, {}
    for t, (w, ps) in sched.items():
        for p in ps:
            load[(p, w)] = load.get((p, w), 0) + TASKS[t]["hours"]
            cnt[(p, w)] = cnt.get((p, w), 0) + 1
    c["hours_and_task_limit"] = all(p in PEOPLE and h <= PEOPLE[p]["hours"] and cnt[(p, w)] <= MAX_TASKS
                                    for (p, w), h in load.items())
    c["order"] = all(d in sched and sched[d][0] < sched[t][0] for t in sched for d in TASKS[t]["deps"])
    c["four_eyes"] = all(chk in sched and not (set(sched[chk][1]) & set(p for b in built if b in sched for p in sched[b][1]))
                         for chk, built in FOUR_EYES.items())
    c["launch"] = LAUNCH in sched and all(sched[t][0] < sched[LAUNCH][0] for t in sched if t != LAUNCH)
    cost = sum(TASKS[t]["cost"] for t in sched)
    c["budget"] = cost <= BUDGET
    try:
        c["cost_reported"] = int(round(float(data.get("total_cost")))) == cost
    except (TypeError, ValueError):
        c["cost_reported"] = False
    value = sum(TASKS[t]["value"] for t in sched if not TASKS[t]["required"])
    valid = all(c.values())
    score = sum(c.values()) + (min(1.0, value / BEST) if valid and BEST else 0.0)
    return {"score": round(score, 2), "max": 10, "valid_plan": valid, "value": value, "best_value": BEST,
            "cost": cost, "failed_checks": [k for k, v in c.items() if not v]}


if __name__ == "__main__":
    print(json.dumps(grade(open(sys.argv[1], encoding="utf-8").read())))
