"""A finished run as one Markdown document: the Captain's answer first, then each role's output.

Built only from what the database holds, so it reads the same from the CLI, the web app or a later
session. Model output is included as written: it is the user's own result, not something Bubs executes.
"""
import json
import os

from . import BubsError

ICON = {"verified": "✓ verified", "done": "✓ done", "unfinished": "◐ not finished", "failed": "✗ failed", "skipped": "⊘ skipped",
        "needs-approval": "⏸ needs approval", "cancelled": "■ cancelled", "interrupted": "⚠ interrupted"}


def run_markdown(db, run_id, details=True):
    rows = db.q("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not rows:
        raise BubsError(f"no run {run_id}")
    run = dict(rows[0])
    tasks = [dict(t) for t in db.q("SELECT * FROM run_tasks WHERE run_id = ? ORDER BY rowid", (run_id,))]
    try:
        plan = json.loads(run.get("plan_json") or "{}")
    except ValueError:
        plan = {}
    asks = {t.get("id"): t.get("task", "") for t in plan.get("tasks", []) if isinstance(t, dict)}
    out = [f"# {run['goal']}", "",
           f"Run `{run_id}` · status **{run['status']}** · {run.get('provider') or ''} {run.get('model') or ''}".rstrip(),
           f"Started {run['started_at']}" + (f", ended {run['ended_at']}" if run.get("ended_at") else ""), ""]
    if isinstance(plan.get("workflow"), str):
        out += [f"Workflow: `{plan['workflow']}`", ""]
    docs = [d.get("name", "") for d in plan.get("documents") or [] if isinstance(d, dict)]
    if docs:
        out += ["Attached documents: " + ", ".join(f"`{n}`" for n in docs), ""]
    after = plan.get("after") if isinstance(plan.get("after"), dict) else None
    if after:
        out += [f"Follows up on run `{after.get('run')}`: {after.get('goal', '')}", ""]
    if run.get("final_status") == "done" and run.get("final_output"):
        out += ["## Final answer", "", run["final_output"].strip(), ""]
    elif run.get("final_status"):
        out += ["## Final answer", "", f"_Not written: {run.get('final_reason') or run['final_status']}._", ""]
    out += ["## Team", "", "| Task | Role | Status | Note |", "|---|---|---|---|"]
    for t in tasks:
        note = " ".join(x for x in (t.get("reason") or "", f"checked by {t['verified_by']}" if t.get("verified_by") else "") if x)
        out.append(f"| {t['task_id']} | {t['role']} | {ICON.get(t['status'], t['status'])} | {_cell(note)} |")
    out.append("")
    if details:
        for t in tasks:
            if not t.get("output"):
                continue
            out += [f"## {t['task_id']} · {t['role']}", ""]
            if asks.get(t["task_id"]):
                out += [f"> {_cell(asks[t['task_id']])}", ""]
            out += [t["output"].strip(), ""]
    out += ["---", "_Written by Bubs from the run's saved record. Check facts and numbers before you rely on them._", ""]
    return "\n".join(out)


def _cell(s):
    return " ".join(str(s or "").split()).replace("|", "\\|")


def write_new(path, text):
    """Write text to a new file only: never over an existing one."""
    try:
        f = open(path, "x", encoding="utf-8", newline="\n")
    except FileExistsError:
        raise BubsError(f"{path} already exists. Nothing was written; pick another file name.") from None
    try:
        with f:
            f.write(text)
    except BaseException:
        os.remove(path)          # ours, created just above: don't leave half a report behind
        raise
    return os.path.abspath(path)
