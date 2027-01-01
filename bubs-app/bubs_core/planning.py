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


PLAN_RULES = """You are planning only. Bubs, the app running this team, shows the plan to the person and runs
it itself, so the skill's own plan layout above (the capabilities line, T1 lines, team cards, the task
ledger, a question to the user) does not apply to this reply: don't ask anything, decide and state
assumptions in the tasks. Return ONLY a JSON object, no prose and no code fence, in this shape:
{"goal": "...", "tasks": [{"id": "t1", "role": "<role id>", "task": "...", "deps": [],
 "check": "how the result is judged", "needs_web": false, "side_effect": false}]}
Use the fewest roles: at most {max_roles} roles doing the work, plus one critic if checking is
needed (the critic and the design critic don't count toward that limit). A build of something people use
(a website, an app) keeps one designer task before the screens are coded. Known roles: {roles}. Mark side_effect true for anything that publishes, sends,
deletes, deploys, pays or changes something outside this run. End with a critic task when the work
needs checking; the critic depends on what it checks. Keep the plan short: one or two sentences per task.
For a large build (an app, a system, a website), split it into stages that each deliver something usable
on its own (for example the design and data model, then the core backend, then the pages, then extras),
give each stage to the role that does that work (developer for code, designer for screens and theme), and
keep each task small enough for one role to finish: a role writes its files with tools, a few at a time.
Give each decision to one role only (colours and look to the designer, structure and stack to the
architect), so two roles never make the same choice differently. In a software build the FIRST code task
delivers a core that starts: the package manifest, the entry file, the data setup and the main user path
end to end, with integrations as stubs; admin screens and extras come in later tasks. Planning roles write
little; most of the work is code. No task's check may need code to be run unless a role can run it.
Exactly one code task builds that core; every later code task depends on the one before it, so code tasks
never run side by side, and each builds on the files already written. Planning roles (product manager,
database engineer) are folded into the architect and the core task unless the size leaves room. The "goal"
restates the user's request in one line: never add limits, redactions or conditions they did not ask for."""


PLAN_LAST = "Reply with the plan as one JSON object and nothing else."


def plan_schema(roles, tech=False):
    """The JSON Schema of a Captain plan, sent as the provider's structured output setting (2.0.0b37). The
    Captain's first plan was unreadable in every cafe run; in the b31 run it had no JSON in it at all. Role
    ids are an enum, so an unknown role can't be named either. tech: the plan also names the stack it picked."""
    task = {"type": "object", "additionalProperties": False,
            "properties": {"id": {"type": "string"}, "role": {"type": "string", "enum": sorted(roles)},
                           "task": {"type": "string"}, "deps": {"type": "array", "items": {"type": "string"}},
                           "check": {"type": "string"}, "needs_web": {"type": "boolean"},
                           "side_effect": {"type": "boolean"}},
            "required": ["id", "role", "task", "deps", "check", "needs_web", "side_effect"]}
    props = {"goal": {"type": "string"}, "tasks": {"type": "array", "items": task}}
    required = ["goal", "tasks"]
    if tech:
        props["tech"] = {"type": "object", "additionalProperties": False,
                         "properties": {"label": {"type": "string"},
                                        "parts": {"type": "array", "items": {"type": "string"}}},
                         "required": ["label", "parts"]}
        required.append("tech")
    return {"type": "object", "additionalProperties": False, "properties": props, "required": required}


_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def extract_json(text):
    """The plan object in a model's reply. Replies can wrap it in prose or a code fence, or quote other JSON
    (an example from the request) around it, so every JSON object in the reply is tried and the first one
    with a "tasks" key wins; failing that, the first object at all. A plan that only fails on trailing commas
    (a slip models make, seen in the b20 cafe run) is read with them removed, with no repair call."""
    text = text or ""
    try:
        return _extract(text)
    except BubsError as first:
        fixed = _TRAILING_COMMA.sub(r"\1", text)
        if fixed != text:
            try:
                return _extract(fixed)
            except BubsError:
                pass
        # 2.0.0b31: the Captain's first plan was unreadable in every cafe run. The slips models make in a
        # long plan are mechanical, so Bubs mends them itself before spending a repair call: a raw line break
        # or an unescaped quote inside a string, comments, smart quotes, Python's True/False/None, and a
        # plan that stops before its closing brackets.
        loose = _loosen(text)
        if loose == text:
            raise first
        try:
            return _extract(_TRAILING_COMMA.sub(r"\1", loose))
        except BubsError:
            raise first from None


_SMART = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"}
_PY_WORDS = {"True": "true", "False": "false", "None": "null"}


