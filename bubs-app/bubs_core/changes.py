"""What each request changed in its folder, and undoing it (2.0.0b40).

People asked AI builders for two things Bubs didn't have: see what a request changed, and go back to how
things were before it, in one step. Projects are often not git repositories, so Bubs keeps its own record.

How it works:

- While a run goes, Bubs' own file tools (write_file, delete_file) tell the Recorder before and after they
  touch a path. The first time a run touches a path, its state before is kept (the bytes, once each, by
  SHA-256, in the database); every time, its state after. Folders a save had to create are kept as folder
  rows, so undo can remove them again.
- At the start and end of a run the folder is listed (size and time of each file, never the contents,
  skipping tool folders such as node_modules and .git). A file that changed without Bubs' file tools, by a
  command the team ran or by the person, is shown as "changed while it ran". Undo leaves those alone: Bubs
  never kept a copy of how they were.
- Undo puts a path back only if it is still exactly as the run left it. A file changed since, by the person
  or by a later request, is left alone and named, unless the person picks "undo anyway" for it. Nothing is
  lost even then: an undo is itself a change set, with the state it replaced kept, so Redo is an undo of the
  undo.
- A folder Bubs created is removed only when it is empty. A file too large to keep a copy of (over KEEP_BYTES)
  can't be put back, and the view says so; a new one Bubs made can still be removed.

Undo must not run while a run is going in the folder: the callers hold the run slot.
"""
import difflib
import hashlib
import json
import os
import stat
import tempfile
import threading
import uuid

from . import BubsError
from .memory import now

KEEP_BYTES = 5 * 1024 * 1024        # the largest file Bubs keeps a copy of
MAX_ROWS = 5000                     # paths one set records; more are not kept (and not undoable)
SCAN_FILES = 5000                   # files the start/end listing looks at; more and the listing is skipped
DIFF_CHARS = 200_000                # the most of one diff sent to a page
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".next", ".nuxt",
             ".cache", ".parcel-cache", ".pytest_cache", ".mypy_cache", "target", ".gradle", ".idea",
             ".bubs-run"}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _rel(workspace, full):
    return os.path.relpath(full, workspace).replace(os.sep, "/")


def _full(workspace, rel):
    """The path inside the workspace, refusing anything that would land outside it (also through a link)."""
    from .tools import _inside
    return _inside(workspace, rel.replace("/", os.sep))


def _state(full):
    """(state, bytes or None, sha or None, mode or None) of what is at full now."""
    try:
        st = os.lstat(full)
    except FileNotFoundError:
        return "absent", None, None, None
    if stat.S_ISDIR(st.st_mode):
        return "dir", None, None, None
    if not stat.S_ISREG(st.st_mode):
        return "other", None, None, None
    if st.st_size > KEEP_BYTES:
        h = hashlib.sha256()
        with open(full, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return "big", None, h.hexdigest(), stat.S_IMODE(st.st_mode)
    with open(full, "rb") as f:
        data = f.read()
    return "file", data, _sha(data), stat.S_IMODE(st.st_mode)


def _same(a_state, a_sha, b_state, b_sha):
    """Is one recorded state the same as another? A big file and a kept file match by their SHA."""
    if a_state in ("file", "big") and b_state in ("file", "big"):
        return a_sha == b_sha
    return a_state == b_state


def scan(workspace):
    """{path: [size, mtime_ns]} of the files in the folder, or None if it has more than SCAN_FILES."""
    out = {}
    if not workspace or not os.path.isdir(workspace):
        return out
    for root, dirs, files in os.walk(workspace):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not os.path.islink(os.path.join(root, d)))
        for name in files:
            full = os.path.join(root, name)
            try:
                st = os.lstat(full)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            out[_rel(workspace, full)] = [st.st_size, st.st_mtime_ns]
            if len(out) > SCAN_FILES:
                return None
    return out


