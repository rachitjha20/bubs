"""Bubs reliability kernel: paths, locking, atomic state, schema migration, task lifecycle, journal.

Standard library only. Imported by bubs.py; has no CLI of its own. Every function here is safe to
call from hooks: nothing prompts, nothing touches the network.

Design notes (see docs/v2/RELIABILITY.md):
- Locks are OS advisory locks (flock / msvcrt), polled with a timeout. The OS releases them when a
  process dies, so a crashed process can never leave a stale lock behind.
- state.json is replaced atomically (temp file + fsync + os.replace). The previous version is kept
  as state.json.bak. A file that can't be parsed is quarantined, never overwritten.
- V2 state is a superset of V1: V1 keys keep their meaning, so V1 readers keep working.
"""
import contextlib
import json
import os
import re
import shutil
import tempfile
import time
import uuid

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

SCHEMA_VERSION = 2

# ------------------------------------------------------------------ paths (with V1 fallbacks)


def state_dir(new_job=False):
    """BUBS_DIR, then V1's SQUAD_DIR, then ./.bubs, or ./.squad if only the V1 directory exists.

    Like git, a subfolder (e.g. site/) uses the nearest parent folder that has a Bubs session. The
    search never leaves the project, so a job in one folder can't take over another project's session:
    - it stops at the folder the Claude Code session started in (CLAUDE_PROJECT_DIR, set for hooks);
      a session there with no Bubs state yet keeps its state in that folder, not in the subfolder;
    - it stops at a repository's top folder (one with .git), which is a project of its own, and a new
      session anywhere in a repository is kept in that top folder;
    - the home folder itself is never a project (~/.bubs holds global settings), and only folders with a
      real state.json count, so an unrelated empty .bubs can't capture the session.
    new_job=True (bubs.py init) doesn't search at all: a new job starts where it was asked for.
    """
    env = os.environ.get("BUBS_DIR") or os.environ.get("SQUAD_DIR")
    if env:
        return env
    cwd = os.getcwd()
    d = os.path.realpath(cwd)
    top_env = os.environ.get("CLAUDE_PROJECT_DIR") or ""
    top = os.path.realpath(top_env) if top_env else ""
    inside = bool(top) and (d == top or d.startswith(top.rstrip(os.sep) + os.sep))
    base = top_env if inside else cwd
    if new_job:
        return _existing_or_new(base)
    home = os.path.realpath(os.path.expanduser("~"))
    while d != home:
        for name in (".bubs", ".squad"):
            if os.path.isfile(os.path.join(d, name, "state.json")):
                return os.path.join(d, name)
        if inside and d == top:
            break
        if os.path.exists(os.path.join(d, ".git")):
            if not inside:
                base = d  # like git: a new session in a repository belongs to the repository's top folder
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return os.path.join(base, ".bubs")


def _existing_or_new(folder):
    """The folder's own state directory: V1's .squad if only that exists, else .bubs."""
    if not os.path.isfile(os.path.join(folder, ".bubs", "state.json")) and \
            os.path.isfile(os.path.join(folder, ".squad", "state.json")):
        return os.path.join(folder, ".squad")
    return os.path.join(folder, ".bubs")


def config_write_path():
    return (os.environ.get("BUBS_CONFIG") or os.environ.get("SQUAD_CONFIG")
            or os.path.expanduser("~/.bubs/config.json"))


def config_read_path():
    path = config_write_path()
    legacy = os.path.expanduser("~/.agent-squad/config.json")
    if not os.environ.get("BUBS_CONFIG") and not os.environ.get("SQUAD_CONFIG") \
            and not os.path.exists(path) and os.path.exists(legacy):
        return legacy
    return path


# ------------------------------------------------------------------ locking


class LockTimeout(RuntimeError):
    pass


