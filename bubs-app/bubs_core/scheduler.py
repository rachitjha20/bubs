"""Who runs what, and when: workload scoring, task priority, worker eligibility and resource limits.

Pure functions plus one small class; the orchestrator's dispatcher calls them and the board (board.py) makes
each choice stick with an atomic claim. Nothing here calls a model or writes the database.

A *worker* is a named slot that plays one or more role cards. By default each role in a plan gets enough
workers that ``workers x max_active_per_worker`` covers ``max_concurrent``, so the default allows as much
parallel work per role as Bubs always did; extra workers (``scheduler.workers`` in config) add named slots,
optionally for several roles. A worker never takes a task of a role it doesn't list.

Workload score of worker w for task t (lower is better; the formula is in docs/SCHEDULING.md):

    load(w)   = W_active   x sum of complexity of w's in-progress tasks
              + W_reserved x sum of complexity of tasks claimed by w but not started yet
              + W_failure  x failure rate of w (Laplace-smoothed, from this run's history)
              + W_slow     x how much slower than its role's average w has been (0 to 2)
              + W_util     x active / max_active
    score(w,t)= load(w) + W_match x (1 - capability match of w for t's role)

Task priority (higher goes first):

    priority(t) = W_priority x plan priority (low 0, normal 1, high 2, or a number 0-10)
                + W_unblocks x number of tasks that (directly or not) wait for t
                + W_age      x minutes t has been ready
                + W_rework   x 1 for a correction task
                + W_deadline x urgency of t's deadline (1 / hours left, at most 10)
"""
import datetime as dt
import math
import os
import time

from . import config as _config

DEFAULTS = {
    "max_concurrent": 0,             # 0 = the app's "parallel" setting
    "max_active_per_worker": 2,
    "workers_per_role": 0,           # 0 = enough to cover max_concurrent
    "workers": [],                   # extra named workers: [{"id", "roles": [...], "max_active"}]
    "class_limits": {"light": 0, "file": 0, "development": 0, "local_llm": 1},   # 0 = no extra limit
    "role_classes": {},              # {"role id": "light" | "file" | "development"}
    "weights": {"active": 1.0, "reserved": 0.5, "failure": 1.0, "slow": 0.5, "util": 0.5, "match": 1.0},
    "priority_weights": {"priority": 10.0, "unblocks": 1.0, "age": 0.1, "rework": 2.0, "deadline": 5.0},
    "complexity": {"small": 0.6, "medium": 1.0, "large": 1.6, "per_100_words": 0.25,
                   "correction": 0.8, "review": 0.7},
    "lease_grace_seconds": 5,        # added to a task's deadline to make its lease
    "lease_retries": 0,              # times a task whose lease ran out goes back to pending (0 = it fails)
    "retry_backoff_seconds": 1.0,    # first wait before a task retry; doubles, at most 30 s
    "heartbeat_seconds": 5,
    "scheduling_interval": 0.2,      # seconds between checks when no event arrives
    "max_rework": 1,                 # correction rounds a critic can ask for before a person must decide
    "min_free_memory_mb": 0,         # 0 = off. Below this, only one task runs at a time
    "max_load_per_cpu": 0.0,         # 0 = off. Above this 1-minute load per CPU, only one task runs
}
WHOLE = {"max_concurrent", "max_active_per_worker", "workers_per_role", "lease_retries", "max_rework",
         "heartbeat_seconds", "min_free_memory_mb"}
CLASSES = ("light", "file", "development", "local_llm")
PRIORITY_WORDS = {"low": 0.0, "normal": 1.0, "medium": 1.0, "high": 2.0, "urgent": 3.0}
LOCAL_PROVIDERS = ("ollama", "lmstudio")
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "[::1]", "0.0.0.0")


def settings(cfg):
    """The scheduler settings: DEFAULTS with the user's ``scheduler`` object laid over them (nested dicts
    merge key by key), so a config without the key behaves as before."""
    mine = (cfg or {}).get("scheduler") or {}
    out = {}
    for k, v in DEFAULTS.items():
        if isinstance(v, dict):
            out[k] = {**v, **(mine.get(k) or {})}
        else:
            out[k] = mine.get(k, v)
    return out


