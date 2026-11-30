"""Bubs agent lifecycle manager (milestone A2).

Standard library only. Operates on the kernel-managed state (state["agent_sessions"]) inside the
caller's locked mutate(); owns no storage of its own. Lifecycle rules live in bubs_kernel.

Honesty rule: Bubs can only change its RECORD of an agent. Each lifecycle event says whether a real
host session was involved: mode "actual" (the host reported it, e.g. a Claude Code hook saw the
subagent start/return) or "logical" (Bubs' bookkeeping only). Nothing here starts or kills a process.
"""
import time

import bubs_kernel as K

DEFAULT_LIMITS = {
    "max_concurrent_agents": 4,      # active (not DORMANT/FAILED) sessions at once
    "max_agents_per_capability": 2,  # active sessions sharing any one capability
    "max_agents_per_project": 12,    # sessions ever created in this project (dormant ones are reused)
    "agent_idle_timeout": 900,       # seconds IDLE before `recover` checkpoints and shuts it down
    "agent_max_runtime": 3600,       # seconds RUNNING before `recover` marks it FAILED
    "max_spawn_retries": 2,          # FAILED -> SPAWNING attempts per session
}


class AgentError(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def limits(cfg):
    return {k: int(cfg.get(k, v)) for k, v in DEFAULT_LIMITS.items()}


def capabilities(role_card):
    raw = (role_card or {}).get("capabilities") or ""
    return [c.strip().lower() for c in raw.split(",") if c.strip()]


# ------------------------------------------------------------------ selection


def select(roster, needs, prefer=()):
    """Smallest set of roles covering the needed capabilities (greedy set cover).

    Ties go to roles in `prefer` (the active team), then to specialist team roles over the generic
    core helpers, then to more specialised roles (fewer capabilities), then by name, so the choice is
    deterministic. Returns (roles, uncovered)."""
    needs = {n.strip().lower() for n in needs if n and n.strip()}
    pool = {rid: set(capabilities(card)) for rid, card in roster.items() if rid != "manager"}
    generic = {rid for rid, card in roster.items() if card.get("team") == "core"}
    chosen, left = [], set(needs)
    while left:
        best = max(pool.items(), key=lambda kv: (len(kv[1] & left), kv[0] in prefer, kv[0] not in generic,
                                                 -len(kv[1]), [-ord(c) for c in kv[0]]), default=None)
        if not best or not best[1] & left:
            break
        chosen.append(best[0])
        left -= best[1]
        del pool[best[0]]
    return chosen, sorted(left)


# ------------------------------------------------------------------ sessions


def sessions(st):
    return st.setdefault("agent_sessions", [])


def find(st, sid):
    s = next((s for s in sessions(st) if s["id"] == sid), None)
    if not s:
        raise AgentError(f"no agent session {sid}", 1)
    return s


def active(st):
    return [s for s in sessions(st) if s["state"] in K.AGENT_ACTIVE]


def move(st, sess, new_state, journal, mode="logical", **data):
    try:
        old = K.agent_transition(sess, new_state)
    except K.InvalidTransition as e:
        journal(st, "agent_transition_rejected", sess.get("task"), session=sess["id"], requested=new_state,
                current=sess["state"])
        raise AgentError(str(e), 2)
    journal(st, "agent_state_changed", sess.get("task"), session=sess["id"], role=sess["role"],
            **{"from": old, "to": new_state, "mode": mode, **data})
    return old


def _check_limits(st, role, ros, lim, creating_new, counts=None):
    act = active(st)
    if len(act) >= lim["max_concurrent_agents"]:
        raise AgentError(f"limit reached: {len(act)} agents already active (max_concurrent_agents "
                         f"{lim['max_concurrent_agents']}). Shut one down or wait.", 3)
    if counts and role in counts:  # the team preset sets this role's head count explicitly
        cap = counts[role][1]
        n = sum(1 for s in act if s["role"] == role)
        if n >= cap:
            raise AgentError(f"limit reached: the team allows at most {cap} {role} agent(s) at once", 3)
        caps = set()
    else:
        caps = set(capabilities(ros.get(role)))
    for cap in sorted(caps):
        n = sum(1 for s in act if cap in capabilities(ros.get(s["role"])))
        if n >= lim["max_agents_per_capability"]:
            raise AgentError(f"limit reached: {n} active agents already have '{cap}' "
                             f"(max_agents_per_capability {lim['max_agents_per_capability']})", 3)
    if creating_new and len(sessions(st)) >= lim["max_agents_per_project"]:
        raise AgentError(f"limit reached: {len(sessions(st))} agent sessions in this project "
                         f"(max_agents_per_project {lim['max_agents_per_project']}); restore a dormant one", 3)


def _make_room(st, lim, journal):
    """Idle agents with no task hold a concurrency slot for nothing: retire the longest-idle ones (to
    DORMANT, restorable with their memory) until a new agent fits. Agents with work are never touched."""
    idle = sorted((s for s in sessions(st) if s["state"] == "IDLE" and not s.get("task") and not s.get("host_ref")),
                  key=lambda s: s.get("idle_since") or s.get("updated") or 0)
    while idle and len(active(st)) >= lim["max_concurrent_agents"]:
        sess = idle.pop(0)
        move(st, sess, "SHUTTING_DOWN", journal, sess.get("mode", "logical"), reason="retired to make room")
        move(st, sess, "DORMANT", journal, sess.get("mode", "logical"), reason="retired to make room")
        journal(st, "agent_retired", sess.get("last_task"), session=sess["id"], reason="idle; made room")


def spawn(st, role, task_id, ros, cfg, journal, mode="logical", host_ref=None, enforce_limits=True, counts=None):
    """Get a session of `role` ready for `task_id`: reuse, restore, retry or create, in that order.

    Returns (session, how) with how in existing | reused | restored | respawned | created."""
    if role == "manager" or role not in ros:
        raise AgentError(f"unknown role {role!r} (see bubs.py roles list --all)", 2)
    lim = limits(cfg)
    task = None
    if task_id:
        task = next((t for t in st["tasks"] if t["id"] == task_id), None)
        if not task:
            raise AgentError(f"no task {task_id}", 2)
        if task["state"] in K.TERMINAL:
            raise AgentError(f"{task_id} is already {task['state']}", 2)
        if task["agent"] != role:
            raise AgentError(f"{task_id} belongs to {task['agent']}, not {role}", 2)
        holder = next((s for s in sessions(st) if s.get("task") == task_id and s["state"] in K.AGENT_ACTIVE), None)
        if holder:  # no duplicate agents for one assignment
            if holder["role"] == role:
                journal(st, "agent_spawn_duplicate_ignored", task_id, session=holder["id"])
                return holder, "existing"
            raise AgentError(f"{task_id} is already assigned to {holder['id']}", 2)
    mine = [s for s in sessions(st) if s["role"] == role]
    now = time.time()

    def finish(sess, how):
        sess["task"] = task_id
        if task_id:
            sess["last_task"] = task_id
        if host_ref:
            sess["host_ref"] = K.redact(str(host_ref))
        sess["mode"] = mode
        journal(st, "agent_spawned", task_id, session=sess["id"], role=role, how=how, mode=mode, host_ref=host_ref)
        return sess, how

    free = next((s for s in mine if s["state"] in ("READY", "IDLE") and not s.get("task")), None)
    if free is None and counts and role in counts and task_id and enforce_limits:
        busy = [s for s in mine if s["state"] in K.AGENT_ACTIVE]
        if len(busy) >= counts[role][1]:  # don't create a parallel agent past the team's head count
            _check_limits(st, role, ros, limits(cfg), creating_new=False, counts=counts)
    if free:
        if free["state"] == "IDLE":
            move(st, free, "READY", journal, mode)
        return finish(free, "reused")

    dormant = next((s for s in mine if s["state"] == "DORMANT"), None)
    failed = next((s for s in mine if s["state"] == "FAILED" and s["spawn_attempts"] < lim["max_spawn_retries"] + 1),
                  None)
    sess, how = (dormant, "restored") if dormant else (failed, "respawned") if failed else (None, "created")
    _make_room(st, lim, journal)
    if enforce_limits:
        _check_limits(st, role, ros, lim, creating_new=sess is None, counts=counts)
    elif len(active(st)) >= lim["max_concurrent_agents"]:
        journal(st, "agent_over_limit", task_id, role=role, active=len(active(st)))  # host already started it
    if sess is None:
        n = 1 + sum(1 for s in sessions(st) if s["role"] == role)
        sess = {"id": f"{role}-{n}", "role": role, "state": "DORMANT", "task": None, "last_task": None,
                "created": now, "updated": now, "idle_since": None, "running_since": None,
                "last_checkpoint": None, "spawn_attempts": 0, "mode": mode, "host_ref": None,
                "memory_scope": f"agent:{role}-{n}"}
        sessions(st).append(sess)
    sess["spawn_attempts"] = sess.get("spawn_attempts", 0) + 1
    move(st, sess, "SPAWNING", journal, mode)
    move(st, sess, "INITIALIZING", journal, mode)
    move(st, sess, "READY", journal, mode)
    return finish(sess, how)


def checkpoint(st, sess, mem, journal, note, next_action=None, mode="logical"):
    """Persist progress to the agent's own memory, then return to the state it was in."""
    prev = sess["state"]
    if prev not in ("READY", "RUNNING", "BLOCKED", "IDLE"):
        raise AgentError(f"{sess['id']} is {prev}; only a live agent can checkpoint", 2)
    move(st, sess, "CHECKPOINTING", journal, mode)
    ids = []
    if note:
        ids.append(mem.add(note, kind="status", scope=sess["memory_scope"], by=sess["role"],
                           status="unverified", task=sess.get("task") or sess.get("last_task"))["id"])
    if next_action:
        ids.append(mem.add(next_action, kind="next_action", scope=sess["memory_scope"], by=sess["role"],
                           status="unverified", task=sess.get("task") or sess.get("last_task"))["id"])
    sess["last_checkpoint"] = {"ts": time.time(), "records": ids}
    journal(st, "agent_checkpointed", sess.get("task"), session=sess["id"], records=ids)
    move(st, sess, prev, journal, mode)
    return ids


def release(st, sess, journal, interrupt, why):
    """Detach the session from its task without losing the task. Returns a message or None."""
    tid = sess.get("task")
    if not tid:
        return None
    task = next((t for t in st["tasks"] if t["id"] == tid), None)
    sess["task"] = None
    if task and task["state"] == "RUNNING":
        return interrupt(st, task, why)  # back to RETRY_WAIT / NEEDS_APPROVAL / FAILED by the M3 rules
    if task and task["state"] not in K.TERMINAL:
        journal(st, "agent_assignment_released", tid, session=sess["id"], task_state=task["state"])
        return f"{tid} stays {task['state']} (unassigned)"
    return None


def shutdown(st, sess, mem, journal, interrupt, why="shutdown", mode="logical"):
    """Checkpoint, hand back unfinished work, go DORMANT. mode="actual" only when the host confirmed it."""
    msgs = []
    if sess["state"] == "DORMANT":
        return msgs
    if sess["state"] in ("SPAWNING", "INITIALIZING"):
        move(st, sess, "FAILED", journal, mode, reason=why)
    if sess["state"] in ("READY", "RUNNING", "BLOCKED", "IDLE"):
        pending = sess.get("task")
        note = f"shut down ({why})" + (f"; task {pending} was unfinished" if pending else "")
        checkpoint(st, sess, mem, journal, note, mode=mode)
        msg = release(st, sess, journal, interrupt, f"agent {sess['id']} shut down")
        if msg:
            msgs.append(msg)
        move(st, sess, "CHECKPOINTING", journal, mode)
        move(st, sess, "SHUTTING_DOWN", journal, mode, reason=why)
    if sess["state"] == "FAILED":
        msg = release(st, sess, journal, interrupt, f"agent {sess['id']} failed")
        if msg:
            msgs.append(msg)
        move(st, sess, "DORMANT", journal, mode, reason=why)
        return msgs
    move(st, sess, "DORMANT", journal, mode, reason=why)
    return msgs


def fail(st, sess, journal, interrupt, reason, mode="logical"):
    move(st, sess, "FAILED", journal, mode, reason=reason)
    msg = release(st, sess, journal, interrupt, f"agent {sess['id']} failed: {reason}")
    return [msg] if msg else []
