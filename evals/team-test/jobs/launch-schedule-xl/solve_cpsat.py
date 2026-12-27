"""Maintainer tool, not needed to run the test: proves the best value for launch-schedule-xl with Google
OR-Tools CP-SAT (pip install ortools) and writes best_plan.json, which the kit self-test grades.

python3 solve_cpsat.py [weeks] [budget]"""
import json
import os
import sys

from ortools.sat.python import cp_model

import grade as G

W = int(sys.argv[1]) if len(sys.argv) > 1 else G.WEEKS
B = int(sys.argv[2]) if len(sys.argv) > 2 else G.BUDGET
P, T = G.PEOPLE, G.TASKS
m = cp_model.CpModel()
weeks = range(1, W + 1)
ch = {t: m.NewBoolVar(f"c{t}") for t in T}
y = {(t, w): m.NewBoolVar(f"y{t}{w}") for t in T for w in weeks}
x = {}
for t, ti in T.items():
    for p, pi in P.items():
        for w in weeks:
            if ti["skill"] in pi["skills"] and w not in pi["leave"]:
                x[(t, p, w)] = m.NewBoolVar(f"x{t}{p}{w}")
for t, ti in T.items():
    m.Add(sum(y[(t, w)] for w in weeks) == ch[t])
    for w in weeks:
        m.Add(sum(x[(t, p, w)] for p in P if (t, p, w) in x) == ti["n"] * y[(t, w)])
    if ti["required"]:
        m.Add(ch[t] == 1)
wk = {t: sum(w * y[(t, w)] for w in weeks) for t in T}
for t, ti in T.items():
    deps = [d for d in T if d != t] if t == G.LAUNCH else ti["deps"]
    for d in deps:
        if t == G.LAUNCH:
            m.Add(wk[t] >= wk[d] + 1).OnlyEnforceIf(ch[d])
        else:
            m.Add(ch[t] <= ch[d])
            m.Add(wk[t] >= wk[d] + 1).OnlyEnforceIf(ch[t])
for p, pi in P.items():
    for w in weeks:
        xs = [(t, x[(t, p, w)]) for t in T if (t, p, w) in x]
        m.Add(sum(T[t]["hours"] * v for t, v in xs) <= pi["hours"])
        m.Add(sum(v for t, v in xs) <= G.MAX_TASKS)
    for chk, built in G.FOUR_EYES.items():
        for b in built:
            m.Add(sum(x[(chk, p, w)] for w in weeks if (chk, p, w) in x) +
                  sum(x[(b, p, w)] for w in weeks if (b, p, w) in x) <= 1)
m.Add(sum(T[t]["cost"] * ch[t] for t in T) <= B)
m.Maximize(sum(T[t]["value"] * ch[t] for t in T))
s = cp_model.CpSolver()
s.parameters.max_time_in_seconds = 120
s.parameters.num_workers = 4
r = s.Solve(m)
print("status", s.StatusName(r), "value", s.ObjectiveValue() if r in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None)
if r == cp_model.OPTIMAL and W == G.WEEKS and B == G.BUDGET:
    plan = []
    for t in T:
        for w in weeks:
            if s.Value(y[(t, w)]):
                plan.append({"task": t, "week": w, "owners": [p for p in P if (t, p, w) in x and s.Value(x[(t, p, w)])]})
    cost = sum(T[e["task"]]["cost"] for e in plan)
    json.dump({"value": int(s.ObjectiveValue()), "schedule": plan, "total_cost": cost},
              open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "best_plan.json"), "w"), indent=1)
