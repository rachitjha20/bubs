"""Two AIs race on one request (2.0.0b59). Off by default: a race costs about twice what one request does.

How a race goes:

1. The person's folder is copied twice, into Bubs' own folder (BUBS_HOME/races/<id>/a and /b). The two racers
   never write in the same folder, so neither can overwrite the other's work, and neither touches the
   person's files while it works.
2. Racer A is the person's usual setup (main AI, plus any AI per helper). Racer B is the second AI picked in
   Settings (race_ai), for every helper; with none picked it is the main AI again, which still gives a second
   try. Both follow the same plan, one after the other (the app runs one request at a time), each as a
   normal run with its own events, cost and checks.
3. The checker compares them. Facts first, from Bubs' own checks (did it finish, did the browser test pass,
   is a security fix still open, does the code start). When the facts don't settle it, one call to the main
   AI reads both answers and changes, without knowing which AI made which (the order is shuffled), and picks.
4. The pick's files are copied into the person's folder as one change set (changes.py), so the change view
   and Undo work on it like on any request. A file the person changed since the race began is left alone.
   With a project that saves files without asking this happens by itself; otherwise the person picks.
   The other racer's copy stays until the person deletes it, so "use the other one" is one click.
"""
import hashlib
import json
import os
import random
import shutil
import stat
import uuid
from contextlib import contextmanager

from . import BubsError, changes, security
from .memory import now

SIDES = ("a", "b")
COPY_FILES = 5000                   # a folder with more files than this is too big to race in
COPY_BYTES = 300 * 1024 * 1024      # ... or more bytes than this
SKIP_DIRS = changes.SKIP_DIRS       # never copied in (node_modules and the like): a racer reinstalls them
DONE = ("applied", "picked", "no-winner", "cancelled", "failed", "interrupted")
ANSWER_CHARS = 5000                 # of each racer's final answer, for the checker
DIFF_CHARS = 9000                   # of each racer's changes, for the checker
FACTS_DECIDE = 2                    # a lead this big on the facts decides without asking the AI


# ------------------------------------------------------------------ folders
def home(db):
    if db.path and db.path != ":memory:":
        return os.path.dirname(os.path.abspath(db.path))
    return os.environ.get("BUBS_HOME") or os.path.join(os.path.expanduser("~"), ".bubs")


def folder(db, race_id, side):
    if side not in SIDES or not race_id or not race_id.replace("-", "").isalnum():
        raise BubsError("no such racer")
    return os.path.join(home(db), "races", race_id, side)


def _files(root):
    """(rel, full) of the regular files under root, skipping SKIP_DIRS and links."""
    if not root or not os.path.isdir(root):
        return
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not os.path.islink(os.path.join(d, x)))
        for n in sorted(names):
            full = os.path.join(d, n)
            try:
                st = os.lstat(full)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                yield os.path.relpath(full, root).replace(os.sep, "/"), full


