"""Plan parsing, validation and dependency scheduling (ported from the V2 runner, provider-neutral)."""
import json
import re

from . import BubsError

SIZES = {"solo": 1, "duo": 2, "squad": 4, "full": None}   # roles doing the work, not counting the critic

_MULTI = re.compile(r"(?i)\b(and then|then|also|plus|as well as|launch|build|plan|strategy|research|compare|"
                    r"analy[sz]e|forecast|design|audit|grow)\b")


def triage(goal):
    """Pick a team size from the request: a short single ask is solo; a few asks a duo; bigger work a squad.
    A preset's full roster runs only when asked (size='full')."""
    words = len((goal or "").split())
    asks = len(_MULTI.findall(goal or "")) + (goal or "").count(",") + (goal or "").count(";")
    if words <= 12 and asks <= 1:
        return "solo"
    if words <= 30 and asks <= 3:
        return "duo"
    return "squad"


PLAN_RULES = """You are planning only. Return ONLY a JSON object, no prose, in this shape:
{"goal": "...", "tasks": [{"id": "t1", "role": "<role id>", "task": "...", "deps": [],
 "check": "how the result is judged", "needs_web": false, "side_effect": false}]}
Use the fewest roles: at most {max_roles} roles doing the work, plus one critic if checking is
needed. Known roles: {roles}. Mark side_effect true for anything that publishes, sends,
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


def team_plan(goal, preset_roles, catalog_roles, size="full"):
    """A plan from a team preset: the first N roles of the preset (its order puts the core roles first)
    work on the goal and a critic checks them. Roles left out are listed in plan['trimmed']."""
    roles = [r for r in preset_roles if r in catalog_roles and r != "critic"]
    cap = SIZES.get(size)
    trimmed = roles[cap:] if cap else []
    roles = roles[:cap] if cap else roles
    tasks = [{"id": f"t{n}", "role": r, "task": f"Your part of: {goal}", "deps": []}
             for n, r in enumerate(roles, 1)]
    if "critic" in catalog_roles and size != "solo":
        tasks.append({"id": f"t{len(tasks) + 1}", "role": "critic", "task": "Check every result against the goal",
                      "deps": [t["id"] for t in tasks]})
    return {"goal": goal, "tasks": tasks, "size": size, "trimmed": trimmed}
