#!/usr/bin/env python3
"""Bubs: ledger, live status, hooks, status line, corner-widget server, and skill scout.

Standard library only. State lives in ./.bubs/state.json (override with BUBS_DIR).

  bubs.py init "goal" [--budget 60000]
  bubs.py set <agent> <idle|thinking|working|done|error> ["task text"] [--tokens N]
  bubs.py task add "title" --agent researcher [--id T1] [--deps T0,T2]
  bubs.py task done|fail <id> [--tokens N]
  bubs.py report [--json]
  bubs.py statusline                # for Claude Code's statusLine
  bubs.py hook                      # for Claude Code hooks (reads JSON on stdin)
  bubs.py serve [--port 8765]       # corner widget at http://localhost:8765
  bubs.py skills search "kw" [--limit 8]
  bubs.py skills install owner/repo path/to/skill [--dest DIR] [--reviewed | --yes]
  bubs.py config [set <key> <value>]   # install_mode: ask | trusted | direct
"""
import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(os.path.dirname(HERE), "ui")

SKILL_ROOT = os.path.dirname(HERE)
TEAM_ORDER = ["core", "strategy", "product", "engineering", "growth", "operations"]


BUILTIN_ONLY = False


def roles_dirs():
    """Built-in roles, then user-wide, then project roles. Later ones override earlier ones."""
    if BUILTIN_ONLY:
        return [os.path.join(SKILL_ROOT, "roles")]
    return [os.path.join(SKILL_ROOT, "roles"),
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
            meta[k.strip()] = v.strip().strip('"').strip("'")
    meta.setdefault("id", os.path.splitext(os.path.basename(path))[0])
    meta["body"] = body.strip()
    meta["path"] = path
    return meta


def roster():
    roles = {"manager": {"id": "manager", "name": "Captain", "emoji": "🧠", "color": "#7c5cff",
                         "team": "lead", "summary": "Plans, delegates, verifies"}}
    for d in roles_dirs():
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                if fn.endswith(".md"):
                    with contextlib.suppress(Exception):
                        c = parse_card(os.path.join(d, fn))
                        if c:
                            roles[c["id"]] = c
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
DEFAULT_BUDGET = 60000
CONFIG_PATH = os.environ.get("BUBS_CONFIG") or os.path.expanduser("~/.bubs/config.json")
DEFAULT_CONFIG = {
    "install_mode": "trusted",  # ask | trusted | direct
    "trusted_owners": ["anthropics", "openai", "microsoft", "google", "vercel-labs"],
    "budget": DEFAULT_BUDGET,
}
INSTALL_MODES = ("ask", "trusted", "direct")


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    with contextlib.suppress(OSError, ValueError):
        with open(CONFIG_PATH) as f:
            cfg.update(json.load(f))
    return cfg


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
        if a.key == "trusted_owners":
            val = [v.strip() for v in val.split(",") if v.strip()]
        cfg[a.key] = val
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)
    print(json.dumps(cfg, indent=2))


# ---------------------------------------------------------------- state io
def squad_dir():
    return os.environ.get("BUBS_DIR") or os.path.join(os.getcwd(), ".bubs")


def state_path():
    return os.path.join(squad_dir(), "state.json")


def fresh_state(goal="", budget=None):
    now = time.time()
    budget = budget or load_config().get("budget", DEFAULT_BUDGET)
    return {
        "goal": goal,
        "budget": budget,
        "started": now,
        "agents": {k: {"state": "idle", "task": "", "tokens": 0, "updated": now} for k in roster()},
        "tasks": [],
        "events": [],
    }


def load():
    try:
        with open(state_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return fresh_state()


@contextlib.contextmanager
def mutate():
    os.makedirs(squad_dir(), exist_ok=True)
    lock = open(os.path.join(squad_dir(), ".lock"), "w")
    try:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        st = load()
        yield st
        tmp = state_path() + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=1)
        os.replace(tmp, state_path())
    finally:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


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
    done = sum(1 for t in st["tasks"] if t["status"] == "done")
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
    with mutate() as st:
        st.clear()
        st.update(fresh_state(a.goal, a.budget))
        st["agents"]["manager"]["state"] = "thinking"
        st["agents"]["manager"]["task"] = "planning"
        log(st, f"bubs started: {a.goal}")
    print(f"bubs ready · goal: {a.goal} · budget {fmt_k(a.budget)} · state {state_path()}")


