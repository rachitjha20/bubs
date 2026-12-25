#!/usr/bin/env python3
"""Bubs: ledger, live status, hooks, status line, corner-widget server, and skill scout.

Standard library only. State lives in ./.bubs/state.json (override with BUBS_DIR).

  bubs.py init "goal" [--budget 400000]
  bubs.py set <agent> <idle|thinking|working|done|error> ["task text"] [--tokens N]
  bubs.py task add "title" --agent researcher [--id T1] [--deps T0,T2]
  bubs.py task done|fail <id> [--tokens N]
  bubs.py report [--json]
  bubs.py statusline                # for Claude Code's statusLine
  bubs.py hook                      # for Claude Code hooks (reads JSON on stdin)
  bubs.py serve [--port 8765]       # corner widget at http://localhost:8765
  bubs.py projects [list|forget ID] [--json]   # the Bubs jobs on this computer (what Bubs Desktop shows)
  bubs.py skills search "kw" [--limit 8]
  bubs.py skills install owner/repo path/to/skill [--dest DIR] [--reviewed | --yes]
  bubs.py config [set <key> <value>]   # install_mode: ask | trusted | direct
  bubs.py task start|cancel|show|list|reconcile …   # V2 task lifecycle
  bubs.py task verify T1 --by critic --pass --evidence REF | --fail --reason "…"   # independent check
  bubs.py recover | events                          # V2 crash recovery and execution journal
  bubs.py project [show|fork]                        # stable project identity
  bubs.py memory add|list|show|supersede|stale …     # project, captain and per-agent memory
  bubs.py agent spawn|run|block|idle|checkpoint|shutdown|fail|list|show|select …   # agent sessions
  bubs.py brief T1 [--session S] [--budget 1500] [--json]   # compact startup briefing for an agent
  bubs.py event emit TYPE … | dispatch | wake list|show|ack | captain wake|sleep|…   # event-driven Captain

V1 names still work: scripts/squad.py, SQUAD_DIR, SQUAD_CONFIG, ./.squad/, ~/.agent-squad/.
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bubs_kernel as K  # noqa: E402  (reliability kernel: locking, atomic state, lifecycle, journal)
import bubs_memory as M  # noqa: E402  (project identity and project-scoped memory)
import bubs_agents as AG  # noqa: E402  (agent lifecycle manager)
import bubs_brief as BR  # noqa: E402  (startup briefings)
import bubs_events as EV  # noqa: E402  (event registry, wake requests, dispatcher)
UI_DIR = os.path.join(os.path.dirname(HERE), "ui")

SKILL_ROOT = os.path.dirname(HERE)
TEAM_ORDER = ["core", "strategy", "product", "engineering", "growth", "operations"]


BUILTIN_ONLY = False


def roles_dirs():
    """Built-in roles, then user-wide, then project roles. Later ones override earlier ones."""
    if BUILTIN_ONLY:
        return [os.path.join(SKILL_ROOT, "roles")]
    return [os.path.join(SKILL_ROOT, "roles"),
            os.path.expanduser("~/.agent-squad/roles"),  # V1 location, still honoured
            os.path.expanduser("~/.bubs/roles"),
            os.path.join(squad_dir(), "roles")]


def parse_card(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not text.startswith("---"):
        return None
    _, fm, body = text.split("---", 2)
    meta = {}
    for line in fm.strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] == '"':
                try:
                    v = json.loads(v)            # a quoted value may hold escaped quotes or colons
                except ValueError:
                    v = v[1:-1]
            meta[k.strip()] = v.strip("'") if isinstance(v, str) else v
    meta.setdefault("id", os.path.splitext(os.path.basename(path))[0])
    meta["body"] = body.strip()
    meta["path"] = path
    return meta


# ---------------------------------------------------------------- approvals for project files
# A project's .bubs folder can arrive inside a downloaded repository. Two things in it could act on this
# computer: saved checks (commands) and project role cards (agent instructions, which can override a
# built-in role such as the critic and are copied into the user's agent files). Both take effect only
# after they were saved or approved on this computer. Approvals are kept next to config.json, outside
# the project, so a repository can't ship its own.
def _approvals_path():
    return os.path.join(os.path.dirname(K.config_write_path()), "approved.json")


def _fingerprint(kind, *parts):
    return hashlib.sha256(json.dumps([kind, *parts], ensure_ascii=False).encode("utf-8")).hexdigest()


def _approved_set():
    with contextlib.suppress(OSError, ValueError, TypeError):
        with open(_approvals_path(), encoding="utf-8") as f:
            return set(json.load(f).get("approved") or [])
    return set()


def _approve(kind, *parts):
    fp = _fingerprint(kind, *parts)
    have = _approved_set()
    if fp not in have:
        have.add(fp)
        K.atomic_write_json(_approvals_path(), {"approved": sorted(have)}, keep_backup=False)
    return fp


def _is_approved(kind, *parts):
    return _fingerprint(kind, *parts) in _approved_set()


def _check_parts(name, argv):
    return (os.path.realpath(_project_root()), name, list(argv))


def _role_parts(path):
    with open(path, encoding="utf-8") as f:
        return (os.path.realpath(path), f.read())


def project_roles_dir():
    return None if BUILTIN_ONLY else os.path.join(squad_dir(), "roles")


SKIPPED_ROLES = []  # project role cards left out because nobody approved them on this computer


def roster():
    roles = {"manager": {"id": "manager", "name": "Captain", "emoji": "🧠", "color": "#7c5cff",
                         "team": "lead", "summary": "Plans, delegates, verifies"}}
    proj = project_roles_dir()
    del SKIPPED_ROLES[:]
    for d in roles_dirs():
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                if fn.endswith(".md"):
                    with contextlib.suppress(Exception):
                        path = os.path.join(d, fn)
                        if proj and d == proj and not _is_approved("role", *_role_parts(path)):
                            SKIPPED_ROLES.append(fn[:-3])
                            continue
                        c = parse_card(path)
                        if c:
                            roles[c["id"]] = c
    if SKIPPED_ROLES and not QUIET_READS and not _ROLES_WARNED:
        _ROLES_WARNED.append(1)
        print(f"bubs: ignoring project role card(s) not approved on this computer: {', '.join(SKIPPED_ROLES)}. "
              f"Show them to the user; with their yes: bubs.py roles trust <id>", file=sys.stderr)
    order = lambda kv: (-1 if kv[0] == "manager" else
                        TEAM_ORDER.index(kv[1].get("team")) if kv[1].get("team") in TEAM_ORDER else 9)
    return dict(sorted(roles.items(), key=order))


def load_teams():
    teams = {}
    for path in (os.path.join(SKILL_ROOT, "teams.json"), os.path.expanduser("~/.bubs/teams.json")):
        with contextlib.suppress(OSError, ValueError):
            with open(path) as f:
                teams.update(json.load(f))
    return teams


def active_team():
    """Project team (.bubs/team) wins over the global one (config 'team'). None = every role."""
    with contextlib.suppress(OSError):
        with open(os.path.join(squad_dir(), "team")) as f:
            name = f.read().strip()
            return name or None
    return load_config().get("team") or None


def active_team_def():
    name = active_team()
    return load_teams().get(name) if name else None


def team_counts():
    """{role: (min, max)} head counts from the active team preset, if it sets any."""
    team = active_team_def() or {}
    out = {}
    for role, c in (team.get("counts") or {}).items():
        lo, hi = (c, c) if isinstance(c, int) else (int(c[0]), int(c[-1]))
        out[role] = (max(0, lo), max(1, hi))
    return out


def agent_config():
    """Agent limits: defaults, then the active team's limits, then the user's own config (which wins)."""
    raw = {}
    with contextlib.suppress(OSError, ValueError):
        with open(K.config_read_path()) as f:
            raw = json.load(f)
    return {**DEFAULT_CONFIG, **((active_team_def() or {}).get("limits") or {}), **raw}


def active_roster():
    ros, name = roster(), active_team()
    team = load_teams().get(name) if name else None
    if not team:
        return ros
    keep = {"manager", *team["roles"]}
    return {k: v for k, v in ros.items() if k in keep}


def public_roster():
    return {k: {f: v.get(f, "") for f in ("name", "emoji", "color", "team", "summary")}
            for k, v in active_roster().items()}

STATES = ("idle", "thinking", "working", "done", "error")
STATE_DOT = {"idle": "○", "thinking": "◔", "working": "●", "done": "✓", "error": "✗"}
DEFAULT_BUDGET = 400000  # 1.3: one real subagent run is typically 50-100k tokens
CONFIG_PATH = K.config_write_path()  # kept for anything importing it; reads fall back to V1 paths
DEFAULT_CONFIG = {
    "install_mode": "ask",  # ask | trusted | direct. 1.3.6: ask is the default; the others are opt-in
    "trusted_owners": ["anthropics", "openai", "microsoft", "google", "vercel-labs"],
    "budget": DEFAULT_BUDGET,
    "max_corrections": 2,  # correction tasks per original task before a human must decide
    **AG.DEFAULT_LIMITS,   # agent lifecycle limits (A2); conservative for an ordinary laptop
    "briefing_budget": 1500,  # estimated tokens per startup briefing (A3)
    "ui_gates": ["function", "taste"],  # checks a `task add --ui` needs before it counts as verified
    "auto_approve_corrections": True,   # corrections start without `task approve` (set false for the old gate)
    "browser_pool": ["browser-1", "browser-2"],  # names agents can lease; one agent per browser at a time
    "browser_lease_ttl": 3600,                   # seconds before an unreleased lease expires
    "check_timeout": 300,                        # seconds a saved check may run
    "waker": "none",           # none | outbox | claude-hook | claude-headless (the last spends tokens)
    "wake_threshold": "normal",  # lowest priority that wakes the Captain; critical always does
    "widget_origins": [],      # 1.6.1: other web origins allowed to read the widget's status.json
    **EV.HEADLESS_DEFAULTS,    # A5: caps and switches for the real wakers
}
INSTALL_MODES = ("ask", "trusted", "direct")


OLD_DEFAULT_BUDGET = 60000  # before 1.3. Saving any setting used to copy it into config.json for good


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    saved = {}
    with contextlib.suppress(OSError, ValueError):
        with open(K.config_read_path()) as f:
            saved = json.load(f)
    if isinstance(saved, dict):
        if saved.get("budget") == OLD_DEFAULT_BUDGET and not saved.get("budget_set"):
            saved = {k: v for k, v in saved.items() if k != "budget"}  # 1.5.6: a stale default, not a choice
        cfg.update(saved)
    return cfg


def save_config(cfg):
    """1.5.6: save only what differs from the defaults, so a later default reaches the user."""
    keep = {k: v for k, v in cfg.items() if k not in DEFAULT_CONFIG or DEFAULT_CONFIG[k] != v or
            (k == "budget" and cfg.get("budget_set"))}
    K.atomic_write_json(K.config_write_path(), keep, keep_backup=False)
    return K.config_write_path()


def cmd_config(a):
    cfg = load_config()
    if a.action == "set":
        if not (a.key and a.value is not None):
            sys.exit("usage: bubs.py config set <key> <value>")
        val = a.value
        if a.key == "install_mode" and val not in INSTALL_MODES:
            sys.exit(f"install_mode must be one of {INSTALL_MODES}")
        if a.key == "budget":
            val = int(val)
            cfg["budget_set"] = True  # the user's own choice, kept even if it equals an old default
        if isinstance(val, str) and val.lower() in ("true", "false", "yes", "no", "on", "off"):
            val = val.lower() in ("true", "yes", "on")
        if a.key in ("trusted_owners", "browser_pool", "ui_gates", "widget_origins") or (a.key in ("browser_tools", "image_tools") and val.lower() != "inherit"):
            val = [v.strip() for v in val.split(",") if v.strip()]
        cfg[a.key] = val
        save_config(cfg)
    print(json.dumps(cfg, indent=2))


# ---------------------------------------------------------------- state io
NEW_JOB = False  # set by `init`: a new job starts in the folder it was asked for, never a parent's


def squad_dir():
    """State directory. See bubs_kernel.state_dir for the V1 fallbacks and the project boundaries."""
    return K.state_dir(new_job=NEW_JOB)


def state_path():
    return os.path.join(squad_dir(), "state.json")


def fresh_state(goal="", budget=None):
    now = time.time()
    budget = budget or load_config().get("budget", DEFAULT_BUDGET)
    return {
        "schema_version": K.SCHEMA_VERSION,
        "session_id": K.new_session_id(),
        "goal": goal,
        "budget": budget,
        "started": now,
        "agents": {k: {"state": "idle", "task": "", "tokens": 0, "updated": now} for k in roster()},
        "tasks": [],
        "events": [],
        "processed": [],
    }


def store():
    return K.Store(squad_dir(), fresh_state)


_READ_WARNED = []


def load():
    """Lock-free snapshot for readers (report, status line, widget). Never writes."""
    s = store()
    st = s.read()
    if getattr(s, "read_note", None) and not _READ_WARNED and not QUIET_READS:
        _READ_WARNED.append(1)
        print(f"bubs: {s.read_note}", file=sys.stderr)
    return st


@contextlib.contextmanager
def mutate(timeout=None):
    """Locked read-modify-write. Atomic save; corrupt files are quarantined, never overwritten.
    Afterwards a real job is noted in this computer's project list, for Bubs Desktop."""
    with store().mutate(timeout=timeout) as st:
        yield st
    note_project(st)


# ---------------------------------------------------------------- this computer's project list
# Bubs Desktop shows every Bubs job on this computer, from any folder, with nothing to start. It finds
# them here: ~/.bubs/projects.json (next to config.json) lists each project's state folder, and the
# project's own .bubs/roster.json gives its team's names and colours. Desktop reads state.json from
# there itself. Only real jobs are listed (a goal or a task), never every folder Claude was opened in.
# Nothing in the list runs anything; it is a list of folders, kept on this computer.
PROJECTS_MAX = 50
PROJECTS_REFRESH = 60  # seconds: an entry seen more recently than this isn't written again


def projects_path():
    return os.path.join(os.path.dirname(K.config_write_path()), "projects.json")


def _read_projects():
    with contextlib.suppress(OSError, ValueError, TypeError, AttributeError):
        with open(projects_path(), encoding="utf-8") as f:
            data = json.load(f)
        items = [p for p in data.get("projects") or [] if isinstance(p, dict) and p.get("state_dir")]
        return items
    return []


def _project_id(state_dir_real):
    return hashlib.sha256(state_dir_real.encode("utf-8")).hexdigest()[:16]


def note_project(st, force=False):
    """Put this job's project on the list (or refresh it). Never raises: hooks call it."""
    try:
        if os.environ.get("BUBS_NO_PROJECT_LIST") or not isinstance(st, dict):
            return
        if not (str(st.get("goal") or "").strip() or st.get("tasks")):
            return
        sd = os.path.realpath(squad_dir())
        if os.path.dirname(sd) == os.path.realpath(os.path.expanduser("~")):
            return  # ~/.bubs is global settings, never a project
        now = time.time()
        mine = next((p for p in _read_projects() if p.get("state_dir") == sd), None)
        if mine and not force and now - float(mine.get("last_seen") or 0) < PROJECTS_REFRESH:
            return
        _write_roster(sd)
        lock_dir = os.path.join(os.path.dirname(projects_path()), ".projects-lock")
        with K.FileLock(lock_dir, timeout=2):
            items = [p for p in _read_projects() if p.get("state_dir") != sd
                     and os.path.isfile(os.path.join(str(p["state_dir"]), "state.json"))]
            items.append({"id": _project_id(sd), "state_dir": sd, "root": os.path.dirname(sd),
                          "name": os.path.basename(os.path.dirname(sd)),
                          "first_seen": (mine or {}).get("first_seen") or now, "last_seen": now})
            items.sort(key=lambda p: float(p.get("last_seen") or 0), reverse=True)
            K.atomic_write_json(projects_path(), {"version": 1, "projects": items[:PROJECTS_MAX]},
                                keep_backup=False)
    except Exception:  # noqa: BLE001 — the list is a convenience; it must never break a job or a hook
        pass