class FileLock:
    """Exclusive inter-process lock on <dir>/.lock with a timeout. Re-entrant within one process."""

    _held = {}

    def __init__(self, directory, timeout=None, poll=0.05):
        self.path = os.path.join(directory, ".lock")
        env_timeout = os.environ.get("BUBS_LOCK_TIMEOUT")
        self.timeout = timeout if timeout is not None else float(env_timeout or 10)
        self.poll = poll
        self.fh = None

    def _try(self):
        if fcntl:
            fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif msvcrt:
            self.fh.seek(0)
            msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)

    def __enter__(self):
        key = os.path.abspath(self.path)
        if key in FileLock._held:  # re-entrant: the same process already holds it
            FileLock._held[key][1] += 1
            self.fh = None
            return self
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.fh = open(self.path, "a+")
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self._try()
                break
            except (BlockingIOError, PermissionError, OSError):
                if time.monotonic() >= deadline:
                    holder = ""
                    with contextlib.suppress(OSError):
                        self.fh.seek(0)
                        holder = self.fh.read().strip()
                    self.fh.close()
                    raise LockTimeout(f"state is locked by another process ({holder or 'unknown'}); "
                                      f"gave up after {self.timeout:g}s")
                time.sleep(self.poll)
        with contextlib.suppress(OSError):  # diagnostic only: who holds it
            self.fh.seek(0)
            self.fh.truncate()
            self.fh.write(f"pid {os.getpid()} since {time.strftime('%H:%M:%S')}")
            self.fh.flush()
        FileLock._held[key] = [self.fh, 1]
        return self

    def __exit__(self, *exc):
        key = os.path.abspath(self.path)
        entry = FileLock._held.get(key)
        if not entry:
            return
        entry[1] -= 1
        if entry[1] > 0:
            return
        del FileLock._held[key]
        fh = entry[0]
        with contextlib.suppress(OSError):
            if fcntl:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            elif msvcrt:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        fh.close()


# ------------------------------------------------------------------ atomic files