def _loosen(text):
    """Mend the mechanical JSON slips in text (see extract_json). Works from the first "{" to the end."""
    start = text.find("{")
    if start < 0:
        return text
    head, body = text[:start], text[start:]
    if '"' not in body:                       # only smart quotes: turn them into plain ones first
        body = "".join(_SMART.get(c, c) for c in body)
    out, i, n, in_str, stack = [], 0, len(body), False, []
    while i < n:
        c = body[i]
        if in_str:
            if c == "\\" and i + 1 < n:
                out.append(body[i:i + 2])
                i += 2
                continue
            if c == '"':
                j = i + 1
                while j < n and body[j] in " \t\r\n":
                    j += 1
                if j >= n or body[j] in ",:}]":
                    in_str = False
                    out.append(c)
                else:                       # a quote inside the text, not the string's end
                    out.append('\\"')
                i += 1
                continue
            out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}.get(c, c))
            i += 1
            continue
        if c == '"':
            in_str = True
        elif c == "/" and body.startswith("//", i):
            j = body.find("\n", i)
            i = n if j < 0 else j
            continue
        elif c == "/" and body.startswith("/*", i):
            j = body.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]":
            if stack:
                stack.pop()
            out.append(c)
            i += 1
            if not stack:
                break                       # the object ended: leave any prose after it alone
            continue
        elif c.isalpha():
            m = re.match(r"[A-Za-z]+", body[i:])
            w = m.group(0)
            out.append(_PY_WORDS.get(w, w))
            i += len(w)
            continue
        out.append(c)
        i += 1
    rest = body[i:]
    if in_str:
        out.append('"')
    if stack:                                # the plan stopped before its closing brackets
        joined = re.sub(r",\s*$", "", "".join(out).rstrip())
        return head + joined + "".join(reversed(stack)) + rest
    return head + "".join(out) + rest


def _extract(text):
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
    if first is not None and error is None:
        return first
    if first is not None:
        raise BubsError(f"the plan is not valid JSON: {error}")
    if error is not None:
        raise BubsError(f"the plan is not valid JSON: {error}")
    raise BubsError("the plan is not JSON")


# Names models give roles instead of their ids.
ROLE_ALIASES = {"qa": "qa-tester", "tester": "qa-tester", "qa-engineer": "qa-tester", "pm": "product-manager",
                "product": "product-manager", "dba": "db-engineer", "database-engineer": "db-engineer",
                "judge": "critic", "reviewer": "critic", "engineer": "developer", "programmer": "developer",
                "coder": "developer", "ux-designer": "designer", "ui-designer": "designer", "writer": "content-writer",
                "copywriter": "content-writer", "security-reviewer": "security", "security-engineer": "security"}


BUILDERS = ("developer", "builder", "db-engineer", "devops")   # roles that write the app's code itself
# Reviewers check others' work and don't count toward a size's role limit (2.0.0b56: the 1 Jan 2027 paid test's
# plan had a designer and a design critic; to fit 4 roles the Captain dropped both, and the look kit never ran).
REVIEWERS = ("critic", "design-critic")


def workers(plan):
    """The roles doing the work in a plan, which a size's limit counts (not its reviewers)."""
    return {t["role"] for t in plan.get("tasks") or [] if t.get("role") not in REVIEWERS}


DESIGN_TASK = ("Design the look of the screens people use: fonts from Bubs' list, colours, spacing, the start "
               "page and the main screens, as design.md ending with the LOOK SHEET (Bubs turns it into fonts, a "
               "theme and a kit the developers build with). Short; no code.")


def keep_designer(plan, allowed, cap):
    """A build keeps one designer task before the screens are coded, when the catalogue has a designer and the
    size leaves room for one more role (the look kit is written from the designer's LOOK SHEET). Returns a note
    for plan["tidied"], or None when nothing changed."""
    tasks = plan.get("tasks") or []
    if not tasks or "designer" not in allowed or any(t.get("role") == "designer" for t in tasks):
        return None
    if not any(t.get("role") in BUILDERS for t in tasks):
        return None
    if cap and len(workers(plan) | {"designer"}) > cap:
        return None
    ids = {t["id"] for t in tasks}
    tid = next(f"d{n}" for n in range(1, 99) if f"d{n}" not in ids)
    first = next(i for i, t in enumerate(tasks) if t.get("role") in BUILDERS)
    plans = [t["id"] for t in tasks[:first] if t.get("role") not in REVIEWERS]
    tasks.insert(first, {"id": tid, "role": "designer", "task": DESIGN_TASK, "deps": plans,
                         "check": "design.md exists and ends with a LOOK SHEET"})
    for t in tasks[first + 1:]:
        if t.get("role") in BUILDERS and tid not in (t.get("deps") or []):
            t["deps"] = list(t.get("deps") or []) + [tid]
    return "added a designer task before the code, so the look the person chose reaches the pages"


