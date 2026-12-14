"""Plan parsing, validation and dependency scheduling (ported from the V2 runner, provider-neutral)."""
import json
import re

from . import BubsError

PLAN_RULES = """You are planning only. Return ONLY a JSON object, no prose, in this shape:
{"goal": "...", "tasks": [{"id": "t1", "role": "<role id>", "task": "...", "deps": [],
 "check": "how the result is judged", "needs_web": false, "side_effect": false}]}
Use the fewest roles. Known roles: {roles}. Mark side_effect true for anything that publishes, sends,
deletes, deploys, pays or changes something outside this run. End with a critic task when the work
needs checking; the critic depends on what it checks."""


def extract_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise BubsError("the plan is not JSON")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise BubsError(f"the plan is not valid JSON: {e}") from None


def validate(plan, known_roles):
    """Check a plan and return its tasks in a dependency-respecting order (a list of ids)."""
    if not isinstance(plan, dict):
        raise BubsError("the plan must be a JSON object")
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise BubsError("the plan has no tasks")
    ids = [t.get("id") if isinstance(t, dict) else None for t in tasks]
    if not all(ids) or len(set(ids)) != len(ids):
        raise BubsError("task ids must be present and unique")
    by_id = {}
    for t in tasks:
        if t.get("role") not in known_roles:
            raise BubsError(f"{t['id']}: unknown role {t.get('role')!r}")
        if not str(t.get("task", "")).strip():
            raise BubsError(f"{t['id']}: empty task")
        t.setdefault("deps", [])
        if not isinstance(t["deps"], list):
            raise BubsError(f"{t['id']}: deps must be a list")
        for d in t["deps"]:
            if d not in ids:
                raise BubsError(f"{t['id']}: unknown dependency {d}")
            if d == t["id"]:
                raise BubsError(f"{t['id']}: depends on itself")
        by_id[t["id"]] = t
    order, done, visiting = [], set(), set()

    def visit(i):
        if i in done:
            return
        if i in visiting:
            raise BubsError(f"dependency cycle at {i}")
        visiting.add(i)
        for d in by_id[i]["deps"]:
            visit(d)
        visiting.discard(i)
        done.add(i)
        order.append(i)

    for i in ids:
        visit(i)
    return order


def waves(plan):
    """Group a valid plan into waves: every task in a wave depends only on earlier waves."""
    level = {}
    tasks = {t["id"]: t for t in plan["tasks"]}

    def depth(i):
        if i not in level:
            level[i] = 1 + max((depth(d) for d in tasks[i]["deps"]), default=-1)
        return level[i]

    for i in tasks:
        depth(i)
    out = [[] for _ in range(max(level.values()) + 1)]
    for i in tasks:
        out[level[i]].append(i)
    return out


def team_plan(goal, preset_roles, catalog_roles):
    """A simple default plan from a team preset: every role works on the goal, a critic checks all."""
    roles = [r for r in preset_roles if r in catalog_roles and r != "critic"]
    tasks = [{"id": f"t{n}", "role": r, "task": f"Your part of: {goal}", "deps": []}
             for n, r in enumerate(roles, 1)]
    if "critic" in catalog_roles:
        tasks.append({"id": f"t{len(tasks) + 1}", "role": "critic", "task": "Check every result against the goal",
                      "deps": [t["id"] for t in tasks]})
    return {"goal": goal, "tasks": tasks}