def atomic_write_json(path, data, keep_backup=True):
    """Write JSON so readers only ever see the old file or the complete new one."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    bak_tmp = None
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        if keep_backup and os.path.exists(path):
            bak_fd, bak_tmp = tempfile.mkstemp(prefix=".bak.", suffix=".tmp", dir=directory)
            os.close(bak_fd)
            shutil.copy2(path, bak_tmp)
            os.replace(bak_tmp, path + ".bak")
        os.replace(tmp, path)
    except BaseException:
        for leftover in (tmp, bak_tmp):
            if leftover:
                with contextlib.suppress(OSError):
                    os.remove(leftover)
        raise
    if hasattr(os, "O_DIRECTORY"):  # make the rename itself durable (POSIX)
        with contextlib.suppress(OSError):
            dfd = os.open(directory, os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ schema


def validate_state(st):
    """Return a list of problems; empty means the shape is usable."""
    if not isinstance(st, dict):
        return ["state is not an object"]
    problems = []
    if not isinstance(st.get("tasks", []), list):
        problems.append("tasks is not a list")
    elif any(not isinstance(t, dict) or "id" not in t for t in st.get("tasks", [])):
        problems.append("a task is not an object with an id")
    if not isinstance(st.get("agents", {}), dict):
        problems.append("agents is not an object")
    if not isinstance(st.get("events", []), list):
        problems.append("events is not a list")
    if isinstance(st.get("schema_version"), int) and st["schema_version"] > SCHEMA_VERSION:
        problems.append(f"schema_version {st['schema_version']} is newer than this Bubs ({SCHEMA_VERSION})")
    return problems


V1_TO_STATE = {"todo": "PENDING", "done": "SUCCEEDED", "error": "FAILED",
               "running": "RUNNING", "cancelled": "CANCELLED"}


def new_session_id():
    return time.strftime("s%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def upgrade_task(t, session_id, now):
    """Add V2 lifecycle fields to a task in place. Repeatable; keeps unknown fields."""
    t.setdefault("title", "")
    t.setdefault("agent", "manager")
    t.setdefault("deps", [])
    t.setdefault("tokens", 0)
    t.setdefault("created", now)
    t.setdefault("status", "todo")
    t.setdefault("state", V1_TO_STATE.get(t["status"], "PENDING"))
    t.setdefault("session_id", session_id)
    t.setdefault("parent", None)
    t.setdefault("priority", 0)
    t.setdefault("started_at", None)
    t.setdefault("updated_at", t["created"])
    t.setdefault("completed_at", t["created"] if t["state"] in TERMINAL else None)
    t.setdefault("attempts", 1 if t["state"] in ("SUCCEEDED", "FAILED") else 0)
    t.setdefault("max_attempts", 3)
    t.setdefault("deadline", None)
    t.setdefault("lease_expires_at", None)
    t.setdefault("idempotency_key", t["id"])
    t.setdefault("input_ref", None)
    t.setdefault("output_ref", None)
    t.setdefault("side_effects", False)
    t.setdefault("deps_verified", False)  # 1.2: start only after dependencies are verified, not just done
    t.setdefault("verification", {"status": "unverified", "by": None, "evidence": None})
    upgrade_verification(t)
    t.setdefault("failure", None)
    t.setdefault("cost", {"tokens_measured": 0, "tokens_estimated": 0})
    return t


def migrate(st):
    """Upgrade any supported state to SCHEMA_VERSION in place. Pure and repeatable; keeps unknown keys."""
    version = st.get("schema_version", 1)
    now = time.time()
    if version < 2:
        st.setdefault("goal", "")
        st.setdefault("budget", None)
        st.setdefault("started", now)
        st.setdefault("agents", {})
        st.setdefault("tasks", [])
        st.setdefault("events", [])
        st.setdefault("session_id", new_session_id())
        st.setdefault("processed", [])
        st["schema_version"] = 2
    for t in st["tasks"]:
        upgrade_task(t, st["session_id"], now)
    st.setdefault("agent_sessions", [])  # A2: additive key, V1 readers ignore it
    st.setdefault("captain", {"state": "DORMANT", "updated": None, "wake": None})   # A4
    st.setdefault("wake_requests", [])                                              # A4
    st.setdefault("dispatch", {"offset": 0, "seen": []})                            # A4
    return st


# ------------------------------------------------------------------ lifecycle

STATES = ("PENDING", "READY", "RUNNING", "BLOCKED", "RETRY_WAIT", "NEEDS_APPROVAL",
          "SUCCEEDED", "FAILED", "CANCELLED")
TERMINAL = {"SUCCEEDED", "FAILED", "CANCELLED"}
TRANSITIONS = {
    "PENDING": {"READY", "BLOCKED", "FAILED", "CANCELLED"},
    "READY": {"RUNNING", "BLOCKED", "NEEDS_APPROVAL", "FAILED", "CANCELLED"},
    "BLOCKED": {"READY", "FAILED", "CANCELLED"},
    "RUNNING": {"SUCCEEDED", "FAILED", "RETRY_WAIT", "NEEDS_APPROVAL", "BLOCKED", "CANCELLED"},
    "RETRY_WAIT": {"READY", "FAILED", "CANCELLED"},
    "NEEDS_APPROVAL": {"READY", "SUCCEEDED", "FAILED", "CANCELLED"},
    "SUCCEEDED": set(),
    "FAILED": set(),
    "CANCELLED": set(),
}
STATE_TO_V1 = {"SUCCEEDED": "done", "FAILED": "error", "CANCELLED": "cancelled", "RUNNING": "running"}
FAILURE_CATEGORIES = ("agent_error", "invalid_output", "verification_failed", "timeout",
                      "deadline_exceeded", "dependency_failed", "provider_unavailable",
                      "interrupted_unknown_outcome", "retry_exhausted", "approval_denied",
                      "budget_exhausted", "cancelled")


class InvalidTransition(ValueError):
    pass


def transition(task, new_state, now=None):
    """Move a task to new_state if the lifecycle allows it. Returns the previous state."""
    old = task["state"]
    if new_state not in STATES:
        raise InvalidTransition(f"unknown state {new_state}")
    if new_state not in TRANSITIONS[old]:
        raise InvalidTransition(f"{task['id']}: {old} → {new_state} is not allowed")
    now = now or time.time()
    task["state"] = new_state
    task["status"] = STATE_TO_V1.get(new_state, "todo")  # keep the V1 field in sync
    task["updated_at"] = now
    if new_state == "RUNNING":
        task["attempts"] = task.get("attempts", 0) + 1
        task["started_at"] = now
    if new_state in TERMINAL:
        task["completed_at"] = now
        task["lease_expires_at"] = None
    return old


def deps_status(st, task):
    """('ok'|'waiting'|'failed'|'missing', [ids]) for a task's dependencies."""
    by_id = {t["id"]: t for t in st["tasks"]}
    missing = [d for d in task.get("deps", []) if d not in by_id]
    if missing:
        return "missing", missing
    failed = [d for d in task["deps"] if by_id[d]["state"] in ("FAILED", "CANCELLED")]
    if failed:
        return "failed", failed
    waiting = [d for d in task["deps"] if by_id[d]["state"] != "SUCCEEDED"]
    if not waiting and task.get("deps_verified"):  # finished isn't enough: wait for independent sign-off
        waiting = [d for d in task["deps"]
                   if (by_id[d].get("verification") or {}).get("status") != "verified"]
    return ("waiting", waiting) if waiting else ("ok", [])


