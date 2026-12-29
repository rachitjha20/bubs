"""The squad at a glance: who is on the latest run, what each role is doing, and what it has spent.

Read only. It answers in the same shape as the plugin widget's status.json (`bubs.py serve`), so one
squad view (the desktop companion, or anything else) can show either. Built from the database alone:
the latest run (or the one running now), its plan, its task rows, its usage rows and its trace.

Token numbers are what the usage table holds. Each agent and the totals carry `tokens_kind`: actual (all
from the provider), estimated (all Bubs' own estimate), mixed, or unknown (calls with no numbers at all).
Efficiency is the plugin's formula, finished tasks per 10,000 tokens, so both views mean the same thing.
"""
import json

ACTIVE = {"running": "working", "queued": "thinking", "revising": "working"}
FINISHED = {"done": "done", "verified": "done", "revised": "done", "unfinished": "done", "failed": "error",
            "cancelled": "idle", "skipped": "idle"}
RANK = {"working": 0, "thinking": 1, "error": 2, "done": 3, "idle": 4}
DONE_STATUSES = ("done", "verified", "revised")


def _kind(kinds):
    kinds = {k for k in kinds if k}
    if not kinds:
        return "none"
    if kinds == {"actual"}:
        return "actual"
    if kinds == {"estimated"}:
        return "estimated"
    if kinds == {"unknown"}:
        return "unknown"
    return "mixed"


def _state(status, run_running):
    if status in ACTIVE:
        # A queued task on a run that has stopped never started: it isn't waiting on anything any more.
        return ACTIVE[status] if run_running else "idle"
    return FINISHED.get(status, "idle")


def _event_text(event, detail):
    try:
        d = json.loads(detail) if detail else {}
    except ValueError:
        d = {}
    if not isinstance(d, dict):
        d = {}
    bits = [f"{k} {v}" for k, v in d.items() if isinstance(v, (str, int, float, bool)) and k != "task"]
    head = f"{d['task']}: " if isinstance(d.get("task"), str) else ""
    return head + event.replace("_", " ") + (" · " + ", ".join(bits) if bits else "")


def snapshot(b, running_id=None, pending_approvals=0):
    """The squad for the run going now, else the latest run, else an empty squad (nothing made up)."""
    roles = b.catalog.roles()
    roster = {"manager": {"name": "Captain", "emoji": "🧠", "color": "", "team": "lead",
                          "summary": "Plans, delegates, verifies and writes the final answer"}}
    for rid, r in roles.items():
        roster[rid] = {"name": r.get("name") or rid, "emoji": r.get("emoji") or "", "color": "",
                       "team": r.get("team") or "custom", "summary": r.get("does") or ""}
    agents = {rid: {"state": "idle", "task": "", "tokens": 0, "tokens_kind": "none", "updated": None}
              for rid in roster}

    row = None
    if running_id:
        rows = b.db.q("SELECT * FROM runs WHERE id = ?", (running_id,))
        row = rows[0] if rows else None
    if row is None:
        rows = b.db.q("SELECT * FROM runs ORDER BY started_at DESC, rowid DESC LIMIT 1")
        row = rows[0] if rows else None

    out = {"source": "bubs-app", "goal": "", "run": None, "roster": roster, "agents": agents, "tasks": [],
           "events": [], "attention": {"pending_approvals": int(pending_approvals or 0)},
           "metrics": {"tokens_used": 0, "tokens_kind": "none", "budget": None, "budget_pct": None,
                       "tasks_done": 0, "tasks_total": 0, "efficiency": 0.0, "mode": None}}
    if row is None:
        return out

    run = dict(row)
    rid = run["id"]
    run_running = run["status"] == "running" or rid == running_id
    try:
        plan = json.loads(run.get("plan_json") or "{}")
    except ValueError:
        plan = {}
    titles = {t.get("id"): t.get("task", "") for t in plan.get("tasks", []) if isinstance(t, dict)}
    out["goal"] = run["goal"]
    out["run"] = {"id": rid, "status": "running" if run_running else run["status"],
                  "started_at": run["started_at"], "ended_at": run["ended_at"],
                  "provider": run["provider"], "model": run["model"]}

    usage = {}
    for u in b.db.q("SELECT task_id, kind, COALESCE(input_tokens, 0) + COALESCE(output_tokens, 0) AS n"
                    " FROM usage WHERE run_id = ?", (rid,)):
        t = usage.setdefault(u["task_id"], {"n": 0, "kinds": set()})
        t["n"] += u["n"] or 0
        t["kinds"].add(u["kind"])

    task_rows = b.db.q("SELECT task_id, role, status, attempts, reason, started_at, ended_at FROM run_tasks"
                       " WHERE run_id = ? ORDER BY rowid", (rid,))
    kinds = {}
    for t in task_rows:
        role, tid = t["role"], t["task_id"]
        if role not in roster:      # a role card removed since the run: still show it, under its id
            roster[role] = {"name": role, "emoji": "", "color": "", "team": "custom", "summary": ""}
            agents[role] = {"state": "idle", "task": "", "tokens": 0, "tokens_kind": "none", "updated": None}
        a = agents[role]
        st = _state(t["status"], run_running)
        u = usage.get(tid, {"n": 0, "kinds": set()})
        a["tokens"] += u["n"]
        kinds.setdefault(role, set()).update(u["kinds"])
        if RANK[st] <= RANK[a["state"]]:
            a["state"], a["task"] = st, f"{tid}: {titles.get(tid, '')}".rstrip(": ")
            a["updated"] = t["ended_at"] or t["started_at"]
        out["tasks"].append({"id": tid, "title": titles.get(tid, ""), "agent": role, "status": t["status"],
                             "attempts": t["attempts"], "reason": t["reason"], "tokens": u["n"],
                             "tokens_kind": _kind(u["kinds"]), "started_at": t["started_at"],
                             "ended_at": t["ended_at"]})
    # The Captain's own calls: planning, synthesis, revisions, and anything not tied to a task row.
    task_ids = {t["task_id"] for t in task_rows}
    cap = agents["manager"]
    for tid, u in usage.items():
        if tid not in task_ids:
            cap["tokens"] += u["n"]
            kinds.setdefault("manager", set()).update(u["kinds"])
    cap["state"] = "working" if run_running else ("error" if run["status"] in ("error", "failed") else "done")
    cap["task"] = "running the squad" if run_running else f"run {run['status']}"
    cap["updated"] = run["ended_at"] or run["started_at"]
    for role, ks in kinds.items():
        agents[role]["tokens_kind"] = _kind(ks)

    used = sum(u["n"] for u in usage.values())
    done = sum(1 for t in task_rows if t["status"] in DONE_STATUSES)
    limit = int(b.cfg.get("run_token_limit") or 0) if isinstance(b.cfg, dict) else 0
    m = out["metrics"]
    m.update(tokens_used=used, tokens_kind=_kind(set().union(*[u["kinds"] for u in usage.values()]) if usage else set()),
             tasks_done=done, tasks_total=len(task_rows),
             efficiency=round(done / (used / 10000), 2) if used else 0.0)
    if limit > 0:
        m["budget"], m["budget_pct"] = limit, round(100 * used / limit, 1)
    out["events"] = [{"t": e["at"], "msg": _event_text(e["event"], e["detail"])}
                     for e in reversed(b.db.q("SELECT at, event, detail FROM trace WHERE run_id = ?"
                                              " ORDER BY id DESC LIMIT 12", (rid,)))]
    return out