def validate(value):
    """Errors in a ``scheduler`` config object (an empty list means it is fine)."""
    errors = []
    if not isinstance(value, dict):
        return ["scheduler must be an object"]
    for k, v in value.items():
        if k not in DEFAULTS:
            errors.append(f"scheduler.{k} is not a setting (known: {', '.join(DEFAULTS)})")
            continue
        d = DEFAULTS[k]
        if k == "workers":
            if not isinstance(v, list) or len(v) > 64:
                errors.append("scheduler.workers must be a list of at most 64 workers")
                continue
            seen = set()
            for w in v:
                if not isinstance(w, dict) or set(w) - {"id", "roles", "max_active"} or not isinstance(w.get("id"), str) \
                        or not w["id"].strip() or len(w["id"]) > 40 or not isinstance(w.get("roles"), list) \
                        or not w["roles"] or not all(isinstance(r, str) and r for r in w["roles"]):
                    errors.append('each scheduler worker is {"id": "name", "roles": ["role id", ...], "max_active": n}')
                    continue
                if w["id"] in seen:
                    errors.append(f"scheduler worker {w['id']!r} is listed twice")
                seen.add(w["id"])
                if "max_active" in w and not (_int(w["max_active"]) and 1 <= w["max_active"] <= 32):
                    errors.append(f"scheduler worker {w['id']}: max_active must be 1 to 32")
        elif k == "role_classes":
            if not isinstance(v, dict) or not all(isinstance(c, str) and c in CLASSES[:3] for c in v.values()):
                errors.append("scheduler.role_classes maps role ids to light, file or development")
        elif isinstance(d, dict):
            if not isinstance(v, dict) or set(v) - set(d):
                errors.append(f"scheduler.{k} takes only: {', '.join(d)}")
            elif not all(_num(x) and 0 <= x <= 1000 for x in v.values()):
                errors.append(f"scheduler.{k} values must be numbers from 0 to 1000")
        elif isinstance(d, bool) or not _num(v):
            errors.append(f"scheduler.{k} must be a number")
        else:
            lo, hi = {"max_concurrent": (0, 64), "max_active_per_worker": (1, 32), "workers_per_role": (0, 16),
                      "lease_retries": (0, 5), "max_rework": (0, 5), "heartbeat_seconds": (1, 60),
                      "scheduling_interval": (0.05, 5), "retry_backoff_seconds": (0, 60),
                      "lease_grace_seconds": (0, 600), "min_free_memory_mb": (0, 1_000_000),
                      "max_load_per_cpu": (0, 64)}[k]
            if not lo <= v <= hi:
                errors.append(f"scheduler.{k} must be from {lo} to {hi}")
            elif k in WHOLE and not _int(v):
                errors.append(f"scheduler.{k} must be a whole number")
    return errors


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _int(x):
    return isinstance(x, int) and not isinstance(x, bool)


# ---------------------------------------------------------------------------------------------- workers
def build_workers(s, roles_needed, max_concurrent):
    """The run's workers: [{"id", "roles", "max_active"}]. Configured workers come first; then each needed role
    gets automatic workers ("<role>-1", ...) unless configured workers already cover it."""
    per = int(s["max_active_per_worker"])
    out, covered = [], set()
    for w in s.get("workers") or []:
        roles = [r for r in w["roles"] if r in roles_needed]
        if roles:
            out.append({"id": w["id"], "roles": list(w["roles"]), "max_active": int(w.get("max_active") or per)})
            covered.update(roles)
    n = int(s["workers_per_role"]) or max(1, math.ceil(max_concurrent / per))
    for r in roles_needed:
        if r in covered:
            continue
        for k in range(1, n + 1):
            out.append({"id": f"{r}-{k}", "roles": [r], "max_active": per})
    return out