def cmd_set(a):
    if a.state not in STATES:
        sys.exit(f"state must be one of {STATES}")
    with mutate() as st:
        agent = set_agent(st, a.agent, a.state, a.task, a.tokens)
    print(f"{agent}: {a.state}")


def cmd_task(a):
    with mutate() as st:
        if a.action == "add":
            tid = a.id or f"T{len(st['tasks']) + 1}"
            if not st["goal"]:
                st["goal"] = a.title
            agent = norm_agent(a.agent)
            st["tasks"].append({"id": tid, "title": a.title, "agent": agent, "status": "todo",
                                "deps": [d for d in (a.deps or "").split(",") if d],
                                "tokens": 0, "created": time.time()})
            log(st, f"{tid} [{agent}] {a.title}")
            print(tid)
            return
        task = next((t for t in st["tasks"] if t["id"] == a.title), None)
        if not task:
            sys.exit(f"no task {a.title}")
        task["status"] = "done" if a.action == "done" else "error"
        task["tokens"] += int(a.tokens or 0)
        set_agent(st, task["agent"], task["status"], f"{task['id']}: {task['title']}", a.tokens)
        print(f"{task['id']} {task['status']}")


def cmd_report(a):
    st = load()
    m = metrics(st)
    if a.json:
        print(json.dumps({"goal": st["goal"], "metrics": m, "agents": st["agents"],
                          "tasks": st["tasks"]}, indent=1))
        return
    ros = roster()
    chips = " ".join(f"{ros.get(t['agent'], {}).get('emoji', '🤖')}{t['id']} "
                     f"{'✅' if t['status'] == 'done' else '❌' if t['status'] == 'error' else '⏳'}"
                     for t in st["tasks"])
    if m["tokens_used"]:
        tail = (f"  |  tokens {fmt_k(m['tokens_used'])} / {fmt_k(m['budget'])}"
                f"  |  efficiency {m['efficiency']} tasks/10k  |  mode {m['mode']}")
    else:
        tail = f"  |  tasks {m['tasks_done']}/{m['tasks_total']}"
    print(f"bubs: {chips or '(solo)'}{tail}")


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
    print(f"{' '.join(bots)}  {bar} {fmt_k(m['tokens_used'])}/{fmt_k(m['budget'])}  "
          f"⚡{m['efficiency']}  ✓{m['tasks_done']}/{m['tasks_total']}")


def _usage_tokens(resp):
    """Best-effort token count from a Task/Agent tool response."""
    if isinstance(resp, dict):
        for k in ("totalTokens", "total_tokens", "tokens"):
            if isinstance(resp.get(k), (int, float)):
                return int(resp[k])
        u = resp.get("usage")
        if isinstance(u, dict):
            return int(sum(v for k, v in u.items() if "tokens" in k and isinstance(v, (int, float))))
        text = json.dumps(resp)
    else:
        text = str(resp or "")
    return len(text) // 4  # rough fallback: ~4 chars per token of returned text


def cmd_hook(a):
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return
    name = ev.get("hook_event_name", "")
    tool = ev.get("tool_name", "")
    with mutate() as st:
        if name == "UserPromptSubmit":
            set_agent(st, "manager", "thinking", "planning")
        elif tool in ("Task", "Agent") and name in ("PreToolUse", "PostToolUse"):
            ti = ev.get("tool_input") or {}
            agent = ti.get("subagent_type") or "builder"
            desc = ti.get("description") or (ti.get("prompt") or "")[:60]
            if name == "PreToolUse":
                set_agent(st, agent, "working", desc)
                set_agent(st, "manager", "working", "delegating")
            else:
                set_agent(st, agent, "done", desc, _usage_tokens(ev.get("tool_response")))
        elif name == "Stop":
            set_agent(st, "manager", "done", "delivered")


def cmd_serve(a):
    import http.server

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kw):
            super().__init__(*args, directory=UI_DIR, **kw)

        def do_GET(self):
            if self.path.split("?")[0] == "/status.json":
                st = load()
                body = json.dumps({"goal": st["goal"], "metrics": metrics(st), "agents": st["agents"],
                                   "tasks": st["tasks"][-12:], "events": st["events"][-8:],
                                   "roster": public_roster()}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/":
                self.path = "/widget.html"
            super().do_GET()

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H)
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