class Recorder:
    """Keeps what one run's file tools change. One run at a time (the run slot), many tasks at once."""

    def __init__(self, db):
        self.db, self.lock, self.set_id, self.workspace = db, threading.Lock(), None, None

    # ------------------------------------------------------------------ a run's start and end
    def begin(self, run_id, workspace):
        """Start (or, for a retry, carry on) the run's change set. Never raises: a record that can't be kept
        must not stop the work."""
        if not workspace:
            return
        try:
            ws = os.path.realpath(workspace)
            with self.lock:
                self.set_id, self.workspace = run_id, ws
                if self.db.q("SELECT 1 FROM change_sets WHERE id = ?", (run_id,)):
                    self.db.x("UPDATE change_sets SET ended_at = NULL WHERE id = ?", (run_id,))   # a retry
                else:
                    listing = scan(ws)
                    self.db.x("INSERT INTO change_sets(id, kind, workspace, created_at, scan_before) VALUES (?,?,?,?,?)",
                              (run_id, "run", ws, now(), None if listing is None else json.dumps(listing)))
        except Exception:
            self.set_id = None

    def end(self, run_id):
        with self.lock:
            if self.set_id != run_id:
                return
            ws, self.set_id, self.workspace = self.workspace, None, None
        try:
            listing = scan(ws)
            self.db.x("UPDATE change_sets SET ended_at = ?, scan_after = ? WHERE id = ?",
                      (now(), None if listing is None else json.dumps(listing), run_id))
        except Exception:
            pass

    # ------------------------------------------------------------------ the file tools' calls
    def _active(self, workspace):
        return self.set_id and self.workspace and os.path.realpath(workspace) == self.workspace

    def before(self, workspace, full, actor=None):
        """Call before a file tool changes full. Keeps the state before, once per run and path, and the
        folders a save is about to create."""
        if not self._active(workspace):
            return
        try:
            with self.lock:
                missing, d = [], os.path.dirname(full)
                while d.startswith(self.workspace + os.sep) and not os.path.lexists(d):
                    missing.append(d)
                    d = os.path.dirname(d)
                for folder in reversed(missing):
                    self._first(_rel(self.workspace, folder), "dir", ("absent", None, None, None), actor)
                self._first(_rel(self.workspace, full), "file", _state(full), actor)
        except Exception:
            pass

    def after(self, workspace, full, actor=None):
        """Call after a file tool changed full (also when it failed: whatever is there now is recorded)."""
        if not self._active(workspace):
            return
        try:
            with self.lock:
                rel = _rel(self.workspace, full)
                st, data, sha, _ = _state(full)
                self._keep(data, sha)
                self.db.x("UPDATE file_changes SET after_state = ?, after_sha = ?, last_at = ?, actor = COALESCE(?, actor)"
                          " WHERE set_id = ? AND path = ?", (st, sha, now(), actor, self.set_id, rel))
                d = os.path.dirname(full)
                while d.startswith(self.workspace + os.sep):
                    self.db.x("UPDATE file_changes SET after_state = ? WHERE set_id = ? AND path = ? AND kind = 'dir'",
                              ("dir" if os.path.isdir(d) else "absent", self.set_id, _rel(self.workspace, d)))
                    d = os.path.dirname(d)
        except Exception:
            pass

    def _first(self, rel, kind, state, actor):
        st, data, sha, mode = state
        if self.db.q("SELECT 1 FROM file_changes WHERE set_id = ? AND path = ?", (self.set_id, rel)):
            return
        if self.db.q("SELECT COUNT(*) FROM file_changes WHERE set_id = ?", (self.set_id,))[0][0] >= MAX_ROWS:
            return
        self._keep(data, sha)
        t = now()
        self.db.x("INSERT INTO file_changes(set_id, path, kind, before_state, before_sha, before_mode, after_state,"
                  " after_sha, actor, first_at, last_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (self.set_id, rel, kind, st, sha, mode, st, sha, actor, t, t))

    def _keep(self, data, sha):
        if data is not None:
            self.db.x("INSERT OR IGNORE INTO change_blobs(sha, size, data) VALUES (?,?,?)", (sha, len(data), data))


# ---------------------------------------------------------------------- reading a set
def _blob(db, sha):
    if not sha:
        return None
    r = db.q("SELECT data FROM change_blobs WHERE sha = ?", (sha,))
    return bytes(r[0][0]) if r else None


def _text(data):
    if data is None or b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _what(r):
    """added | changed | deleted | same (written back exactly as it was)."""
    b, a = r["before_state"], r["after_state"]
    if b == "absent" and a != "absent":
        return "added"
    if a == "absent" and b != "absent":
        return "deleted"
    return "same" if _same(b, r["before_sha"], a, r["after_sha"]) else "changed"


def _now(db, ws, r):
    """as-left | as-before | changed-since, for a row, from what is on disk now."""
    try:
        st, _, sha, _ = _state(_full(ws, r["path"]))
    except PermissionError:
        return "changed-since"
    if r["kind"] == "dir":
        return "as-left" if st == r["after_state"] else "as-before" if st == r["before_state"] else "changed-since"
    if _same(st, sha, r["after_state"], r["after_sha"]):
        return "as-left"
    if _same(st, sha, r["before_state"], r["before_sha"]):
        return "as-before"
    return "changed-since"


def _counts(db, r):
    if r["kind"] == "dir":
        return None
    before = _text(_blob(db, r["before_sha"])) if r["before_state"] == "file" else ("" if r["before_state"] == "absent" else None)
    after = _text(_blob(db, r["after_sha"])) if r["after_state"] == "file" else ("" if r["after_state"] == "absent" else None)
    if before is None or after is None:
        return None
    plus = minus = 0
    for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0):
        if line.startswith("+") and not line.startswith("+++"):
            plus += 1
        elif line.startswith("-") and not line.startswith("---"):
            minus += 1
    return plus, minus