def _write_roster(sd):
    """The team's public names and colours, for Bubs Desktop. Rewritten only when it changes."""
    path = os.path.join(sd, "roster.json")
    body = json.dumps(public_roster(), ensure_ascii=False, sort_keys=True)
    with contextlib.suppress(OSError):
        with open(path, encoding="utf-8") as f:
            if f.read() == body:
                return
    os.makedirs(sd, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
    os.replace(tmp, path)


def cmd_projects(a):
    """The Bubs jobs on this computer, as Bubs Desktop lists them."""
    items = [p for p in _read_projects() if os.path.isfile(os.path.join(str(p["state_dir"]), "state.json"))]
    if a.action == "forget":
        if not a.id:
            sys.exit("bubs: give the project id to forget (bubs.py projects list shows them)")
        lock_dir = os.path.join(os.path.dirname(projects_path()), ".projects-lock")
        with K.FileLock(lock_dir, timeout=5):
            have = [p for p in _read_projects() if os.path.isfile(os.path.join(str(p["state_dir"]), "state.json"))]
            left = [p for p in have if p.get("id") != a.id]
            if len(left) == len(have):
                sys.exit(f"bubs: no project {a.id} on the list")
            K.atomic_write_json(projects_path(), {"version": 1, "projects": left}, keep_backup=False)
        print(f"forgot {a.id} (its .bubs folder is untouched; a new job there lists it again)")
        return
    rows = []
    for p in items:
        st = K.Store(str(p["state_dir"]), fresh_state).read()
        busy = [k for k, v in (st.get("agents") or {}).items() if v.get("state") in ("working", "thinking")]
        done = sum(1 for t in st.get("tasks") or [] if t.get("status") == "done")
        rows.append({"id": p.get("id"), "name": p.get("name"), "root": p.get("root"),
                     "goal": st.get("goal") or "", "busy": busy, "tasks_done": done,
                     "tasks_total": len(st.get("tasks") or []), "last_seen": p.get("last_seen")})
    if a.json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print("No Bubs jobs listed yet. Start one with /bubs in Claude Code; it is listed by itself.")
        return
    for r in rows:
        state = f"{len(r['busy'])} working" if r["busy"] else "quiet"
        print(f"{r['id']}  {(r['name'] or '')[:40]}  {r['tasks_done']}/{r['tasks_total']} done  {state}  "
              f"{(r['root'] or '')[:120]}\n    {(r['goal'])[:100]}")


def journal(st, event_type, task_id=None, **data):
    return K.journal(squad_dir(), event_type, st.get("session_id"), task_id, **data)


def norm_agent(name):
    n = (name or "manager").lower().strip()
    n = n.rsplit(":", 1)[-1]  # plugin agents are namespaced, e.g. "bubs:bubs-sales"
    for prefix in ("bubs-", "squad-"):
        if n.startswith(prefix):
            n = n[len(prefix):]
    aliases = {"research": "researcher", "critical": "critic", "scout": "skill-scout",
               "skills": "skill-scout", "economist": "token-economist", "tokens": "token-economist",
               "build": "builder", "general-purpose": "builder", "explore": "researcher",
               "plan": "critic", "captain": "manager", "analyst": "idea-analyst",
               "marketing": "marketer", "db": "db-engineer", "dev": "developer", "calling": "caller"}
    return aliases.get(n, n)


def log(st, msg):
    st["events"].append({"t": time.time(), "msg": msg})
    st["events"] = st["events"][-50:]


def set_agent(st, agent, state, task=None, tokens=0):
    agent = norm_agent(agent)
    a = st["agents"].setdefault(agent, {"state": "idle", "task": "", "tokens": 0, "updated": 0})
    a["state"] = state
    if task is not None:
        a["task"] = task
    a["tokens"] = a.get("tokens", 0) + int(tokens or 0)
    a["updated"] = time.time()
    log(st, f"{agent} → {state}" + (f": {task}" if task else ""))
    return agent


# ---------------------------------------------------------------- metrics
def metrics(st):
    used = sum(a.get("tokens", 0) for a in st["agents"].values())
    done = sum(1 for t in st["tasks"] if t.get("status") == "done")
    budget = st.get("budget") or DEFAULT_BUDGET
    eff = round(done / (used / 10000), 2) if used else 0.0
    pct = round(100 * used / budget, 1)
    mode = "finish-solo" if pct >= 85 else "tighten" if pct >= 50 else "continue"
    return {"tokens_used": used, "budget": budget, "budget_pct": pct, "tasks_done": done,
            "tasks_total": len(st["tasks"]), "efficiency": eff, "mode": mode}


def fmt_k(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


# ---------------------------------------------------------------- commands
def cmd_init(a):
    global NEW_JOB
    NEW_JOB = True  # a new job starts here, even under a folder that has a job of its own
    with mutate() as st:
        archived = None
        if st.get("tasks"):  # V1 wiped the previous session here; V2 archives it first
            archived = os.path.join(squad_dir(), "sessions", f"{st.get('session_id') or int(st.get('started', 0))}.json")
            K.atomic_write_json(archived, st, keep_backup=False)
            journal(st, "session_archived", path=archived, tasks=len(st["tasks"]))
        st.clear()
        st.update(fresh_state(a.goal, a.budget))
        if getattr(a, "one_agent", False):  # one agent plays every role: its checks aren't independent
            st["one_agent"] = True
        st["agents"]["manager"]["state"] = "thinking"
        st["agents"]["manager"]["task"] = "planning"
        log(st, f"bubs started: {a.goal}")
        journal(st, "session_started", goal=a.goal, budget=st["budget"], archived_previous=archived)
    print(f"bubs ready · goal: {a.goal} · budget {fmt_k(st['budget'])} · state {state_path()}"
          + (" · one-agent route: checks are recorded as self-checks (✓self)" if st.get("one_agent") else ""))


def cmd_set(a):
    if a.state not in STATES:
        sys.exit(f"state must be one of {STATES}")
    with mutate() as st:
        agent = set_agent(st, a.agent, a.state, a.task, a.tokens)
    print(f"{agent}: {a.state}")


EVENT_FOR = {"READY": "task_ready", "RUNNING": "task_started", "SUCCEEDED": "task_succeeded",
             "FAILED": "task_failed", "RETRY_WAIT": "retry_scheduled", "NEEDS_APPROVAL": "approval_requested",
             "BLOCKED": "task_blocked", "CANCELLED": "task_cancelled"}
TASK_ICON = {"SUCCEEDED": "✅", "FAILED": "❌", "CANCELLED": "⊘", "RUNNING": "▶", "RETRY_WAIT": "↻",
             "NEEDS_APPROVAL": "✋", "BLOCKED": "⛔"}
DEFAULT_LEASE = 1800  # seconds a RUNNING task may go without a heartbeat before `recover` acts


class TaskError(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def _find(st, tid):
    t = next((t for t in st["tasks"] if t["id"] == tid), None)
    if not t:
        raise TaskError(f"no task {tid}", 1)
    return t


def _move(st, t, new, **data):
    try:
        old = K.transition(t, new)
    except K.InvalidTransition as e:
        journal(st, "transition_rejected", t["id"], requested=new, current=t["state"])
        raise TaskError(str(e), 2)
    journal(st, EVENT_FOR[new], t["id"], **{"from": old, "agent": t["agent"], **data})
    if new == "SUCCEEDED" or new in K.TERMINAL:
        _free_task_session(st, t, new)
    return old


def _free_task_session(st, t, why):
    """The task is finished: its agent goes IDLE (free for the next task) and gives back its browser.
    The host run may still be going; its host_ref stays, so the reply and cost still reach the task."""
    for sess in AG.sessions(st):
        if sess.get("task") != t["id"] or sess["state"] not in ("READY", "RUNNING", "BLOCKED"):
            continue
        sess["task"], sess["last_task"] = None, t["id"]
        try:
            AG.move(st, sess, "IDLE", journal, sess.get("mode", "logical"), reason=f"{t['id']} {why.lower()}")
            sess["idle_since"] = time.time()
        except AG.AgentError:
            pass
        _release_browsers(st, sess["id"])


def _start(st, t, lease=DEFAULT_LEASE, force=False):
    """Bring a task to RUNNING, respecting dependencies. Returns True if it is now running."""
    if t["state"] == "RUNNING":
        return True
    if t["state"] in K.TERMINAL:
        raise TaskError(f"{t['id']} is already {t['state']}", 2)
    if t["state"] == "NEEDS_APPROVAL":
        raise TaskError(f"{t['id']} needs a human decision first: bubs.py task reconcile {t['id']} "
                        f"--outcome done|not-done", 3)
    if t.get("deadline") and time.time() > t["deadline"]:
        t["failure"] = {"category": "deadline_exceeded", "message": "deadline passed before start"}
        _move(st, t, "FAILED", category="deadline_exceeded")
        raise TaskError(f"{t['id']} missed its deadline", 3)
    status, ids = K.deps_status(st, t)
    if status == "missing":
        raise TaskError(f"{t['id']} depends on unknown task(s): {', '.join(ids)}", 2)
    if status in ("failed", "waiting") and not force:
        if t["state"] == "RETRY_WAIT":
            _move(st, t, "READY")
        if t["state"] != "BLOCKED":
            _move(st, t, "BLOCKED", reason=status, on=ids)
        t["failure"] = ({"category": "dependency_failed", "message": f"dependency failed: {', '.join(ids)}"}
                        if status == "failed" else None)
        raise TaskError(f"{t['id']} is blocked: " + (f"dependency failed ({', '.join(ids)})" if status == "failed"
                                                      else f"waiting on {', '.join(ids)}"), 3)
    if t["state"] in ("PENDING", "BLOCKED", "RETRY_WAIT"):
        _move(st, t, "READY")
    _move(st, t, "RUNNING", attempt=t.get("attempts", 0) + 1)
    t["lease_expires_at"] = time.time() + lease
    t["failure"] = None
    set_agent(st, t["agent"], "working", f"{t['id']}: {t['title']}")
    return True


def cmd_task_run(a):
    """register → start → assign an agent session → print its briefing, in one call."""
    import argparse as _ap
    out, err, sess_id = [], None, None
    try:
        with mutate() as st:
            try:
                if a.id and any(x["id"] == a.id for x in st["tasks"]) and (not a.title or a.title == a.id):
                    out.append(a.id)  # an existing task (e.g. a correction T1.c1): start and assign it
                else:
                    if not a.title:
                        raise TaskError('usage: bubs.py task run "<title>" --agent <role>  (or --id <existing task>)', 2)
                    _task_action(_ap.Namespace(**{**vars(a), "action": "add"}), st, out)
                tid = out[-1]
                t = _find(st, tid)
                if t["state"] != "RUNNING":
                    _start(st, t, a.lease, a.force)
                try:
                    sess, how = AG.spawn(st, t["agent"], tid, roster(), agent_config(), journal, counts=team_counts())
                    if sess["state"] in ("READY", "IDLE"):
                        AG.move(st, sess, "RUNNING", journal)
                    sess_id = sess["id"]
                    out.append(f"{tid} running · agent {sess['id']} ({how})")
                    probe_shots = t["agent"] == "design-critic" and st.get("probes")  # screenshots exist already
                    if probe_shots:
                        out.append(f"no browser leased: the page probe's screenshots are in the briefing "
                                   f"(bubs.py browser claim --agent {sess['id']} if more is needed)")
                    if t["agent"] in BROWSER_ROLES and load_config().get("browser_pool") and not probe_shots:
                        try:
                            out.append(f"browser {_claim_browser(st, sess['id'])} leased to {sess['id']}")
                        except AG.AgentError as e:
                            out.append(f"no browser free ({e}); the agent must wait or work without one")
                except AG.AgentError as e:  # e.g. a limit: the task still runs, the Captain plays the role
                    out.append(f"{tid} running · no agent session ({e}); run the role yourself")
            except TaskError as e:
                err = e
    except K.LockTimeout as e:
        sys.exit(f"bubs: {e}")
    print("\n".join(out[1:] if len(out) > 1 else out))
    if err:
        print(f"bubs: {err}", file=sys.stderr)
        sys.exit(err.code)
    if not a.no_brief:
        print()
        cmd_brief(_ap.Namespace(task=out[0], session=sess_id, budget=None, instruction=None, json=False))


def cmd_task(a):
    out, err = [], None
    if a.action == "run":
        return cmd_task_run(a)
    if a.action in ("list", "show"):  # read-only: no lock, no write
        try:
            _task_action(a, load(), out)
        except TaskError as e:
            err = e
        if out:
            print("\n".join(out))
        if err:
            print(f"bubs: {err}", file=sys.stderr)
            sys.exit(err.code)
        return
    try:
        with mutate() as st:
            try:
                _task_action(a, st, out)
            except TaskError as e:
                err = e  # keep any state changes made before the error (e.g. BLOCKED), then report
    except K.LockTimeout as e:
        sys.exit(f"bubs: {e}")
    if out:
        print("\n".join(out))
    if err:
        print(f"bubs: {err}", file=sys.stderr)
        sys.exit(err.code)


def _task_action(a, st, out):
    if a.action == "add":
        if a.id and not a.id.replace("-", "").replace("_", "").replace(".", "").isalnum():
            raise TaskError("task id: letters, digits, '-', '_' or '.' only", 2)
        key = a.key or a.id
        existing = next((t for t in st["tasks"] if (key and t.get("idempotency_key") == key)
                         or (a.id and t["id"] == a.id)), None)
        if existing:
            if existing["title"] == a.title and existing["agent"] == norm_agent(a.agent):
                journal(st, "task_duplicate_ignored", existing["id"], key=key)
                out.append(existing["id"])
                return
            raise TaskError(f"task {existing['id']} already exists with a different title or agent; "
                            f"use a new --id", 2)
        tid = a.id or f"T{len(st['tasks']) + 1}"
        while not a.id and any(t["id"] == tid for t in st["tasks"]):
            tid = f"T{int(tid[1:]) + 1}"
        if not st["goal"]:
            st["goal"] = a.title
        agent = norm_agent(a.agent)
        now = time.time()
        t = {"id": tid, "title": a.title, "agent": agent, "status": "todo",
             "deps": [d for d in (a.deps or "").split(",") if d], "tokens": 0, "created": now}
        K.upgrade_task(t, st["session_id"], now)
        t["idempotency_key"] = key or tid
        t["parent"] = a.parent
        t["priority"] = a.priority
        t["max_attempts"] = a.max_attempts
        t["side_effects"] = a.side_effects
        t["acceptance"] = [c for c in (K.clean_reference(c, "acceptance criterion") for c in a.accept or []) if c]
        t["max_corrections"] = a.max_corrections
        t["deps_verified"] = bool(getattr(a, "deps_verified", False))
        if getattr(a, "minor", False):  # small-change lane: no design gate, a named self-check is enough
            t["minor"], t["gates"] = True, []
        if getattr(a, "review", False):  # the work IS a review: its agent records the verdict on it
            t["review"], t["gates"] = True, []
        inputs = [x.strip() for x in (getattr(a, "inputs", None) or "").split(",") if x.strip()]
        missing = [x for x in inputs if not any(o["id"] == x for o in st["tasks"])]
        if missing:
            raise TaskError(f"--from names unknown task(s): {', '.join(missing)}", 2)
        if inputs:
            t["inputs"] = inputs
        if (a.gate_add or a.ui) and not getattr(a, "minor", False) and not getattr(a, "review", False):
            gates = [g.strip().lower() for g in (a.gate_add or []) if g.strip()] or \
                list(load_config().get("ui_gates", ["function", "taste"]))
            t["gates"] = list(dict.fromkeys(gates))
        if a.deadline:
            t["deadline"] = now + a.deadline
        st["tasks"].append(t)
        if not t["acceptance"] and not t.get("minor") and not t.get("review") and agent != "manager":
            print(f"note: {tid} has no --accept criteria, so reviewers can only check the standing ones; "
                  f"anything in the title alone can't be failed by name", file=sys.stderr)
        log(st, f"{tid} [{agent}] {a.title}")
        journal(st, "task_created", tid, agent=agent, title=a.title, deps=t["deps"],
                side_effects=a.side_effects, max_attempts=a.max_attempts)
        out.append(tid)
        return

    if a.action == "list":
        for t in st["tasks"]:
            gates = t.get("gates") or []
            gv = (t.get("verification") or {}).get("gates") or {}
            marks = " ".join(f"{g}:{'✓' if (gv.get(g) or {}).get('status') == 'pass' else '✗' if (gv.get(g) or {}).get('status') == 'fail' else '·'}"
                             for g in gates)
            via = next((h.get("via") for h in reversed((t.get("verification") or {}).get("history") or []) if h.get("via")), None)
            if marks and via and _vstatus(t) == "verified":
                marks = f"via {via}"  # the gates were re-passed on the correction
            out.append(f"{t['id']:8} {t['state']:15} {_vlabel(t):18} {t['agent']:16} "
                       f"{t.get('attempts', 0)}/{t.get('max_attempts', 3)}  {t['title']}" + (f"  [{marks}]" if marks else ""))
        return
    t = _find(st, a.title)
    if a.action == "show":
        out.append(json.dumps({"task": t, "events": K.read_journal(squad_dir(), task_id=t["id"])}, indent=1))
        return
    if a.action == "start":
        _start(st, t, a.lease, a.force)
        out.append(f"{t['id']} running (attempt {t['attempts']}/{t['max_attempts']})")
        return
    if a.action == "heartbeat":
        if t["state"] != "RUNNING":
            raise TaskError(f"{t['id']} is {t['state']}, not RUNNING", 2)
        t["lease_expires_at"] = time.time() + a.lease
        tokens = int(a.tokens or 0)
        if tokens:  # tokens spent so far (a delta), shown while the agent is still working
            t["tokens"] += tokens
            t["cost"]["tokens_measured" if a.measured else "tokens_estimated"] += tokens
            ag = st["agents"].setdefault(norm_agent(t["agent"]), {"state": "working", "task": "", "tokens": 0, "updated": 0})
            ag["tokens"] = ag.get("tokens", 0) + tokens
            ag["updated"] = time.time()
        out.append(f"{t['id']} lease extended {a.lease}s" + (f", +{tokens} tokens" if tokens else ""))
        return
    if a.action == "cancel":
        _move(st, t, "CANCELLED", reason=a.reason)
        t["failure"] = {"category": "cancelled", "message": a.reason or "cancelled"}
        set_agent(st, t["agent"], "idle", f"{t['id']}: cancelled")
        out.append(f"{t['id']} cancelled")
        return
    if a.action == "reconcile":
        if t["state"] != "NEEDS_APPROVAL":
            raise TaskError(f"{t['id']} is {t['state']}; only NEEDS_APPROVAL tasks are reconciled", 2)
        if not a.outcome:
            raise TaskError("say what really happened: --outcome done|not-done|failed", 2)
        if a.outcome == "done":
            _move(st, t, "SUCCEEDED", reconciled=True)
            v = t["verification"]  # a human saying it happened is not a quality check
            v["reconciled"] = True
            v["history"].append({"result": "reconciled", "by": "human", "at": time.time(),
                                 "evidence": K.clean_reference(a.reason, "reason")})
        elif a.outcome == "failed":
            _move(st, t, "FAILED", reconciled=True)
        else:
            _move(st, t, "READY", reconciled=True)
            t["failure"] = None
        out.append(f"{t['id']} {t['state'].lower()}")
        return

    if a.action == "verify":
        _verify(st, t, a, out)
        return
    if a.action == "close":  # done + verify in one call
        if bool(a.result_pass) == bool(a.result_fail):  # check first: a refused close must not half-finish
            raise TaskError("say exactly one of --pass or --fail", 2)
        if not a.by:
            raise TaskError("say who verified it: --by <agent> (or --by human)", 2)
        if t["state"] != "SUCCEEDED":
            import argparse as _ap
            mark = len(out)
            _task_action(_ap.Namespace(**{**vars(a), "action": "done"}), st, out)
            if t.get("review"):  # "T1 done" next to "FAIL" reads as a contradiction
                del out[mark:]
        _verify(st, t, a, out)
        return
    if a.action in ("approve", "deny"):
        if t["state"] != "NEEDS_APPROVAL":
            raise TaskError(f"{t['id']} is {t['state']}; nothing to approve", 2)
        if (t.get("failure") or {}).get("category") == "interrupted_unknown_outcome":
            raise TaskError(f"{t['id']} was interrupted and may already have happened; say what happened with "
                            f"bubs.py task reconcile {t['id']} --outcome done|not-done|failed", 2)
        if a.action == "approve":
            _move(st, t, "READY", approved_by="human", note=K.clean_reference(a.reason, "reason"))
            journal(st, "approval_granted", t["id"], by="human")
        else:
            t["failure"] = {"category": "approval_denied", "message": K.clean_reference(a.reason, "reason")}
            _move(st, t, "FAILED", category="approval_denied")
            journal(st, "approval_denied", t["id"], by="human")
        out.append(f"{t['id']} {'approved' if a.action == 'approve' else 'denied'}")
        return

    tokens = int(a.tokens or 0)
    if a.action == "done":
        if t["state"] == "SUCCEEDED":  # repeated completion: idempotent
            journal(st, "task_duplicate_ignored", t["id"], action="done")
            out.append(f"{t['id']} done")
            return
        if t["state"] == "NEEDS_APPROVAL":
            raise TaskError(f"{t['id']} needs a human decision: bubs.py task reconcile {t['id']} --outcome …", 3)
        if t["state"] != "RUNNING":
            _start(st, t, force=a.force)  # V1 allowed todo → done directly
        _move(st, t, "SUCCEEDED", tokens=tokens, measured=a.measured)
        t["verification"] = {"status": "unverified", "by": None, "evidence": None}  # self-reported
        K.upgrade_verification(t)  # full shape now: `task close` verifies in the same transaction
    else:  # fail
        if t["state"] in K.TERMINAL:
            if t["state"] == "FAILED":
                journal(st, "task_duplicate_ignored", t["id"], action="fail")
                out.append(f"{t['id']} error")
                return
            raise TaskError(f"{t['id']} is already {t['state']}", 2)
        category = a.category or "agent_error"
        t["failure"] = {"category": category, "message": a.reason}
        if a.retry and t["state"] == "RUNNING" and t["attempts"] < t["max_attempts"]:
            _move(st, t, "RETRY_WAIT", category=category, attempt=t["attempts"])
        else:
            if a.retry and t["state"] == "RUNNING":
                t["failure"] = {"category": "retry_exhausted", "message": a.reason, "last": category}
            _move(st, t, "FAILED", category=t["failure"]["category"])
    t["tokens"] += tokens
    t["cost"]["tokens_measured" if a.measured else "tokens_estimated"] += tokens
    agent_state = "done" if t["state"] == "SUCCEEDED" else "error"
    set_agent(st, t["agent"], agent_state, f"{t['id']}: {t['title']}", tokens)
    if t["state"] == "RETRY_WAIT":
        out.append(f"{t['id']} retry_wait (attempt {t['attempts']}/{t['max_attempts']})")
    else:
        out.append(f"{t['id']} {t['status']}")


VERIFY_MARK = {"verified": "✓", "rejected": "✗", "correction_pending": "↻"}


def _vstatus(t):
    return (t.get("verification") or {}).get("status", "unverified")


def _vlabel(t):
    """What `task list` shows: a review's verdict and a self-check aren't independent verification."""
    v = t.get("verification") or {}
    if v.get("status") == "verified" and v.get("review"):
        return f"reviewed:{(v.get('review_verdict') or '?').upper()}"
    if v.get("status") == "verified" and v.get("self_checked"):
        return "self-checked"
    return _vstatus(t)


def _vmark(t):
    v = t.get("verification") or {}
    if v.get("status") == "verified" and v.get("review"):
        return "◎"  # a review: complete, its verdict recorded
    return "✓self" if v.get("status") == "verified" and v.get("self_checked") else VERIFY_MARK.get(_vstatus(t), "")


BUILTIN_CRITERIA = {"function", "taste", "security", "user"}  # the gate names are always valid criteria


def standing_criteria():
    """Project-wide acceptance criteria (memory kind 'acceptance'): every task is checked against them."""
    try:
        view, _ = M.Memory(squad_dir()).view("project")
    except Exception:  # noqa: BLE001 — memory is optional context here
        return []
    live = [r for r in view.values() if r["kind"] == "acceptance" and not r.get("untrusted")
            and r["effective_status"] not in ("superseded", "stale", "expired")]
    return [r["content"] for r in sorted(live, key=lambda r: r["ts"])]


def _match_criterion(c, known):
    """A reviewer's wording of a listed criterion ("body text contrast AA") counts as that criterion."""
    if c in known or c.lower() in {k.lower() for k in known}:
        return next((k for k in known if k.lower() == c.lower()), c)
    words = lambda x: set(re.findall(r"[a-z0-9]{2,}", x.lower()))
    mine, best, score = words(c), None, 0.0
    for k in known:
        common = len(mine & words(k))
        sc = common / max(1, len(mine))
        if common >= 2 and sc > score:
            best, score = k, sc
    return best if score >= 0.75 else None


def _finish_rechecks(st, t, verifier, out):
    """A re-check review (`--review --from F2,F3`) is done when its reviewer has a verdict on each task."""
    for r in st["tasks"]:
        if not (r.get("review") and r["agent"] == verifier and t["id"] in (r.get("inputs") or [])
                and r["state"] == "RUNNING"):
            continue
        targets = [x for x in st["tasks"] if x["id"] in r["inputs"] and not x.get("review")]
        verdicts = {}
        for x in targets:
            mine = [h for h in (x.get("verification") or {}).get("history", []) if h.get("by") == verifier]
            if not mine:
                break
            verdicts[x["id"]] = mine[-1]["result"]
        else:
            if not verdicts:
                continue
            _move(st, r, "SUCCEEDED")
            result = "fail" if "fail" in verdicts.values() else "pass"
            summary = ", ".join(f"{k} {v}" for k, v in verdicts.items())
            v = r["verification"]
            v["history"].append({"result": result, "by": verifier, "evidence": summary, "review": True, "at": time.time()})
            K.verify_transition(r, "verified")
            v.update(by=verifier, at=time.time(), evidence=summary, review=True, review_verdict=result)
            journal(st, "review_recorded", r["id"], by=verifier, verdict=result, evidence=summary, auto=True)
            out.append(f"{r['id']} finished · review recorded: {result.upper()} ({summary})")


def _verify(st, t, a, out):
    """Record a verdict, then file any separate findings it carries (`--finding … [--finding-for T]`)."""
    _verify_core(st, t, a, out)
    if not t.get("review"):
        _finish_rechecks(st, t, "human" if a.by.strip().lower() in K.HUMAN_VERIFIERS else norm_agent(a.by), out)
    texts = [f for f in (K.clean_reference(f, "finding") for f in getattr(a, "finding", None) or []) if f]
    if not texts:
        return
    by = "human" if a.by.strip().lower() in K.HUMAN_VERIFIERS else norm_agent(a.by)
    target = _find(st, a.finding_for) if getattr(a, "finding_for", None) else None
    for f in texts:
        rec = {"text": f, "by": by, "from_task": t["id"], "at": time.time()}
        if target:
            target.setdefault("findings", []).append(rec)
        else:
            with contextlib.suppress(Exception):
                M.Memory(squad_dir()).add(f, kind="finding", scope="project", by=by, status="proposed",
                                          task=t["id"], source=f"found while checking {t['id']}")
        journal(st, "finding_filed", t["id"], by=by, target=target and target["id"], finding=f)
    where = f"on {target['id']}" if target else "for the Captain (bubs.py memory list --kind finding)"
    out.append(f"{len(texts)} separate finding(s) filed {where}; {t['id']}'s verdict is unaffected")


EVIDENCE_FILE = re.compile(r"(?<![\w/.:-])((?:~|\.{1,2})?/?[\w.@-]+(?:/[\w.@-]+)*\.(?:png|jpe?g|webp|gif|svg|"
                           r"pdf|html?|txt|log|json|csv|md|js|ts|py|xml|mp4|webm))(?![\w/])", re.I)


def _missing_evidence_files(evidence):
    """File paths cited as evidence that don't exist (URLs and plain words are left alone)."""
    if not evidence:
        return []
    text = re.sub(r"\b[a-z][a-z0-9+.-]*://\S+", " ", evidence, flags=re.I)  # drop URLs
    root = _project_root()
    missing = []
    for path in dict.fromkeys(m.group(1) for m in EVIDENCE_FILE.finditer(text)):
        full = os.path.expanduser(path)
        if not os.path.isabs(full):
            full = os.path.join(root, full)
        if not os.path.exists(full):
            missing.append(path)
    return missing


def _verify_core(st, t, a, out):
    """Record an independent PASS/FAIL. A FAIL opens one linked correction task, up to a limit."""
    if bool(a.result_pass) == bool(a.result_fail):
        raise TaskError("say exactly one of --pass or --fail", 2)
    if not a.by:
        raise TaskError("say who verified it: --by <agent> (or --by human)", 2)
    human = a.by.strip().lower() in K.HUMAN_VERIFIERS
    verifier = "human" if human else norm_agent(a.by)
    if t["state"] != "SUCCEEDED":
        raise TaskError(f"{t['id']} is {t['state']}; only finished (SUCCEEDED) work can be verified", 2)
    self_check = None
    own_review = not human and verifier == t["agent"] and t.get("review")
    if not human and verifier == t["agent"] and not own_review:
        if t.get("minor") and a.self_check:
            self_check = K.clean_reference(a.self_check, "self-check")
            if not a.evidence:
                a.evidence = self_check
        else:
            journal(st, "verification_refused", t["id"], by=verifier, reason="self_verification")
            raise TaskError(f"{t['id']} was done by {t['agent']}; it needs a different verifier (independent check)"
                            + (" — or, for a --minor task, --self-check \"<what you measured>\"" if t.get("minor") else "")
                            + (". If this task is itself a review, create it with --review" if
                               verifier in BROWSER_ROLES | {"critic"} else ""), 2)
    try:
        evidence = K.clean_reference(a.evidence)
        reason = K.clean_reference(a.reason, "reason")
        criteria = [c for c in (K.clean_reference(c, "criterion") for c in a.criterion or []) if c]
    except K.InvalidVerification as e:
        raise TaskError(str(e), 2)
    result = "pass" if a.result_pass else "fail"
    missing = _missing_evidence_files(evidence)
    if missing:  # recorded anyway (it may live elsewhere), but nobody should take it on trust
        out.append(f"⚠ evidence file(s) not found from the project root: {', '.join(missing[:5])}")
        journal(st, "verification_evidence_missing", t["id"], files=missing[:20])
    if result == "pass" and not evidence:
        raise TaskError("a PASS needs --evidence (a test run, file, URL or log the check is based on)", 2)
    if result == "fail" and not (reason or criteria):
        raise TaskError("a FAIL needs --reason and/or --criterion naming what failed", 2)
    allowed = list(t["acceptance"]) + standing_criteria()
    if result == "fail" and criteria:
        known = list(dict.fromkeys(allowed + sorted(BUILTIN_CRITERIA)))
        matched, unknown = [], []
        for c in criteria:
            m = _match_criterion(c, known)
            matched.append(m or c)
            if m is None:
                unknown.append(c)
            elif m != c:
                out.append(f"criterion {c!r} recorded as {m!r}")
        criteria = matched
        if unknown:  # recorded as free text: refusing a real finding over wording loses it
            out.append(f"⚠ not one of {t['id']}'s listed criteria, recorded as free text: {unknown}")
            journal(st, "verification_free_text_criteria", t["id"], criteria=unknown)
    if own_review and t["verification"]["status"] == "verified":
        v0 = t["verification"]
        if getattr(a, "finding", None):
            out.append(f"{t['id']} verdict already recorded; filing the finding(s) only")
            return  # _verify files the findings
        if v0.get("review_verdict") == result:  # e.g. a re-check that finished itself: nothing to do
            out.append(f"{t['id']} already finished · review recorded: {result.upper()}")
            return
    if own_review:  # the reviewer's verdict on what it reviewed; fixes are new tasks (--from this one)
        v = t["verification"]
        v["history"].append({"result": result, "by": verifier, "evidence": evidence, "reason": reason,
                             "criteria": criteria, "review": True, "at": time.time()})
        K.verify_transition(t, "verified")
        v.update(by=verifier, at=time.time(), evidence=evidence, reason=reason, review=True, review_verdict=result)
        journal(st, "review_recorded", t["id"], by=verifier, verdict=result, criteria=criteria, evidence=evidence)
        out.append(f"{t['id']} finished · review recorded: {result.upper()}" + (
            f". The Captain rules on the findings, then fixes go in new tasks: task run \"Fix: …\" --agent "
            f"developer --from {t['id']}" if result == "fail" else ""))
        return
    gates = t.get("gates") or []
    gate = (a.gate or "function").strip().lower()
    if gates and gate not in gates:
        raise TaskError(f"{t['id']} has gates {gates}; --gate {gate} isn't one of them", 2)
    if gate == "user" and not human:
        journal(st, "verification_refused", t["id"], by=verifier, reason="user_gate_needs_human", gate=gate)
        raise TaskError(f"only the user can pass or fail {t['id']}'s user gate: record it with --by human, and only "
                        f"after the user has said so themselves", 2)
    if not gates and gate != "function":
        raise TaskError(f"{t['id']} has no '{gate}' gate (add UI work with `task add --ui` to require taste)", 2)
    v = t["verification"]
    attempt = {"result": result, "by": verifier, "evidence": evidence, "reason": reason, "criteria": criteria}
    if gates:
        attempt["gate"] = gate
    last = v["history"][-1] if v["history"] else None
    same = last and {k: last.get(k) for k in attempt} == attempt
    gate_done = gates and result == "pass" and (v["gates"].get(gate) or {}).get("status") == "pass"
    if same and (gate_done or v["status"] in ({"verified"} if result == "pass" else {"rejected", "correction_pending"})):
        journal(st, "verification_duplicate_ignored", t["id"], by=verifier, result=result, gate=gate)
        out.append(f"{t['id']} {v['status']} (already recorded)")
        return
    if v["status"] == "correction_pending" and not human:
        pending = v["corrections"][-1] if v["corrections"] else "?"
        fix = next((x for x in st["tasks"] if x["id"] == pending), None)
        failed_gates = {h.get("gate") for h in v["history"] if h.get("result") == "fail"}
        if result == "fail" and gates and gate not in failed_gates and fix and \
                fix["state"] not in K.TERMINAL | {"SUCCEEDED"}:
            # a different gate failed too: the open correction must fix this as well, in the same round
            cb = fix.setdefault("correction_brief", {})
            cb.setdefault("also_failed", []).append({"by": verifier, "gate": gate if gates else None,
                                                     "criteria": criteria, "reason": reason, "evidence": evidence})
            for c in criteria:
                if c not in fix.setdefault("acceptance", []):
                    fix["acceptance"].append(c)
            v["history"].append({**attempt, "at": time.time(), "merged_into": pending})
            v["gates"][gate] = {"status": "fail", "by": verifier, "at": time.time(), "evidence": evidence or reason}
            journal(st, "verification_failed", t["id"], by=verifier, reason=reason, criteria=criteria,
                    evidence=evidence, gate=gate if gates else None, merged_into=pending)
            out.append(f"{t['id']} {gate if gates else ''} failure added to the open correction {pending}: "
                       f"it now covers this too".replace("  ", " "))
            return
        raise TaskError(f"{t['id']} has a correction in progress ({pending}); verify that task once it's done", 2)
    now = time.time()
    attempt["at"] = now
    if gates:
        if v["status"] == "verified":
            raise TaskError(f"{t['id']} is already verified", 2)
        v["gates"][gate] = {"status": result, "by": verifier, "at": now, "evidence": evidence or reason}
        if result == "pass":
            missing = [g for g in gates if (v["gates"].get(g) or {}).get("status") != "pass"]
            if missing:  # partial: recorded, not yet verified
                v["history"].append(attempt)
                journal(st, "verification_gate_passed", t["id"], by=verifier, gate=gate, evidence=evidence,
                        still_needed=missing)
                out.append(f"{t['id']} {gate} check passed (by {verifier}); still needs: {', '.join(missing)}")
                return
    try:
        K.verify_transition(t, "verified" if result == "pass" else "rejected", human=human)
    except K.InvalidVerification as e:
        journal(st, "verification_refused", t["id"], by=verifier, reason=str(e))
        raise TaskError(str(e), 2)
    v["history"].append(attempt)
    v.update(by=verifier, at=now, evidence=evidence, reason=reason)
    v["self_checked"] = (bool(self_check) or bool(st.get("one_agent"))) and result == "pass"
    if result == "pass":
        journal(st, "verification_passed", t["id"], by=verifier, evidence=evidence, human=human)
        out.append(f"{t['id']} verified by {verifier}")
        root = _find(st, t["correction_of"]) if t.get("correction_of") else None
        if root and root["verification"]["status"] == "correction_pending" and \
                root["verification"]["corrections"][-1:] == [t["id"]]:
            K.verify_transition(root, "verified")
            root["verification"]["history"].append({**attempt, "via": t["id"]})
            root["verification"].update(by=verifier, at=now, evidence=evidence, reason=f"via correction {t['id']}")
            journal(st, "verification_passed", root["id"], by=verifier, evidence=evidence, via=t["id"])
            out.append(f"{root['id']} verified (via correction {t['id']})")
        return

    journal(st, "verification_failed", t["id"], by=verifier, reason=reason, criteria=criteria, evidence=evidence,
            gate=gate if gates else None)
    if gate == "taste":  # remember rejected directions so the next builder briefing shows them
        with contextlib.suppress(Exception):
            M.Memory(squad_dir()).add(f"Rejected look on {t['id']}: " + "; ".join(criteria + ([reason] if reason else [])),
                                      kind="failed_approach", scope="project", by=verifier, task=t["id"],
                                      source=f"taste check by {verifier}")
    root = _find(st, t["correction_of"]) if t.get("correction_of") else t
    open_fix = [c for c in st["tasks"] if c.get("correction_of") == root["id"] and c["id"] != t["id"]
                and (c["state"] not in K.TERMINAL or (c["state"] == "SUCCEEDED" and _vstatus(c) == "unverified"))]
    if open_fix:  # an equivalent correction is already underway: never open a second one
        journal(st, "correction_duplicate_ignored", root["id"], existing=open_fix[0]["id"])
        out.append(f"{t['id']} rejected; correction {open_fix[0]['id']} is already open")
        return
    limit = root.get("max_corrections")
    if limit is None:
        limit = int(load_config().get("max_corrections", 2))
    if root["corrections_count"] >= limit:
        root["escalated"] = True
        if root is not t and root["verification"]["status"] == "correction_pending":
            K.verify_transition(root, "rejected")
        journal(st, "verification_escalated", root["id"], corrections=root["corrections_count"], limit=limit)
        out.append(f"⚠ {root['id']} escalated: {root['corrections_count']} correction(s) failed (limit {limit}). "
                   f"A human must decide: fix it by hand, then bubs.py task verify {root['id']} --by human --pass "
                   f"--evidence …, or cancel the follow-up work.")
        return
    n = root["corrections_count"] + 1
    cid = f"{root['id']}.c{n}"
    agent = norm_agent(a.assign) if a.assign else t["agent"]
    title = f"Fix {root['id']}: " + (criteria[0] if criteria else reason)
    fix = {"id": cid, "title": title[:160], "agent": agent, "status": "todo", "deps": [], "tokens": 0,
           "created": now}
    K.upgrade_task(fix, st["session_id"], now)
    fix.update(parent=root["id"], correction_of=root["id"], corrects=t["id"], idempotency_key=f"correction:{root['id']}:{n}",
               # what failed, plus everything the original still had to meet: a fix mustn't break the rest
               acceptance=list(dict.fromkeys(criteria + list(root["acceptance"]))), input_ref=evidence,
               side_effects=root["side_effects"],
               gates=list(root.get("gates") or []),  # a fix re-passes every gate: no regressions slip through
               max_attempts=t.get("max_attempts", 3),
               correction_brief={"failed_criteria": criteria, "reason": reason, "evidence": evidence,
                                 "verifier": verifier, "rejected_task": t["id"]})
    st["tasks"].append(fix)
    root["corrections_count"] = n
    root["verification"]["corrections"].append(cid)
    K.verify_transition(root, "correction_pending")
    journal(st, "correction_created", cid, correction_of=root["id"], rejected=t["id"], agent=agent,
            attempt=n, limit=limit)
    note = ""
    auto = bool(load_config().get("auto_approve_corrections", True)) and not getattr(a, "no_auto_approve", False)
    if root["side_effects"] and not auto:  # redoing work that touches the outside world: a human first
        _move(st, fix, "READY")
        _move(st, fix, "NEEDS_APPROVAL", reason="correction would repeat side effects")
        note = f" (needs approval first: bubs.py task approve {cid})"
    log(st, f"{cid} [{agent}] {fix['title']}")
    out.append(f"{t['id']} rejected → correction {cid} for {agent} ({n}/{limit}){note}")


def _interrupt_task(st, t, why):
    """A RUNNING task lost its runner (lease expiry, agent shutdown). Never drop it, never blindly re-run it."""
    if t.get("side_effects"):
        # A timeout is not proof that nothing happened: a human must check before any retry.
        t["failure"] = {"category": "interrupted_unknown_outcome",
                        "message": f"{why}; it may already have taken effect"}
        _move(st, t, "NEEDS_APPROVAL", reason="interrupted_unknown_outcome", why=why)
        msg = f"{t['id']} NEEDS_APPROVAL ({why}; may have side effects, check before retrying)"
    elif t["attempts"] < t["max_attempts"]:
        t["failure"] = {"category": "timeout", "message": f"{why} without completion"}
        _move(st, t, "RETRY_WAIT", category="timeout", why=why)
        msg = f"{t['id']} RETRY_WAIT ({why}; attempt {t['attempts']}/{t['max_attempts']})"
    else:
        t["failure"] = {"category": "retry_exhausted", "message": f"{why} on last attempt"}
        _move(st, t, "FAILED", category="retry_exhausted", why=why)
        msg = f"{t['id']} FAILED ({why}, no attempts left)"
    set_agent(st, t["agent"], "error", f"{t['id']}: interrupted")
    return msg


def cmd_recover(a):
    """Find interrupted, expired or overdue work and move it somewhere safe."""
    actions, needs_human = [], []
    with mutate() as st:
        now = time.time()
        for t in st["tasks"]:
            if t["state"] in K.TERMINAL or t["state"] == "NEEDS_APPROVAL":
                if t["state"] == "NEEDS_APPROVAL":
                    needs_human.append(t)
                continue
            if t.get("deadline") and now > t["deadline"]:
                t["failure"] = {"category": "deadline_exceeded", "message": "deadline passed"}
                _move(st, t, "FAILED", category="deadline_exceeded")
                actions.append(f"{t['id']} FAILED (deadline passed)")
            elif t["state"] == "RUNNING" and t.get("lease_expires_at") and now > t["lease_expires_at"]:
                actions.append(_interrupt_task(st, t, "lease expired"))
                if t["state"] == "NEEDS_APPROVAL":
                    needs_human.append(t)
        _expire_leases(st, now)
        lim = AG.limits(agent_config())
        mem = None
        for sess in list(AG.sessions(st)):
            if sess["state"] == "IDLE" and sess.get("idle_since") and now - sess["idle_since"] > lim["agent_idle_timeout"]:
                mem = mem or M.Memory(squad_dir())
                actions += AG.shutdown(st, sess, mem, journal, _interrupt_task, why="idle timeout")
                actions.append(f"agent {sess['id']} DORMANT (idle > {lim['agent_idle_timeout']}s; checkpointed)")
            elif sess["state"] == "RUNNING" and sess.get("running_since") and \
                    now - sess["running_since"] > lim["agent_max_runtime"]:
                actions += AG.fail(st, sess, journal, _interrupt_task, reason="max runtime exceeded")
                actions.append(f"agent {sess['id']} FAILED (running > {lim['agent_max_runtime']}s)")
        for t in st["tasks"]:
            if t["state"] == "NEEDS_APPROVAL" and t not in needs_human:
                needs_human.append(t)
        journal(st, "recovery_performed", actions=actions, needs_human=[t["id"] for t in needs_human])
    for line in actions or ["nothing to recover"]:
        print(line)
    for t in needs_human:
        print(f"⚠ {t['id']} needs you: {(t.get('failure') or {}).get('message', 'awaiting a decision')} "
              f"→ bubs.py task reconcile {t['id']} --outcome done|not-done|failed")


def _agent_line(sess):
    task = sess.get("task") or "-"
    return f"{sess['id']:20} {sess['state']:14} {task:10} {sess.get('mode', 'logical'):8} {sess['role']}"


def cmd_agent(a):
    ros = roster()
    if a.action == "select":
        needs = [c for c in (a.capability or "").split(",") if c.strip()]
        team = active_roster()
        chosen, missing = AG.select(ros, needs, prefer=set(team))
        if not needs:
            print("no capabilities needed: solo, no agents")
        for rid in chosen:
            caps = ", ".join(AG.capabilities(ros[rid]))
            print(f"{ros[rid].get('emoji', '🤖')} {rid:16} {caps}")
        if missing:
            print(f"⚠ no role offers: {', '.join(missing)} (add one: bubs.py roles add …)", file=sys.stderr)
        return
    if a.action in ("list", "show"):
        st = load()
        if a.action == "list":
            rows = [s for s in AG.sessions(st) if a.all or s["state"] != "DORMANT"]
            print("\n".join(_agent_line(s) for s in rows) or "no agent sessions")
            return
        try:
            sess = AG.find(st, a.id)
        except AG.AgentError as e:
            print(f"bubs: {e}", file=sys.stderr)
            sys.exit(e.code)
        evs = [e for e in K.read_journal(squad_dir()) if (e.get("data") or {}).get("session") == sess["id"]]
        print(json.dumps({"session": sess, "events": evs[-30:]}, indent=1))
        return
    out, err = [], None
    mode = "actual" if a.actual else "logical"
    try:
        with mutate() as st:
            try:
                if a.action == "report":
                    _agent_report(st, a, out)
                elif a.action == "spawn":
                    if not a.role:
                        raise AG.AgentError("usage: bubs.py agent spawn --role <role> [--task T1]", 2)
                    sess, how = AG.spawn(st, norm_agent(a.role), a.task, ros, agent_config(), journal, counts=team_counts(),
                                         mode=mode, host_ref=a.actual)
                    out.append(f"{sess['id']} {how} ({sess['state']}, {mode})")
                else:
                    sess = AG.find(st, a.id)
                    if a.action == "run":
                        if not sess.get("task"):
                            raise AG.AgentError(f"{sess['id']} has no task; spawn it with --task", 2)
                        AG.move(st, sess, "RUNNING", journal, mode)
                        set_agent(st, sess["role"], "working", f"{sess['task']}")
                    elif a.action == "block":
                        AG.move(st, sess, "BLOCKED", journal, mode, reason=K.clean_reference(a.reason, "reason"))
                    elif a.action == "idle" and sess["state"] == "IDLE":
                        out.append(f"{sess['id']} is already idle")  # finishing its task already freed it
                    elif a.action == "idle":
                        task = next((t for t in st["tasks"] if t["id"] == sess.get("task")), None)
                        if task and task["state"] == "RUNNING":
                            raise AG.AgentError(f"{sess['id']} is still on {task['id']} (RUNNING): finish or fail the "
                                                f"task first, or shut the agent down to hand it back", 3)
                        msg = AG.release(st, sess, journal, _interrupt_task, "agent went idle")
                        AG.move(st, sess, "IDLE", journal, mode)
                        set_agent(st, sess["role"], "idle", "")
                        out += [msg] if msg else []
                    elif a.action == "checkpoint":
                        if not (a.note or a.next):
                            raise AG.AgentError("checkpoint needs --note and/or --next", 2)
                        ids = AG.checkpoint(st, sess, M.Memory(squad_dir()), journal,
                                            a.note, a.next, mode)
                        out.append(f"{sess['id']} checkpointed → {', '.join(ids)}")
                    elif a.action == "shutdown":
                        _release_browsers(st, sess["id"])
                        out += AG.shutdown(st, sess, M.Memory(squad_dir()), journal, _interrupt_task,
                                           why=K.clean_reference(a.reason, "reason") or "requested", mode=mode)
                        set_agent(st, sess["role"], "idle", "")
                        note = "" if mode == "actual" else " (record only: Bubs doesn't control the host session)"
                        out.append(f"{sess['id']} DORMANT{note}")
                    elif a.action == "fail":
                        _release_browsers(st, sess["id"])
                        out += AG.fail(st, sess, journal, _interrupt_task,
                                       K.clean_reference(a.reason, "reason") or "failed", mode)
                        set_agent(st, sess["role"], "error", sess.get("last_task") or "")
                        out.append(f"{sess['id']} FAILED")
                    if a.action in ("run", "block", "idle"):
                        out.append(f"{sess['id']} {sess['state']}")
            except (AG.AgentError, TaskError, M.MemoryError_, K.InvalidVerification) as e:
                err = e
    except K.LockTimeout as e:
        sys.exit(f"bubs: {e}")
    if out:
        print("\n".join(o for o in out if o))
    if err:
        print(f"bubs: {err}", file=sys.stderr)
        sys.exit(getattr(err, "code", 2))


def context_topics(st, mem):
    """A6: versions of what agents' work depends on. Memory topics are counts; the task graph is a hash."""
    import hashlib
    v = mem.versions()
    graph = sorted((t["id"], t["agent"], tuple(t.get("deps", [])), t["state"] in K.TERMINAL) for t in st["tasks"])
    return {"requirements": v["requirements"], "architecture": v["architecture"],
            "project": v["scopes"].get("project", 0),
            "task_graph": hashlib.sha256(repr(graph).encode()).hexdigest()[:10]}


def cmd_brief(a):
    """Startup briefing for the agent that will work on a task. Records which context versions it used."""
    try:
        mem = M.Memory(squad_dir())
        with mutate() as st:
            if not any(t["id"] == a.task for t in st["tasks"]):
                raise AG.AgentError(f"no task {a.task}", 1)
            sess = None
            if a.session:
                sess = AG.find(st, a.session)
            else:  # the agent on it now, else the one that last worked on it (its memory comes back)
                cands = [x for x in AG.sessions(st) if x.get("task") == a.task and x["state"] in K.AGENT_ACTIVE] or \
                        [x for x in AG.sessions(st) if x.get("last_task") == a.task]
                sess = cands[-1] if cands else None
            view, _ = mem.view()
            _warn_folder_memory(mem)
            budget = a.budget or int(load_config().get("briefing_budget", 1500))
            b = BR.build(st, a.task, roster(), view, mem.identity, session=sess, budget=budget,
                         global_taste=M.global_taste(exclude_project=mem.project_id),
                         latest_instruction=K.clean_reference(a.instruction, "instruction"),
                         topics=context_topics(st, mem), previous=(sess or {}).get("last_briefing"))
            if sess:
                sess["last_briefing"] = {"ts": time.time(), "task": a.task, "versions": b["context_versions"],
                                         "tokens_estimated": b["tokens_estimated"]}
            journal(st, "briefing_generated", a.task, session=b["session"], tokens_estimated=b["tokens_estimated"],
                    budget=budget, dropped=b["dropped"], versions=b["context_versions"]["memory"])
    except (AG.AgentError, M.MemoryError_, K.InvalidVerification) as e:
        print(f"bubs: {e}", file=sys.stderr)
        sys.exit(getattr(e, "code", 2))
    except K.LockTimeout as e:
        sys.exit(f"bubs: {e}")
    if a.json:
        print(json.dumps({k: v for k, v in b.items() if k != "text"}, indent=1))
        return
    print(b["text"])
    note = f"~{b['tokens_estimated']} tokens (estimate) of {budget}"
    if b["over_budget"]:
        note += "; over budget: only protected items remain (task, criteria, user decisions, next action)"
    print(f"\n({note})", file=sys.stderr)


def _fault(point):
    """Test hook: BUBS_FAULT=<point> makes the process die at that point, like a crash."""
    if os.environ.get("BUBS_FAULT") == point:
        os._exit(9)


def cmd_event(a):
    etype = (a.type or "").strip()
    if not EV.emittable(etype):
        print(f"bubs: unknown event type {etype!r}. Known: "
              f"{', '.join(t for t in EV.REGISTRY if t.isupper())}, or CUSTOM_<NAME>", file=sys.stderr)
        sys.exit(2)
    try:
        with mutate() as st:
            if a.task and not any(t["id"] == a.task for t in st["tasks"]):
                raise EV.EventError(f"no task {a.task}", 1)
            ev = journal(st, etype, a.task, summary=K.clean_reference(a.summary, "summary"), session=a.session)
    except EV.EventError as e:
        print(f"bubs: {e}", file=sys.stderr)
        sys.exit(e.code)
    pr, wakes = EV.policy(etype)
    print(f"{ev['event_id'][:12]} {etype} ({pr}{', wakes the Captain on dispatch' if wakes else ', recorded only'})")


def _dispatch_once(waker, cfg):
    threshold = cfg.get("wake_threshold", "normal")
    with mutate() as st:
        wr, seen, batched = EV.collect(st, squad_dir(), threshold, journal)
        deliverable = wr and wr["status"] in ("queued", "failed") and wr["attempts"] < EV.MAX_DELIVERY_ATTEMPTS
        if deliverable and waker == "claude-headless" and not EV.headless_rate_ok(st, cfg, time.time()):
            journal(st, "wake_rate_limited", wake=wr["id"], limit=cfg.get("headless_max_wakes_per_hour"))
            return (f"{wr['id']} waiting: headless wake limit reached "
                    f"({cfg.get('headless_max_wakes_per_hour')}/hour); it will go out on a later dispatch")
        snapshot = captain = None
        if deliverable:
            wr["attempts"] += 1
            wr["waker"] = waker
            snapshot = json.loads(json.dumps(wr))
            captain = dict(st["captain"])
    if not snapshot:
        return f"nothing to wake the Captain for ({seen} new event(s) read)"
    _fault("dispatch_before_deliver")
    try:
        status, result, extra = EV.deliver(squad_dir(), snapshot, waker, cfg, captain, os.path.abspath(__file__))
    except Exception as e:  # noqa: BLE001 — a failed delivery is recorded and retried, never lost
        status, result, extra = "failed", f"{e.__class__.__name__}: {K.redact(str(e))}", {}
    _fault("dispatch_after_deliver")
    with mutate() as st:
        wr = next(w for w in st["wake_requests"] if w["id"] == snapshot["id"])
        if wr["status"] != "acked":  # the Captain may already have acknowledged it during the run
            wr["status"], wr["result"] = status, result
        if status == "delivered":
            wr["delivered_at"] = time.time()
        if extra.get("host_session"):
            st["captain"]["host_session"] = extra["host_session"]
        journal(st, f"wake_{status}", wake=wr["id"], waker=waker, attempt=wr["attempts"], result=result,
                tokens=extra.get("tokens"), tokens_source=extra.get("tokens_source"), cost_usd=extra.get("cost_usd"))
        final = wr["status"]
    return (f"{snapshot['id']} {final} ({len(snapshot['events'])} event(s), priority {snapshot['priority']}"
            f"{', +' + str(batched) + ' new' if batched else ''}): {result}")


def cmd_dispatch(a):
    cfg = load_config()
    waker = a.waker or cfg.get("waker", "none")
    if waker not in EV.WAKERS or cfg.get("wake_threshold", "normal") not in EV.PRIORITIES:
        sys.exit(f"bubs: waker must be one of {EV.WAKERS} and wake_threshold one of {EV.PRIORITIES}")
    runs = 0
    while True:
        print(_dispatch_once(waker, cfg), flush=True)
        runs += 1
        if a.watch is None or (a.max_runs and runs >= a.max_runs):
            return
        time.sleep(max(1.0, a.watch))


def _wake_line(w):
    when = time.strftime("%H:%M:%S", time.localtime(w["created"]))
    return f"{w['id']}  {w['status']:9} {w['priority']:8} {len(w['events']):3} event(s)  {when}"


def cmd_wake(a):
    if a.action in ("list", "show"):
        st = load()
        reqs = st.get("wake_requests", [])
        if a.action == "list":
            rows = [w for w in reqs if a.all or w["status"] != "acked"]
            print("\n".join(_wake_line(w) for w in rows) or "no wake requests")
            return
        w = next((w for w in reqs if w["id"] == a.id), None)
        if not w:
            print(f"bubs: no wake request {a.id}", file=sys.stderr)
            sys.exit(1)
        print(json.dumps(w, indent=1))
        return
    with mutate() as st:  # ack
        w = next((w for w in st["wake_requests"] if w["id"] == a.id), None)
        if not w:
            print(f"bubs: no wake request {a.id}", file=sys.stderr)
            sys.exit(1)
        if w["status"] == "acked":
            print(f"{w['id']} already acked")
            return
        w["status"], w["acked_at"] = "acked", time.time()
        journal(st, "wake_acked", wake=w["id"], note=K.clean_reference(a.note, "note"))
    print(f"{a.id} acked")


def cmd_captain(a):
    out = []
    with mutate() as st:
        cap = st["captain"]
        try:
            if a.action == "status":
                pending = [w for w in st["wake_requests"] if w["status"] != "acked"]
                out.append(f"captain {cap['state']}" + (f" (wake {cap['wake']})" if cap.get("wake") else "")
                           + f"; {len(pending)} unacknowledged wake request(s)")
            elif a.action == "wake":
                pending = [w for w in st["wake_requests"] if w["status"] != "acked"]
                wr = next((w for w in pending if w["id"] == a.request), None) if a.request else \
                    (max(pending, key=lambda w: (EV.RANK[w["priority"]], -w["created"])) if pending else None)
                if a.request and not wr:
                    raise EV.EventError(f"no unacknowledged wake request {a.request}", 1)
                for nxt in ("WAKING", "INITIALIZING", "REVIEWING"):
                    old = K.captain_transition(cap, nxt)
                    journal(st, "captain_state_changed", **{"from": old, "to": nxt, "wake": wr and wr["id"]})
                cap["wake"] = wr["id"] if wr else None
                out.append(f"captain REVIEWING" + (f" {wr['id']} ({wr['priority']})" if wr else " (no pending events)"))
                for item in (wr or {}).get("summary", []):
                    out.append(f"  - {item['type']}" + (f" {item['task']}" if item.get("task") else "")
                               + (f": {item['note']}" if item.get("note") else ""))
                if wr:
                    out.append(f"When done: bubs.py captain sleep --ack --note \"<what you decided>\"")
            elif a.action in ("decide", "dispatch"):
                nxt = "DECIDING" if a.action == "decide" else "DISPATCHING"
                old = K.captain_transition(cap, nxt)
                journal(st, "captain_state_changed", **{"from": old, "to": nxt})
                out.append(f"captain {nxt}")
            elif a.action == "sleep":
                old = K.captain_transition(cap, "CHECKPOINTING")
                journal(st, "captain_state_changed", **{"from": old, "to": "CHECKPOINTING"})
                if a.note:
                    rec = M.Memory(squad_dir()).add(a.note, kind="status", scope="captain", by="manager",
                                                    status="unverified")
                    cap["last_checkpoint"] = {"ts": time.time(), "record": rec["id"]}
                if a.ack and cap.get("wake"):
                    w = next((w for w in st["wake_requests"] if w["id"] == cap["wake"]), None)
                    if w and w["status"] != "acked":
                        w["status"], w["acked_at"] = "acked", time.time()
                        journal(st, "wake_acked", wake=w["id"])
                        out.append(f"{w['id']} acked")
                K.captain_transition(cap, "SLEEPING")
                journal(st, "captain_state_changed", **{"from": "CHECKPOINTING", "to": "SLEEPING"})
                cap["wake"] = None
                out.append("captain SLEEPING")
            elif a.action == "fail":
                old = K.captain_transition(cap, "FAILED")
                journal(st, "captain_state_changed", **{"from": old, "to": "FAILED",
                                                        "reason": K.clean_reference(a.reason, "reason")})
                out.append("captain FAILED (its wake request stays unacknowledged and will be offered again)")
                cap["wake"] = None
        except K.InvalidTransition as e:
            journal(st, "captain_transition_rejected", requested=a.action, current=cap["state"])
            print(f"bubs: {e}", file=sys.stderr)
            sys.exit(2)
        except (EV.EventError, M.MemoryError_) as e:
            print(f"bubs: {e}", file=sys.stderr)
            sys.exit(getattr(e, "code", 2))
    print("\n".join(out))


def _agent_report(st, a, out):
    """Structured completion report from a specialist. Completes or fails the task; never verifies it."""
    if not a.task or a.status not in ("done", "failed"):
        raise AG.AgentError("usage: bubs.py agent report --task T1 --status done|failed --summary \"…\" "
                            "[--evidence REF] [--files a,b] [--tests \"…\"] [--session S]", 2)
    t = _find(st, a.task)
    summary = K.clean_reference(a.summary, "summary")
    if not summary:
        raise AG.AgentError("a report needs --summary", 2)
    sess = AG.find(st, a.id) if a.id else None
    by = sess["role"] if sess else t["agent"]
    report = {"status": a.status, "summary": summary, "evidence": K.clean_reference(a.evidence),
              "files": [f.strip() for f in (a.files or "").split(",") if f.strip()],
              "tests": K.clean_reference(a.tests, "tests"), "by": by, "session": sess and sess["id"],
              "at": time.time()}
    t.setdefault("reports", []).append(report)
    mem = M.Memory(squad_dir())
    scope = sess["memory_scope"] if sess else "project"
    for f in report["files"][:20]:
        mem.add(f, kind="file", scope=scope, by=by, status="unverified", task=t["id"], source="agent report")
    if report["tests"]:
        mem.add(report["tests"], kind="test_result", scope=scope, by=by, status="unverified", task=t["id"],
                source="agent report")
    import argparse as _ap
    if a.status == "done":
        _task_action(_ap.Namespace(action="done", title=t["id"], tokens=0, measured=False, force=False), st, out)
        etype = "AGENT_TASK_COMPLETED"
    else:
        _task_action(_ap.Namespace(action="fail", title=t["id"], tokens=0, measured=False, retry=a.retry,
                                   category="agent_error", reason=summary), st, out)
        etype = "AGENT_TASK_FAILED"
    journal(st, etype, t["id"], summary=summary, evidence=report["evidence"], session=report["session"], by=by)
    if sess and sess["state"] in ("RUNNING", "BLOCKED", "READY"):
        AG.release(st, sess, journal, _interrupt_task, "report filed")
        AG.move(st, sess, "IDLE", journal, sess.get("mode", "logical"))
    out.append(f"{etype} for {t['id']} (verification: {t['verification']['status']}; the Captain decides next)")


# ---------------------------------------------------------------- findings, checks, browsers (1.3)
DISPOSITIONS = ("not-a-bug", "wont-fix", "duplicate", "fixed", "by-design")
BROWSER_ROLES = {"qa-tester", "design-critic", "discovery-researcher"}


def cmd_finding(a):
    """The Captain rules on a reviewer's finding; later reviewers see the ruling and don't re-report it."""
    try:
        if a.disposition not in DISPOSITIONS:
            raise M.MemoryError_(f"--disposition must be one of {', '.join(DISPOSITIONS)}")
        if not a.reason:
            raise M.MemoryError_("say why: --reason \"…\" (e.g. 'WCAG 2.5.8 exempts inline links')")
        text = f"{a.finding} → {a.disposition}: {a.reason}"
        rec = M.Memory(squad_dir()).add(text, kind="ruling", scope="project", by=a.by or "manager",
                                        status="confirmed", task=a.task, source="finding ruling")
        print(f"{rec['id']} ruled {a.disposition}; reviewers will see it in their briefings")
    except M.MemoryError_ as e:
        print(f"bubs: {e}", file=sys.stderr)
        sys.exit(2)


def _project_root():
    return os.path.dirname(os.path.abspath(squad_dir()))


def cmd_check(a):
    """Saved, repeatable checks: the same check, run the same way, by builder and reviewer alike."""
    import shlex
    if a.action == "list":
        checks = load().get("checks") or {}
        for name, c in sorted(checks.items()):
            last = c.get("last") or {}
            mark = {"pass": "✓", "fail": "✗"}.get(last.get("result"), "·")
            if not _is_approved("check", *_check_parts(name, c["argv"])):
                mark = "⚠"
            print(f"{mark} {name:16} {' '.join(c['argv'])}" + (f"   ({c['desc']})" if c.get("desc") else ""))
        if any(not _is_approved("check", *_check_parts(n, c["argv"])) for n, c in checks.items()):
            print("⚠ = not saved or approved on this computer; it won't run until the user approves it "
                  "(bubs.py check trust <name>)")
        if not checks:
            print("no saved checks (bubs.py check add <name> --cmd \"…\")")
        return
    if a.action in ("add", "remove"):
        if not a.name or not re.match(r"^[a-z0-9][a-z0-9_.-]{0,40}$", a.name):
            sys.exit("bubs: check name: lowercase letters, digits, '.', '_' or '-'")
        with mutate() as st:
            checks = st.setdefault("checks", {})
            if a.action == "remove":
                checks.pop(a.name, None)
                journal(st, "check_removed", name=a.name)
                print(f"check {a.name} removed")
                return
            if not a.cmd:
                sys.exit('bubs: give the command: --cmd "npx playwright test tests/zoom.spec.ts"')
            argv = shlex.split(a.cmd)
            checks[a.name] = {"argv": argv, "desc": K.clean_reference(a.desc, "description"),
                              "added_by": a.by or "human", "ts": time.time(), "last": None}
            journal(st, "check_added", name=a.name, argv=argv, by=a.by or "human")
        _approve("check", *_check_parts(a.name, argv))  # saved here, so it's approved here
        print(f"check {a.name} saved: {' '.join(argv)}")
        return
    if a.action == "trust":
        checks = load().get("checks") or {}
        names = sorted(checks) if a.all else [a.name] if a.name else []
        if not names:
            sys.exit("bubs: check trust <name> (or --all)")
        for n in names:
            if n not in checks:
                sys.exit(f"bubs: no saved check {n} (see bubs.py check list)")
            _approve("check", *_check_parts(n, checks[n]["argv"]))
            print(f"check {n} approved on this computer: {' '.join(checks[n]['argv'])}")
        return
    # run
    checks = load().get("checks") or {}
    names = sorted(checks) if a.all or not a.name else [a.name]
    missing = [n for n in names if n not in checks]
    if missing:
        sys.exit(f"bubs: no saved check {', '.join(missing)} (see bubs.py check list)")
    timeout = float(load_config().get("check_timeout", 300))
    results, failed = {}, []
    unapproved = [n for n in names if not _is_approved("check", *_check_parts(n, checks[n]["argv"]))]
    if unapproved:  # never run a command that arrived with the project folder
        for n in unapproved:
            print(f"✗ {n}: not run. This check wasn't saved or approved on this computer: "
                  f"{' '.join(checks[n]['argv'])}")
        sys.exit("bubs: show the command(s) above to the user. Only with their yes: bubs.py check trust "
                 + (unapproved[0] if len(unapproved) == 1 else "--all") + ", then run the checks again")
    for n in names:
        t0 = time.time()
        try:  # an argv list, no shell: what was saved is exactly what runs
            argv = checks[n]["argv"]
            if argv and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", argv[0]):  # "VAR=x cmd": no shell, so via env
                argv = ["env"] + argv
            r = subprocess.run(argv, cwd=_project_root(), capture_output=True, text=True, timeout=timeout)
            ok, tail = r.returncode == 0, (r.stdout + r.stderr).strip()[-400:] or f"exit {r.returncode}"
        except FileNotFoundError:
            ok, tail = False, f"command not found: {checks[n]['argv'][0]}"
        except subprocess.TimeoutExpired:
            ok, tail = False, f"timed out after {timeout:g}s"
        results[n] = {"result": "pass" if ok else "fail", "at": time.time(), "secs": round(time.time() - t0, 1),
                      "output": K.redact(tail)}
        shown = results[n]["output"][-300:] if not ok else " | ".join(results[n]["output"].splitlines()[-3:])[-200:]
        print(f"{'✓' if ok else '✗'} {n} ({results[n]['secs']}s)" + (f": {shown}" if shown and shown != "exit 0" else ""))
        if not ok:
            failed.append(n)
    with mutate() as st:
        for n, res in results.items():
            if n in st.get("checks", {}):
                st["checks"][n]["last"] = res
        journal(st, "checks_run", task_id=a.task, passed=[n for n in results if n not in failed], failed=failed)
    if failed:
        sys.exit(1)


def _expire_leases(st, now=None):
    now = now or time.time()
    leases = st.setdefault("browsers", {})
    for name in [n for n, l in leases.items() if l.get("expires") and now > l["expires"]]:
        journal(st, "browser_lease_expired", name=name, holder=leases[name].get("holder"))
        del leases[name]
    return leases


def _claim_browser(st, holder, name=None):
    cfg = load_config()
    leases = _expire_leases(st)
    mine = next((n for n, l in leases.items() if l.get("holder") == holder), None)
    if mine and (name is None or name == mine):
        leases[mine]["expires"] = time.time() + float(cfg.get("browser_lease_ttl", 3600))
        return mine
    pool = list(cfg.get("browser_pool") or [])
    if name:
        if name in leases and leases[name]["holder"] != holder:
            raise AG.AgentError(f"{name} is in use by {leases[name]['holder']} until "
                                f"{time.strftime('%H:%M', time.localtime(leases[name]['expires']))}", 3)
        choice = name
    else:
        choice = next((n for n in pool if n not in leases), None)
        if not choice:
            raise AG.AgentError(f"all browsers are in use ({', '.join(pool) or 'empty pool'}); wait, or add one to "
                                f"browser_pool", 3)
    profile = os.path.join(squad_dir(), "browsers", choice)
    with contextlib.suppress(OSError):
        os.makedirs(profile, exist_ok=True)
    leases[choice] = {"holder": holder, "since": time.time(), "profile": profile,
                      "expires": time.time() + float(cfg.get("browser_lease_ttl", 3600))}
    journal(st, "browser_claimed", name=choice, holder=holder)
    return choice


def _release_browsers(st, holder):
    leases = st.setdefault("browsers", {})
    for name in [n for n, l in leases.items() if l.get("holder") == holder]:
        del leases[name]
        journal(st, "browser_released", name=name, holder=holder)


def cmd_browser(a):
    if a.action == "list":
        st = load()
        leases = st.get("browsers") or {}
        now = time.time()
        for n in list(load_config().get("browser_pool") or []) + [n for n in leases if n not in load_config().get("browser_pool", [])]:
            l = leases.get(n)
            live = l and (not l.get("expires") or l["expires"] > now)
            print(f"{n:12} " + (f"in use by {l['holder']} until {time.strftime('%H:%M', time.localtime(l['expires']))}"
                                if live else "free"))
        return
    with mutate() as st:
        try:
            if a.action == "claim":
                if not a.agent:
                    raise AG.AgentError("say who: --agent <session id, e.g. qa-tester-1>", 2)
                name = _claim_browser(st, a.agent, a.name)
                print(f"{name} → {a.agent} (profile folder: .bubs/browsers/{name})")
            else:
                if not (a.name or a.agent):
                    raise AG.AgentError("release what: a browser name or --agent <session>", 2)
                if a.name:
                    l = st.setdefault("browsers", {}).pop(a.name, None)
                    if l:
                        journal(st, "browser_released", name=a.name, holder=l.get("holder"))
                else:
                    _release_browsers(st, a.agent)
                print("released")
        except AG.AgentError as e:
            print(f"bubs: {e}", file=sys.stderr)
            sys.exit(e.code)


def cmd_cost(a):
    """Real subagent token use per task and per agent (provider-reported only; the main session isn't visible)."""
    st = load()
    rows = []
    for t in st["tasks"]:
        c = t.get("cost") or {}
        if c.get("tokens_measured") or c.get("unmeasured_runs") or c.get("tokens_estimated"):
            rows.append((t["id"], t["agent"], c.get("tokens_measured", 0), c.get("unmeasured_runs", 0),
                         c.get("tokens_estimated", 0), t["title"]))
    if a.json:
        unlinked = sum(v.get("tokens_measured", 0) for v in st["agents"].values()) - sum(r[2] for r in rows)
        print(json.dumps({"tasks": [dict(zip(("id", "agent", "measured", "unmeasured_runs", "estimated", "title"), r))
                                    for r in rows], "unlinked": max(0, unlinked),
                          "agents": {k: {"measured": v.get("tokens_measured", 0),
                                         "unmeasured_runs": v.get("unmeasured_runs", 0)}
                                     for k, v in st["agents"].items()
                                     if v.get("tokens_measured") or v.get("unmeasured_runs")}}, indent=1))
        return
    total = sum(r[2] for r in rows)
    unlinked = sum(v.get("tokens_measured", 0) for v in st["agents"].values()) - total
    print(f"{'task':8} {'agent':16} {'tokens':>9}  title")
    for tid, agent, meas, unm, est, title in rows:
        extra = (f" +{unm} unmeasured run(s)" if unm else "") + (f" (+{fmt_k(est)} estimated)" if est else "")
        print(f"{tid:8} {agent:16} {fmt_k(meas):>9}  {title[:50]}{extra}")
    if unlinked > 0:
        print(f"{'-':8} {'(no task)':16} {fmt_k(unlinked):>9}  subagent runs that couldn't be matched to a task")
        total += unlinked
    print(f"{'total':25} {fmt_k(total):>9}  (subagents only, provider-reported; your main session isn't included)")


def _probe_summary(d):
    """A compact, agent-ready account of a probe: what failed, with selectors and numbers."""
    lines = []
    for w in d.get("widths", []):
        bits = [f"status {w.get('status')}"]
        if w.get("scrollWidth", 0) > w["width"]:
            widest = (w.get("overflow") or [{}])[0]
            bits.append(f"OVERFLOW scrollWidth {w['scrollWidth']} (widest {widest.get('sel', '?')} to {widest.get('right', '?')}px)")
        else:
            bits.append("no overflow")
        if w.get("contrastFailures"):
            worst = "; ".join(f"{c['sel']} {c['ratio']}:1 (needs {c['need']})" for c in w["contrast"][:4])
            bits.append(f"{w['contrastFailures']} text(s) below AA, from pixels: {worst}")
        else:
            bits.append(f"contrast AA ok ({w.get('textsChecked', 0)} texts, from pixels)")
        if w.get("touch"):
            small = w.get("smallTargets") or []
            bits.append(f"{len(small)} tap target(s) under 24px: " + ", ".join(f"{t['sel']} {t['w']}x{t['h']}" for t in small[:3])
                        if small else "tap targets ok (2.5.8, touch emulated)")
            spaced = w.get("smallButSpaced") or []
            if isinstance(spaced, list) and spaced:
                bits.append(f"{len(spaced)} under 24px but exempt (2.5.8 {'/'.join(sorted({x['why'] for x in spaced}))}): "
                            + ", ".join(f"{x['sel']} {x['w']}x{x['h']}" for x in spaced[:5]))
        for key, label in (("unlabelled", "unlabelled field(s)"), ("noAlt", "image(s) without alt"),
                           ("consoleErrors", "console error(s)"), ("failedRequests", "failed request(s)")):
            if w.get(key):
                bits.append(f"{len(w[key])} {label}: {', '.join(w[key][:2])}")
        lines.append(f"{w['width']}px{' touch' if w.get('touch') else ''}: " + "; ".join(bits))
    return lines


def _url_up(url):
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:  # noqa: S310 (a local dev server the user named)
            return resp.status < 500
    except Exception:  # noqa: BLE001
        return False


def _start_server(command, url, wait):
    """Start the dev server for a probe (argv, no shell), and wait until the URL answers."""
    import shlex
    if _url_up(url):
        print(f"(the server at {url} is already up; --serve not started)")
        return None
    try:
        proc = subprocess.Popen(shlex.split(command), cwd=_project_root(), stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=(os.name != "nt"))
    except FileNotFoundError:
        sys.exit(f"bubs: --serve: command not found: {shlex.split(command)[0]}")
    deadline = time.time() + wait
    while time.time() < deadline:
        if proc.poll() is not None:
            sys.exit(f"bubs: --serve exited (code {proc.returncode}) before {url} answered")
        if _url_up(url):
            return proc
        time.sleep(0.3)
    _stop_server(proc)
    sys.exit(f"bubs: --serve: {url} didn't answer within {wait:g}s")


def _stop_server(proc):
    if not proc or proc.poll() is not None:
        return
    try:
        if os.name != "nt":
            os.killpg(proc.pid, 15)  # the whole group: dev servers start children
        else:
            proc.terminate()
        proc.wait(timeout=10)
    except Exception:  # noqa: BLE001
        with contextlib.suppress(Exception):
            proc.kill()


def cmd_probe(a):
    """Measure a page once (overflow, contrast from pixels, tap targets, labels, errors, screenshots) and
    keep the result, so every reviewer's briefing starts from the same numbers."""
    import shlex
    url = a.url
    if not re.match(r"^https?://", url or ""):
        sys.exit("bubs: probe needs an http(s) URL, e.g. http://localhost:3000/")
    widths = ",".join(str(int(w)) for w in re.findall(r"\d+", a.widths or "375,1440")) or "375,1440"
    slug = re.sub(r"[^a-z0-9]+", "-", url.lower().split("://", 1)[1]).strip("-")[:60] or "page"
    out = a.out or os.path.join(squad_dir(), "probes", slug)
    cmd = os.environ.get("BUBS_PROBE_CMD")  # tests and custom probes; the default needs Node + Playwright
    argv = shlex.split(cmd) if cmd else ["node", os.path.join(HERE, "probe.js")]
    argv += [url, out, widths]
    server = _start_server(a.serve, url, a.wait) if a.serve else None
    try:
        r = subprocess.run(argv, cwd=_project_root(), capture_output=True, text=True,
                           timeout=float(load_config().get("check_timeout", 300)))
    except FileNotFoundError:
        sys.exit("bubs: probe needs Node.js (and Playwright: npm i -D playwright). Without them, reviewers "
                 "measure by hand.")
    except subprocess.TimeoutExpired:
        sys.exit("bubs: probe timed out")
    finally:
        _stop_server(server)
    try:
        d = json.loads((r.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        sys.exit(f"bubs: probe gave no result (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    if d.get("error"):
        sys.exit(f"bubs: probe: {d.get('message') or d['error']}")
    lines = _probe_summary(d)
    shots = [p for w in d.get("widths", []) for p in [(w.get("screenshots") or {}).get("fold")] if p]
    with mutate() as st:
        st.setdefault("probes", {})[url] = {"at": time.time(), "summary": lines, "screenshots": shots,
                                            "full": [p for w in d.get("widths", []) for p in
                                                     [(w.get("screenshots") or {}).get("full")] if p],
                                            "task": a.task}
        journal(st, "page_probed", a.task, url=url, widths=widths,
                problems=sum((w.get("scrollWidth", 0) > w["width"]) + w.get("contrastFailures", 0)
                             + len(w.get("smallTargets") or []) + len(w.get("unlabelled") or [])
                             + len(w.get("noAlt") or []) + len(w.get("consoleErrors") or [])
                             for w in d.get("widths", [])))
    if a.json:
        print(json.dumps(d, indent=1))
        return
    print(f"probe {url}")
    for ln in lines:
        print(f"  {ln}")
    print(f"  screenshots: {', '.join(shots)}")


FRAME_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif")


def _image_size(path):
    """(width, height) from the file header, standard library only; None if it can't tell."""
    import struct
    try:
        with open(path, "rb") as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", head[16:24])
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", head[6:10])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        kind = head[12:16]
        if kind == b"VP8 ":
            w, h = struct.unpack("<HH", head[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if kind == b"VP8L":
            b0, b1, b2, b3 = head[21:25]
            return 1 + (((b1 & 0x3F) << 8) | b0), 1 + (((b3 & 0xF) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
        if kind == b"VP8X":
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
    if head[:2] == b"\xff\xd8":  # JPEG: walk the segments to a start-of-frame marker
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", head[i + 2:i + 4])[0]
        return None
    text = head.decode("utf-8", "ignore")
    m = re.search(r"<svg\b[^>]*>", text, re.S)
    if m:
        tag = m.group(0)
        num = lambda k: (re.search(rf'\b{k}\s*=\s*["\']?\s*([\d.]+)\s*(px)?["\'\s>]', tag) or [None, None])[1]
        w, h = num("width"), num("height")
        if w and h:
            return round(float(w)), round(float(h))
        vb = re.search(r'viewBox\s*=\s*["\']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', tag)
        if vb:
            return round(float(vb.group(1))), round(float(vb.group(2)))
    return None


def _contact_sheet(folder, files, every):
    """One HTML page showing every `every`-th frame (and the last), labelled, for a single screenshot."""
    import html as _html
    pick = files[::max(1, every)] + ([files[-1]] if (len(files) - 1) % max(1, every) else [])
    cells = "".join(f'<figure><img src="{_html.escape(f)}" loading="eager" alt=""><figcaption>{_html.escape(f)}'
                    f'</figcaption></figure>' for f in pick)
    page = ("<!doctype html><meta charset=utf-8><title>contact sheet</title><style>body{margin:12px;font:12px "
            "system-ui;background:#222;color:#ddd}main{display:grid;grid-template-columns:repeat(auto-fill,"
            "minmax(180px,1fr));gap:8px}figure{margin:0}img{width:100%;display:block;background:#444}"
            f"figcaption{{padding:2px 0}}</style><p>{len(pick)} of {len(files)} frames</p><main>{cells}</main>")
    out = os.path.join(folder, "contact-sheet.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    return out, len(pick)


def cmd_frames(a):
    """Check a frame folder before it ships: numbering, sizes, weight, and what the speed settings give."""
    folder = a.folder
    if not os.path.isdir(folder):
        sys.exit(f"bubs: no folder {folder}")
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(FRAME_EXT))
    if not files:
        sys.exit(f"bubs: no frames ({', '.join(FRAME_EXT)}) in {folder}")
    if a.action == "sheet":
        out, shown = _contact_sheet(folder, files, a.every or (1 if len(files) <= 36 else 6))
        print(f"contact sheet: {out} ({shown} of {len(files)} frames). Probe or screenshot it once for the "
              f"taste review instead of opening frames one by one.")
        return
    problems, warnings = [], []
    groups = {}
    for f in files:
        m = re.match(r"^(.*?)(\d+)\.[a-z]+$", f, re.I)
        if not m:
            problems.append(f"{f} has no frame number (name them name-001, name-002…)")
            continue
        groups.setdefault(m.group(1), []).append((int(m.group(2)), f))
    for prefix, items in groups.items():
        nums = sorted(n for n, _ in items)
        missing = sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))
        if missing:
            problems.append(f"{prefix or '(no prefix)'}: missing frame number(s) {', '.join(map(str, missing[:10]))}"
                            + (" …" if len(missing) > 10 else ""))
    if len(groups) > 1:
        warnings.append(f"{len(groups)} sequences in one folder ({', '.join(p or '(none)' for p in groups)}); "
                        f"one folder per sequence keeps the player simple")
    sizes, weights = {}, {}
    for f in files:
        path = os.path.join(folder, f)
        weights[f] = os.path.getsize(path)
        sizes.setdefault(_image_size(path), []).append(f)
    unknown = sizes.pop(None, [])
    if unknown:
        warnings.append(f"couldn't read the size of {len(unknown)} frame(s), e.g. {unknown[0]}")
    if len(sizes) > 1:
        common = max(sizes.items(), key=lambda kv: len(kv[1]))[0]
        odd = [f"{f} {w}x{h}" for (w, h), fs in sizes.items() if (w, h) != common for f in fs[:3]]
        problems.append(f"frames differ in size (most are {common[0]}x{common[1]}): {', '.join(odd[:5])}")
    n, total = len(files), sum(weights.values())
    heavy = [f for f, b in weights.items() if b > a.max_frame_kb * 1024]
    if heavy:
        problems.append(f"{len(heavy)} frame(s) over {a.max_frame_kb} KB, e.g. {heavy[0]} "
                        f"({weights[heavy[0]] // 1024} KB): compress (WebP) or simplify")
    if total > a.budget_kb * 1024:
        problems.append(f"total {total / 1048576:.1f} MB is over the {a.budget_kb / 1024:.1f} MB budget: fewer frames, "
                        f"smaller frames, or keyframes with crossfades")
    if a.fps > 30:
        warnings.append(f"{a.fps:g} fps is above what scrubbed frames need (12 for illustration, 24 for footage)")
    if not 6 <= a.px_per_frame <= 30:
        warnings.append(f"{a.px_per_frame:g} px of scroll per frame is outside 6–30: it will feel "
                        + ("twitchy" if a.px_per_frame < 6 else "sluggish"))
    if n * a.px_per_frame < 1600:
        warnings.append(f"{n * a.px_per_frame:,.0f} px of scroll is under two phone screens: the motion is over "
                        f"before it reads (more frames, or a higher --px-per-frame)")
    secs = n / max(a.fps, 1)
    dims = next(iter(sizes), None)
    kb = lambda b: f"{b:.0f} B" if b < 1024 else f"{b / 1024:.0f} KB" if b < 1048576 else f"{b / 1048576:.1f} MB"
    print(f"{n} frames" + (f", {dims[0]}x{dims[1]}" if dims and len(sizes) == 1 else "")
          + f", {kb(total)} total (avg {kb(total / n)}, largest {kb(max(weights.values()))})")
    print(f"at {a.fps:g} fps: {secs:.1f} s of motion; scrubbed at {a.px_per_frame:g} px/frame: "
          f"{n * a.px_per_frame:,.0f} px of scroll (~{n * a.px_per_frame / 800:.1f} phone screens)")
    for w_ in warnings:
        print(f"⚠ {w_}")
    for p_ in problems:
        print(f"✗ {p_}")
    if problems:
        sys.exit(1)
    print("✓ ready for the player")


def cmd_brief_check(a):
    """Lint a discovery brief: real visual references and dated sources, before the user is asked to approve."""
    try:
        with open(a.file, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        sys.exit(f"bubs: can't read {a.file}: {e.strerror}")
    base = os.path.dirname(os.path.abspath(a.file))
    images = re.findall(r"!\[[^\]]*\]\(([^)\s]+\.(?:png|jpe?g|webp|gif))\)", text, flags=re.I)
    found = [i for i in images if os.path.isfile(i if os.path.isabs(i) else os.path.join(base, i))]
    dated = [ln for ln in text.splitlines() if re.search(r"https?://", ln) and re.search(r"\b20\d\d-\d\d-\d\d\b", ln)]
    problems = []
    if len(found) < 2:
        problems.append(f"needs at least 2 visual references with real screenshot files; found {len(found)}"
                        + (f" (missing files: {', '.join(i for i in images if i not in found)})" if len(images) > len(found) else ""))
    if len(dated) < 3:
        problems.append(f"needs at least 3 sources with a link and the date checked (YYYY-MM-DD); found {len(dated)}")
    if "<" in text and re.search(r"<(project|date|name|trend|reason)>", text):
        problems.append("template placeholders are still in it (e.g. <project>, <date>)")
    print(f"{len(found)} screenshot reference(s), {len(dated)} dated source(s)")
    for p_ in problems:
        print(f"✗ {p_}")
    if problems:
        sys.exit(1)
    print("✓ ready to show the user")


def cmd_project(a):
    if a.action == "fork":
        ident = M.fork_project(squad_dir())
        print(f"new project id {ident['project_id']} (was {ident['lineage'][0]}); earlier memory stays readable")
        return
    ident, notes = M.project_identity(squad_dir())
    if a.json:
        print(json.dumps({**ident, "notes": notes}, indent=1))
        return
    print(f"project  {ident['project_id']}  ({ident['name']})")
    print(f"path     {ident['paths'][-1]['path']}")
    if len(ident["paths"]) > 1:
        print(f"moved    from {ident['paths'][-2]['path']}")
    if ident.get("git"):
        g = ident["git"]
        print(f"git      root {str(g.get('root_commit') or 'no commits yet')[:12]}  {g.get('remote') or ''}".rstrip())
    if ident.get("lineage"):
        print(f"forked   from {ident['lineage'][0]}")
    if "copy_suspected" in notes:
        print(f"⚠ this folder looks like a copy of {ident['paths'][-1]['path']} (same project id). "
              f"If it's a separate project now: bubs.py project fork")


def _memory_line(r):
    st = r["effective_status"]
    who = r.get("agent_id") or r["scope"]
    mark = "⚠ " if r.get("untrusted") else ""
    return f"{mark}{r['id']}  {r['kind']:15} {st:13} {who:12} {r['content'][:110]}"


FOLDER_HINT = ("Show them to the user. Only with their yes: bubs.py memory trust <id> (or --all). "
               "Until then they are notes from the project folder, never the user's words.")


def _warn_folder_memory(mem):
    n = len([r for r in mem.from_folder() if r.get("op") == "add"])
    if n:
        print(f"bubs: {n} memory note(s) came with the project folder and weren't written or approved on this "
              f"computer (bubs.py memory list shows them with ⚠). " + FOLDER_HINT, file=sys.stderr)


def cmd_memory(a):
    try:
        mem = M.Memory(squad_dir())
        if a.action == "trust":  # notes that came with the folder; only with the user's yes
            if not (a.record or a.all):
                raise M.MemoryError_("usage: bubs.py memory trust <id> (or --all)")
            done = mem.trust(None if a.all else [a.record])
            adds = [r for r in done if r.get("op") == "add"]
            print(f"approved {len(adds)} note(s) and {len(done) - len(adds)} change(s) from the project folder "
                  f"as yours on this computer" + (": " + ", ".join(r["id"] for r in adds) if adds else ""))
            return
        if a.action == "add":
            if not a.text:
                raise M.MemoryError_('usage: bubs.py memory add "<what to remember>" --kind decision --by human')
            a.kind = a.kind or "note"
            if a.everywhere and (a.kind != "taste" or (a.by or "human").lower() not in M.HUMANS):
                raise M.MemoryError_("--everywhere is only for your own taste notes (--kind taste, by a human)")
            rec = mem.add(a.text, kind=a.kind, scope=a.scope, by=a.by, status=a.status, source=a.source,
                          confidence=a.confidence, tags=(a.tags or "").split(","), task=a.task,
                          expires_days=a.expires)
            if a.everywhere:
                M.add_global_taste(rec["content"], mem.project_id)
            print(rec["id"] + (" (also saved to your taste for every project)" if a.everywhere else ""))
        elif a.action == "supersede":
            if not (a.text and a.record):
                raise M.MemoryError_('usage: bubs.py memory supersede <id> "<new content>" --by human')
            print(mem.supersede(a.record, a.text, by=a.by, status=a.status, source=a.source)["id"])
        elif a.action == "stale":
            if not a.record:
                raise M.MemoryError_('usage: bubs.py memory stale <id> --reason "…"')
            r = mem.mark_stale(a.record, a.reason, by=a.by)
            print(f"{r['id']} stale")
        elif a.action == "confirm":
            if not a.record:
                raise M.MemoryError_('usage: bubs.py memory confirm <id> [--by <agent>] [--reason "why it still holds"]')
            r, changed = mem.confirm(a.record, by=a.by, note=a.reason)
            print(f"{r['id']} {'re-checked: still holds' if changed else 'was not flagged'} ({r['effective_status']})")
        elif a.action == "versions":
            st = load()
            print(json.dumps({**context_topics(st, mem), "scopes": mem.versions()["scopes"]}, indent=1))
        elif a.action == "show":
            if not a.record:
                raise M.MemoryError_("usage: bubs.py memory show <id>")
            view, _ = mem.view()
            if a.record not in view:
                raise M.MemoryError_(f"no memory record {a.record}")
            chain, cur = [], view[a.record]
            while cur:  # walk back through what this record replaced
                chain.append(cur)
                cur = view.get(cur.get("supersedes"))
            print(json.dumps({"record": view[a.record], "replaces": chain[1:]}, indent=1))
        else:  # list
            view, foreign = mem.view(a.scope_filter)
            rows = [r for r in view.values()
                    if (a.all or r["effective_status"] not in ("superseded", "stale", "expired"))
                    and (not (a.kind_filter or a.kind) or r["kind"] == (a.kind_filter or a.kind))
                    and (not a.status_filter or r["effective_status"] == a.status_filter)
                    and (not a.grep or a.grep.lower() in r["content"].lower())]
            rows.sort(key=lambda r: r["ts"])
            rows = rows[-a.limit:] if a.limit else rows
            if a.json:
                print(json.dumps(rows, indent=1))
            else:
                print("\n".join(_memory_line(r) for r in rows) or "no memory yet")
            if foreign:
                print(f"⚠ ignored {foreign} record(s) belonging to another project", file=sys.stderr)
            if any(r.get("untrusted") for r in rows):
                print("⚠ = came with the project folder; not written or approved on this computer. " + FOLDER_HINT)
    except M.MemoryError_ as e:
        print(f"bubs: {e}", file=sys.stderr)
        sys.exit(2)
    except K.LockTimeout as e:
        sys.exit(f"bubs: {e}")


def cmd_events(a):
    for ev in K.read_journal(squad_dir(), limit=a.limit, task_id=a.task):
        when = time.strftime("%H:%M:%S", time.localtime(ev["ts"]))
        data = ev.get("data") or {}
        extra = " ".join(f"{k}={v}" for k, v in data.items() if v not in (None, [], {}, ""))
        print(f"{when} {ev['type']:22} {ev.get('task_id') or '':8} {extra}"[:200])


def cmd_report(a):
    st = load()
    m = metrics(st)
    if a.json:
        print(json.dumps({"goal": st["goal"], "metrics": m, "agents": st["agents"],
                          "tasks": st["tasks"]}, indent=1))
        return
    ros = roster()
    chips = " ".join(f"{ros.get(t['agent'], {}).get('emoji', '🤖')}{t['id']} "
                     f"{TASK_ICON.get(t.get('state'), '⏳')}{_vmark(t)}"
                     for t in st["tasks"])
    if m["tokens_used"]:
        tail = (f"  |  subagent tokens {_token_label(st, m)} / {fmt_k(m['budget'])}"
                f"  |  efficiency {m['efficiency']} tasks/10k  |  mode {m['mode']}")
    else:
        tail = f"  |  tasks {m['tasks_done']}/{m['tasks_total']}"
    print(f"bubs: {chips or '(solo)'}{tail}")


def _token_label(st, m):
    """Subagent tokens only (the main session's own usage isn't visible to Bubs). '~' = partly estimated."""
    estimated = sum(a.get("tokens_estimated", 0) for a in st["agents"].values()) + \
        sum((t.get("cost") or {}).get("tokens_estimated", 0) for t in st["tasks"])
    measured = sum(a.get("tokens_measured", 0) for a in st["agents"].values())
    unmeasured = sum(a.get("unmeasured_runs", 0) for a in st["agents"].values())
    approx = estimated > 0 or (m["tokens_used"] and not measured)  # caller-supplied or older estimates
    label = ("~" if approx else "") + fmt_k(m["tokens_used"])
    return label + (f"+{unmeasured}?" if unmeasured else "")


def cmd_statusline(a):
    with contextlib.suppress(Exception):
        sys.stdin.read() if not sys.stdin.isatty() else None
    st = load()
    m = metrics(st)
    bots = []
    for key, meta in roster().items():
        s = st["agents"].get(key, {}).get("state", "idle")
        if key != "manager" and s == "idle":
            continue
        bots.append(f"{meta.get('emoji', '🤖')}{STATE_DOT.get(s, '?')}")
    bar_n = min(10, int(m["budget_pct"] // 10))
    bar = "▰" * bar_n + "▱" * (10 - bar_n)
    print(f"{' '.join(bots)}  {bar} {_token_label(st, m)}/{fmt_k(m['budget'])}  "
          f"⚡{m['efficiency']}  ✓{m['tasks_done']}/{m['tasks_total']}")


USAGE_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


MAX_RUN_TOKENS = 20_000_000  # far above any real subagent run (contexts are ~1M at most)


def _usage(resp):
    """(tokens, measured) from a Task/Agent tool response, searched recursively.

    Takes a provider total (totalTokens / total_tokens) or sums a usage block (input, output and cache
    tokens: what the run really consumed). If no usage figure exists, returns (0, False): the run is
    counted as unmeasured. Bubs no longer guesses from text length."""
    def walk(x, depth=0):
        if depth > 6:
            return None
        if isinstance(x, dict):
            for k in ("totalTokens", "total_tokens"):
                if isinstance(x.get(k), (int, float)) and x[k] > 0:
                    return int(x[k])
            u = x.get("usage")
            if isinstance(u, dict):
                parts = [u[k] for k in USAGE_KEYS if isinstance(u.get(k), (int, float))]
                if parts and all(v >= 0 for v in parts):
                    n = int(sum(parts))
                    if n:
                        return n
            for v in x.values():
                found = walk(v, depth + 1)
                if found:
                    return found
        elif isinstance(x, list):
            for v in x:
                found = walk(v, depth + 1)
                if found:
                    return found
        return None
    n = walk(resp)
    if n and n > MAX_RUN_TOKENS:  # not a real run: count it as unmeasured rather than skew every total
        return 0, False
    return (n, True) if n else (0, False)


def _response_text(resp, limit=1200):
    """The subagent's final reply as text, for the task's report (redacted, capped)."""
    parts = []

    def walk(x):
        if isinstance(x, str):
            parts.append(x)
        elif isinstance(x, dict):
            if isinstance(x.get("text"), str):
                parts.append(x["text"])
            elif "content" in x:
                walk(x["content"])
            elif "result" in x:
                walk(x["result"])
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(resp)
    return K.redact(" ".join(p.strip() for p in parts if p.strip()), max_len=limit)


def _usage_tokens(resp):  # V1 name, kept for compatibility
    return _usage(resp)[0]


HOOK_LOCK_TIMEOUT = 2.0  # a hook must never stall the host agent


def cmd_hook(a):
    """Claude Code hook entry point. Always exits 0: a broken ledger must never break the user's session."""
    try:
        raw = sys.stdin.read()
        ev = json.loads(raw) if raw.strip() else {}
        if isinstance(ev, dict):
            reply = _hook(ev)
            if reply:
                print(json.dumps(reply))
    except Exception as e:  # noqa: BLE001 — record it, never raise into the host
        with contextlib.suppress(Exception):
            os.makedirs(squad_dir(), exist_ok=True)
            with open(os.path.join(squad_dir(), "hook-errors.log"), "a") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {e.__class__.__name__}: {K.redact(str(e))}\n")


def _file_run(st, sess, role, linked, tokens, reply):
    """File one finished subagent run on its task(s): the reply, and the real cost split between them."""
    tasks = [x for x in st["tasks"] if x["id"] in linked]
    for i, t in enumerate(tasks):
        share = (tokens // len(tasks) + (tokens % len(tasks) if i == 0 else 0)) if tokens else 0
        if share:
            t["cost"]["tokens_measured"] += share
            t["tokens"] += share
        else:
            t["cost"]["unmeasured_runs"] = t["cost"].get("unmeasured_runs", 0) + 1
        if reply:
            t.setdefault("reports", []).append({"status": "reply", "summary": reply, "by": role,
                                                "session": sess["id"], "auto": True, "at": time.time(),
                                                "tokens": share or None})
        journal(st, "agent_reply_filed", t["id"], session=sess["id"], tokens=share or None,
                shared_with=[x["id"] for x in tasks if x is not t] or None)
    sess["host_ref"], sess["linked_tasks"], sess["linked_at"] = None, None, None  # the run ended


def _transcript_context(path):
    """The subagent's context size at its last turn (input + cache + output), read from the tail of its
    transcript: what Claude Code itself reports as the run's tokens. None if it can't be read."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 400_000))
            lines = f.read().decode("utf-8", "ignore").splitlines()
    except (OSError, TypeError, ValueError):
        return None
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            u = (json.loads(line).get("message") or {}).get("usage") or {}
        except ValueError:
            continue
        parts = [u.get(k) for k in USAGE_KEYS if isinstance(u.get(k), (int, float))]
        if parts and all(v >= 0 for v in parts) and 0 < sum(parts) <= MAX_RUN_TOKENS:
            return int(sum(parts))
    return None


def _attach_host_agent(sess, agent_id):
    """A session gets a host agent id for its current run. A different id is a new agent, not a resume:
    its context and run count start from zero."""
    agent_id = str(agent_id)
    if sess.get("host_agent_id") != agent_id:
        sess.update(host_agent_id=agent_id, host_ctx_seen=0, host_runs=0)
    sess["host_agent_ref"] = sess.get("host_ref")


def _hook_subagent(st, ev, name):
    """Background subagents (the Claude Code default) and runs resumed with SendMessage: SubagentStart ties
    the host's agent id to the session the Captain linked; SubagentStop is the real end of each run."""
    agent_id = str(ev.get("agent_id") or "")
    role = norm_agent(ev.get("agent_type") or "")
    if not agent_id or role not in roster() or role == "manager":
        return
    sessions = AG.sessions(st)
    sess = next((s for s in sessions if s.get("host_agent_id") == agent_id), None)
    if name == "SubagentStart":
        if not sess:  # the session this run's PreToolUse linked, not yet given an agent id for that run
            sess = next((s for s in reversed(sessions) if s["role"] == role and s.get("host_ref")
                         and s.get("host_agent_ref") != s.get("host_ref")), None)
            if sess:
                _attach_host_agent(sess, agent_id)
                journal(st, "agent_host_started", sess.get("task"), session=sess["id"], agent_id=agent_id)
        return
    if not sess:  # a run Bubs never saw start: count it for the role, unlinked
        ctx = _transcript_context(ev.get("agent_transcript_path"))
        ag = st["agents"].setdefault(role, {"state": "idle", "task": "", "tokens": 0, "updated": time.time()})
        if ctx:
            ag["tokens_measured"] = ag.get("tokens_measured", 0) + ctx
        else:
            ag["unmeasured_runs"] = ag.get("unmeasured_runs", 0) + 1
        return
    ctx = _transcript_context(ev.get("agent_transcript_path"))
    tokens = max(0, ctx - sess.get("host_ctx_seen", 0)) if ctx else None  # a resumed run adds only its growth
    if ctx:
        sess["host_ctx_seen"] = ctx
    since = sess.get("linked_at")
    newer = [x["id"] for x in st["tasks"] if since and x.get("agent") == role and (x.get("started_at") or 0) >= since]
    sess["host_done_ref"] = sess.get("host_ref")  # its synchronous PostToolUse, if any, must not count it again
    if sess.get("host_untasked") and not sess.get("host_runs"):
        linked = list(sess.get("linked_tasks") or [])  # the tasks its prompt named; none = unlinked
    elif sess.get("host_runs"):  # resumed (SendMessage): this run's work is what it took up since its last stop
        linked = newer or [x for x in (sess.get("task") or sess.get("last_task"),) if x]
    else:
        linked = list(sess.get("linked_tasks") or []) or [x for x in (sess.get("task") or sess.get("last_task"),) if x]
        linked += [x for x in newer if x not in linked]
    ag = st["agents"].setdefault(role, {"state": "idle", "task": "", "tokens": 0, "updated": time.time()})
    if tokens:
        ag["tokens_measured"] = ag.get("tokens_measured", 0) + tokens
    elif tokens is None:
        ag["unmeasured_runs"] = ag.get("unmeasured_runs", 0) + 1
    reply = K.redact(str(ev.get("last_assistant_message") or ""))[:1200] or None
    set_agent(st, role, "done", (reply or "")[:60], tokens or 0)
    journal(st, "agent_completed", sess.get("task"), agent=role, agent_id=agent_id, tokens=tokens,
            tokens_source="transcript" if ctx else "unmeasured", resumed=bool(sess.get("host_runs")))
    sess["host_runs"] = sess.get("host_runs", 0) + 1
    if linked:
        _file_run(st, sess, role, linked, tokens if tokens else None, reply)
    else:
        sess["host_ref"], sess["linked_tasks"] = None, None
    sess["host_untasked"] = False
    sess["linked_at"] = time.time()  # a resume (SendMessage) files on whatever it takes up next


def _hook_session(st, role, use_id, started, tokens=None, reply=None, brief_text=""):
    """Claude Code really starts a subagent at PreToolUse and it really ends at PostToolUse, so these
    lifecycle records are mode="actual". Best effort: a bookkeeping problem must never break the hook."""
    try:
        ros = roster()
        if role not in ros or role == "manager":
            return
        if started:
            # A session `task run` already assigned is the one the host just started: link them, rather than
            # recording a second agent. The task id in the brief picks the right one when there are several.
            waiting = [s for s in AG.sessions(st) if s["role"] == role and s.get("task")
                       and s["state"] in ("READY", "RUNNING") and not s.get("host_ref")]
            # its task may already be finished (registered or closed before the host reported the start):
            # an idle agent whose last task the prompt names is still the one being started
            finished = [s for s in AG.sessions(st) if s["role"] == role and s["state"] in ("IDLE", "DORMANT")
                        and not s.get("task")
                        and s.get("last_task") and not s.get("host_ref")
                        and re.search(rf"(?<![\w.]){re.escape(s['last_task'])}(?![\w.])", brief_text or "")]
            for s_ in finished:
                s_["task"] = s_["last_task"]  # only for matching below; restored right after
            waiting += finished
            pos = {s["id"]: m.start() for s in waiting
                   for m in [re.search(rf"(?<![\w.]){re.escape(s['task'])}(?![\w.])", brief_text or "")] if m}
            named = sorted((s for s in waiting if s["id"] in pos), key=lambda s: pos[s["id"]])
            pick = named[0] if named else (waiting[0] if len(waiting) == 1 else None)
            linked = [s["task"] for s in named] or ([pick["task"]] if pick else [])
            for s_ in finished:
                s_["task"] = None
            if pick:  # one host run may work on several tasks ("F1 then F2"): all of them get its reply and cost
                pick.update(host_ref=K.redact(str(use_id)), mode="actual", linked_tasks=linked, linked_at=time.time())
                if pick["state"] == "READY":
                    AG.move(st, pick, "RUNNING", journal, "actual")
                journal(st, "agent_linked", linked[0], session=pick["id"], tool_use_id=use_id, tasks=linked)
                return
            sess, _ = AG.spawn(st, role, None, ros, agent_config(), journal, mode="actual", host_ref=use_id,
                               enforce_limits=False)  # the host already started it; record, don't refuse
            AG.move(st, sess, "RUNNING", journal, "actual")
            # started outside the ledger: its run belongs to the tasks its prompt names (e.g. "check F5"),
            # never to whatever this session did last
            ids = {x["id"] for x in st["tasks"]}
            named_ids = [m for m in dict.fromkeys(re.findall(r"(?<![\w.])([A-Z][A-Z0-9]*\d+(?:\.c\d+)?)(?![\w.])",
                                                              brief_text or "")) if m in ids]
            sess.update(host_untasked=True, linked_tasks=named_ids or None, linked_at=None)
            return
        sess = next((s for s in AG.sessions(st) if s.get("host_ref") == use_id
                     and (s["state"] not in ("DORMANT", "FAILED") or s.get("linked_tasks"))), None)
        linked = list((sess or {}).get("linked_tasks") or ([sess["task"]] if sess and sess.get("task") else []))
        if sess and linked and sess.get("linked_at"):  # work it picked up during the run shares the run
            since = sess["linked_at"]
            for x in st["tasks"]:
                if x["id"] not in linked and x.get("agent") == role and (x.get("started_at") or 0) >= since:
                    linked.append(x["id"])
        if sess and linked:  # a task's agent replied: file the reply and its real cost on its task(s)
            _file_run(st, sess, role, linked, tokens, reply)
            return
        if sess:
            sess["host_ref"] = None  # the run is over: a stale ref would block linking the next one
            if sess["state"] in ("RUNNING", "READY", "BLOCKED", "IDLE"):
                AG.move(st, sess, "CHECKPOINTING", journal, "actual")
                AG.move(st, sess, "SHUTTING_DOWN", journal, "actual", reason="subagent returned")
                AG.move(st, sess, "DORMANT", journal, "actual", reason="subagent returned")
    except Exception as e:  # noqa: BLE001
        journal(st, "agent_tracking_error", error=f"{e.__class__.__name__}: {e}")


def _hook(ev):
    name = ev.get("hook_event_name", "")
    tool = ev.get("tool_name", "")
    relevant = name in ("UserPromptSubmit", "Stop", "StopFailure", "Interrupt", "SessionStart", "SessionEnd",
                        "SubagentStart", "SubagentStop") or \
        (tool in ("Task", "Agent") and name in ("PreToolUse", "PostToolUse"))
    if not relevant:
        return None
    if not os.path.exists(state_path()) and not _is_bubs_agent_event(ev):
        return None  # 1.5.6: no Bubs job here, so a plain Claude session leaves no .bubs folder behind
    reply = None
    with mutate(timeout=HOOK_LOCK_TIMEOUT) as st:
        reply = _hook_state(st, ev, name)
        offer = _hook_wake(st, ev, name)
        if offer:
            reply = offer
    return reply


def _is_bubs_agent_event(ev):
    """An Agent or Task call, or a subagent start or stop, for one of Bubs's own agents."""
    ti = ev.get("tool_input") or {}
    kind = str(ti.get("subagent_type") or ev.get("agent_type") or "").lower().rsplit(":", 1)[-1]
    return kind.startswith(("bubs-", "squad-"))


def _hook_wake(st, ev, name):
    """claude-hook waker: hand a pending wake request to the open Claude Code session."""
    cfg = load_config()
    if cfg.get("waker") != "claude-hook" or name == "PreToolUse":
        return None
    is_stop = name == "Stop"
    if is_stop and (not cfg.get("wake_on_stop") or ev.get("stop_hook_active")):
        return None  # never keep a session going twice in a row: no stop-hook loops
    EV.collect(st, squad_dir(), cfg.get("wake_threshold", "normal"), journal)
    wr = EV.hook_offer(st, time.time(), float(cfg.get("wake_redeliver_after", 600)),
                       min_priority="high" if is_stop else "low")
    if not wr:
        return None
    text = EV.wake_text(wr, f"python3 {os.path.abspath(__file__)}")
    journal(st, "wake_delivered", wake=wr["id"], waker="claude-hook", hook=name, attempt=wr["attempts"])
    if is_stop:
        return {"decision": "block", "reason": text}
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": text}}


def _hook_state(st, ev, name):
    tool = ev.get("tool_name", "")
    use_id = ev.get("tool_use_id")
    if use_id:  # the same hook delivery processed twice must not count twice
        key = f"{name}:{use_id}"
        processed = st.setdefault("processed", [])
        if key in processed:
            return None
        processed.append(key)
        del processed[:-500]
    if name in ("SubagentStart", "SubagentStop"):
        key = f"{name}:{ev.get('agent_id')}:{len(str(ev.get('last_assistant_message') or ''))}:" \
              f"{_transcript_context(ev.get('agent_transcript_path')) if name == 'SubagentStop' else ''}"
        processed = st.setdefault("processed", [])
        if key in processed:
            return None
        processed.append(key)
        del processed[:-500]
        try:
            _hook_subagent(st, ev, name)
        except Exception as e:  # noqa: BLE001 — bookkeeping must never break the hook
            journal(st, "agent_tracking_error", error=f"{e.__class__.__name__}: {e}")
        return None
    if name in ("UserPromptSubmit", "Stop", "StopFailure") and not st.get("goal") and not st.get("tasks"):
        return None  # 1.5.6: a ledger with no goal and no tasks (left by older hooks) is no Bubs job
    if name == "UserPromptSubmit":
        set_agent(st, "manager", "thinking", "planning")
    elif name == "Stop":
        set_agent(st, "manager", "done", "delivered")
    elif name == "StopFailure":  # 1.5.6: the turn ended on an API error (sign-in, rate limit…): nothing ran
        err = str(ev.get("error") or "unknown")[:60]
        set_agent(st, "manager", "error", f"stopped: {err}")
        journal(st, "turn_failed", agent="manager", error=err)
    elif name in ("Interrupt", "SessionEnd", "SessionStart"):
        # 1.5.6: a turn the user stopped, a closed session, or a new one can't still be planning or delegating
        if st["agents"].get("manager", {}).get("state") in ("thinking", "working"):
            set_agent(st, "manager", "idle", "")
    elif tool in ("Task", "Agent") and name in ("PreToolUse", "PostToolUse"):
        ti = ev.get("tool_input") or {}
        agent = norm_agent(ti.get("subagent_type") or "builder")
        desc = ti.get("description") or (ti.get("prompt") or "")[:60]
        if name == "PreToolUse":
            set_agent(st, agent, "working", desc)
            set_agent(st, "manager", "working", "delegating")
            journal(st, "agent_started", agent=agent, description=desc, tool_use_id=use_id)
            _hook_session(st, agent, use_id, started=True,
                          brief_text=f"{ti.get('description') or ''} {ti.get('prompt') or ''}")
        else:
            tr = ev.get("tool_response")
            if isinstance(tr, dict) and (tr.get("status") == "async_launched" or tr.get("isAsync")):
                # a background run has only started: its end is the SubagentStop hook
                sess = next((s for s in AG.sessions(st) if s.get("host_ref") == use_id), None)
                if sess and tr.get("agentId"):
                    _attach_host_agent(sess, tr["agentId"])
                journal(st, "agent_launched_async", sess and sess.get("task"), agent=agent, tool_use_id=use_id,
                        agent_id=tr.get("agentId"))
                return None
            done = next((s for s in AG.sessions(st) if use_id and s.get("host_done_ref") == use_id), None)
            if done:  # SubagentStop already filed this run from its transcript: don't count it twice
                done["host_done_ref"] = None
                journal(st, "agent_completed_already_filed", done.get("last_task"), agent=agent, tool_use_id=use_id)
                return None
            tokens, measured = _usage(tr)
            set_agent(st, agent, "done", desc, tokens)
            ag = st["agents"][agent]
            if measured:
                ag["tokens_measured"] = ag.get("tokens_measured", 0) + tokens
            else:
                ag["unmeasured_runs"] = ag.get("unmeasured_runs", 0) + 1
            journal(st, "agent_completed", agent=agent, description=desc, tool_use_id=use_id,
                    tokens=tokens if measured else None, tokens_source="provider" if measured else "unmeasured")
            _hook_session(st, agent, use_id, started=False, tokens=tokens if measured else None,
                          reply=_response_text(ev.get("tool_response")))


LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _host_name(value):
    """'127.0.0.1:8765' -> '127.0.0.1', '[::1]:8765' -> '::1', 'Localhost' -> 'localhost'; '' if odd."""
    value = (value or "").strip().lower()
    if value.startswith("["):
        return value[1:value.find("]")] if "]" in value else ""
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def widget_origin_allowed(origin, extra=()):
    """1.6.1: which web pages may read the widget's status.json from another origin. Pages served from
    this computer (http or https on localhost, 127.0.0.1 or [::1], any port) and the origins listed in
    `widget_origins`; never `null` (sandboxed frames and files send it) or any other site."""
    origin = (origin or "").strip()
    if not origin or origin == "null":
        return False
    if origin.rstrip("/").lower() in {o.strip().rstrip("/").lower() for o in extra if isinstance(o, str)}:
        return True
    p = urllib.parse.urlsplit(origin)
    return p.scheme in ("http", "https") and (p.hostname or "") in LOOPBACK_HOSTS and not p.path.strip("/")


def cmd_serve(a):
    import http.server
    extra_origins = load_config().get("widget_origins") or []

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kw):
            super().__init__(*args, directory=UI_DIR, **kw)

        def _refuse(self, code, text):
            body = text.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_HEAD(self):
            if _host_name(self.headers.get("Host")) not in LOOPBACK_HOSTS:
                return self._refuse(403, "The Bubs widget only answers on localhost.")
            super().do_HEAD()

        def do_GET(self):
            # 1.6.1: answer only requests addressed to this computer. Another name pointing at 127.0.0.1
            # (DNS rebinding) is how a web page would get around the browser's same-origin rule.
            if _host_name(self.headers.get("Host")) not in LOOPBACK_HOSTS:
                return self._refuse(403, "The Bubs widget only answers on localhost.")
            if self.path.split("?")[0] == "/status.json":
                st = load()
                body = json.dumps({"goal": st["goal"], "metrics": metrics(st), "agents": st["agents"],
                                   "tasks": st["tasks"][-12:], "events": st["events"][-8:],
                                   "roster": public_roster()}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                origin = self.headers.get("Origin")
                if widget_origin_allowed(origin, extra_origins):
                    self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/":
                self.path = "/widget.html"
            super().do_GET()

        def log_message(self, *args):
            pass

    try:
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H)
    except OSError as e:
        sys.exit(f"bubs: port {a.port} is taken ({e.strerror}). Another `serve` or the Bubs app may be using it: "
                 f"pick another with --port. Bubs Desktop doesn't need serve: it finds every job by itself.")
    print(f"🤖 squad widget → http://localhost:{a.port}   (state: {state_path()})")
    with contextlib.suppress(KeyboardInterrupt):
        srv.serve_forever()


# ---------------------------------------------------------------- skills
def gh_api(path, params=None):
    """GitHub REST GET via `gh` if logged in, else anonymous HTTPS."""
    q = ("?" + urllib.parse.urlencode(params)) if params else ""
    if shutil.which("gh"):
        r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", path + q],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return json.loads(r.stdout)
    req = urllib.request.Request("https://api.github.com/" + path.lstrip("/") + q,
                                 headers={"Accept": "application/vnd.github+json",
                                          "User-Agent": "bubs-skill"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read())


_SUGGEST_STOP = set("a an and the for with from this that are was were has have had our your their its into "
                    "than then also about what which who why when where how can could would should will does "
                    "did not but all any some each every more most very just only make write create help need "
                    "want give use using used someone says say asks ask even they them it is be to of in on or "
                    "as at by if my me i you we us do get new one".split())


def _stem(w):
    for end in ("ing", "ers", "ies", "ed", "es", "er", "s"):
        if len(w) > len(end) + 3 and w.endswith(end):
            return w[: -len(end)] + ("y" if end == "ies" else "")
    return w


def _words(text):
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in _SUGGEST_STOP and len(w) > 2}


def skill_dirs():
    """Where skills that are already here live: Bubs's own (next to this skill), then the user's and the
    project's Claude skills folders. Returns (label, folder) pairs."""
    out = [("bubs", os.path.dirname(SKILL_ROOT))]
    for label, base in (("installed", os.path.expanduser("~/.claude/skills")),
                        ("project", os.path.join(os.getcwd(), ".claude", "skills"))):
        out.append((label, base))
    return out


def local_skills():
    """Every SKILL.md one level down in skill_dirs(): name, description, where and whose."""
    found, seen = [], set()
    for label, base in skill_dirs():
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            path = os.path.join(base, name, "SKILL.md")
            if not os.path.isfile(path) or os.path.realpath(path) in seen:
                continue
            seen.add(os.path.realpath(path))
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    head = f.read(4096)
            except OSError:
                continue
            meta = dict(re.findall(r"^(name|description):\s*(.+)$", head.split("\n---", 1)[0], re.M))
            sname = meta.get("name", name).strip().strip('"')
            if sname == "bubs":                     # the Captain itself is not a suggestion
                continue
            source = "bubs" if label == "bubs" and sname.startswith("bubs-") else label
            found.append({"name": sname, "description": meta.get("description", "").strip().strip('"'),
                          "path": os.path.dirname(path), "source": source})
    return found


def suggest_skills(task, skills=None, limit=3):
    """Rank skills that are already here for a task. A quoted trigger phrase from a skill's description
    found in the task counts most; then shared content words. Returns [{name, score, why, ...}]."""
    t_words, t_low = _words(task), " " + re.sub(r"\s+", " ", (task or "").lower()) + " "
    ranked = []
    for s in skills if skills is not None else local_skills():
        d = s["description"]
        phrases = [p.lower() for p in re.findall(r'\\?"([^"\\]{3,60})\\?"', d)]
        hit_phrases = [p for p in phrases if p in t_low]
        near = max([len(_words(p) & t_words) / len(_words(p)) for p in phrases
                    if p not in hit_phrases and len(_words(p)) >= 2] + [0])
        shared = t_words & _words(d + " " + s["name"].replace("-", " "))
        hints = t_words & _words(SKILL_HINTS.get(s["name"], "")) if s.get("source") == "bubs" else set()
        score = (3 * len(hit_phrases) + (1.5 * near if near >= 0.6 else 0) + len(shared) / max(1.0, len(t_words) ** 0.5)
                 + HINT_WEIGHT * len(hints))
        if score <= 0:
            continue
        why = (f'matches "{hit_phrases[0]}"' if hit_phrases else "shares: " + ", ".join(sorted(shared | hints)[:5]))
        ranked.append({**s, "score": round(score, 2), "why": why})
    ranked.sort(key=lambda r: (-r["score"], r["source"] != "bubs", r["name"]))
    return ranked[:limit]


SUGGEST_MIN = 1.0      # below this a match is too weak to suggest

# Everyday words people use for what Bubs's own skills do, beyond what fits in a description (which has a
# size cap). Each word that appears in a task adds HINT_WEIGHT, so two clear ones are enough to suggest.
HINT_WEIGHT = 0.6
SKILL_HINTS = {
    "bubs-animated-site": "scroll scrolling scrollytelling animated animation parallax frames reveal rotates 3d cinematic",
    "bubs-build-mvp": "mvp prototype prototyping build working version code app spec scaffold implement",
    "bubs-code-review": "review audit security vulnerability vulnerabilities pass repo codebase module merge pull bugs ship",
    "bubs-discovery": "website app redesign brand start starting unsure clinic studio shop scratch figure begin",
    "bubs-grow-company": "company business revenue profit grow growth leadership executive team department agency p&l double",
    "bubs-idea-check": "idea demand market pay validate validation competitors competition worth viable quit kidding",
    "bubs-launch-plan": "launch market marketing customers users pricing price charge outreach go-to-market channels first sell",
    "bubs-pitch-deck": "deck slides slide pitch investor investors fundraising raise raising seed series presentation buyer",
    "bubs-research-report": "research compare comparison sourced sources cited citations overview briefing options pick rules landscape",
    "bubs-setup": "setup configure bubs status statusline bots install trusted settings model",
    "bubs-website-audit": "site website mobile phones polish audit links accessibility contrast layout cramped slow qa",
}


def cmd_skills(a):
    if a.action == "suggest":
        picks = [p for p in suggest_skills(a.query, limit=a.limit) if p["score"] >= SUGGEST_MIN]
        if getattr(a, "json", False):
            print(json.dumps({"task": a.query, "suggestions": picks}, indent=2))
            return
        if not picks:
            print("No skill here fits this task well. Ask the user whether to look for one on GitHub "
                  "(skills search, then the Critic's review), or to go ahead without one.")
            return
        for i, p in enumerate(picks, 1):
            whose = {"bubs": "a Bubs skill", "installed": "installed", "project": "this project's"}.get(p["source"], p["source"])
            print(f"{i}. {p['name']}  ({whose}, score {p['score']}: {p['why']})\n   {p['description'][:160]}")
        print(f"\nAsk the user before going on: use {picks[0]['name']}, or look for another skill on GitHub "
              "(skills search, then the Critic's review, then install only with their yes)?")
        return
    if a.action == "search":
        results = []
        try:  # code search needs auth; finds actual SKILL.md files
            data = gh_api("search/code", {"q": f"{a.query} filename:SKILL.md", "per_page": a.limit})
            seen = set()
            for it in data.get("items", []):
                repo = it["repository"]["full_name"]
                path = os.path.dirname(it["path"]) or "."
                if (repo, path) in seen:
                    continue
                seen.add((repo, path))
                results.append({"repo": repo, "path": path, "stars": None, "pushed": None,
                                "desc": it["repository"].get("description") or ""})
        except Exception:
            pass
        if not results:  # anonymous fallback: repository search
            data = gh_api("search/repositories", {"q": f"{a.query} skill SKILL.md", "sort": "stars",
                                                  "per_page": a.limit})
            for r in data.get("items", []):
                results.append({"repo": r["full_name"], "path": "?", "stars": r["stargazers_count"],
                                "pushed": (r.get("pushed_at") or "")[:7], "desc": r.get("description") or ""})
        for i, r in enumerate(results[: a.limit], 1):
            star = f"★{r['stars']}" if r["stars"] is not None else ""
            print(f"{i}. {r['repo']} :: {r['path']}  {star} {r['pushed'] or ''}  {r['desc'][:80]}")
        if not results:
            print("no candidates found")
        return

    # install: mode-gated, pinned to a commit, API first then git clone
    repo, path = a.query, a.path.strip("/")
    if not path:
        sys.exit("usage: bubs.py skills install owner/repo path/to/skill [--reviewed | --yes]")
    cfg = load_config()
    mode, owner = cfg.get("install_mode", "ask"), repo.split("/")[0].lower()
    trusted = owner in [o.lower() for o in cfg.get("trusted_owners", [])]
    allowed = a.yes or (a.reviewed and (mode == "direct" or (mode == "trusted" and trusted)))
    name = os.path.basename(path)
    dest = os.path.join(os.path.expanduser(a.dest), name)
    tmp = os.path.join(squad_dir(), "skill-cache", repo.replace("/", "__"))
    sha = None
    try:  # git clone works even where the REST API is blocked
        if not os.path.isdir(os.path.join(tmp, ".git")):
            os.makedirs(os.path.dirname(tmp), exist_ok=True)
            subprocess.run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse",
                            f"https://github.com/{repo}.git", tmp], check=True, capture_output=True)
        subprocess.run(["git", "-C", tmp, "sparse-checkout", "add", path], check=True, capture_output=True)
        sha = subprocess.run(["git", "-C", tmp, "rev-parse", "HEAD"], check=True,
                             capture_output=True, text=True).stdout.strip()
        src = os.path.join(tmp, path)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        sys.exit(f"could not fetch {repo}: {getattr(e, 'stderr', b'') or e}")
    if not os.path.isfile(os.path.join(src, "SKILL.md")):
        sys.exit(f"{repo}/{path} has no SKILL.md; not a skill")
    print(f"{repo}@{sha[:10]} :: {path} → {dest}   (mode: {mode}{', trusted owner' if trusted else ''})")
    for root, _, fs in os.walk(src):
        for f in fs:
            fp = os.path.join(root, f)
            print(f"  {os.path.relpath(fp, src)}  ({os.path.getsize(fp)} B)")
    print(f"review copy: {src}")
    if not allowed:
        why = ("mode is 'ask'" if mode == "ask" else "not reviewed yet (pass --reviewed after a Critic PASS)"
               if not a.reviewed else f"'{owner}' is not a trusted owner")
        print(f"\nNot installed: {why}. Ask the user, then re-run with --yes.")
        return
    if os.path.exists(dest):
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".git"))
    with open(os.path.join(dest, ".bubs-source"), "w") as w:
        w.write(f"{repo}@{sha}:{path}\n")
    print(f"installed {name} pinned at {sha[:10]}")


# ---------------------------------------------------------------- roles
AGENT_TEMPLATE = """---
name: bubs-{id}
description: {description}
{tools_line}model: {model}
---
{body}
"""


def _tools_line(tools, browser_tools=None, image_tools=None):
    """'inherit' (or '*') omits the tools line: the agent then gets every tool the session has, which can
    add tens of thousands of tokens of tool definitions to each run. '@browser' expands to the
    browser_tools setting: nothing by default (browser work runs Playwright through Bash), a list of
    browser MCP tool names, or 'inherit' for the old everything-included behaviour."""
    tools = str(tools).strip()
    extras = {"@browser": browser_tools, "@image": image_tools}
    if any(k in tools for k in extras):
        names = []
        for name in (x.strip() for x in tools.split(",")):
            if name not in extras:
                names.append(name)
                continue
            extra = extras[name] or []
            if isinstance(extra, str):
                extra = [extra] if extra.strip().lower() in ("inherit", "*") else [x.strip() for x in extra.split(",")]
            if any(str(x).strip().lower() in ("inherit", "*") for x in extra):
                return ""
            names += [x for x in extra if x]
        tools = ", ".join(dict.fromkeys(n for n in names if n))
    return "" if tools.lower() in ("inherit", "*", "") else f"tools: {tools}\n"


def sync_agents(out, skill_path=None, only=None):
    """skill_path: how agent bodies should refer to this skill folder (default: its real path).
    Generated plugin files (--builtin-only) never depend on the local config."""
    cfg = {} if BUILTIN_ONLY else load_config()
    browser_tools, image_tools = cfg.get("browser_tools"), cfg.get("image_tools")
    out = os.path.expanduser(out)
    os.makedirs(out, exist_ok=True)
    n = 0
    for rid, r in roster().items():
        if rid == "manager" or (only and rid not in only):
            continue
        body = r["body"].replace("$SKILL_DIR", skill_path or SKILL_ROOT)
        if r.get("skills"):  # hints, not dependencies: the agent works without them
            body += (f"\n\nIf any of these skills are installed, use them for this role: {r['skills']}. "
                     f"They're optional; do the work without them if they aren't there.")
        with open(os.path.join(out, f"bubs-{rid}.md"), "w") as f:
            desc = json.dumps(f"Bubs {r.get('team', 'custom')} role. {r.get('summary', '')}", ensure_ascii=False)
            f.write(AGENT_TEMPLATE.format(id=rid, description=desc,
                                          tools_line=_tools_line(r.get("tools", "Read, Write, Grep, Glob, Bash, WebSearch, WebFetch"),
                                                                 browser_tools, image_tools),
                                          model=r.get("model", "sonnet"), body=body))
        n += 1
    return n


def cmd_roles(a):
    if a.action == "list":
        team = None
        name = active_team()
        if name and not a.all:
            print(f"team: {name}  (all roles: roles list --all · change: team use <name>|none)")
        for rid, r in (roster() if a.all else active_roster()).items():
            if r.get("team") != team:
                team = r.get("team")
                print(f"\n[{team}]")
            print(f"  {r.get('emoji', '🤖')} {rid:16} {r.get('name', ''):10} {r.get('summary', '')}")
        return
    if a.action == "sync":
        global BUILTIN_ONLY
        BUILTIN_ONLY = a.builtin_only
        print(f"wrote {sync_agents(a.out, a.skill_path)} agent files → {os.path.expanduser(a.out)}")
        return
    if not a.id:
        sys.exit("give a role id")
    if a.action == "trust":  # a project role card that came with the folder; only with the user's yes
        path = os.path.join(project_roles_dir() or "", f"{a.id}.md")
        if not project_roles_dir() or not os.path.isfile(path):
            sys.exit(f"bubs: no project role card {a.id}.md in {project_roles_dir()}")
        _approve("role", *_role_parts(path))
        print(f"project role {a.id} approved on this computer: {path}")
        return
    if a.action == "remove":
        for d in roles_dirs()[1:]:  # user and project roles only
            p = os.path.join(d, f"{a.id}.md")
            if os.path.exists(p):
                os.remove(p)
                print(f"removed {p}")
                agent_file = os.path.join(os.path.expanduser(a.agents_dir), f"bubs-{a.id}.md")
                if os.path.exists(agent_file):
                    os.remove(agent_file)
                    print(f"removed {agent_file}")
                return
        sys.exit(f"no custom role '{a.id}' (built-in roles can't be removed; override them instead)")
    rid = a.id.lower().strip()
    if not rid.replace("-", "").isalnum():
        sys.exit("role id: letters, digits and hyphens only")
    body = a.prompt
    if a.prompt_file:
        with open(a.prompt_file) as f:
            body = f.read()
    if not body:
        sys.exit("give the role's instructions with --prompt \"...\" or --prompt-file FILE")
    d = roles_dirs()[-1] if a.scope == "project" else roles_dirs()[-2]
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{rid}.md")
    with open(path, "w") as f:
        f.write(f"""---
id: {rid}
name: {json.dumps(a.name or rid.title(), ensure_ascii=False)}
emoji: "{a.emoji}"
color: "{a.color}"
team: {a.team}
model: {a.model}
tools: {a.tools}
summary: {json.dumps(a.summary or body.splitlines()[0][:80], ensure_ascii=False)}
---
{body.strip()}
""")
    if a.scope == "project":  # written here, so it's approved here
        _approve("role", *_role_parts(path))
    print(f"added {a.emoji} {rid} → {path}")
    agents_dir = os.path.expanduser(a.agents_dir)
    sync_agents(agents_dir, only={rid})   # this role only: the built-in ones come with the plugin
    print(f"agent file → {os.path.join(agents_dir, f'bubs-{rid}.md')} (loads in a new Claude Code session; until "
          f"then brief a general-purpose agent with {path})")


# ---------------------------------------------------------------- teams
def cmd_team(a):
    teams, ros = load_teams(), roster()
    if a.action == "list":
        cur = active_team()
        for name, t in teams.items():
            mark = "●" if name == cur else " "
            emojis = "".join(ros.get(r, {}).get("emoji", "") for r in t["roles"])
            print(f"{mark} {name:17} {emojis}  {t['summary']}")
        print(f"\nactive: {cur or 'none (every role available)'}")
        return
    if a.action == "show":
        cur = active_team()
        print(f"team: {cur or 'none (every role available)'}")
        counts = team_counts()
        for rid, r in active_roster().items():
            c = counts.get(rid)
            print(f"  {r.get('emoji', '🤖')} {rid}" + (f"  ×{c[0]}–{c[1]}" if c and c[0] != c[1] else f"  ×{c[0]}" if c else ""))
        return
    if a.action == "save":
        if not (a.name and a.roles):
            sys.exit('usage: bubs.py team save <name> --roles a,b,c [--summary "..."]')
        roles = [r.strip() for r in a.roles.split(",") if r.strip()]
        unknown = [r for r in roles if r not in ros]
        if unknown:
            sys.exit(f"unknown roles: {', '.join(unknown)} (see roles list --all)")
        path = os.path.expanduser("~/.bubs/teams.json")
        custom = {}
        with contextlib.suppress(OSError, ValueError):
            with open(path) as f:
                custom = json.load(f)
        custom[a.name] = {"summary": a.summary or "custom team", "roles": roles}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(custom, f, indent=2)
        print(f"saved team {a.name}: {', '.join(roles)}")
        return
    # use
    if not a.name:
        sys.exit("usage: bubs.py team use <name>|none [--global]")
    name = None if a.name == "none" else a.name
    if name and name not in teams:
        sys.exit(f"no team '{name}'. Teams: {', '.join(teams)}")
    if a.globally:
        cfg = load_config()
        cfg["team"] = name
        save_config(cfg)
    else:
        os.makedirs(squad_dir(), exist_ok=True)
        with open(os.path.join(squad_dir(), "team"), "w") as f:
            f.write(name or "")
    where = "everywhere" if a.globally else "this project"
    print(f"team → {name or 'none (every role)'} for {where}")


# ---------------------------------------------------------------- setup
def cmd_setup(a):
    cfg = load_config()
    if a.install_mode:
        if a.install_mode not in INSTALL_MODES:
            sys.exit(f"install_mode must be one of {INSTALL_MODES}")
        cfg["install_mode"] = a.install_mode
        print(f"install mode → {a.install_mode}  ({save_config(cfg)})")
    if a.statusline:
        path = os.path.expanduser(a.settings)
        settings = {}
        if os.path.exists(path):
            try:
                with open(path) as f:
                    settings = json.load(f)
            except (ValueError, OSError) as e:
                sys.exit(f"bubs: {path} isn't valid JSON ({e}); fix or move it, then run this again. Nothing was changed.")
            if not isinstance(settings, dict):
                sys.exit(f"bubs: {path} doesn't hold a JSON object; nothing was changed.")
            shutil.copy(path, path + ".bubs-backup")
        cmd = f'python3 "{os.path.abspath(__file__)}" statusline'
        current = settings.get("statusLine", {}).get("command", "")
        if current and "bubs.py" not in current and not a.force:
            print(f"status line not changed: you already have one ({current}). Re-run with --force to replace it.")
        else:
            settings["statusLine"] = {"type": "command", "command": cmd}
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                json.dump(settings, f, indent=2)
            print(f"status-line bots on → {path} (restart Claude Code to see them)")
    if a.waker:
        cfg = load_config()
        cfg["waker"] = a.waker
        save_config(cfg)
        print(f"waker → {a.waker}")
        if a.waker == "claude-headless":
            print(f"⚠ this runs `claude -p` in the background when work needs the Captain, and that costs tokens. "
                  f"Caps: ${cfg.get('headless_max_budget_usd')} per wake (Claude Code's own estimate; it can "
                  f"overshoot), {cfg.get('headless_max_wakes_per_hour')} wakes/hour, {cfg.get('headless_timeout')}s "
                  f"timeout, tools limited to Read/Grep/Glob and this bubs.py. Change with bubs.py config set …")
        if a.waker == "claude-hook":
            print("Pending wake requests will appear in your open Claude Code session at the next prompt, session "
                  "start or subagent return. No extra model calls.")
    if not (a.install_mode or a.statusline or a.waker):
        print(json.dumps(cfg, indent=2))


# ---------------------------------------------------------------- cli
_ROLES_WARNED = []
QUIET_READS = False  # the status line, hooks and the widget must never print warnings


TASK_HELP = {  # `task <action> --help`: only what that action uses (agents lost turns reading all 30 flags)
    "add": 'task add "title" --agent ROLE [--id T1] [--accept "criterion"]… [--deps T0 [--deps-verified]]\n'
           '  [--ui | --minor | --review | --require GATE] [--from T1,T2] [--side-effects] [--max-attempts N]',
    "run": 'task run "title" --agent ROLE [same options as add]   register + start + assign + print the briefing\n'
           'task run --id T1.c1   start an existing task (e.g. a correction)   [--no-brief]',
    "close": 'task close T1 --by WHO --pass --evidence "what you measured, or paths/URLs"\n'
             'task close T1 --by WHO --fail --criterion "criterion" [--criterion …] --reason "one line" [--evidence …]\n'
             '  [--gate function|taste|security|user]  only when the task has gates\n'
             '  [--self-check "what you measured"]     a --minor task closed by its own agent\n'
             '  [--finding "problem elsewhere" [--finding-for T5]]   doesn\'t change this verdict\n'
             '  [--no-auto-approve]  a failing side-effect task\'s correction waits for task approve\n'
             'done + verify in one call; WHO must not be the task\'s agent (except --review and --minor)',
    "verify": "task verify T1 --by WHO --pass|--fail …   like close, for a task that is already done (see: task close --help)",
    "done": "task done T1   the agent says it finished: recorded as unverified",
    "fail": 'task fail T1 --reason "what went wrong" [--retry] [--category CATEGORY]',
    "start": "task start T1 [--lease SECONDS] [--force]   respects dependencies",
    "reconcile": "task reconcile T1 --outcome done|not-done|failed   a human resolves an interrupted task",
    "approve": "task approve T1   let a correction waiting for approval run",
    "deny": 'task deny T1 --reason "why"',
    "cancel": "task cancel T1", "heartbeat": "task heartbeat T1 [--lease SECONDS]",
    "show": "task show T1   the task, its verification and its events (JSON)",
    "list": "task list",
}


# ---------------------------------------------------------------- safe terminal output
# Titles, notes and check output can come from agents or from a downloaded project folder. Printed as they
# are, terminal control sequences in them could clear the screen, rewrite lines or retitle the window, and
# bidi overrides could make text read differently from what it is. Everything bubs.py prints goes through
# this filter: tab and newline stay, other control characters become visible symbols.
_UNSAFE = {c: chr(0x2400 + c) for c in range(0x20) if c not in (9, 10)}
_UNSAFE.update({0x7F: "\u2421", **{c: "\ufffd" for c in range(0x80, 0xA0)},
                **{c: "\ufffd" for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}})


def safe_text(s):
    return s.translate(_UNSAFE) if isinstance(s, str) else s


class _SafeStream:
    def __init__(self, stream):
        self._s = stream

    def write(self, s):
        return self._s.write(safe_text(s))

    def __getattr__(self, name):
        return getattr(self._s, name)


def _clean_argv(argv):
    """Bytes that aren't UTF-8 reach Python as lone surrogates, which can't be saved. Replace them."""
    return [a.encode("utf-8", "surrogateescape").decode("utf-8", "replace") if isinstance(a, str) else a
            for a in argv]


def main():
    sys.argv = _clean_argv(sys.argv)
    sys.stdout, sys.stderr = _SafeStream(sys.stdout), _SafeStream(sys.stderr)
    if len(sys.argv) >= 4 and sys.argv[1] == "task" and sys.argv[2] in TASK_HELP and \
            any(x in ("-h", "--help") for x in sys.argv[3:]):
        print("usage: bubs.py " + TASK_HELP[sys.argv[2]].replace("\ntask ", "\n       bubs.py task "))
        return
    with contextlib.suppress(AttributeError, ValueError):  # quiet exit when piped into head
        import signal
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    p = argparse.ArgumentParser(prog="bubs.py", description="Bubs control")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init"); s.add_argument("goal"); s.add_argument("--budget", type=int)
    s.add_argument("--one-agent", action="store_true",
                   help="no subagents: you play every role, so passes are recorded as self-checks, not verified")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("set"); s.add_argument("agent"); s.add_argument("state"); s.add_argument("task", nargs="?")
    s.add_argument("--tokens", type=int, default=0); s.set_defaults(fn=cmd_set)

    s = sub.add_parser("task", help="task ledger and lifecycle")
    s.add_argument("action", choices=["add", "run", "start", "done", "fail", "cancel", "heartbeat", "reconcile",
                                      "verify", "close", "approve", "deny", "show", "list"])
    s.add_argument("--minor", action="store_true", help="add/run: a small change, no design gate; self-check allowed")
    s.add_argument("--self-check", help="verify/close a --minor task yourself: say exactly what you measured")
    s.add_argument("--no-auto-approve", action="store_true",
                   help="verify/close --fail: a correction of a side-effect task waits for task approve")
    s.add_argument("--no-brief", action="store_true", help="run: don't print the briefing")
    s.add_argument("--review", action="store_true",
                   help="add/run: the task is a review or audit; its agent records the verdict on it with task close")
    s.add_argument("--from", dest="inputs", help="add/run: tasks whose reports this one works from, e.g. T1,T2 "
                                                 "(their findings go into the briefing)")
    s.add_argument("--finding", action="append",
                   help="verify/close: a separate problem found while checking (repeatable); doesn't change the verdict")
    s.add_argument("--finding-for", help="verify/close: the task the --finding belongs to (default: the Captain)")
    s.add_argument("title", nargs="?", default="", help="task title (add/run) or task id (everything else)")
    s.add_argument("--agent", default="manager"); s.add_argument("--id"); s.add_argument("--deps")
    s.add_argument("--tokens", type=int, default=0)
    s.add_argument("--measured", action="store_true", help="--tokens came from the provider, not an estimate")
    s.add_argument("--key", help="idempotency key: re-adding with the same key is a no-op")
    s.add_argument("--parent"); s.add_argument("--priority", type=int, default=0)
    s.add_argument("--max-attempts", type=int, default=3)
    s.add_argument("--deadline", type=int, help="seconds from now")
    s.add_argument("--side-effects", action="store_true",
                   help="task changes things outside the ledger (files, APIs); interrupted runs need a human check")
    s.add_argument("--lease", type=int, default=DEFAULT_LEASE, help="seconds before an unfinished run counts as interrupted")
    s.add_argument("--retry", action="store_true", help="fail: schedule a retry if attempts remain")
    s.add_argument("--category", choices=K.FAILURE_CATEGORIES); s.add_argument("--reason")
    s.add_argument("--outcome", choices=["done", "not-done", "failed"])
    s.add_argument("--force", action="store_true", help="start/done even if dependencies aren't finished")
    s.add_argument("--accept", action="append", help="add: an acceptance criterion (repeatable)")
    s.add_argument("--max-corrections", type=int, help="add: correction tasks allowed before escalating")
    s.add_argument("--by", help="verify: who checked it (must not be the task's agent; 'human' allowed)")
    s.add_argument("--pass", dest="result_pass", action="store_true", help="verify: the work meets its criteria")
    s.add_argument("--fail", dest="result_fail", action="store_true", help="verify: it doesn't")
    s.add_argument("--evidence", help="verify: test run, file path, URL or log the verdict rests on (stored, never opened)")
    s.add_argument("--criterion", action="append", help="verify --fail: an acceptance criterion that failed (repeatable)")
    s.add_argument("--assign", help="verify --fail: agent for the correction task (default: the original agent)")
    s.add_argument("--gate", help="verify: which check this is, e.g. function or taste (default: function)")
    s.add_argument("--ui", action="store_true", help="add: UI work, needs the function AND taste checks to be verified")
    s.add_argument("--deps-verified", action="store_true",
                   help="add/run: wait until dependencies are VERIFIED, not just done (e.g. an approved brief)")
    s.add_argument("--require", dest="gate_add", action="append",
                   help="add: a check this task needs before it counts as verified (repeatable)")
    s.set_defaults(fn=cmd_task)

    s = sub.add_parser("recover", help="handle interrupted, expired or overdue tasks"); s.set_defaults(fn=cmd_recover)
    s = sub.add_parser("agent", help="agent sessions: spawn, run, checkpoint, shutdown, select …")
    s.add_argument("action", choices=["spawn", "run", "block", "idle", "checkpoint", "shutdown", "fail",
                                      "report", "list", "show", "select"])
    s.add_argument("--status", choices=["done", "failed"], help="report: outcome")
    s.add_argument("--summary"); s.add_argument("--evidence"); s.add_argument("--files"); s.add_argument("--tests")
    s.add_argument("--retry", action="store_true", help="report --status failed: schedule a retry if attempts remain")
    s.add_argument("id", nargs="?", help="session id, e.g. developer-1")
    s.add_argument("--role"); s.add_argument("--task")
    s.add_argument("--capability", help="select: comma-separated capabilities needed")
    s.add_argument("--note", help="checkpoint: what happened / where things stand")
    s.add_argument("--next", help="checkpoint: the exact next action")
    s.add_argument("--reason")
    s.add_argument("--actual", metavar="HOST_REF",
                   help="the host really started/ended this session (pass its id); default is a logical record")
    s.add_argument("--all", action="store_true", help="list: include dormant sessions")
    s.set_defaults(fn=cmd_agent)

    s = sub.add_parser("brief", help="compact startup briefing for the agent working on a task")
    s.add_argument("task"); s.add_argument("--session", help="agent session id (default: the one on the task)")
    s.add_argument("--budget", type=int, help="estimated-token cap (default: config briefing_budget, 1500)")
    s.add_argument("--instruction", help="the user's latest message, if it matters for this task")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_brief)

    s = sub.add_parser("event", help="record an event (see the registry in bubs_events.py)")
    s.add_argument("action", choices=["emit"]); s.add_argument("type")
    s.add_argument("--task"); s.add_argument("--summary"); s.add_argument("--session")
    s.set_defaults(fn=cmd_event)
    s = sub.add_parser("dispatch", help="turn new events into a Captain wake request and deliver it")
    s.add_argument("--waker", choices=list(EV.WAKERS))
    s.add_argument("--watch", type=float, metavar="SECONDS", help="keep running, dispatching every N seconds")
    s.add_argument("--max-runs", type=int, help="with --watch: stop after N runs")
    s.set_defaults(fn=cmd_dispatch)
    s = sub.add_parser("wake", help="wake requests: list, show, ack")
    s.add_argument("action", choices=["list", "show", "ack"]); s.add_argument("id", nargs="?")
    s.add_argument("--all", action="store_true"); s.add_argument("--note"); s.set_defaults(fn=cmd_wake)
    s = sub.add_parser("captain", help="the Captain's wake/decide/dispatch/sleep cycle")
    s.add_argument("action", choices=["status", "wake", "decide", "dispatch", "sleep", "fail"])
    s.add_argument("--request", help="wake: a specific wake request (default: the most urgent)")
    s.add_argument("--note", help="sleep: checkpoint note for captain memory")
    s.add_argument("--ack", action="store_true", help="sleep: acknowledge the wake request handled")
    s.add_argument("--reason"); s.set_defaults(fn=cmd_captain)

    s = sub.add_parser("probe", help="measure a page once for every reviewer: overflow, contrast, targets, errors")
    s.add_argument("url"); s.add_argument("--widths", default="375,1440"); s.add_argument("--out")
    s.add_argument("--task", help="the task this probe is for (journal only)")
    s.add_argument("--serve", help='start this dev server first and stop it after, e.g. "npm run dev"')
    s.add_argument("--wait", type=float, default=30, help="--serve: seconds to wait for the URL (default 30)")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_probe)

    s = sub.add_parser("frames", help="check a frame-sequence folder: numbering, sizes, weight, speed")
    s.add_argument("action", choices=["check", "sheet"]); s.add_argument("folder")
    s.add_argument("--every", type=int, help="sheet: show every Nth frame (default: all up to 36 frames, else every 6th)")
    s.add_argument("--fps", type=float, default=12); s.add_argument("--px-per-frame", type=float, default=12)
    s.add_argument("--budget-kb", type=int, default=4096, help="total weight allowed (default 4 MB)")
    s.add_argument("--max-frame-kb", type=int, default=300); s.set_defaults(fn=cmd_frames)

    s = sub.add_parser("brief-check", help="lint a discovery brief: screenshots and dated sources")
    s.add_argument("file"); s.set_defaults(fn=cmd_brief_check)

    s = sub.add_parser("cost", help="real subagent token use per task and agent")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_cost)

    s = sub.add_parser("finding", help="rule on a reviewer's finding so it isn't re-reported")
    s.add_argument("action", choices=["rule"]); s.add_argument("finding")
    s.add_argument("--disposition", required=True, choices=list(DISPOSITIONS)); s.add_argument("--reason")
    s.add_argument("--by"); s.add_argument("--task"); s.set_defaults(fn=cmd_finding)

    s = sub.add_parser("check", help="saved, repeatable checks: add, run, list, remove, trust")
    s.add_argument("action", choices=["add", "run", "list", "remove", "trust"]); s.add_argument("name", nargs="?")
    s.add_argument("--cmd", help='add: the command, e.g. "npx playwright test tests/zoom.spec.ts"')
    s.add_argument("--desc"); s.add_argument("--by"); s.add_argument("--all", action="store_true")
    s.add_argument("--task", help="run: the task these results belong to"); s.set_defaults(fn=cmd_check)

    s = sub.add_parser("browser", help="browser leases so parallel agents never share one")
    s.add_argument("action", choices=["claim", "release", "list"]); s.add_argument("name", nargs="?")
    s.add_argument("--agent", help="the agent session holding it, e.g. qa-tester-2"); s.set_defaults(fn=cmd_browser)

    s = sub.add_parser("project", help="stable project identity")
    s.add_argument("action", nargs="?", choices=["show", "fork"], default="show")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_project)

    s = sub.add_parser("memory", help="project, captain and per-agent memory")
    s.add_argument("action", choices=["add", "list", "show", "supersede", "stale", "confirm", "versions", "trust"])
    s.add_argument("arg1", nargs="?"); s.add_argument("arg2", nargs="?")
    s.add_argument("--kind", choices=M.KINDS, help="add: the kind of record (default note); list: same as --for-kind")
    s.add_argument("--scope", default="project", help="project | captain | agent:<id>")
    s.add_argument("--by", default="human", help="who is recording it: human, or an agent id")
    s.add_argument("--status", choices=M.STATUSES)
    s.add_argument("--source", help="where it came from: file, URL, task id, 'user message'")
    s.add_argument("--confidence", type=float); s.add_argument("--tags"); s.add_argument("--task")
    s.add_argument("--expires", type=float, help="days until this record expires")
    s.add_argument("--reason", help="stale: why it no longer holds")
    s.add_argument("--everywhere", action="store_true",
                   help="add --kind taste: also remember this taste note for future projects (~/.bubs)")
    s.add_argument("--all", action="store_true",
                   help="list: include superseded, stale and expired; trust: every note from the project folder")
    s.add_argument("--json", action="store_true"); s.add_argument("--limit", type=int)
    s.add_argument("--grep"); s.add_argument("--for-kind", dest="kind_filter", choices=M.KINDS)
    s.add_argument("--for-status", dest="status_filter")
    s.add_argument("--in", dest="scope_filter", help="list: only this scope")
    s.set_defaults(fn=cmd_memory)

    s = sub.add_parser("events", help="show the execution journal")
    s.add_argument("--limit", type=int, default=30); s.add_argument("--task"); s.set_defaults(fn=cmd_events)

    s = sub.add_parser("report"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_report)
    sub.add_parser("statusline").set_defaults(fn=cmd_statusline)
    sub.add_parser("hook").set_defaults(fn=cmd_hook)
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8765); s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("projects", help="the Bubs jobs on this computer, as Bubs Desktop lists them")
    s.add_argument("action", nargs="?", choices=["list", "forget"], default="list")
    s.add_argument("id", nargs="?"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_projects)

    s = sub.add_parser("skills"); s.add_argument("action", choices=["suggest", "search", "install"])
    s.add_argument("query", help="the task (suggest), keywords (search) or owner/repo (install)")
    s.add_argument("--json", action="store_true", help="suggest: machine-readable")
    s.add_argument("path", nargs="?", default="", help="skill folder inside the repo (install)")
    s.add_argument("--limit", type=int, default=8); s.add_argument("--dest", default="~/.claude/skills")
    s.add_argument("--yes", action="store_true", help="the user explicitly approved")
    s.add_argument("--reviewed", action="store_true", help="the critic passed it; install_mode decides")
    s.set_defaults(fn=cmd_skills)

    s = sub.add_parser("roles", help="list, add, remove, sync or trust roles")
    s.add_argument("action", choices=["list", "add", "remove", "sync", "trust"])
    s.add_argument("id", nargs="?"); s.add_argument("--name"); s.add_argument("--emoji", default="🤖")
    s.add_argument("--color", default="#8e8aa8"); s.add_argument("--team", default="custom")
    s.add_argument("--model", default="sonnet"); s.add_argument("--summary")
    s.add_argument("--tools", default="Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch")
    s.add_argument("--prompt"); s.add_argument("--prompt-file")
    s.add_argument("--scope", choices=["user", "project"], default="user")
    s.add_argument("--agents-dir", default="~/.claude/agents")
    s.add_argument("--out", default="~/.claude/agents")
    s.add_argument("--skill-path", help="path agents should use for this skill, e.g. ${CLAUDE_PLUGIN_ROOT}/skills/bubs")
    s.add_argument("--builtin-only", action="store_true", help="sync only the built-in roles (for packaging)")
    s.add_argument("--all", action="store_true", help="list every role, not just the active team")
    s.set_defaults(fn=cmd_roles)

    s = sub.add_parser("team", help="team presets: list, show, use, save")
    s.add_argument("action", choices=["list", "show", "use", "save"]); s.add_argument("name", nargs="?")
    s.add_argument("--roles"); s.add_argument("--summary")
    s.add_argument("--global", dest="globally", action="store_true"); s.set_defaults(fn=cmd_team)

    s = sub.add_parser("setup", help="choose install mode, turn on status-line bots")
    s.add_argument("--install-mode", choices=list(INSTALL_MODES)); s.add_argument("--statusline", action="store_true")
    s.add_argument("--waker", choices=list(EV.WAKERS), help="how the Captain is woken (claude-headless spends tokens)")
    s.add_argument("--settings", default="~/.claude/settings.json"); s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_setup)

    s = sub.add_parser("config"); s.add_argument("action", nargs="?", choices=["show", "set"], default="show")
    s.add_argument("key", nargs="?"); s.add_argument("value", nargs="?"); s.set_defaults(fn=cmd_config)

    a = p.parse_args()
    if a.cmd == "memory":  # add "<text>" | supersede <id> "<text>" | show/stale <id>
        a.text, a.record = ((a.arg1, None) if a.action in ("add", "versions") else
                            (a.arg2, a.arg1) if a.action == "supersede" else (None, a.arg1))
    global QUIET_READS
    QUIET_READS = a.cmd in ("hook", "statusline", "serve", "widget")
    try:
        a.fn(a)
    except K.NewerStateError as e:
        if a.cmd == "hook":
            return  # hooks always exit 0
        sys.exit(f"bubs: {e}")
    except K.InvalidVerification as e:  # untrusted text refused (too long, not text): nothing was saved
        if a.cmd == "hook":
            return
        print(f"bubs: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
