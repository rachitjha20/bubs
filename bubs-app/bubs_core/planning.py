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
    """The plan object in a model's reply. Replies can wrap it in prose or a code fence, or quote other JSON
    (an example from the request) around it, so every JSON object in the reply is tried and the first one
    with a "tasks" key wins; failing that, the first object at all."""
    text = text or ""
    dec, first, error = json.JSONDecoder(), None, None
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text, m.start())
        except json.JSONDecodeError as e:
            error = error or e
            continue
        if isinstance(obj, dict) and "tasks" in obj:
            return obj
        if first is None and isinstance(obj, dict):
            first = obj
    if first is not None:
        return first
    if error is not None:
        raise BubsError(f"the plan is not valid JSON: {error}")
    raise BubsError("the plan is not JSON")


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


# ---------------------------------------------------------------------------------------------- role choice
# Words that say which role a request needs. Matched on word stems, so "competitors" finds "competitor".
# This is the offline fallback and the tie-breaker for presets; a real model plans with the role cards.
INTENTS = {
    "idea-analyst": "idea viable viability validate worth could work feasible demand",
    "discovery-researcher": "interview brief requirement discovery",
    "researcher": "research fact source find docs version look up compare",
    "data-analyst": "market size tam sam som data dataset metric kpi analyse analyze survey",
    "strategist": "strategy strategic competitor competition growth goal priority quarter okr position",
    "finance": "price pricing cost costs unit economics margin runway budget break even profit",
    "forecaster": "forecast projection project revenue scenario cash flow headcount",
    "marketer": "launch marketing market positioning message channel brand campaign audience go-to-market gtm",
    "content-writer": "blog post copy seo landing page newsletter caption article write-up",
    "sales": "sales sell pitch deck outreach lead prospect email tier",
    "caller": "call script cold calling objection phone",
    "product-manager": "mvp scope feature roadmap user story requirement must-have",
    "designer": "ux ui design screen layout wireframe flow",
    "design-critic": "look feel visual taste screenshot",
    "architect": "architecture system design stack component api",
    "developer": "build code implement feature app website",
    "builder": "script file code chunk",
    "db-engineer": "database schema migration index sql",
    "devops": "deploy deployment ci pipeline hosting monitoring docker",
    "qa-tester": "test testing bug break qa",
    "security": "security threat vulnerability privacy audit secure",
    "legal": "legal law compliance policy terms gdpr contract license",
    "company-analyst": "company business profile existing my our",
    "operations-manager": "operation process supplier vendor tool weekly inventory",
    "people-lead": "hire hiring recruit team structure job description onboarding employee",
    "customer-success": "churn retention retain onboarding upsell customer",
    "support": "faq support help reply ticket escalation",
}
_STOP = set("a an the and or of for to in on at by with from is are be it this that my our your can could "
            "would should will do does how what which who why when where i we you me us them as into than then "
            "also plus app plan make write create help need want get give run check new next good best one two "
            "first all any some about".split())
_NOT_WORKERS = {"critic", "monitor", "token-economist", "skill-scout"}   # checkers and housekeeping, not doers