def _row(db, ws, r):
    what, now_is = _what(r), _now(db, ws, r)
    out = {"path": r["path"], "kind": r["kind"], "change": what, "now": now_is,
           "undone": bool(r["undone_by"]), "by": r["actor"]}
    if r["kind"] == "file":
        c = _counts(db, r)
        out["text"] = c is not None
        if c:
            out["added_lines"], out["removed_lines"] = c
        if r["before_state"] == "big" or r["after_state"] == "big":
            out["big"] = True
    out["can_undo"], out["why"] = _undoable(r, now_is)
    return out


def _undoable(r, now_is):
    if r["undone_by"]:
        return False, "already undone"
    if _what(r) == "same":
        return False, "nothing changed"
    if r["before_state"] == "big":
        return False, "it was too large for Bubs to keep a copy of how it was"
    if now_is == "as-before":
        return False, "it is already as it was before"
    if now_is == "changed-since":
        return False, "it changed after this request (by you or a later request)"
    return True, None


def _going(db, s):
    """Is the set's run still going? A run stopped by a crash keeps no end time here, but recovery marks it."""
    if s["ended_at"] is not None:
        return False
    if s["kind"] != "run":
        return True
    r = db.q("SELECT status FROM runs WHERE id = ?", (s["id"],))
    return bool(r) and r[0][0] == "running"


def get_set(db, set_id):
    r = db.q("SELECT * FROM change_sets WHERE id = ?", (set_id,))
    return dict(r[0]) if r else None


def summary(db, set_id):
    """What a run (or an undo) changed, for the change view. None if Bubs kept no record of it."""
    s = get_set(db, set_id)
    if not s:
        return None
    ws = s["workspace"]
    rows = [dict(r) for r in db.q("SELECT * FROM file_changes WHERE set_id = ? ORDER BY path", (set_id,))]
    files = [_row(db, ws, r) for r in rows if r["kind"] == "file" and _what(r) != "same"]
    folders = [_row(db, ws, r) for r in rows if r["kind"] == "dir" and _what(r) != "same"]
    mine = {r["path"] for r in rows}
    other = _other(s, mine)
    live = [f for f in files if not f["undone"]]
    undo = db.q("SELECT id FROM change_sets WHERE kind = 'undo' AND of_set = ? ORDER BY created_at DESC, rowid DESC",
                (set_id,))
    redo = None
    for u in undo:
        if db.q("SELECT 1 FROM file_changes WHERE undone_by IS NULL AND set_id = ?", (u[0],)) and \
                db.q("SELECT 1 FROM file_changes WHERE set_id = ? AND undone_by = ?", (set_id, u[0])):
            redo = u[0]
            break
    state = ("none" if not files else "undone" if not live else "partly-undone" if len(live) < len(files) else "changes")
    return {"set": set_id, "kind": s["kind"], "of": s["of_set"], "workspace": ws, "running": _going(db, s),
            "state": state, "files": files, "folders": folders, "other": other,
            "can_undo": [f["path"] for f in live if f["can_undo"]],
            "changed_since": [f["path"] for f in live if f["now"] == "changed-since"],
            "redo": redo,
            "counts": {"added": sum(f["change"] == "added" for f in files),
                       "changed": sum(f["change"] == "changed" for f in files),
                       "deleted": sum(f["change"] == "deleted" for f in files)}}