def match(worker, role):
    """How well a worker fits a role: 1.0 for its first (main) role, 0.7 for a role it also lists, 0 otherwise."""
    roles = worker["roles"]
    if role not in roles:
        return 0.0
    return 1.0 if roles[0] == role else 0.7


# ---------------------------------------------------------------------------------------------- tasks
def resource_class(s, role, roles_catalog, plan):
    """light, file or development. A role may be set in role_classes; engineering roles are development;
    tasks of a run with attached documents are file work; everything else is light."""
    explicit = (s.get("role_classes") or {}).get(role)
    if explicit in CLASSES[:3]:
        return explicit
    card = roles_catalog.get(role) or {}
    if _config.group_of(card) == "engineering":
        return "development"
    if plan.get("documents"):
        return "file"
    return "light"


def complexity(s, task, card, kind="work"):
    """Estimated relative effort of a task: the role card's model size, the task's length, its kind, and an
    optional ``complexity`` multiplier in the plan (0.1 to 10)."""
    c = s["complexity"]
    base = float(c.get((card or {}).get("size") or "medium", c["medium"]))
    words = len(str(task.get("task", "")).split())
    base *= 1 + float(c["per_100_words"]) * min(words / 100, 4)
    if kind == "correction":
        base *= float(c["correction"])
    elif kind in ("review", "re-review"):
        base *= float(c["review"])
    mult = task.get("complexity")
    if _num(mult) and 0.1 <= mult <= 10:
        base *= mult
    return round(base, 3)


def plan_priority(task):
    p = task.get("priority")
    if isinstance(p, str):
        return PRIORITY_WORDS.get(p.strip().lower(), 1.0)
    if _num(p):
        return max(0.0, min(10.0, float(p)))
    return 1.0


def downstream(plan):
    """For each task, how many tasks wait for it, directly or through others."""
    kids = {t["id"]: [] for t in plan["tasks"]}
    for t in plan["tasks"]:
        for d in t.get("deps", []):
            kids.setdefault(d, []).append(t["id"])
    out = {}

    def walk(i, seen):
        for k in kids.get(i, []):
            if k not in seen:
                seen.add(k)
                walk(k, seen)
        return seen
    for i in kids:
        out[i] = len(walk(i, set()))
    return out


def deadline_urgency(task, now=None):
    d = task.get("deadline")
    if not isinstance(d, str) or not d.strip():
        return 0.0
    try:
        when = dt.datetime.fromisoformat(d.strip().replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    now = now or dt.datetime.now(dt.timezone.utc)
    hours = (when - now).total_seconds() / 3600
    return 10.0 if hours <= 0.1 else min(10.0, 1.0 / hours)


def priority(s, task, unblocks, ready_seconds=0.0, kind="work", now=None):
    w = s["priority_weights"]
    return round(w["priority"] * plan_priority(task) + w["unblocks"] * unblocks
                 + w["age"] * (ready_seconds / 60) + w["rework"] * (1 if kind == "correction" else 0)
                 + w["deadline"] * deadline_urgency(task, now), 4)


# ---------------------------------------------------------------------------------------------- scoring
def load(s, worker, active, reserved=(), history=None, role_avg=None):
    """A worker's current load. active / reserved: complexities of its tasks. history: {"completed", "failed",
    "busy_seconds"} from the board; role_avg: average seconds per task for workers of the same role."""
    w = s["weights"]
    h = history or {}
    done, failed = int(h.get("completed") or 0), int(h.get("failed") or 0)
    fail_rate = (failed + 0.0) / (done + failed + 2)          # 0 with no history, smoothed
    slow = 0.0
    if role_avg and done + failed:
        mine = float(h.get("busy_seconds") or 0) / (done + failed)
        slow = max(0.0, min(2.0, mine / role_avg - 1)) if role_avg > 0 else 0.0
    util = len(active) / max(1, worker["max_active"])
    return (w["active"] * sum(active) + w["reserved"] * sum(reserved) + w["failure"] * fail_rate
            + w["slow"] * slow + w["util"] * util)


def score(s, worker, role, load_value):
    return round(load_value + s["weights"]["match"] * (1 - match(worker, role)), 6)


def choose(s, task, candidates):
    """The best worker for a task among eligible candidates [(worker, load_value, active_count)], or None.
    Lowest score wins; ties go to the worker with fewer active tasks, then to the worker id."""
    best = None
    for w, lv, n in candidates:
        key = (score(s, w, task["role"], lv), n, w["id"])
        if best is None or key < best[0]:
            best = (key, w)
    return best[1] if best else None


# ---------------------------------------------------------------------------------------------- resources
def is_local(provider):
    """True when the AI behind a provider runs on this machine (Ollama, LM Studio, or an OpenAI-compatible
    server on localhost), so its calls compete for this machine's memory and processor."""
    p = getattr(provider, "primary", provider)       # a fallback chain: the AI it tries first
    name = getattr(p, "name", "")
    if name in LOCAL_PROVIDERS:
        return True
    base = (getattr(p, "base", "") or "").lower()
    host = base.split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0] if base else ""
    return host in LOCAL_HOSTS