# ------------------------------------------------------------------ agent sessions (A2)
#
# A role (roles/*.md) is permanent. An agent SESSION is one instance of a role doing work in this
# project; it can sleep (DORMANT) and be restored with its memory. Bubs owns the session RECORD.
# Whether a real host session started or ended is recorded separately as mode "logical" | "actual".

AGENT_STATES = ("DORMANT", "SPAWNING", "INITIALIZING", "READY", "RUNNING", "BLOCKED", "IDLE",
                "CHECKPOINTING", "SHUTTING_DOWN", "FAILED")
AGENT_ACTIVE = {"SPAWNING", "INITIALIZING", "READY", "RUNNING", "BLOCKED", "IDLE", "CHECKPOINTING"}
AGENT_TRANSITIONS = {
    "DORMANT": {"SPAWNING"},
    "SPAWNING": {"INITIALIZING", "FAILED"},
    "INITIALIZING": {"READY", "FAILED"},
    "READY": {"RUNNING", "IDLE", "CHECKPOINTING", "SHUTTING_DOWN", "FAILED"},
    "RUNNING": {"BLOCKED", "IDLE", "CHECKPOINTING", "FAILED"},
    "BLOCKED": {"RUNNING", "IDLE", "CHECKPOINTING", "FAILED"},
    "IDLE": {"RUNNING", "READY", "CHECKPOINTING", "SHUTTING_DOWN"},
    "CHECKPOINTING": {"READY", "RUNNING", "IDLE", "BLOCKED", "SHUTTING_DOWN"},
    "SHUTTING_DOWN": {"DORMANT"},
    "FAILED": {"SPAWNING", "DORMANT"},
}


def agent_transition(sess, new_state, now=None):
    old = sess["state"]
    if new_state not in AGENT_STATES:
        raise InvalidTransition(f"unknown agent state {new_state}")
    if new_state not in AGENT_TRANSITIONS[old]:
        raise InvalidTransition(f"agent {sess['id']}: {old} → {new_state} is not allowed")
    now = now or time.time()
    sess["state"] = new_state
    sess["updated"] = now
    if new_state == "IDLE":
        sess["idle_since"] = now
    elif new_state == "RUNNING":
        sess["idle_since"] = None
        sess["running_since"] = sess.get("running_since") or now
    if new_state in ("IDLE", "DORMANT", "FAILED", "READY"):
        sess["running_since"] = None
    return old


# ------------------------------------------------------------------ captain (A4)
#
# The Captain is the coordinating LLM session. It need not stay alive: it wakes for a batch of
# events, decides, dispatches, checkpoints and sleeps. These states are Bubs' RECORD of that cycle.

CAPTAIN_STATES = ("DORMANT", "WAKING", "INITIALIZING", "REVIEWING", "DECIDING", "DISPATCHING",
                  "CHECKPOINTING", "SLEEPING", "FAILED")
CAPTAIN_TRANSITIONS = {
    "DORMANT": {"WAKING"},
    "SLEEPING": {"WAKING", "DORMANT"},
    "WAKING": {"INITIALIZING", "FAILED"},
    "INITIALIZING": {"REVIEWING", "FAILED"},
    "REVIEWING": {"DECIDING", "CHECKPOINTING", "FAILED"},
    "DECIDING": {"DISPATCHING", "REVIEWING", "CHECKPOINTING", "FAILED"},
    "DISPATCHING": {"REVIEWING", "DECIDING", "CHECKPOINTING", "FAILED"},
    "CHECKPOINTING": {"SLEEPING", "REVIEWING", "FAILED"},
    "FAILED": {"WAKING", "DORMANT"},
}


def captain_transition(cap, new_state, now=None):
    old = cap["state"]
    if new_state not in CAPTAIN_STATES:
        raise InvalidTransition(f"unknown captain state {new_state}")
    if new_state not in CAPTAIN_TRANSITIONS[old]:
        raise InvalidTransition(f"captain: {old} → {new_state} is not allowed")
    cap["state"] = new_state
    cap["updated"] = now or time.time()
    return old


def read_journal_from(directory, offset):
    """Events after byte `offset`, and the offset just past the last COMPLETE line.

    Journal writes happen under the state lock, and so do dispatcher reads, so an unterminated last
    line can only be a torn write from a crash. It is not consumed here; the next append terminates
    it (append_line) and it is skipped as unparseable."""
    path = os.path.join(directory, "events.jsonl")
    try:
        size = os.path.getsize(path)
    except OSError:
        return [], 0
    if offset > size:  # the file was replaced or truncated: start over (event ids prevent repeats)
        offset = 0
    events = []
    with open(path, "rb") as f:
        f.seek(offset)
        data = f.read()
    end = data.rfind(b"\n") + 1
    for line in data[:end].splitlines():
        with contextlib.suppress(ValueError, UnicodeDecodeError):
            ev = json.loads(line)
            if isinstance(ev, dict) and ev.get("event_id"):
                events.append(ev)
    return events, offset + end