def _other(s, mine):
    """Files that changed while the run went, not through Bubs' file tools."""
    if s["kind"] != "run":
        return {"checked": False, "files": []}
    if s["scan_before"] is None or (s["ended_at"] and s["scan_after"] is None):
        return {"checked": False, "files": [], "note": f"the folder has over {SCAN_FILES} files, so Bubs didn't list it"}
    if not s["ended_at"] or s["scan_after"] is None:
        return {"checked": False, "files": [], "note": "the request didn't finish, so Bubs didn't list the folder after it"}
    before, after = json.loads(s["scan_before"]), json.loads(s["scan_after"])
    out = []
    for p in sorted(set(before) | set(after)):
        if p in mine:
            continue
        if p not in before:
            out.append({"path": p, "change": "added"})
        elif p not in after:
            out.append({"path": p, "change": "deleted"})
        elif before[p] != after[p]:
            out.append({"path": p, "change": "changed"})
    return {"checked": True, "files": out[:500], "more": max(0, len(out) - 500),
            "skipped": sorted(SKIP_DIRS - {".bubs-run"})}


def diff(db, set_id, path):
    """The change to one file as a unified diff: how it was before the request, and how the request left it.
    Says when the file changed again since."""
    s = get_set(db, set_id)
    if not s:
        raise BubsError("Bubs kept no record of what that request changed")
    r = db.q("SELECT * FROM file_changes WHERE set_id = ? AND path = ? AND kind = 'file'", (set_id, path))
    if not r:
        raise BubsError(f"that request didn't change {path}")
    r = dict(r[0])
    out = {"path": path, "change": _what(r), "now": _now(db, s["workspace"], r)}
    before = "" if r["before_state"] == "absent" else _text(_blob(db, r["before_sha"]))
    after = "" if r["after_state"] == "absent" else _text(_blob(db, r["after_sha"]))
    if before is None or after is None:
        out.update(text=False, diff="", note="not a text file Bubs kept a copy of, so there is nothing to show line by line")
        return out
    lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(), f"before/{path}", f"after/{path}",
                                      lineterm="", n=3))
    text = "\n".join(lines)
    out.update(text=True, diff=text[:DIFF_CHARS], cut=len(text) > DIFF_CHARS)
    return out


# ---------------------------------------------------------------------- undo and redo
def _write_back(full, data, mode, expect):
    """Put data at full, only if what is there is still `expect` (state, sha). Through a temporary file in the
    same folder, so a reader never sees half a file."""
    os.makedirs(os.path.dirname(full), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".bubs-undo-", dir=os.path.dirname(full))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if mode is not None:
            try:
                os.chmod(tmp, mode)
            except OSError:
                pass
        st, _, sha, _ = _state(full)
        if not _same(st, sha, *expect):
            raise _Moved()
        os.replace(tmp, full)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class _Moved(Exception):
    """The file changed between Bubs' check and the undo: it is left alone."""


