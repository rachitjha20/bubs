"""The shared task board: every task of a run, its Kanban state, who owns it, and what happened to it.

The board lives in SQLite (migration 006), so it survives a restart and two threads (or two processes on one
database) can't claim the same task: a claim is one compare-and-set inside a transaction. The orchestrator's
``run_tasks`` rows stay the record that older code reads; the board adds owners, leases, reviews and events.

States and what they mean:

  backlog      waiting for its dependencies
  pending      ready: every dependency has ended with usable work; a worker may claim it
  in_progress  claimed by one worker, which holds a lease until a deadline
  review       the worker submitted output; it is NOT done until an independent critic approves it
  rework       a critic rejected it; a linked correction task carries the fix (this row is kept as it was)
  blocked      can't run now: waiting for the user's approval, a dependency failed, or a limit stopped it
  done         independently reviewed and approved (or, for a review task, the review itself finished)
  failed       it ran and failed, or was cancelled; the reason says which

Only the transitions in TRANSITIONS are allowed. Moving a task to the state it is already in changes nothing
and returns False, so a repeated event can't apply twice. A worker can only move a task it owns.
"""
import json
import queue
import threading
import time

from . import BubsError, security

STATES = ("backlog", "pending", "in_progress", "review", "rework", "blocked", "done", "failed")
TERMINAL = ("done", "failed")
TRANSITIONS = {
    "backlog": {"pending", "blocked", "failed"},
    "pending": {"in_progress", "blocked", "failed", "backlog"},
    "in_progress": {"review", "done", "failed", "pending", "blocked"},
    "review": {"done", "rework", "failed"},
    "rework": {"review"},                      # its correction failed: back to waiting for a person
    "blocked": {"pending", "backlog", "failed"},
    "done": set(),
    "failed": {"pending", "backlog"},          # a lease that expired, a retry of the run
}
# A dependency in one of these states has produced output another task can use. "review" counts: a task
# that depends on unreviewed work runs with it (as Bubs always has), it just isn't Done itself.
DEP_OK = ("review", "rework", "done")
REVIEW_ROLES = ("critic", "security")      # roles that still run on the part of the work that exists
ENDED_BADLY = ("failed", "blocked")
KINDS = ("work", "review", "correction", "re-review")
REVIEW_KINDS = ("review", "re-review")
DECISIONS = ("approved", "rejected", "needs_clarification", "human_review")
EVENT_TYPES = ("task.created", "task.available", "task.claimed", "task.started", "task.completed",
               "task.submitted_for_review", "task.approved", "task.rejected", "task.rework_created",
               "task.blocked", "task.unblocked", "task.failed", "task.requeued", "task.reviewed",
               "worker.available", "worker.unavailable", "worker.failed")
MAX_DETAIL = 2000


class BoardError(BubsError):
    """A refused board change: an unknown task, a transition that isn't allowed, or a worker acting on a
    task it doesn't own."""


class Notifier:
    """In-process publish/subscribe for board events, filtered at the source so a subscriber only gets what
    concerns it: a worker's subscription sees ``task.available`` for the roles it can do and events about its
    own tasks, not every event of the run. A subscription with no roles and no worker sees the whole run.
    Queues are bounded; a subscriber that stops reading loses old events, never blocks the publisher."""

    def __init__(self, maxsize=1000):
        self.maxsize, self.lock, self.subs = maxsize, threading.Lock(), []

    def subscribe(self, run_id, roles=None, worker=None):
        sub = {"run": run_id, "roles": set(roles) if roles else None, "worker": worker,
               "queue": queue.Queue(maxsize=self.maxsize)}
        with self.lock:
            self.subs.append(sub)
        return sub

    def unsubscribe(self, sub):
        with self.lock:
            if sub in self.subs:
                self.subs.remove(sub)

    @staticmethod
    def wants(sub, ev):
        if sub["run"] != ev["run_id"]:
            return False
        if sub["roles"] is None and sub["worker"] is None:
            return True
        if sub["worker"] is not None and ev.get("worker_id") == sub["worker"]:
            return True
        if sub["roles"] is not None and ev["type"] == "task.available" and ev.get("role") in sub["roles"]:
            return True
        return False

    def publish(self, ev):
        with self.lock:
            subs = [s for s in self.subs if self.wants(s, ev)]
        for s in subs:
            try:
                s["queue"].put_nowait(ev)
            except queue.Full:
                try:
                    s["queue"].get_nowait()
                    s["queue"].put_nowait(ev)
                except (queue.Empty, queue.Full):
                    pass