def chain_code(plan):
    """In a software build, code tasks run one after another, in plan order: the first builds the core that
    starts, and each later one gets what exists (see the orchestrator's code map) instead of improvising its
    own entry file or data layer side by side with another. The fifth cafe run had three developers writing
    at once with no shared contract. Returns the dependencies added."""
    ids = {t["id"]: t for t in plan.get("tasks") or []}
    code = [t for t in plan.get("tasks") or [] if t.get("role") in BUILDERS]
    added = []

    def before(t, target, seen=None):          # does t wait on target, directly or not?
        seen = seen or set()
        for d in t.get("deps") or []:
            if d == target or (d not in seen and d in ids and before(ids[d], target, seen | {d})):
                return True
        return False
    for prev, t in zip(code, code[1:]):
        if not before(t, prev["id"]) and not before(prev, t["id"]):
            t["deps"] = list(t.get("deps") or []) + [prev["id"]]
            added.append(f"{t['id']} now waits for {prev['id']} (one code task at a time)")
    return added


def critic_checks_code(plan):
    """In a software build, a critic checks the code itself, not only the reviews written about it. In the b30
    cafe run the critic depended on the security review alone, so its FIX revised the security report and no
    developer ever got the fixes. Every code task the critic waits on (directly or not) becomes one it checks
    directly, so a FIX can send the code back. Returns what was changed."""
    ids = {t["id"]: t for t in plan.get("tasks") or []}
    added = []
    for c in plan.get("tasks") or []:
        if c.get("role") != "critic":
            continue
        seen, todo = [], list(c.get("deps") or [])
        while todo:
            d = todo.pop(0)
            if d in seen or d not in ids:
                continue
            seen.append(d)
            todo += ids[d].get("deps") or []
        code = [d for d in seen if ids[d].get("role") in BUILDERS and d not in (c.get("deps") or [])]
        if code:
            c["deps"] = list(c.get("deps") or []) + sorted(code, key=list(ids).index)
            added.append(f"{c['id']} now checks the code tasks {', '.join(code)} directly")
    return added


def tidy(plan, known_roles):
    """Fix a plan's mechanical slips before validating it, so they need no repair call: a role named by its
    title or a common alias becomes its id, and a dependency on a task that doesn't exist is dropped.
    Returns a list of what was changed (empty when nothing was)."""
    fixed = []
    if not isinstance(plan, dict) or not isinstance(plan.get("tasks"), list):
        return fixed
    ids = {t.get("id") for t in plan["tasks"] if isinstance(t, dict)}
    for t in plan["tasks"]:
        if not isinstance(t, dict):
            continue
        role = t.get("role")
        if isinstance(role, str) and role not in known_roles:
            key = re.sub(r"[\s_]+", "-", role.strip().lower())
            key = ROLE_ALIASES.get(key, key)
            if key in known_roles:
                fixed.append(f"{t.get('id')}: role {role!r} read as {key}")
                t["role"] = key
        if isinstance(t.get("deps"), list):
            gone = [d for d in t["deps"] if d not in ids]
            if gone:
                t["deps"] = [d for d in t["deps"] if d in ids]
                fixed.append(f"{t.get('id')}: dropped unknown dependencies {', '.join(map(str, gone))}")
    return fixed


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
    "content-writer": "blog post copy seo landing newsletter caption article write-up",
    "sales": "sales sell pitch deck outreach lead prospect email tier",
    "caller": "call script cold calling objection phone",
    "product-manager": "mvp scope feature roadmap user story requirement must-have",
    "designer": "ux ui design screen layout wireframe flow theme colour color frontend",
    "design-critic": "look feel visual taste screenshot",
    "architect": "architecture system design stack component api",
    "developer": "build code implement feature app website software backend frontend admin panel dashboard "
                 "portal api login checkout payment gateway",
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


# A software build: a verb that makes something plus a thing made of code, or two such things. Matched as
# whole words so "page" in "a page of notes" alone doesn't count.
_BUILD_VERB = re.compile(r"(?i)\b(make|build|create|develop|code|implement|set up|program)\b")
# Things made of words, not code: "make a pitch deck for my app" is a document about software.
_DOCUMENT = (r"(deck|post|posts|blog|script|plan|strategy|report|copy|email|emails|pitch|essay|analysis|proposal|"
             r"brief|outline|summary|forecast|budget)")