def undo(db, set_id, paths=None, anyway=(), actor="user"):
    """Put the set's paths back as they were before it (all of them, or only `paths`). A path changed since is
    skipped unless it is in `anyway`. Returns {undo, restored, removed, skipped: [{path, why}]}. The undo is a
    change set of its own, so it can be undone too (redo)."""
    s = get_set(db, set_id)
    if not s:
        raise BubsError("Bubs kept no record of what that request changed, so it can't undo it")
    if _going(db, s):
        raise BubsError("that request is still going; stop it or wait before undoing it")
    ws = s["workspace"]
    if not os.path.isdir(ws):
        raise BubsError(f"the folder {ws} isn't there any more")
    want = set(paths) if paths else None
    anyway = set(anyway or ())
    rows = [dict(r) for r in db.q("SELECT * FROM file_changes WHERE set_id = ? AND undone_by IS NULL ORDER BY path",
                                  (set_id,))]
    if want is not None:
        unknown = want - {r["path"] for r in rows}
        if unknown:
            raise BubsError(f"that request didn't change {sorted(unknown)[0]}, or it is already undone")
        rows = [r for r in rows if r["path"] in want or (r["kind"] == "dir" and any(p.startswith(r["path"] + "/") for p in want))]
    uid = "undo-" + uuid.uuid4().hex[:12]
    t = now()
    db.x("INSERT INTO change_sets(id, kind, of_set, workspace, created_at) VALUES (?,?,?,?,?)", (uid, "undo", set_id, ws, t))
    out = {"undo": uid, "restored": [], "removed": [], "skipped": []}

    def keep(rel, kind, before, after):
        st, data, sha, mode = before
        if data is not None:
            db.x("INSERT OR IGNORE INTO change_blobs(sha, size, data) VALUES (?,?,?)", (sha, len(data), data))
        db.x("INSERT OR REPLACE INTO file_changes(set_id, path, kind, before_state, before_sha, before_mode, after_state,"
             " after_sha, actor, first_at, last_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
             (uid, rel, kind, st, sha, mode, after[0], after[1], actor, t, t))

    def done(r):
        db.x("UPDATE file_changes SET undone_by = ? WHERE id = ?", (uid, r["id"]))
        # Undoing an undo (redo): the run's rows it had put back stand again.
        if s["kind"] == "undo":
            db.x("UPDATE file_changes SET undone_by = NULL WHERE set_id = ? AND path = ? AND undone_by = ?",
                 (s["of_set"], r["path"], set_id))

    files = [r for r in rows if r["kind"] == "file"]
    folders = sorted([r for r in rows if r["kind"] == "dir"], key=lambda r: r["path"].count("/"))
    # Folders that must exist again before files go back into them: shallowest first.
    for r in folders:
        if r["before_state"] == "dir" and r["after_state"] == "absent":
            full = _full(ws, r["path"])
            if not os.path.lexists(full):
                os.makedirs(full, exist_ok=True)
                keep(r["path"], "dir", ("absent", None, None, None), ("dir", None))
                done(r)
    for r in files:
        rel = r["path"]
        if _what(r) == "same":
            done(r)
            continue
        try:
            full = _full(ws, rel)
        except PermissionError:
            out["skipped"].append({"path": rel, "why": "it is now outside the folder (a link changed)"})
            continue
        cur = _state(full)
        if cur[0] in ("dir", "other"):
            out["skipped"].append({"path": rel, "why": "something else is there now"})
            continue
        if _same(cur[0], cur[2], r["before_state"], r["before_sha"]):
            done(r)          # already as it was: nothing to do
            continue
        if not _same(cur[0], cur[2], r["after_state"], r["after_sha"]) and rel not in anyway:
            out["skipped"].append({"path": rel, "why": "it changed after this request (by you or a later request)",
                                   "changed_since": True})
            continue
        if r["before_state"] == "big":
            out["skipped"].append({"path": rel, "why": "it was too large for Bubs to keep a copy of how it was"})
            continue
        try:
            if r["before_state"] == "absent":
                if cur[0] != "absent":
                    again = _state(full)
                    if not _same(again[0], again[2], cur[0], cur[2]):
                        raise _Moved()
                    keep(rel, "file", cur, ("absent", None))
                    os.remove(full)
                    out["removed"].append(rel)
                done(r)
            else:
                data = _blob(db, r["before_sha"])
                if data is None:
                    out["skipped"].append({"path": rel, "why": "Bubs' copy of how it was is missing"})
                    continue
                parent = os.path.dirname(full)
                made = []
                d = parent
                while d.startswith(os.path.realpath(ws) + os.sep) and not os.path.lexists(d):
                    made.append(d)
                    d = os.path.dirname(d)
                for m in reversed(made):
                    keep(_rel(ws, m), "dir", ("absent", None, None, None), ("dir", None))
                keep(rel, "file", cur, ("file", r["before_sha"]))
                _write_back(full, data, r["before_mode"], (cur[0], cur[2]))
                out["restored"].append(rel)
                done(r)
        except _Moved:
            db.x("DELETE FROM file_changes WHERE set_id = ? AND path = ?", (uid, rel))
            out["skipped"].append({"path": rel, "why": "it changed while Bubs was undoing it", "changed_since": True})
    # Folders this set created: removed if they are empty now, deepest first.
    for r in reversed(folders):
        if r["before_state"] == "absent" and r["after_state"] == "dir":
            full = _full(ws, r["path"])
            if os.path.isdir(full) and not os.path.islink(full):
                try:
                    os.rmdir(full)
                    keep(r["path"], "dir", ("dir", None, None, None), ("absent", None))
                    out["removed"].append(r["path"] + "/")
                    done(r)
                except OSError:
                    pass       # it has other files in it: they stay, and so does the folder
            else:
                done(r)
    db.x("UPDATE change_sets SET ended_at = ? WHERE id = ?", (now(), uid))
    if not db.q("SELECT 1 FROM file_changes WHERE set_id = ?", (uid,)):
        db.x("DELETE FROM change_sets WHERE id = ?", (uid,))
        out["undo"] = None
    return out


def redo(db, set_id):
    """Undo the latest undo of a run: its changes stand again (only paths still as the undo left them)."""
    s = summary(db, set_id)
    if not s or not s["redo"]:
        raise BubsError("there is no undo of that request to take back")
    return undo(db, s["redo"])