def cmd_skills(a):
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
    mode, owner = cfg.get("install_mode", "trusted"), repo.split("/")[0].lower()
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
description: Bubs {team} role. {summary}
tools: {tools}
model: {model}
---
{body}
"""


def sync_agents(out, skill_path=None):
    """skill_path: how agent bodies should refer to this skill folder (default: its real path)."""
    out = os.path.expanduser(out)
    os.makedirs(out, exist_ok=True)
    n = 0
    for rid, r in roster().items():
        if rid == "manager":
            continue
        body = r["body"].replace("$SKILL_DIR", skill_path or SKILL_ROOT)
        with open(os.path.join(out, f"bubs-{rid}.md"), "w") as f:
            f.write(AGENT_TEMPLATE.format(id=rid, team=r.get("team", "custom"), summary=r.get("summary", ""),
                                          tools=r.get("tools", "Read, Write, Grep, Glob, Bash, WebSearch, WebFetch"),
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
    if a.action == "remove":
        for d in roles_dirs()[1:]:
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
    d = roles_dirs()[2] if a.scope == "project" else roles_dirs()[1]
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{rid}.md")
    with open(path, "w") as f:
        f.write(f"""---
id: {rid}
name: {a.name or rid.title()}
emoji: "{a.emoji}"
color: "{a.color}"
team: {a.team}
model: {a.model}
tools: {a.tools}
summary: {a.summary or body.splitlines()[0][:80]}
---
{body.strip()}
""")
    print(f"added {a.emoji} {rid} → {path}")
    agents_dir = os.path.expanduser(a.agents_dir)
    if os.path.isdir(agents_dir):
        sync_agents(agents_dir)
        print(f"synced agent files → {agents_dir}")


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
        for rid, r in active_roster().items():
            print(f"  {r.get('emoji', '🤖')} {rid}")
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
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)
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
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)
        print(f"install mode → {a.install_mode}  ({CONFIG_PATH})")
    if a.statusline:
        path = os.path.expanduser(a.settings)
        settings = {}
        if os.path.exists(path):
            with open(path) as f:
                settings = json.load(f)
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
    if not (a.install_mode or a.statusline):
        print(json.dumps(cfg, indent=2))


# ---------------------------------------------------------------- cli
def main():
    with contextlib.suppress(AttributeError, ValueError):  # quiet exit when piped into head
        import signal
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    p = argparse.ArgumentParser(prog="bubs.py", description="Bubs control")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init"); s.add_argument("goal"); s.add_argument("--budget", type=int)
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("set"); s.add_argument("agent"); s.add_argument("state"); s.add_argument("task", nargs="?")
    s.add_argument("--tokens", type=int, default=0); s.set_defaults(fn=cmd_set)

    s = sub.add_parser("task"); s.add_argument("action", choices=["add", "done", "fail"])
    s.add_argument("title", help="task title (add) or task id (done/fail)")
    s.add_argument("--agent", default="manager"); s.add_argument("--id"); s.add_argument("--deps")
    s.add_argument("--tokens", type=int, default=0); s.set_defaults(fn=cmd_task)

    s = sub.add_parser("report"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_report)
    sub.add_parser("statusline").set_defaults(fn=cmd_statusline)
    sub.add_parser("hook").set_defaults(fn=cmd_hook)
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8765); s.set_defaults(fn=cmd_serve)

    s = sub.add_parser("skills"); s.add_argument("action", choices=["search", "install"])
    s.add_argument("query", help="keywords (search) or owner/repo (install)")
    s.add_argument("path", nargs="?", default="", help="skill folder inside the repo (install)")
    s.add_argument("--limit", type=int, default=8); s.add_argument("--dest", default="~/.claude/skills")
    s.add_argument("--yes", action="store_true", help="the user explicitly approved")
    s.add_argument("--reviewed", action="store_true", help="the critic passed it; install_mode decides")
    s.set_defaults(fn=cmd_skills)

    s = sub.add_parser("roles", help="list, add, remove or sync roles")
    s.add_argument("action", choices=["list", "add", "remove", "sync"])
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
    s.add_argument("--settings", default="~/.claude/settings.json"); s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_setup)

    s = sub.add_parser("config"); s.add_argument("action", nargs="?", choices=["show", "set"], default="show")
    s.add_argument("key", nargs="?"); s.add_argument("value", nargs="?"); s.set_defaults(fn=cmd_config)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