# ------------------------------------------------------------------ verification
#
# A task's lifecycle state says whether the work claims to be finished. Its verification status says
# whether someone OTHER than the agent that did it has checked it, with evidence. The two are
# independent on purpose: SUCCEEDED + unverified is the normal state of self-reported work.

VERIFY_STATES = ("unverified", "verified", "rejected", "correction_pending")
VERIFY_TRANSITIONS = {
    "unverified": {"verified", "rejected"},
    "rejected": {"correction_pending"},           # a correction was created; humans may also override
    "correction_pending": {"verified", "correction_pending", "rejected"},
    "verified": set(),
}
HUMAN_VERIFIERS = {"human", "user"}
MAX_EVIDENCE = 500
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class NewerStateError(RuntimeError):
    """The state was written by a newer Bubs: never overwrite it."""


class InvalidVerification(ValueError):
    pass


def upgrade_verification(t):
    """Bring a task's verification record to the V2 shape. Repeatable; keeps unknown keys."""
    v = t.get("verification")
    if not isinstance(v, dict):
        v = t["verification"] = {"status": "unverified", "by": None, "evidence": None}
    if v.get("status") == "reconciled":  # M3 wrote this when a human said "it happened"
        v["status"] = "unverified"
        v["reconciled"] = True
    if v.get("status") not in VERIFY_STATES:
        v["status"] = "unverified"
    v.setdefault("by", None)
    v.setdefault("evidence", None)
    v.setdefault("at", None)
    v.setdefault("reason", None)
    v.setdefault("history", [])
    v.setdefault("corrections", [])
    v.setdefault("gates", {})            # gate name -> latest {"status", "by", "at", "evidence"}
    t.setdefault("gates", [])            # required gates, e.g. ["function", "taste"]; [] = one plain check
    t.setdefault("acceptance", [])
    t.setdefault("correction_of", None)
    t.setdefault("corrects", None)
    t.setdefault("corrections_count", 0)
    t.setdefault("max_corrections", None)
    t.setdefault("escalated", False)
    return v