def telemetry():
    """What the operating system says about memory and load, or None for what it doesn't say. Never guessed."""
    out = {"mem_available_mb": None, "mem_total_mb": None, "load_per_cpu": None}
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            info = {line.split(":")[0]: line.split(":")[1].strip() for line in f if ":" in line}
        if "MemAvailable" in info:
            out["mem_available_mb"] = int(info["MemAvailable"].split()[0]) // 1024
        if "MemTotal" in info:
            out["mem_total_mb"] = int(info["MemTotal"].split()[0]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    try:
        out["load_per_cpu"] = round(os.getloadavg()[0] / (os.cpu_count() or 1), 3)
    except (OSError, AttributeError):
        pass
    return out


class Governor:
    """Concurrency limits by resource class and for local inference, plus an optional pressure gate: when
    free memory is below ``min_free_memory_mb`` or the load per CPU is above ``max_load_per_cpu``, only one
    task runs at a time (so work still moves on). With no telemetry, only the configured limits apply."""

    def __init__(self, s, max_concurrent, probe=telemetry, probe_every=2.0, clock=time.monotonic):
        self.s, self.max_concurrent, self.probe, self.every, self.clock = s, max(1, int(max_concurrent)), probe, probe_every, clock
        self._last, self._seen = None, -1e9

    def reading(self):
        if self.clock() - self._seen >= self.every:
            try:
                self._last = self.probe() or {}
            except Exception:
                self._last = {}
            self._seen = self.clock()
        return self._last or {}

    def pressure(self):
        """Why the machine is under pressure, or None."""
        r = self.reading()
        mem_min, load_max = float(self.s["min_free_memory_mb"] or 0), float(self.s["max_load_per_cpu"] or 0)
        if mem_min and r.get("mem_available_mb") is not None and r["mem_available_mb"] < mem_min:
            return f"free memory {r['mem_available_mb']} MB is below {mem_min:g} MB"
        if load_max and r.get("load_per_cpu") is not None and r["load_per_cpu"] > load_max:
            return f"load per CPU {r['load_per_cpu']} is above {load_max:g}"
        return None

    def allows(self, task, running):
        """None if ``task`` may start now beside ``running`` (board rows in progress), else why not."""
        n = len(running)
        if n >= self.max_concurrent:
            return f"{n} tasks are running (max_concurrent {self.max_concurrent})"
        limits = self.s["class_limits"]
        cls = task["resource_class"]
        lim = int(limits.get(cls) or 0)
        if lim and sum(1 for t in running if t["resource_class"] == cls) >= lim:
            return f"the {cls} limit ({lim}) is reached"
        if task.get("local_ai"):
            lim = int(limits.get("local_llm") or 0)
            if lim and sum(1 for t in running if t.get("local_ai")) >= lim:
                return f"the local AI limit ({lim}) is reached"
        if n >= 1:
            why = self.pressure()
            if why:
                return why
        return None