def _sha_file(full):
    h = hashlib.sha256()
    with open(full, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest(root):
    """{path: sha256} of the folder's files, refusing a folder too big to race in."""
    out, total = {}, 0
    for rel, full in _files(root):
        total += os.path.getsize(full)
        if len(out) >= COPY_FILES or total > COPY_BYTES:
            raise BubsError(f"this folder is too big for a race (more than {COPY_FILES} files or "
                            f"{COPY_BYTES // (1024 * 1024)} MB, not counting node_modules and the like); "
                            "send the request without racing")
        out[rel] = _sha_file(full)
    return out


def copy_in(src, dst, files):
    """Copy the listed files of src into a new, empty dst (times kept)."""
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    for rel in files:
        target = os.path.join(dst, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(os.path.join(src, rel.replace("/", os.sep)), target)


def delta(base, racer_root):
    """What a racer changed against the folder as it was: {path: "added" | "changed" | "deleted"}."""
    now_files = {rel: _sha_file(full) for rel, full in _files(racer_root)}
    out = {}
    for rel, sha in now_files.items():
        if rel not in base:
            out[rel] = "added"
        elif base[rel] != sha:
            out[rel] = "changed"
    for rel in base:
        if rel not in now_files:
            out[rel] = "deleted"
    return dict(sorted(out.items()))


# ------------------------------------------------------------------ the record
def create(db, goal, workspace, project, ai_a, ai_b, auto_apply):
    rid = uuid.uuid4().hex[:12]
    base = manifest(workspace) if workspace and os.path.isdir(workspace) else {}
    for side in SIDES:
        copy_in(workspace, folder(db, rid, side), base) if base else _empty(folder(db, rid, side))
    db.x("INSERT INTO races(id, goal, workspace, project, status, ai_a, ai_b, manifest, auto_apply, created_at)"
         " VALUES (?,?,?,?,?,?,?,?,?,?)",
         (rid, security.redact(goal or "")[:4000], workspace, project, "racing", json.dumps(ai_a), json.dumps(ai_b),
          json.dumps(base), 1 if auto_apply else 0, now()))
    return rid


def _empty(path):
    if os.path.exists(path):
        shutil.rmtree(path)
    os.makedirs(path)


def set_fields(db, race_id, **kw):
    cols = ", ".join(f"{k} = ?" for k in kw)
    db.x(f"UPDATE races SET {cols} WHERE id = ?", (*[json.dumps(v) if isinstance(v, (dict, list)) else v
                                                     for v in kw.values()], race_id))


def row(db, race_id):
    r = db.q("SELECT * FROM races WHERE id = ?", (race_id,))
    if not r:
        raise BubsError("no such race")
    out = dict(r[0])
    for k in ("ai_a", "ai_b", "verdict", "manifest"):
        try:
            out[k] = json.loads(out[k]) if out[k] else None
        except ValueError:
            out[k] = None
    return out


def recover(db):
    """Races left going by a process that stopped are marked interrupted; their copies stay for the person."""
    try:
        db.x("UPDATE races SET status = 'interrupted', ended_at = ? WHERE status IN ('racing', 'checking')", (now(),))
    except Exception:       # an old database without the table: nothing to recover
        pass


# ------------------------------------------------------------------ who races
def ai_label(provider):
    return {"provider": getattr(provider, "name", "") or "", "model": getattr(provider, "model", "") or ""}


@contextmanager
def racer_b(orch, provider):
    """Racer B's AI does every part of its run (no AI per helper, no model per size), then the usual setup
    comes back, whatever happened."""
    saved = (orch.provider, orch.team_providers, orch.role_providers, orch.model_tiers)
    if provider is not None:
        orch.provider, orch.team_providers, orch.role_providers, orch.model_tiers = provider, {}, {}, {}
    try:
        yield
    finally:
        orch.provider, orch.team_providers, orch.role_providers, orch.model_tiers = saved


# ------------------------------------------------------------------ the checker
def side_facts(db, ledger, run_id, result, base, racer_root):
    """What Bubs itself knows about one racer's work: no AI involved."""
    result = result or {}
    st = result.get("status")
    if not st and run_id:
        r = db.q("SELECT status FROM runs WHERE id = ?", (run_id,))
        st = r[0][0] if r else None
    final = result.get("final") or {}
    bt, sec, tc, cc = (result.get(k) for k in ("browser_test", "security_check", "tech_check", "code_check"))
    files = delta(base, racer_root) if racer_root and os.path.isdir(racer_root) else {}
    cost = 0.0
    if ledger is not None and run_id:
        c = ledger.summary(run_id).get("cost") or {}
        cost = round((c.get("actual_usd") or 0) + (c.get("estimated_usd") or 0), 4)
    f = {"run": run_id, "status": st or "failed", "answered": final.get("status") == "done",
         "files": files, "cost_usd": cost,
         "browser_test": None if not bt or not bt.get("ran") else {"ok": bool(bt.get("ok")),
                                                                  "problems": int(bt.get("problems") or 0)},
         "security_fixes_open": int((sec or {}).get("fix") or 0) if sec else 0,
         "code_problems": _code_problems(cc),
         "tech_ok": None if not tc else bool(tc.get("ok"))}
    f["score"] = score(f)
    return f


def _code_problems(cc):
    if not isinstance(cc, dict):
        return 0
    for k in ("problems", "blocking", "findings"):
        v = cc.get(k)
        if isinstance(v, list):
            return len(v)
        if isinstance(v, int):
            return v
    return 0


def score(f):
    """Points from the facts alone. Finishing counts most; each check that failed takes a point off."""
    pts = {"ok": 4, "partial": 2}.get(f["status"], 0)
    if f["answered"]:
        pts += 1
    bt = f.get("browser_test")
    if bt:
        pts += 1 if bt["ok"] else -min(2, max(1, bt["problems"]))
    if f.get("security_fixes_open"):
        pts -= 1
    if f.get("code_problems"):
        pts -= 1
    if f.get("tech_ok") is False:
        pts -= 1
    return pts


def _finished(f):
    return f["status"] in ("ok", "partial")


def _diff_text(base_root, racer_root, files, limit):
    """The racer's changes as text for the checker, cut to limit."""
    import difflib
    out, used = [], 0
    for rel, what in files.items():
        if used >= limit:
            out.append(f"... and {len(files) - len(out)} more files")
            break
        head = f"### {rel} ({what})"
        body = ""
        if what != "deleted":
            try:
                with open(os.path.join(racer_root, rel.replace("/", os.sep)), encoding="utf-8") as fh:
                    new = fh.read()
            except (OSError, UnicodeDecodeError):
                new = None
            old = ""
            if what == "changed" and base_root:
                try:
                    with open(os.path.join(base_root, rel.replace("/", os.sep)), encoding="utf-8") as fh:
                        old = fh.read()
                except (OSError, UnicodeDecodeError):
                    old = None
            if new is None or old is None:
                body = "(not text)"
            elif what == "added":
                body = new
            else:
                body = "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=2))
        piece = (head + "\n" + body)[: max(200, limit - used)]
        out.append(piece)
        used += len(piece)
    return "\n\n".join(out) if out else "(no files changed)"


JUDGE_SYSTEM = (
    "You are the checker in a race: two AI teams did the same request, separately. Decide which result is "
    "better for the person who asked. Judge what was delivered, not what the answer claims: read the changes. "
    "Count: does it do what was asked, does it work (Bubs' own checks are facts), is anything missing or "
    "broken, is it safe, is it well made. Length is not quality. You don't know which AI made which, and that "
    "doesn't matter. Reply with one JSON object only: "
    '{"better": 1 or 2 or 0 for "as good as each other", "why": "two or three plain sentences", '
    '"score_1": 0-10, "score_2": 0-10, "missing_1": ["..."], "missing_2": ["..."]}')


def _entry(n, facts, answer, diff):
    checks = {k: facts[k] for k in ("status", "browser_test", "security_fixes_open", "code_problems", "tech_ok")}
    return (f"## Result {n}\nBubs' checks: {json.dumps(checks)}\nFiles: {len(facts['files'])} changed\n\n"
            f"### Its answer\n{(answer or '(no answer)')[:ANSWER_CHARS]}\n\n### Its changes\n{diff}")


def judge(provider, ledger, race_id, goal, entries, rng=None, max_tokens=1500, timeout=180):
    """One call to the main AI comparing the two results, in a shuffled order. entries: {"a": (facts, answer,
    diff), "b": ...}. Returns {"better": "a" | "b" | None, "why", "scores", "missing", "order"}; raises on a
    reply that can't be read (the caller falls back to the facts)."""
    from .planning import extract_json
    from .providers.base import Request
    order = list(SIDES)
    (rng or random).shuffle(order)
    text = (f"# The request\n{goal}\n\n" + "\n\n".join(_entry(i + 1, *entries[s]) for i, s in enumerate(order)))
    req = Request(messages=[{"role": "user", "content": text}], system=JUDGE_SYSTEM, max_tokens=max_tokens,
                  timeout=timeout)
    res = provider.generate(req)
    if ledger is not None:
        ledger.record(res, run_id=race_id, task_id="race-checker")
    data = extract_json(res.text or "")
    if not isinstance(data, dict) or data.get("better") not in (0, 1, 2, "0", "1", "2"):
        raise BubsError("the checker's reply had no pick")
    n = int(data["better"])
    pick = order[n - 1] if n else None
    side_of = {str(i + 1): s for i, s in enumerate(order)}
    scores, missing = {}, {}
    for i, s in side_of.items():
        v = data.get(f"score_{i}")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            scores[s] = max(0, min(10, round(float(v), 1)))
        m = data.get(f"missing_{i}")
        if isinstance(m, list):
            missing[s] = [security.redact(str(x))[:300] for x in m[:8]]
    # The checker numbered them in its shuffled order; the person reads racer letters.
    import re
    why = re.sub(r"\b([Rr])esult ([12])\b", lambda m: ("R" if m.group(1) == "R" else "r") + "acer " + side_of[m.group(2)].upper(),
                 str(data.get("why") or ""))
    return {"better": pick, "why": security.redact(why)[:1200], "scores": scores,
            "missing": missing, "order": order, "model": res.model, "provider": res.provider}


def decide(facts, ai=None, ai_error=None):
    """The pick and how it was made, from both racers' facts and (when it ran) the AI's comparison."""
    fa, fb = facts["a"], facts["b"]
    if not _finished(fa) and not _finished(fb):
        return {"winner": None, "by": "facts", "why": "Neither racer finished, so there is nothing to pick."}
    if _finished(fa) != _finished(fb):
        w = "a" if _finished(fa) else "b"
        return {"winner": w, "by": "facts", "why": f"Only racer {w.upper()} finished its work."}
    lead = fa["score"] - fb["score"]
    if abs(lead) >= FACTS_DECIDE:
        w = "a" if lead > 0 else "b"
        return {"winner": w, "by": "facts",
                "why": f"Bubs' own checks went clearly better for racer {w.upper()} ({max(fa['score'], fb['score'])} "
                       f"points to {min(fa['score'], fb['score'])})."}
    if ai and ai.get("better"):
        return {"winner": ai["better"], "by": "checker", "why": ai.get("why") or ""}
    if lead:
        w = "a" if lead > 0 else "b"
        return {"winner": w, "by": "facts", "why": ("The checker found them as good as each other; " if ai else
                                                    "The checker couldn't compare them; ") +
                f"Bubs' own checks went a little better for racer {w.upper()}."}
    w = "a" if fa["cost_usd"] <= fb["cost_usd"] else "b"
    return {"winner": w, "by": "cost", "why": ("The checker found them as good as each other" if ai else
                                              "The checker couldn't compare them") +
            f" and Bubs' checks agree, so the one that cost less (racer {w.upper()}) is picked."}


def check(db, ledger, provider, race_id, results, rng=None):
    """Compare the two racers and save the verdict. results: {"a": run result or None, "b": ...}."""
    r = row(db, race_id)
    set_fields(db, race_id, status="checking")
    base = r["manifest"] or {}
    base_root = r["workspace"]
    facts = {s: side_facts(db, ledger, r[f"run_{s}"], results.get(s), base, folder(db, race_id, s)) for s in SIDES}
    ai, err = None, None
    need_ai = (all(_finished(facts[s]) for s in SIDES) and abs(facts["a"]["score"] - facts["b"]["score"]) < FACTS_DECIDE)
    if need_ai and provider is not None:
        entries = {}
        for s in SIDES:
            res = results.get(s) or {}
            answer = ((res.get("final") or {}).get("output")) or _final_from_db(db, r[f"run_{s}"])
            entries[s] = (facts[s], answer, _diff_text(base_root, folder(db, race_id, s), facts[s]["files"], DIFF_CHARS))
        try:
            ai = judge(provider, ledger, race_id, r["goal"], entries, rng=rng)
        except Exception as e:           # a failed comparison falls back to the facts, it never ends the race
            err = security.redact(str(e))[:300]
    pick = decide(facts, ai, err)
    verdict = {"facts": facts, "ai": ai, "ai_error": err, **pick}
    status = "picked" if pick["winner"] else "no-winner"
    set_fields(db, race_id, verdict=verdict, winner=pick["winner"], status=status,
               ended_at=None if status == "picked" else now())
    return verdict


def _final_from_db(db, run_id):
    if not run_id:
        return ""
    r = db.q("SELECT final_output FROM runs WHERE id = ?", (run_id,))
    return (r[0][0] or "") if r else ""


# ------------------------------------------------------------------ putting the pick in the person's folder
def apply(db, race_id, side, anyway=()):
    """Copy one racer's changes into the real folder as a change set of its own (Undo puts it back). A file
    that changed in the real folder since the race began is skipped unless its path is in anyway. If the
    other racer's copy is in, it is undone first. Returns what was copied and skipped."""
    r = row(db, race_id)
    if side not in SIDES:
        raise BubsError("pick racer a or b")
    if r["status"] in ("racing", "checking"):
        raise BubsError("the race is still going")
    ws, base = r["workspace"], r["manifest"] or {}
    if not ws:
        raise BubsError("this race had no folder, so there is nothing to copy in")
    src = folder(db, race_id, side)
    if not os.path.isdir(src):
        raise BubsError("that racer's copy was deleted, so it can't be used any more")
    fa = ((r["verdict"] or {}).get("facts") or {}).get(side) or {}
    if fa and not _finished(fa):
        raise BubsError(f"racer {side.upper()} didn't finish, so its work can't be used")
    if r["applied"] and _undone(db, r["applied_set"]):
        r["applied"] = None                    # the person undid the copy: nothing of the race is in the folder
    if r["applied"] == side:
        return {"copied": [], "skipped": [], "set": r["applied_set"], "already": True}
    if r["applied"] and r["applied_set"]:
        out = changes.undo(db, r["applied_set"], actor="race")
        if out.get("skipped"):
            raise BubsError("the other racer's files changed since they were copied in, so Bubs won't swap "
                            "them; undo them in the change view first")
    files = delta(base, src)
    rec = changes.Recorder(db)
    set_id = uuid.uuid4().hex[:12]           # like a run id, so every change view and Undo take it
    real = os.path.realpath(ws)
    os.makedirs(real, exist_ok=True)
    rec.begin(set_id, real)
    copied, skipped = [], []
    try:
        for rel, what in files.items():
            dest = changes._full(real, rel)
            now_state = _sha_file(dest) if os.path.isfile(dest) else (None if not os.path.lexists(dest) else "other")
            if now_state != base.get(rel) and rel not in anyway:
                skipped.append({"path": rel, "why": "it changed in your folder after the race began"})
                continue
            rec.before(real, dest, actor=f"race:{side}")
            try:
                if what == "deleted":
                    if os.path.isfile(dest):
                        os.remove(dest)
                else:
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.copy2(os.path.join(src, rel.replace("/", os.sep)), dest)
                copied.append({"path": rel, "change": what})
            finally:
                rec.after(real, dest, actor=f"race:{side}")
    finally:
        rec.end(set_id)
    set_fields(db, race_id, applied=side, applied_set=set_id, status="applied", ended_at=now())
    return {"copied": copied, "skipped": skipped, "set": set_id}


def _undone(db, set_id):
    s = changes.summary(db, set_id) if set_id else None
    return bool(s) and s["state"] in ("undone", "none")


def delete_copies(db, race_id):
    r = row(db, race_id)
    if r["status"] in ("racing", "checking"):
        raise BubsError("the race is still going")
    shutil.rmtree(os.path.join(home(db), "races", race_id), ignore_errors=True)
    set_fields(db, race_id, note="copies deleted")
    return {"deleted": True}


def view(db, ledger, race_id):
    """The race for a page: both racers, the pick and why, what is in the folder now."""
    r = row(db, race_id)
    v = r["verdict"] or {}
    sides = {}
    for s in SIDES:
        f = (v.get("facts") or {}).get(s) or {}
        run = r[f"run_{s}"]
        status = f.get("status")
        if not status and run:
            q = db.q("SELECT status FROM runs WHERE id = ?", (run,))
            status = q[0][0] if q else "starting"
        cost = f.get("cost_usd")
        if cost is None and run and ledger is not None:
            c = ledger.summary(run).get("cost") or {}
            cost = round((c.get("actual_usd") or 0) + (c.get("estimated_usd") or 0), 4)
        sides[s] = {"run": run, "ai": r[f"ai_{s}"], "status": status or ("waiting" if not run else "starting"),
                    "cost_usd": cost, "files": len(f.get("files") or {}), "score": f.get("score"),
                    "browser_test": f.get("browser_test"), "security_fixes_open": f.get("security_fixes_open"),
                    "checker_score": ((v.get("ai") or {}).get("scores") or {}).get(s),
                    "missing": ((v.get("ai") or {}).get("missing") or {}).get(s) or [],
                    "copy_kept": os.path.isdir(folder(db, race_id, s))}
    checker = 0.0
    if ledger is not None:
        c = ledger.summary(race_id).get("cost") or {}
        checker = round((c.get("actual_usd") or 0) + (c.get("estimated_usd") or 0), 4)
    applied = None if r["applied"] and _undone(db, r["applied_set"]) else r["applied"]
    total = round(sum(x["cost_usd"] or 0 for x in sides.values()) + checker, 4)
    return {"id": r["id"], "goal": r["goal"], "status": r["status"], "workspace": r["workspace"],
            "project": r["project"], "racers": sides, "winner": r["winner"], "by": v.get("by"), "why": v.get("why"),
            "ai_error": v.get("ai_error"), "applied": applied, "applied_set": r["applied_set"] if applied else None,
            "auto_apply": bool(r["auto_apply"]), "checker_cost_usd": checker, "cost_usd": total,
            "created_at": r["created_at"], "ended_at": r["ended_at"], "note": r["note"],
            "done": r["status"] in DONE}


def follow_up_of(db, run_id):
    """The run a follow-up continues: after a race, the racer whose work is in the folder (else the pick)."""
    try:
        r = db.q("SELECT id, run_a, run_b, applied, winner FROM races WHERE run_a = ? OR run_b = ?", (run_id, run_id))
    except Exception:
        return run_id
    if not r:
        return run_id
    side = r[0]["applied"] or r[0]["winner"]
    return (r[0][f"run_{side}"] if side in SIDES else None) or run_id


def listing(db, limit=50):
    return [dict(x) for x in db.q("SELECT id, goal, status, winner, applied, run_a, run_b, created_at, ended_at"
                                  " FROM races ORDER BY created_at DESC LIMIT ?", (max(1, min(int(limit), 200)),))]