def clean_reference(value, what="evidence"):
    """Evidence and reasons are untrusted text: never opened, never executed, only stored."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidVerification(f"{what} must be text")
    value = _CONTROL.sub("", value).strip()
    if not value:
        return None
    if len(value) > MAX_EVIDENCE:
        raise InvalidVerification(f"{what} is longer than {MAX_EVIDENCE} characters; point to a file or URL instead")
    return redact(value)


def verify_transition(task, new_status, human=False):
    v = task["verification"]
    old = v["status"]
    if new_status not in VERIFY_STATES:
        raise InvalidVerification(f"unknown verification status {new_status}")
    allowed = VERIFY_TRANSITIONS[old] | ({"verified"} if human and old in ("rejected", "correction_pending") else set())
    if new_status not in allowed:
        raise InvalidVerification(f"{task['id']}: verification {old} → {new_status} is not allowed")
    v["status"] = new_status
    return old


# ------------------------------------------------------------------ journal

_SECRET_PATTERNS = [
    re.compile(r"\b(sk|pk|rk)-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}"),
    re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key)\s*[=:]\s*\S+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
MAX_FIELD = 500


def redact(value, max_len=MAX_FIELD):
    """Mask secret-looking strings, recursively. Truncates text over max_len (None = never truncate)."""
    if isinstance(value, str):
        for pat in _SECRET_PATTERNS:
            value = pat.sub("[REDACTED]", value)
        if max_len is None or len(value) <= max_len:
            return value
        return value[:max_len] + f"…[+{len(value) - max_len} chars]"
    if isinstance(value, dict):
        return {k: redact(v, max_len) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, max_len) for v in value]
    return value


def append_line(path, line):
    """Append one JSON line durably. If an earlier write was torn (no trailing newline), start on a
    fresh line first, so a torn record can never swallow the next, valid one."""
    with open(path, "a+b") as f:
        f.seek(0, os.SEEK_END)
        if f.tell():
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write(line.encode("utf-8") + b"\n")
        f.flush()
        os.fsync(f.fileno())


def journal(directory, event_type, session_id=None, task_id=None, **data):
    """Append one event to <dir>/events.jsonl. Call while holding the state lock."""
    ev = {"event_id": uuid.uuid4().hex, "ts": round(time.time(), 3), "type": event_type,
          "session_id": session_id, "task_id": task_id}
    if data:
        ev["data"] = redact(data)
    os.makedirs(directory, exist_ok=True)
    append_line(os.path.join(directory, "events.jsonl"), json.dumps(ev, ensure_ascii=False))
    return ev


def read_journal(directory, limit=None, task_id=None):
    path = os.path.join(directory, "events.jsonl")
    out = []
    with contextlib.suppress(OSError):
        with open(path, encoding="utf-8") as f:
            for line in f:
                with contextlib.suppress(ValueError):  # a torn last line is skipped, not fatal
                    ev = json.loads(line)
                    if task_id is None or ev.get("task_id") == task_id:
                        out.append(ev)
    return out[-limit:] if limit else out


# ------------------------------------------------------------------ state store


class Store:
    """Loads, recovers, migrates and saves <dir>/state.json."""

    def __init__(self, directory, fresh_factory):
        self.dir = directory
        self.path = os.path.join(directory, "state.json")
        self.fresh = fresh_factory

    def read(self):
        """Lock-free read for status line / widget / report. Never modifies files.
        self.read_note says when it had to fall back to the backup (or nothing usable)."""
        self.read_note = None
        damaged = False
        for candidate in (self.path, self.path + ".bak"):
            try:
                st = _read_json(candidate)
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                damaged = True
                continue
            problems = validate_state(st)
            if any("newer than this Bubs" in p for p in problems):
                raise NewerStateError(f"{candidate}: {problems[0]}. Upgrade Bubs to read it.")
            if not problems:
                if candidate != self.path and damaged:
                    self.read_note = (f"{self.path} is damaged; showing the backup. The next change moves the "
                                      f"damaged file aside and restores the backup.")
                return migrate(st)
            damaged = True
        if damaged:
            self.read_note = f"{self.path} and its backup are unreadable; showing an empty ledger."
        return migrate(self.fresh())

    def load_for_write(self):
        """Read under the lock. Quarantines a corrupt file instead of overwriting it."""
        try:
            st = _read_json(self.path)
            problems = validate_state(st)
        except FileNotFoundError:
            return migrate(self.fresh()), None
        except (OSError, ValueError) as e:
            problems = [f"unreadable: {e.__class__.__name__}: {e}"]
        if not problems:
            return migrate(st), None
        if any("newer than this Bubs" in p for p in problems):
            raise NewerStateError(f"{self.path}: {problems[0]}. Upgrade Bubs instead of overwriting it.")
        quarantine = f"{self.path}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
        os.replace(self.path, quarantine)
        recovered_from = None
        with contextlib.suppress(OSError, ValueError):
            bak = _read_json(self.path + ".bak")
            if not validate_state(bak):
                recovered_from = self.path + ".bak"
                return migrate(bak), {"problems": problems, "quarantined": quarantine,
                                      "recovered_from": recovered_from}
        return migrate(self.fresh()), {"problems": problems, "quarantined": quarantine,
                                       "recovered_from": None}

    def save(self, st):
        st["schema_version"] = SCHEMA_VERSION
        atomic_write_json(self.path, st)

    @contextlib.contextmanager
    def mutate(self, timeout=None):
        """Lock, load (recovering if needed), yield, then save atomically. Nothing is saved on error."""
        with FileLock(self.dir, timeout=timeout):
            st, recovery = self.load_for_write()
            if recovery:
                have = {t.get("id") for t in st.get("tasks", [])}
                lost = []
                for e in read_journal(self.dir):
                    tid = e.get("task_id")
                    if e.get("type") == "task_created" and tid and tid not in have and tid not in lost:
                        lost.append(tid)
                recovery["lost_tasks"] = lost
                journal(self.dir, "state_recovered", st.get("session_id"), **recovery)
                import sys as _sys
                print(f"bubs: {self.path} was damaged ({recovery['problems'][0][:120]}). Moved it to "
                      f"{os.path.basename(recovery['quarantined'])}; "
                      + (f"restored the backup." if recovery.get("recovered_from") else "started an empty ledger.")
                      + (f" {len(lost)} task(s) in the journal aren't in the restored state: {', '.join(lost[:10])}"
                         f" (see bubs.py events --task <id>) — re-add them." if lost else ""), file=_sys.stderr)
            yield st
            self.save(st)
