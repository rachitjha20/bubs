"""Finish this (app 2.0.0b36): one tap sends the team back for only what a build left undone.

Aditya chose this on 29 Dec 2026 with the browser test. A build that ends with gaps (tasks that didn't
finish or were skipped, a critic's FIX that wasn't settled, a code check problem, the wrong technology, a
failed browser check; since the 30 Dec 2026 fix only journeys where the app itself went wrong, never ones Bubs' own
test couldn't follow; and a security finding, 2.0.0b44) gets a list of those gaps, taken from Bubs' own records of the run, never from a
model's summary. "Finish this" starts a follow-up run in the same folder, with the same project,
permissions, technology and look, whose request is that list and nothing more. It is a new run, so it keeps
to the cost limit like any other, and with running code on it ends with a new browser test of its own.
"""
import json
import re

from . import BubsError, browsertest, seccheck, security

OPEN = ("unfinished", "failed", "skipped", "cancelled", "interrupted", "needs-approval", "queued", "running")
FIX_LINE = re.compile(r"^\W*(?:FIX|FAIL)\s+([A-Za-z0-9_.-]+)\s*:\s*(.+)$", re.M)
VERDICT_FIX = re.compile(r"^\W*VERDICT:\s*(?:FIX|FAIL)\b(.*)", re.M | re.S)
MAX_GAPS = 25


def _trace(db, run_id, event):
    rows = db.q("SELECT detail FROM trace WHERE run_id = ? AND event = ? ORDER BY rowid DESC LIMIT 1", (run_id, event))
    if not rows or not rows[0]["detail"]:
        return None
    try:
        return json.loads(rows[0]["detail"])
    except ValueError:
        return None


def gaps(db, run_id):
    """What the run left undone, from Bubs' own records: [{kind, what, detail}]."""
    rows = db.q("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not rows:
        raise BubsError("no such run")
    run = rows[0]
    try:
        plan = json.loads(run["plan_json"] or "{}") or {}
    except ValueError:
        plan = {}
    titles = {t.get("id"): t.get("task") or t.get("title") or "" for t in plan.get("tasks") or []}
    tasks = [dict(r) for r in db.q("SELECT * FROM run_tasks WHERE run_id = ? ORDER BY rowid", (run_id,))]
    out = []
    for t in tasks:
        if t["status"] in OPEN:
            out.append({"kind": "task", "what": f"{t['role']}: {titles.get(t['task_id']) or t['task_id']}"[:200],
                        "detail": f"ended {t['status']}" + (f" ({t['reason']})" if t.get("reason") else "")})
    unapproved = set((_trace(db, run_id, "not_approved") or {}).get("tasks") or [])
    for t in tasks:
        if t["role"] != "critic" or not t.get("output"):
            continue
        text = t["output"]
        lines = [(tid, why) for tid, why in FIX_LINE.findall(text) if tid in unapproved or not unapproved]
        lines = [x for x in lines if any(r["task_id"] == x[0] and r["status"] != "verified" for r in tasks)]
        for tid, why in lines:
            out.append({"kind": "review", "what": f"critic's FIX for {tid}", "detail": why.strip()[:400]})
        if not lines and unapproved:
            m = VERDICT_FIX.search(text)
            if m:
                out.append({"kind": "review", "what": "critic's FIX", "detail": m.group(1).strip()[:600]})
    code = _trace(db, run_id, "code_check_run") or {}
    for p in (code.get("problems") or [])[:10]:
        out.append({"kind": "code", "what": "code check", "detail": str(p)[:300]})
    st = code.get("start") or {}
    if st.get("ran") and st.get("started") is False:
        out.append({"kind": "code", "what": "start check", "detail": "the app didn't start: " + str(st.get("detail"))[:300]})
    tech = _trace(db, run_id, "tech_check") or {}
    if tech and tech.get("ok") is False:
        out.append({"kind": "tech", "what": "technology", "detail": str(tech.get("detail"))[:400]})
    try:
        sec = seccheck.load(run_id)
    except ValueError:
        sec = None
    if sec:
        for f in seccheck.fixes(sec):
            if f.get("ours", True):
                out.append({"kind": "security", "what": "security check",
                            "detail": f"{f['file']}:{f['line']}: {f['title']}. Fix: {f['fix']}"[:400]})
        for o in sec.get("open") or []:
            if o.get("level") == seccheck.FIX:
                out.append({"kind": "security", "what": "security check (running app)",
                            "detail": f"{o['title']} ({o['evidence']}). Fix: {o['fix']}"[:400]})
    bt = browsertest.load(run_id)
    if bt and bt.get("ran"):
        for p in bt.get("problems") or []:
            out.append({"kind": "browser", "what": "browser test", "detail": p[:400]})
        for n in (bt.get("notes") or [])[:6]:
            out.append({"kind": "look", "what": "browser test (how it looks)", "detail": n[:300]})
        lr = bt.get("look_review") or {}
        if (lr.get("fix") or {}).get("status") != "done":       # fixes the run's own fix round didn't make
            for f in ((lr.get("review") or {}).get("fixes") or [])[:5]:
                out.append({"kind": "look", "what": f"look review ({f.get('where') or 'page'})",
                            "detail": f"{f.get('what')}: {f.get('how')}"[:400]})
    return security.redact(out[:MAX_GAPS])


def preview(db, run_id):
    """What Finish this would do: the gaps and the request it would send."""
    rows = db.q("SELECT id, goal, status FROM runs WHERE id = ?", (run_id,))
    if not rows:
        raise BubsError("no such run")
    if rows[0]["status"] in ("running", "starting"):
        raise BubsError("this run is still going; finish it once it ends")
    if empty_finish(db, run_id):
        # 1 Jan 2027: a Finish run that did nothing offered Finish again, and three were pressed in 34
        # seconds on an old build. Offering it once more only repeats the same empty run.
        return {"run": run_id, "status": rows[0]["status"], "gaps": [], "goal": None,
                "note": "This Finish run did nothing, so Bubs doesn't offer it again. Send a new request instead."}
    g = gaps(db, run_id)
    return {"run": run_id, "status": rows[0]["status"], "gaps": g, "goal": brief(rows[0]["goal"], g) if g else None}


def empty_finish(db, run_id):
    """True for a Finish run that ended without any task's work (status skipped or failed)."""
    rows = db.q("SELECT status, goal, plan_json FROM runs WHERE id = ?", (run_id,))
    if not rows or rows[0]["status"] not in ("skipped", "failed"):
        return False
    try:
        plan = json.loads(rows[0]["plan_json"] or "{}") or {}
    except ValueError:
        plan = {}
    said = str(plan.get("request") or rows[0]["goal"] or "")
    return bool(plan.get("finish")) or said.startswith("Finish the earlier build")


def brief(goal, items):
    """The follow-up run's request: finish only these, in the same folder, keeping the rest."""
    lines = [f"Finish the earlier build (\u201c{str(goal)[:300]}\u201d) in the same folder. Work only on the gaps "
             "below, which Bubs found in its own checks of that run. Keep everything that already works, the "
             "technology and the look as they are. When it's done, start the app and check each gap again.",
             "Don't rename or reword buttons, links, headings or messages that work just to match a browser test: "
             "Bubs' browser test reads the app's own words. Change words only where a gap says what a person sees "
             "is wrong.", "", "Gaps:"]
    for n, x in enumerate(items, 1):
        lines.append(f"{n}. [{x['what']}] {x['detail']}")
    return "\n".join(lines)