class Board:
    def __init__(self, db, bus=None, notifier=None, clock=time.time):
        self.db, self.bus, self.clock = db, bus, clock
        self.notifier = notifier or Notifier()

    # ------------------------------------------------------------ events
    def emit(self, run_id, etype, task_id=None, worker_id=None, **detail):
        """Record a board event, then tell subscribers and the live event bus."""
        if etype not in EVENT_TYPES:
            raise BoardError(f"unknown board event {etype!r}")
        at = self.clock()
        clean = security.redact(detail) if detail else {}
        text = json.dumps(clean, ensure_ascii=False, default=str)[:MAX_DETAIL] if clean else None
        eid = self.db.x("INSERT INTO board_events(run_id, at, type, task_id, worker_id, detail) VALUES (?,?,?,?,?,?)",
                        (run_id, at, etype, task_id, worker_id, text))
        ev = {"id": eid, "run_id": run_id, "type": etype, "task_id": task_id, "worker_id": worker_id, "at": at,
              **{k: v for k, v in clean.items() if k not in ("id", "run_id", "type", "at")}}
        self.notifier.publish(ev)
        if self.bus is not None:
            self.bus.publish(run_id, "board", event=etype, task=task_id, worker=worker_id,
                             **{k: v for k, v in clean.items() if k in ("state", "role", "reason", "decision",
                                                                         "parent", "score")})
        return ev

    # ------------------------------------------------------------ tasks
    def add_task(self, run_id, task_id, kind, role, plan_task=None, deps=(), priority=0.0, complexity=1.0,
                 resource_class="light", local_ai=False, parent_id=None, state="backlog", reason=None):
        """Create a task row. Returns False if it already exists (so creating twice is harmless)."""
        if kind not in KINDS:
            raise BoardError(f"unknown task kind {kind!r}")
        if state not in STATES:
            raise BoardError(f"unknown state {state!r}")
        n = self.db.changed(
            "INSERT OR IGNORE INTO board_tasks(run_id, task_id, kind, role, parent_id, plan_task, state, priority,"
            " complexity, resource_class, local_ai, deps_json, reason, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, task_id, kind, role, parent_id, plan_task or task_id, state, float(priority), float(complexity),
             resource_class, 1 if local_ai else 0, json.dumps(list(deps)), reason, self.clock()))
        if n:
            self.emit(run_id, "task.created", task_id, kind=kind, role=role, state=state, parent=parent_id)
        return bool(n)

    def get(self, run_id, task_id):
        rows = self.db.q("SELECT * FROM board_tasks WHERE run_id = ? AND task_id = ?", (run_id, task_id))
        return _row(rows[0]) if rows else None

    def tasks(self, run_id):
        return [_row(r) for r in self.db.q("SELECT * FROM board_tasks WHERE run_id = ? ORDER BY rowid", (run_id,))]

    def move(self, run_id, task_id, to, owner=None, expect=None, **fields):
        """Change a task's state if the move is allowed. Returns True if it changed, False if the task was
        already there (or not in one of ``expect``). Raises BoardError for a move that is never allowed or a
        worker that doesn't own the task. Compare-and-set on the row's version: a concurrent change wins and
        this one returns False."""
        if to not in STATES:
            raise BoardError(f"unknown state {to!r}")
        allowed = {"reason", "decision", "superseded_by", "lease_until", "not_before", "retry_count",
                   "submitted_at", "reviewed_at", "ended_at", "worker_id"}
        if set(fields) - allowed:
            raise BoardError(f"can't set {sorted(set(fields) - allowed)} on a board task")
        with self.db.tx(immediate=True):
            t = self.get(run_id, task_id)
            if t is None:
                raise BoardError(f"no board task {task_id!r} in run {run_id}")
            if owner is not None and t["worker_id"] != owner:
                raise BoardError(f"worker {owner} does not own task {task_id}")
            if t["state"] == to or (expect is not None and t["state"] not in expect):
                return False
            if to not in TRANSITIONS[t["state"]]:
                raise BoardError(f"task {task_id}: {t['state']} -> {to} is not allowed")
            if to == "done" and t["kind"] not in REVIEW_KINDS and fields.get("decision") != "approved":
                raise BoardError(f"task {task_id}: only an approved review moves work to done")
            if "reason" in fields and fields["reason"] is not None:
                fields["reason"] = security.redact(str(fields["reason"]))[:MAX_DETAIL]
            if to in TERMINAL or to in ("review", "rework"):
                fields.setdefault("lease_until", None)
            if to in TERMINAL:
                fields.setdefault("ended_at", self.clock())
            sets = ", ".join(f"{k} = ?" for k in fields)
            n = self.db.changed(f"UPDATE board_tasks SET state = ?, version = version + 1{', ' + sets if sets else ''}"
                                " WHERE run_id = ? AND task_id = ? AND version = ?",
                                (to, *fields.values(), run_id, task_id, t["version"]))
        return bool(n)

    def claim(self, run_id, task_id, worker_id, lease_seconds):
        """Atomically give a pending task to a worker. All of these are checked inside one transaction, and
        the claim fails (False) if any is not true: the task is pending and unowned, its retry wait is over,
        every dependency has usable work, the worker exists, can do the task's role, has room, and (for a
        review) did not do any of the work it would review."""
        now = self.clock()
        with self.db.tx(immediate=True):
            t = self.get(run_id, task_id)
            w = self.worker(run_id, worker_id)
            if t is None or w is None or t["state"] != "pending" or t["worker_id"] is not None:
                return False
            if t["not_before"] and t["not_before"] > now:
                return False
            if t["role"] not in w["roles"] or w["state"] in ("unavailable", "failed") or w["active"] >= w["max_active"]:
                return False
            deps = [self.get(run_id, d) for d in t["deps"]]
            if any(d is None for d in deps):
                return False
            if (t["kind"] in REVIEW_KINDS or t["role"] in REVIEW_ROLES) and deps:
                # A critic or security review checks what did finish once everything it checks has ended; a
                # failed stage must not leave the rest unchecked. Whether there is anything to look at (a task
                # before them finished, or failed work left files) is the dispatcher's call (_ready).
                if any(d["state"] not in DEP_OK + ENDED_BADLY for d in deps):
                    return False
            elif any(d["state"] not in DEP_OK for d in deps):
                return False
            if t["kind"] in REVIEW_KINDS and worker_id in self.authors(run_id, t["deps"]):
                return False
            n = self.db.changed("UPDATE board_tasks SET state = 'in_progress', worker_id = ?, claimed_at = ?,"
                                " lease_until = ?, version = version + 1 WHERE run_id = ? AND task_id = ?"
                                " AND state = 'pending' AND worker_id IS NULL AND version = ?",
                                (worker_id, now, now + lease_seconds, run_id, task_id, t["version"]))
            if n:
                self.db.x("UPDATE board_workers SET active = active + 1, state = 'busy' WHERE run_id = ? AND worker_id = ?",
                          (run_id, worker_id))
        if n:
            self.emit(run_id, "task.claimed", task_id, worker_id, role=t["role"], state="in_progress")
        return bool(n)

    def authors(self, run_id, task_ids):
        """The workers that produced these tasks' output, including the corrections made to them."""
        out, todo, seen = set(), list(task_ids), set()
        while todo:
            i = todo.pop()
            if i in seen:
                continue
            seen.add(i)
            t = self.get(run_id, i)
            if t is None:
                continue
            if t["worker_id"]:
                out.add(t["worker_id"])
            if t["parent_id"] and t["kind"] == "correction":
                todo.append(t["parent_id"])
            for r in self.db.q("SELECT task_id FROM board_tasks WHERE run_id = ? AND parent_id = ? AND kind = 'correction'",
                               (run_id, i)):
                todo.append(r["task_id"])
        return out

    def finish(self, run_id, task_id, worker_id, to, seconds=0.0, ok=True, **fields):
        """The owning worker ends its work on a task: the task moves to ``to`` and the worker gets its slot
        back. Idempotent: a second finish for the same task does nothing."""
        if not self.move(run_id, task_id, to, owner=worker_id, expect=("in_progress",), **fields):
            return False
        col = "completed" if ok else "failed"
        self.db.x(f"UPDATE board_workers SET active = MAX(0, active - 1), {col} = {col} + 1,"
                  " busy_seconds = busy_seconds + ?, state = CASE WHEN state IN ('unavailable', 'failed') THEN state"
                  " WHEN active - 1 > 0 THEN 'busy' ELSE 'available' END WHERE run_id = ? AND worker_id = ?",
                  (max(0.0, float(seconds or 0)), run_id, worker_id))
        return True

    def renew(self, run_id, task_id, worker_id, until):
        """Extend the lease of a task the worker still holds."""
        return bool(self.db.changed("UPDATE board_tasks SET lease_until = ? WHERE run_id = ? AND task_id = ?"
                                    " AND worker_id = ? AND state = 'in_progress'", (until, run_id, task_id, worker_id)))

    def expired(self, run_id=None, at=None):
        """In-progress tasks whose lease has run out."""
        at = self.clock() if at is None else at
        sql = "SELECT * FROM board_tasks WHERE state = 'in_progress' AND lease_until IS NOT NULL AND lease_until < ?"
        args = [at]
        if run_id:
            sql += " AND run_id = ?"
            args.append(run_id)
        return [_row(r) for r in self.db.q(sql, args)]

    def requeue(self, run_id, task_id, reason, not_before=None, max_retries=0):
        """Take a task back from the worker that held it (its lease ran out, or Bubs stopped). It goes back to
        pending, after ``not_before``, while its retries last; after that it fails. The worker is marked
        failed: it didn't finish what it claimed. Returns the new state, or None if nothing changed."""
        t = self.get(run_id, task_id)
        if t is None or t["state"] != "in_progress":
            return None
        to = "pending" if t["retry_count"] < max_retries else "failed"
        fields = {"reason": reason, "worker_id": None, "lease_until": None}
        if to == "pending":
            fields.update(retry_count=t["retry_count"] + 1, not_before=not_before)
        if not self.move(run_id, task_id, to, expect=("in_progress",), **fields):
            return None
        if t["worker_id"]:
            self.db.x("UPDATE board_workers SET active = MAX(0, active - 1), failed = failed + 1,"
                      " state = CASE WHEN active - 1 > 0 THEN 'busy' ELSE 'available' END"
                      " WHERE run_id = ? AND worker_id = ?", (run_id, t["worker_id"]))
            self.emit(run_id, "worker.failed", task_id, t["worker_id"], reason=reason)
        self.emit(run_id, "task.requeued" if to == "pending" else "task.failed", task_id, state=to, reason=reason)
        return to

    def reset(self, run_id, task_ids, reason="retried"):
        """A retry of the run: these tasks start again from the backlog, owned by nobody."""
        for i in task_ids:
            t = self.get(run_id, i)
            if t is None or t["state"] == "backlog":
                continue
            self.db.x("UPDATE board_tasks SET state = 'backlog', worker_id = NULL, lease_until = NULL, decision = NULL,"
                      " superseded_by = NULL, not_before = NULL, reason = ?, retry_count = retry_count + 1,"
                      " version = version + 1, ended_at = NULL WHERE run_id = ? AND task_id = ?", (reason, run_id, i))

    # ------------------------------------------------------------ workers
    def add_worker(self, run_id, worker_id, roles, max_active):
        self.db.x("INSERT INTO board_workers(run_id, worker_id, roles_json, max_active, state, heartbeat_at, active)"
                  " VALUES (?,?,?,?,?,?,0) ON CONFLICT(run_id, worker_id) DO UPDATE SET roles_json = excluded.roles_json,"
                  " max_active = excluded.max_active, state = 'available', heartbeat_at = excluded.heartbeat_at, active = 0",
                  (run_id, worker_id, json.dumps(list(roles)), int(max_active), "available", self.clock()))
        self.emit(run_id, "worker.available", worker_id=worker_id, roles=list(roles))

    def worker(self, run_id, worker_id):
        rows = self.db.q("SELECT * FROM board_workers WHERE run_id = ? AND worker_id = ?", (run_id, worker_id))
        return _worker(rows[0]) if rows else None

    def workers(self, run_id):
        return [_worker(r) for r in self.db.q("SELECT * FROM board_workers WHERE run_id = ? ORDER BY rowid", (run_id,))]

    def heartbeat(self, run_id, at=None):
        self.db.x("UPDATE board_workers SET heartbeat_at = ? WHERE run_id = ? AND state != 'unavailable'",
                  (self.clock() if at is None else at, run_id))

    def set_worker_state(self, run_id, worker_id, state):
        n = self.db.changed("UPDATE board_workers SET state = ? WHERE run_id = ? AND worker_id = ? AND state != ?",
                            (state, run_id, worker_id, state))
        if n and state in ("unavailable", "failed"):
            self.emit(run_id, "worker.unavailable" if state == "unavailable" else "worker.failed", worker_id=worker_id)
        return bool(n)

    def close_run(self, run_id):
        """The run ended: its workers are no longer available for anything."""
        self.db.x("UPDATE board_workers SET state = 'unavailable', active = 0 WHERE run_id = ?", (run_id,))

    # ------------------------------------------------------------ reviews
    def record_review(self, run_id, task_id, critic_task, decision, verdict=None, reasons=None, round_no=0):
        if decision not in DECISIONS:
            raise BoardError(f"unknown review decision {decision!r}")
        critic = self.get(run_id, critic_task)
        author = self.get(run_id, task_id)
        self.db.x("INSERT INTO board_reviews(run_id, task_id, critic_task, critic_worker, author_worker, decision,"
                  " verdict, reasons, round, at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (run_id, task_id, critic_task, critic and critic["worker_id"], author and author["worker_id"],
                   decision, verdict, security.redact(reasons or "")[:MAX_DETAIL] or None, round_no, self.clock()))
        self.db.x("UPDATE board_tasks SET decision = ?, reviewed_at = ? WHERE run_id = ? AND task_id = ?",
                  (decision, self.clock(), run_id, task_id))
        self.emit(run_id, "task.reviewed", task_id, critic and critic["worker_id"], decision=decision,
                  parent=critic_task)

    def reviews(self, run_id):
        return [dict(r) for r in self.db.q("SELECT * FROM board_reviews WHERE run_id = ? ORDER BY id", (run_id,))]

    def events(self, run_id, after=0, limit=500):
        rows = self.db.q("SELECT * FROM board_events WHERE run_id = ? AND id > ? ORDER BY id LIMIT ?",
                         (run_id, after, limit))
        out = []
        for r in rows:
            e = dict(r)
            e["detail"] = json.loads(e["detail"]) if e["detail"] else {}
            out.append(e)
        return out

    # ------------------------------------------------------------ monitoring
    def summary(self, run_id):
        """Everything the dashboard shows, from the stored board (never from a simulation)."""
        tasks, workers = self.tasks(run_id), self.workers(run_id)
        counts = {s: 0 for s in STATES}
        for t in tasks:
            counts[t["state"]] += 1
        exec_t = [t["submitted_at"] - t["claimed_at"] for t in tasks
                  if t["claimed_at"] and t["submitted_at"] and t["kind"] in ("work", "correction")]
        review_t = [t["reviewed_at"] - t["submitted_at"] for t in tasks if t["submitted_at"] and t["reviewed_at"]]
        assigned = [e for e in self.events(run_id, limit=5000) if e["type"] == "task.claimed"]
        for w in workers:
            w["load"] = sum(t["complexity"] for t in tasks if t["worker_id"] == w["worker_id"] and t["state"] == "in_progress")
            w["tasks"] = [t["task_id"] for t in tasks if t["worker_id"] == w["worker_id"]]
            done = w["completed"] + w["failed"]
            w["avg_seconds"] = round(w["busy_seconds"] / done, 2) if done else None
        live = [w for w in workers if w["state"] != "unavailable"]
        return {
            "counts": {"total": len(tasks), **counts, "awaiting_review": counts["review"],
                       "corrections": sum(1 for t in tasks if t["kind"] == "correction")},
            "workers": {"total": len(workers), "busy": sum(1 for w in live if w["active"] > 0),
                        "idle": sum(1 for w in live if w["active"] == 0),
                        "available": sum(1 for w in live if w["active"] < w["max_active"])},
            "worker_list": workers,
            "tasks": tasks,
            "assignments": [{"task": e["task_id"], "worker": e["worker_id"], "at": e["at"]} for e in assigned],
            "reviews": self.reviews(run_id),
            "avg_exec_seconds": round(sum(exec_t) / len(exec_t), 2) if exec_t else None,
            "avg_review_seconds": round(sum(review_t) / len(review_t), 2) if review_t else None,
        }


def _row(r):
    d = dict(r)
    d["deps"] = json.loads(d.pop("deps_json") or "[]")
    d["local_ai"] = bool(d["local_ai"])
    return d


def _worker(r):
    d = dict(r)
    d["roles"] = json.loads(d.pop("roles_json") or "[]")
    return d