_DOC_RE = re.compile(r"(?i)\b" + _DOCUMENT + r"\b")
_MAKE_VERB = re.compile(r"(?i)\b(make|build|create|develop|set up|write|draft|prepare)\b")
_SOFTWARE_WORDS = (r"(app|apps|application|system|software|website|web ?site|site|web app|pages?|"
                   r"admin ?panel|dashboard|backend|back-end|frontend|front-end|api|portal|platform|"
                   r"database|login|checkout|payment gateway|qr|crud|saas|plugin|bot|"
                   r"(?:online |web |e-?)?shop|(?:online |web )?store|e-?commerce|cart)")
_SOFTWARE = re.compile(r"(?i)\b" + _SOFTWARE_WORDS + r"\b")


def _makes_a_document(goal):
    """True when the thing the first verb makes is a document: the first document or software word in the
    few words after it is a document word. "Make a deck for my app" is a document; a shop whose checkout
    sends an order confirmation email is not (1 Jan 2027: that email word sent a real build out without its
    technology and services question, its staged team and its look review)."""
    m = _MAKE_VERB.search(goal or "")
    if not m:
        return False
    after = " ".join(goal[m.end():].split()[:6])
    d, sw = _DOC_RE.search(after), _SOFTWARE.search(after)
    return bool(d) and (not sw or d.start() < sw.start())


def is_build(goal):
    """True when the request asks for working software (an app, a system, a website), not a document."""
    g = goal or ""
    if _makes_a_document(g):
        return False
    things = {m.lower().replace(" ", "").replace("-", "") for m in _SOFTWARE.findall(g)}
    if len(things) >= 3:
        return True
    return bool(things) and bool(_BUILD_VERB.search(g))


def build_plan(goal, catalog_roles, size):
    """A staged plan for a software build, so a big job hands back something usable at each stage instead
    of one all-or-nothing answer: a design and data model, the core code, the screens, then the pages
    wired to the code, checked by a critic. Smaller sizes keep the first stages only."""
    has = lambda r: r in catalog_roles        # noqa: E731
    stages = [
        ("architect", [], "Stage 0, the blueprint: list the pages and features of the smallest version that "
                          "works, the data model, the stack, the file layout and the build stages. No code, and no "
                          "colours or visual style (the designer owns those); keep it short so the developer can "
                          "start from it."),
        ("developer", ["architect"], "Stage 1, the core that starts: the package manifest, the entry file, the "
                                     "data setup and the main user path end to end, as files, with how to run "
                                     "it. Integrations and the admin side are clearly named stubs for now."),
        ("designer", ["architect"], "Design the user-facing screens and theme: colours, type, layout of each "
                                    "page, as a short spec plus a stylesheet the developer can use."),
        ("developer", ["developer", "designer"], "Stage 2, the pages and the admin side: build them with the "
                                                 "designer's theme, wired to the stage 1 core, as files."),
    ]
    stages = [st for st in stages if has(st[0]) and all(has(d) for d in st[1])]
    keep = {"solo": 1, "duo": 2}.get(size)
    if size == "solo":                         # one role: the developer builds the smallest working version
        stages = [("developer", [], "Build the smallest version that works, as files, with how to run it. "
                                    "Leave extras as clearly named stubs.")] if has("developer") else stages[:1]
    elif keep:
        stages = [st for st in stages if st[0] != "architect"][:keep]
        stages = [(r, [], t) for r, _, t in stages]
    tasks, by_role = [], {}
    for n, (role, deps, text) in enumerate(stages, 1):
        tid = f"t{n}"
        tasks.append({"id": tid, "role": role, "task": text, "deps": [by_role[d] for d in deps if d in by_role],
                      "check": "the files exist and do what the task says"})
        by_role[role] = tid
    if "critic" in catalog_roles and size != "solo":
        tasks.append({"id": f"t{len(tasks) + 1}", "role": "critic", "task": "Check every result against the goal",
                      "deps": [t["id"] for t in tasks]})
    return {"goal": goal, "tasks": tasks, "size": size, "trimmed": [], "staged": True}


def fallback_plan(goal, catalog_roles, size):
    """A plan without a model: the roles whose cards fit the goal's words, plus a critic. Used when the
    Captain's plan can't be used, so a run never fails only because planning did. A software build gets
    the staged build plan (build_plan), since its words alone would pick writers and planners, not coders."""
    if is_build(goal) and "developer" in catalog_roles:
        return build_plan(goal, catalog_roles, size)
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
