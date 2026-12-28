"""Crash recovery and retries.

A run writes its task rows as each task changes state, and a heartbeat every few seconds while it runs.
When Bubs starts, a run still marked running whose heartbeat is older than STALE_AFTER seconds belonged to
a process that stopped: it is marked ``interrupted``, its unfinished tasks too, and everything that had
finished stays as it was. Nothing is rerun automatically.

A retry reruns only what didn't finish, reusing the saved outputs of what did. It is previewed first, and
the preview's token must come back with the confirmation, so two confirmations of the same preview (two
clicks, two windows) start one retry, not two. Bubs can't know whether an interrupted step had already
acted (a provider call billed, a file written), so it never claims exactly-once: side-effect tasks always
ask again, and the preview says when one may already have happened.
"""
import datetime as dt
import hashlib
import json
import time

from . import BubsError
from .memory import now

STALE_AFTER = 60                              # seconds without a heartbeat before a run counts as stopped
LEASE_REASON = "Bubs stopped while this task was on the board; its lease ended with the process"
UNFINISHED = ("queued", "running", "retrying")
REUSABLE = ("done", "verified")
RETRYABLE_RUNS = ("interrupted", "partial", "cancelled")
INTERRUPTED_REASON = ("Bubs stopped before this task finished. It may have partly run: a model call or a "
                      "tool call may already have happened.")


def _age(stamp, at):
    try:
        return (at - dt.datetime.fromisoformat(stamp)).total_seconds()
    except (TypeError, ValueError):
        return None


def load_plan(row):
    """The run's plan from its stored JSON, or BubsError if the record is damaged."""
    try:
        plan = json.loads(row["plan_json"])
        tasks = plan["tasks"]
        ids = [t["id"] for t in tasks]
        if not ids or len(set(ids)) != len(ids) or not all(isinstance(t.get("deps", []), list) and
                                                            {"role", "task"} <= set(t) for t in tasks):
            raise ValueError("bad tasks")
        for t in tasks:
            t.setdefault("deps", [])
            if set(t["deps"]) - set(ids):
                raise ValueError("unknown dependency")
        return plan
    except (TypeError, ValueError, KeyError, json.JSONDecodeError):
        raise BubsError(f"run {row['id']}: its saved plan is damaged, so it can't be recovered or retried") from None


def recover(db, stale_after=STALE_AFTER, at=None):
    """Mark runs whose process stopped as interrupted. Returns the run ids it changed."""
    at = at or dt.datetime.now(dt.timezone.utc)
    found = []
    for row in db.q("SELECT id, heartbeat_at, started_at, plan_json FROM runs WHERE status = 'running'"):
        age = _age(row["heartbeat_at"], at)
        if age is not None and age < stale_after:
            continue                     # another Bubs process is still running it
        with db.tx():
            # compare-and-set: if the run finished meanwhile, leave it alone
            if not db.changed("UPDATE runs SET status = 'interrupted', ended_at = ? WHERE id = ? AND status = 'running'"
                              " AND heartbeat_at IS ?",
                              (now(), row["id"], row["heartbeat_at"])):
                continue
            db.x("UPDATE run_tasks SET status = 'interrupted', reason = ?, ended_at = COALESCE(ended_at, ?)"
                 f" WHERE run_id = ? AND status IN ({','.join('?' * len(UNFINISHED))})",
                 (INTERRUPTED_REASON, now(), row["id"], *UNFINISHED))
            try:
                plan = load_plan(row)
            except BubsError:
                plan = None
            if plan:   # a task with no row at all (the crash came before it was saved) is interrupted too
                have = {r[0] for r in db.q("SELECT task_id FROM run_tasks WHERE run_id = ?", (row["id"],))}
                for t in plan["tasks"]:
                    if t["id"] not in have:
                        db.x("INSERT INTO run_tasks(run_id, task_id, role, status, attempts, reason) VALUES (?,?,?,?,?,?)",
                             (row["id"], t["id"], t["role"], "interrupted", 0, INTERRUPTED_REASON))
            # The board: whatever a worker of the stopped process held goes back to nobody, marked failed
            # (the run is interrupted; a retry puts it back on the board). Its workers are gone.
            db.x("UPDATE board_tasks SET state = 'failed', worker_id = NULL, lease_until = NULL, reason = ?,"
                 " ended_at = ?, version = version + 1 WHERE run_id = ? AND state IN ('in_progress', 'pending', 'backlog')",
                 (LEASE_REASON, time.time(), row["id"]))
            db.x("UPDATE board_workers SET state = 'unavailable', active = 0 WHERE run_id = ?", (row["id"],))
            db.x("INSERT INTO board_events(run_id, at, type, detail) VALUES (?,?,?,?)",
                 (row["id"], time.time(), "worker.unavailable", json.dumps({"reason": LEASE_REASON})))
            db.x("INSERT INTO trace(run_id, at, event, detail) VALUES (?,?,?,?)",
                 (row["id"], now(), "recovered", json.dumps({"heartbeat_at": row["heartbeat_at"],
                                                              "plan_readable": plan is not None})))
        found.append(row["id"])
    return found


def retry_plan(db, run_id):
    """What a retry would do, without doing it: tasks to rerun, tasks whose saved output is reused, notes on
    side effects, and a token that changes whenever the run changes."""
    rows = db.q("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not rows:
        raise BubsError("no such run")
    run = rows[0]
    if run["status"] not in RETRYABLE_RUNS:
        raise BubsError(f"run {run_id} is {run['status']}; only interrupted, partial or cancelled runs can be retried")
    plan = load_plan(run)
    saved = {r["task_id"]: dict(r) for r in db.q("SELECT * FROM run_tasks WHERE run_id = ?", (run_id,))}
    retry, reuse = [], []
    for t in plan["tasks"]:
        r = saved.get(t["id"])
        if r and r["status"] in REUSABLE and r["output"] is not None:
            reuse.append(t["id"])
            continue
        note = []
        if t.get("side_effect"):
            note.append("has side effects: it will ask for your approval again")
            if r and r["status"] in ("interrupted", "failed"):
                note.append("it may already have happened before it stopped; check before you approve")
        if r is None:
            note.append("no saved record; it runs from the start")
        retry.append({"id": t["id"], "role": t["role"], "status": r["status"] if r else "missing",
                      "reason": r["reason"] if r else None, "side_effect": bool(t.get("side_effect")),
                      "deps": t["deps"], "note": "; ".join(note)})
    if not retry:
        raise BubsError(f"run {run_id}: every task finished; nothing to retry")
    unknown = sorted(set(saved) - {t["id"] for t in plan["tasks"]})
    state = [run["status"], run["retries"]] + sorted((k, v["status"], v["attempts"]) for k, v in saved.items())
    token = hashlib.sha256(json.dumps(state).encode()).hexdigest()[:16]
    return {"run_id": run_id, "run_status": run["status"], "round": run["retries"] + 1, "retry": retry,
            "reuse": reuse, "ignored_records": unknown, "token": token}