def _stems(text):
    out = set()
    for w in re.findall(r"[a-z][a-z-]+", (text or "").lower()):
        if w in _STOP:
            continue
        for suf in ("ing", "ers", "er", "es", "s"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        if len(w) > 4 and w.endswith("e"):      # price / pricing, estimate / estimating meet at one stem
            w = w[:-1]
        out.add(w)
    return out


def rank_roles(goal, candidates, catalog_roles=None):
    """Order candidate role ids by how well they fit the goal: words that name the role's kind of work
    count most, then words shared with its role card's 'does' and 'when' lines. Ties keep the given order.
    Returns [(role_id, score)]."""
    g = _stems(goal)
    scored = []
    for n, rid in enumerate(candidates):
        info = (catalog_roles or {}).get(rid) or {}
        score = 3 * len(g & _stems(INTENTS.get(rid, "")))
        score += len(g & _stems(" ".join((info.get("does", ""), info.get("when", ""), info.get("name", "")))))
        scored.append((-score, n, rid))
    return [(rid, -s) for s, _, rid in sorted(scored)]


def pick_roles(goal, candidates, catalog_roles, cap):
    """The cap roles that fit the goal best. A role with no match is only picked to fill a slot when
    nothing matches at all, so the result is never empty."""
    ranked = rank_roles(goal, candidates, catalog_roles)
    top = ranked[0][1] if ranked else 0
    # Strong matches first; a weak one-word match only fills a slot a strong match left open.
    hits = [r for r, s in ranked if s > 0 and s * 3 >= top] + [r for r, s in ranked if 0 < s and s * 3 < top]
    chosen = (hits or [r for r, _ in ranked])[:cap] if cap else [r for r, _ in ranked]
    return [r for r in candidates if r in chosen]          # keep the preset's order (core roles first)


def team_plan(goal, preset_roles, catalog_roles, size="full"):
    """A plan from a team preset: the N preset roles that fit the goal best (by its words; the preset's
    order breaks ties, so its core roles come first) work on the goal and a critic checks them.
    Roles left out are listed in plan['trimmed']."""
    roles = [r for r in preset_roles if r in catalog_roles and r != "critic"]
    cap = SIZES.get(size)
    picked = pick_roles(goal, roles, catalog_roles, cap) if cap else roles
    trimmed = [r for r in roles if r not in picked]
    roles = picked
    tasks = [{"id": f"t{n}", "role": r, "task": _role_task(goal, catalog_roles.get(r)), "deps": []}
             for n, r in enumerate(roles, 1)]
    if "critic" in catalog_roles and size != "solo":
        tasks.append({"id": f"t{len(tasks) + 1}", "role": "critic", "task": "Check every result against the goal",
                      "deps": [t["id"] for t in tasks]})
    return {"goal": goal, "tasks": tasks, "size": size, "trimmed": trimmed}


def workflow_plan(goal, wf, catalog_roles):
    """A plan from a workflow without a model: its roles in the contract's order, each after the one
    before, every task checked against the workflow's acceptance criteria; a critic, if the workflow has
    one, checks all of them last."""
    roles = [r for r in wf["roles"] if r in catalog_roles]
    if not roles:
        raise BubsError(f"workflow {wf['id']} names no roles this catalog has")
    workers = [r for r in roles if r != "critic"]
    extra = [r for r in wf.get("optional_roles", []) if r in catalog_roles and r != "critic"]
    if extra:      # roles the workflow lets the goal choose from a preset: the ones its words fit best
        workers += [r for r in pick_roles(goal, extra, catalog_roles, 3)
                    if any(sc > 0 for x, sc in rank_roles(goal, [r], catalog_roles))]
    tasks, prev = [], []
    for n, r in enumerate(workers, 1):
        tasks.append({"id": f"t{n}", "role": r, "task": _role_task(goal, catalog_roles.get(r)) +
                      f". Follow the {wf['title']} workflow.", "deps": prev, "check": wf.get("acceptance", "")})
        prev = [f"t{n}"]
    if "critic" in roles:
        tasks.append({"id": f"t{len(tasks) + 1}", "role": "critic", "deps": [t["id"] for t in tasks],
                      "task": "Check every result against the workflow's acceptance criteria",
                      "check": wf.get("acceptance", "")})
    return {"goal": goal, "tasks": tasks, "size": "full", "workflow": wf["id"]}


def _role_task(goal, info):
    does = (info or {}).get("does", "")
    return f"Your part of: {goal}" + (f" (your focus: {does[:1].lower() + does[1:]})" if does else "")


def fallback_plan(goal, catalog_roles, size):
    """A plan without a model: the roles whose cards fit the goal's words, plus a critic. Used when the
    Captain's plan can't be used, so a run never fails only because planning did."""
    workers = [r for r in catalog_roles if r not in _NOT_WORKERS]
    cap = SIZES.get(size) or 4
    roles = pick_roles(goal, workers, catalog_roles, cap)
    if not any(s > 0 for _, s in rank_roles(goal, roles, catalog_roles)):
        roles = ["researcher"] if "researcher" in catalog_roles else roles[:1]
    plan = team_plan(goal, roles, catalog_roles, "full")
    if size == "solo" and plan["tasks"][-1]["role"] == "critic":
        plan["tasks"].pop()
    plan["size"], plan["trimmed"] = size, []
    return plan
