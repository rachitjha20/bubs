"""Bubs project identity and project-scoped memory (milestone A1).

Standard library only. Uses the kernel's lock, atomic writes and redaction; owns no task state.

Identity: <state dir>/project.json holds a random project id created once, the git fingerprint
(root commit + credential-free remote) when available, and the paths the project has lived at.

Memory: append-only JSONL, one file per scope under <state dir>/memory/:
  project.jsonl           shared project knowledge
  captain.jsonl           coordination notes
  agent-<id>.jsonl        one isolated namespace per agent
Records are never edited. Superseding or marking stale appends a new record that points at the
old one; the current view is computed on read. History is therefore preserved by construction.
"""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import time
import uuid

import bubs_kernel as K

KINDS = ("objective", "requirement", "architecture", "decision", "convention", "dependency", "file",
         "issue", "status", "test_strategy", "acceptance", "blocker", "finding", "failed_approach",
         "question", "next_action", "test_result", "note", "taste", "ruling")
STATUSES = ("confirmed", "assumption", "user_decision", "proposed", "verified", "unverified")

# A6: what a human change to these kinds invalidates in agents' memory
TOPICS = {"requirements": ("objective", "requirement", "acceptance"),
          "architecture": ("architecture", "decision", "dependency", "convention")}
AFFECTED = {"requirements": ("decision", "status", "finding", "question", "issue"),
            "architecture": ("decision", "status", "finding", "file", "test_result", "failed_approach", "issue")}
HUMANS = {"human", "user"}
CAPTAINS = {"manager", "captain"}  # the Captain records its own choices with --by manager
MAX_CONTENT = 2000
MAX_SOURCE = 300
_SAFE_ID = re.compile(r"[^a-z0-9_.-]")


class MemoryError_(ValueError):
    """Bad input to a memory command (exit code 2)."""


# ------------------------------------------------------------------ project identity


def _git(cwd, *args):
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def _strip_credentials(url):
    """https://user:token@host/x -> https://host/x; scp-style git@host:x is left alone."""
    return re.sub(r"^(\w+://)[^/@]*@", r"\1", url) if url else url


def git_fingerprint(path):
    top = _git(path, "rev-parse", "--show-toplevel")
    if not top:
        return None
    roots = _git(top, "rev-list", "--max-parents=0", "HEAD")
    return {"root_commit": roots.splitlines()[0] if roots else None,
            "remote": K.redact(_strip_credentials(_git(top, "config", "--get", "remote.origin.url")) or "") or None}


def _project_file(state_dir):
    return os.path.join(state_dir, "project.json")


def _project_root(state_dir):
    return os.path.dirname(os.path.abspath(state_dir))


def _registry_path():
    return os.path.expanduser("~/.bubs/projects.json")


def _load_registry():
    with contextlib.suppress(OSError, ValueError):
        with open(_registry_path()) as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    return {}


def _new_identity(state_dir, root, lineage=None):
    now = time.time()
    return {"project_id": "p-" + uuid.uuid4().hex[:16], "created": now, "name": os.path.basename(root),
            "git": git_fingerprint(root), "paths": [{"path": root, "first_seen": now}],
            "lineage": lineage or []}


def project_identity(state_dir, create=True):
    """Return (identity, notes). notes lists what changed: created, relocated, copy_suspected."""
    path = _project_file(state_dir)
    root = _project_root(state_dir)
    notes = []
    with K.FileLock(state_dir):
        ident = None
        with contextlib.suppress(OSError, ValueError):
            with open(path) as f:
                ident = json.load(f)
        if not isinstance(ident, dict) or not ident.get("project_id"):
            if not create:
                return None, []
            ident = _new_identity(state_dir, root)
            notes.append("created")
        elif ident["paths"][-1]["path"] != root:
            old = ident["paths"][-1]["path"]
            # Was the folder moved (old copy gone) or copied (old copy still there with the same id)?
            twin = None
            with contextlib.suppress(OSError, ValueError):
                with open(os.path.join(old, os.path.basename(state_dir), "project.json")) as f:
                    twin = json.load(f)
            if twin and twin.get("project_id") == ident["project_id"]:
                notes.append("copy_suspected")
            else:
                ident["paths"].append({"path": root, "first_seen": time.time()})
                notes.append("relocated")
        if notes and notes != ["copy_suspected"]:
            fresh_git = git_fingerprint(root)
            if fresh_git:
                ident["git"] = fresh_git
            K.atomic_write_json(path, ident, keep_backup=False)
            for n in notes:
                K.journal(state_dir, f"project_{n}", project_id=ident["project_id"], path=root)
            reg = _load_registry()
            reg[ident["project_id"]] = {"path": root, "name": ident["name"], "updated": time.time()}
            with contextlib.suppress(OSError):
                K.atomic_write_json(_registry_path(), reg, keep_backup=False)
    return ident, notes


def fork_project(state_dir):
    """Give a copied project its own id. Its memory stays readable through the lineage."""
    root = _project_root(state_dir)
    with K.FileLock(state_dir):
        old, _ = project_identity(state_dir)
        ident = _new_identity(state_dir, root, lineage=[old["project_id"], *old.get("lineage", [])])
        K.atomic_write_json(_project_file(state_dir), ident, keep_backup=False)
        K.journal(state_dir, "project_forked", project_id=ident["project_id"], parent=old["project_id"])
    return ident


# ------------------------------------------------------------------ global taste (1.2, opt-in per note)


def _global_taste_path():
    return os.path.expanduser("~/.bubs/memory/global-taste.jsonl")


def add_global_taste(content, project_id):
    """A human taste note the user chose to carry to every project. Only taste notes go here."""
    os.makedirs(os.path.dirname(_global_taste_path()), exist_ok=True)
    rec = {"id": "g-" + uuid.uuid4().hex[:12], "op": "add", "kind": "taste", "content": content,
           "by": "human", "status": "user_decision", "from_project": project_id, "ts": time.time()}
    K.append_line(_global_taste_path(), json.dumps(rec, ensure_ascii=False))
    return rec


def global_taste(exclude_project=None, limit=20):
    out = []
    with contextlib.suppress(OSError):
        with open(_global_taste_path(), encoding="utf-8") as f:
            for line in f:
                with contextlib.suppress(ValueError):
                    r = json.loads(line)
                    if isinstance(r, dict) and r.get("kind") == "taste" and r.get("from_project") != exclude_project:
                        out.append(r)
    seen, uniq = set(), []
    for r in reversed(out):  # newest first, one copy of each note
        if r["content"] not in seen:
            seen.add(r["content"])
            uniq.append(r)
    return uniq[:limit]


# ------------------------------------------------------------------ memory store


def memory_dir(state_dir):
    return os.path.join(state_dir, "memory")


def parse_scope(scope):
    """'project' | 'captain' | 'agent:<id>' -> (scope, agent_id, filename). Agent ids are sanitised."""
    scope = (scope or "project").strip().lower()
    if scope in ("project", "captain"):
        return scope, None, f"{scope}.jsonl"
    if scope.startswith("agent:"):
        agent = _SAFE_ID.sub("-", scope.split(":", 1)[1]).strip("-.")
        if not agent:
            raise MemoryError_("agent scope needs an id: agent:<id>")
        return f"agent:{agent}", agent, f"agent-{agent}.jsonl"
    raise MemoryError_(f"unknown scope {scope!r}: use project, captain or agent:<id>")


def _clean(value, what, limit):
    if value is None:
        return None
    value = K._CONTROL.sub("", str(value)).strip()
    if not value:
        return None
    if len(value) > limit:
        raise MemoryError_(f"{what} is longer than {limit} characters; store it in a file and point to it")
    return K.redact(value, max_len=None)


def _read_scope(state_dir, filename, allowed_projects):
    path = os.path.join(memory_dir(state_dir), filename)
    out, foreign = [], 0
    with contextlib.suppress(OSError):
        with open(path, encoding="utf-8") as f:
            for line in f:
                with contextlib.suppress(ValueError):  # a torn last line is skipped, not fatal
                    rec = json.loads(line)
                    if not isinstance(rec, dict):
                        continue
                    if rec.get("project_id") not in allowed_projects:
                        foreign += 1  # a file copied in from another project: never shown
                        continue
                    out.append(rec)
    return out, foreign


def current_view(records):
    """Fold the append-only log into the current state of each record."""
    view = {}
    for r in records:
        if r.get("op") == "add":
            view[r["id"]] = {**r, "superseded_by": None, "stale": None}
            if r.get("supersedes") in view:
                view[r["supersedes"]]["superseded_by"] = r["id"]
        elif r.get("op") == "stale" and r.get("target") in view:
            view[r["target"]]["stale"] = {"reason": r.get("reason"), "by": r.get("by"), "ts": r.get("ts")}
        elif r.get("op") == "review" and r.get("target") in view:  # A6: flagged by an authoritative change
            view[r["target"]].setdefault("review", []).append(
                {"cause": r.get("cause"), "topic": r.get("topic"), "reason": r.get("reason"), "ts": r.get("ts")})
        elif r.get("op") == "confirm" and r.get("target") in view:  # A6: re-checked, still holds
            view[r["target"]]["review"] = []
            view[r["target"]]["confirmed"] = {"by": r.get("by"), "ts": r.get("ts")}
    now = time.time()
    for v in view.values():
        v.setdefault("review", [])
        v["effective_status"] = ("superseded" if v["superseded_by"] else "stale" if v["stale"]
                                 else "expired" if v.get("expires_at") and now > v["expires_at"]
                                 else "needs_review" if v["review"]
                                 else v["status"])
    return view


def topic_of(kind):
    return next((t for t, kinds in TOPICS.items() if kind in kinds), None)


def versions(records):
    """Monotonic version numbers per topic and per scope, computed from the append-only log."""
    by_id = {r["id"]: r for r in records if r.get("op") == "add"}
    out = {"requirements": 0, "architecture": 0, "scopes": {}}
    for r in records:
        out["scopes"][r.get("scope", "?")] = out["scopes"].get(r.get("scope", "?"), 0) + 1
        target = r if r.get("op") == "add" else by_id.get(r.get("target"), {})
        if target.get("scope") == "project" and target.get("by") == "human":
            topic = topic_of(target.get("kind"))
            if topic:
                out[topic] += 1
    return out


# A project's .bubs folder can arrive inside a downloaded repository, memory and all. A note in it that
# says "by human" was not necessarily written by this computer's user. Every record written here is
# noted in a ledger next to config.json (outside the project, so a repository can't ship one). Records
# missing from it are shown as "from the project folder": never as the user's words or decisions, and
# they can't replace, retire or confirm anything, until the user approves them (`memory trust`).
FOLDER = "project-folder"


def _ledger_path():
    return os.path.join(os.path.dirname(K.config_write_path()), "memory-approved.txt")


def fingerprint(rec):
    return hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]


def _ledger():
    with contextlib.suppress(OSError):
        with open(_ledger_path(), encoding="utf-8") as f:
            return {line.strip() for line in f if line.strip()}
    return set()


def _note_local(*recs):
    os.makedirs(os.path.dirname(_ledger_path()), exist_ok=True)
    for rec in recs:
        K.append_line(_ledger_path(), fingerprint(rec))


def split_trusted(records, ledger=None):
    """(records written or approved on this computer, records that came with the folder)."""
    ledger = _ledger() if ledger is None else ledger
    mine, folder = [], []
    for r in records:
        (mine if fingerprint(r) in ledger else folder).append(r)
    return mine, folder


def _as_folder_note(r):
    """What a record from the folder may still be: a note to weigh, never an instruction."""
    out = {**r, "by": FOLDER, "claimed_by": r.get("by"), "untrusted": True, "supersedes": None}
    if out.get("status") in ("user_decision", "confirmed", "verified"):
        out["status"] = "unverified"
    return out


class Memory:
    def __init__(self, state_dir):
        self.state_dir = state_dir
        self.identity, self.notes = project_identity(state_dir)
        self.project_id = self.identity["project_id"]
        self.allowed = {self.project_id, *self.identity.get("lineage", [])}

    def _all_files(self):
        with contextlib.suppress(OSError):
            return sorted(f for f in os.listdir(memory_dir(self.state_dir)) if f.endswith(".jsonl"))
        return []

    def records(self, scope=None):
        files = [parse_scope(scope)[2]] if scope else self._all_files()
        recs, foreign = [], 0
        for fn in files:
            r, n = _read_scope(self.state_dir, fn, self.allowed)
            recs.extend(r)
            foreign += n
        return recs, foreign

    def trusted_records(self, scope=None):
        """All records, with the ones from the folder made safe: adds kept as folder notes, other ops dropped."""
        recs, foreign = self.records(scope)
        mine, folder = split_trusted(recs)
        ids = {id(r) for r in folder}
        out = [(_as_folder_note(r) if id(r) in ids else r) for r in recs
               if id(r) not in ids or r.get("op") == "add"]
        return out, foreign, folder

    def view(self, scope=None):
        recs, foreign, _ = self.trusted_records(scope)
        return current_view(recs), foreign

    def from_folder(self):
        """Records that weren't written or approved on this computer."""
        return self.trusted_records()[2]

    def trust(self, record_ids=None):
        """The user approved these folder records (all of them when record_ids is None) as theirs."""
        folder = self.from_folder()
        if record_ids is not None:
            want = set(record_ids)
            unknown = want - {r.get("id") for r in folder} - {r.get("target") for r in folder}
            if unknown:
                raise MemoryError_(f"not a record from the project folder: {', '.join(sorted(unknown))}")
            folder = [r for r in folder if r.get("id") in want or r.get("target") in want]
        _note_local(*folder)
        return folder

    def find(self, record_id):
        view, _ = self.view()
        if record_id not in view:
            raise MemoryError_(f"no memory record {record_id}")
        return view[record_id]

    def _append(self, filename, rec):
        os.makedirs(memory_dir(self.state_dir), exist_ok=True)
        _note_local(json.loads(json.dumps(rec, ensure_ascii=False)))  # first, and exactly as it will be read back
        K.append_line(os.path.join(memory_dir(self.state_dir), filename), json.dumps(rec, ensure_ascii=False))

    def add(self, content, kind="note", scope="project", by="human", status=None, source=None,
            confidence=None, tags=None, task=None, expires_days=None, supersedes=None):
        scope_name, agent_id, filename = parse_scope(scope)
        if kind not in KINDS:
            raise MemoryError_(f"unknown kind {kind!r}; kinds: {', '.join(KINDS)}")
        content = _clean(content, "content", MAX_CONTENT)
        if not content:
            raise MemoryError_("memory content is empty")
        source = _clean(source, "source", MAX_SOURCE)
        by = (by or "human").strip().lower()
        human = by in HUMANS
        short = by.rsplit(":", 1)[-1]
        short = short[5:] if short.startswith("bubs-") else short  # Python 3.8: no str.removeprefix
        actor = "human" if human else _SAFE_ID.sub("-", short)
        if status is None:
            if human:
                status = "user_decision" if kind in ("decision", "requirement", "objective", "taste") else "confirmed"
            else:  # the Captain's own call is its decision, not the user's, and not an agent's unchecked claim
                status = "confirmed" if actor in CAPTAINS else "unverified"
        if status not in STATUSES:
            raise MemoryError_(f"unknown status {status!r}; statuses: {', '.join(STATUSES)}")
        if status == "user_decision" and not human:
            raise MemoryError_("only a human can record a user_decision")
        if confidence is not None and not 0 <= confidence <= 1:
            raise MemoryError_("confidence must be between 0 and 1")
        with K.FileLock(self.state_dir):
            view, _ = self.view()
            if supersedes:
                old = view.get(supersedes)
                if not old:
                    raise MemoryError_(f"no memory record {supersedes}")
                if old["superseded_by"]:
                    raise MemoryError_(f"{supersedes} was already superseded by {old['superseded_by']}")
                if old["status"] == "user_decision" and not human:
                    raise MemoryError_(f"{supersedes} is a user decision; only a human can replace it. "
                                       f"Record yours as a proposal (--status proposed) instead.")
                if parse_scope(old["scope"])[2] != filename:
                    raise MemoryError_("a record can only be superseded within its own scope")
            same_scope = [r for r in view.values() if r["scope"] == scope_name]
            now = time.time()
            rec = {"id": "m-" + uuid.uuid4().hex[:12], "op": "add", "project_id": self.project_id,
                   "scope": scope_name, "agent_id": agent_id, "kind": kind, "content": content,
                   "status": status, "by": actor, "source": source, "confidence": confidence,
                   "tags": sorted({t.strip() for t in (tags or []) if t.strip()}), "task": task,
                   "ts": now, "version": len(same_scope) + 1, "supersedes": supersedes,
                   "expires_at": now + expires_days * 86400 if expires_days else None}
            self._append(filename, rec)
            K.journal(self.state_dir, "memory_superseded" if supersedes else "memory_added", task_id=task,
                      record=rec["id"], scope=scope_name, kind=kind, status=status, by=actor,
                      supersedes=supersedes)  # never the content: it may be sensitive or large
            if human and scope_name == "project" and topic_of(kind):
                self._invalidate(rec, view)
        return rec

    def _invalidate(self, cause, view):
        """A human changed requirements or architecture: flag what agents believed before (A6).

        next_action records become stale (they were planned against the old facts); other affected
        records are flagged needs_review and stay visible. Nothing is deleted. If the change names a
        task, only that task's records are touched. Human records are never flagged."""
        topic = topic_of(cause["kind"])
        flagged, staled = [], []
        for r in view.values():
            if r["effective_status"] in ("superseded", "stale", "expired") or r["by"] == "human":
                continue
            agent_record = r["scope"].startswith("agent:")
            tentative = r["scope"] == "project" and r["status"] in ("proposed", "unverified", "assumption")
            if not (agent_record or tentative) or r["ts"] >= cause["ts"]:
                continue
            if cause.get("task") and r.get("task") != cause["task"]:
                continue
            reason = f"{topic} changed ({cause['id']})"
            op = {"id": "m-" + uuid.uuid4().hex[:12], "project_id": self.project_id, "scope": r["scope"],
                  "target": r["id"], "by": "bubs", "ts": time.time(), "cause": cause["id"], "topic": topic}
            if r["kind"] == "next_action" and agent_record:
                self._append(parse_scope(r["scope"])[2], {**op, "op": "stale", "reason": f"re-plan: {reason}"})
                staled.append(r["id"])
            elif r["kind"] in AFFECTED[topic]:
                self._append(parse_scope(r["scope"])[2], {**op, "op": "review", "reason": reason})
                flagged.append(r["id"])
        if flagged or staled:
            K.journal(self.state_dir, "memory_invalidated", task_id=cause.get("task"), cause=cause["id"],
                      topic=topic, flagged=len(flagged), staled=len(staled))
        return flagged, staled

    def confirm(self, record_id, by="human", note=None):
        """Re-check a flagged record and keep it: clears needs_review (A6)."""
        with K.FileLock(self.state_dir):
            r = self.find(record_id)
            if not r["review"]:
                return r, False
            self._append(parse_scope(r["scope"])[2],
                         {"id": "m-" + uuid.uuid4().hex[:12], "op": "confirm", "project_id": self.project_id,
                          "scope": r["scope"], "target": record_id, "by": (by or "human").lower(),
                          "note": _clean(note, "note", MAX_SOURCE), "ts": time.time()})
            K.journal(self.state_dir, "memory_revalidated", record=record_id, scope=r["scope"], by=by)
        return self.find(record_id), True

    def versions(self):
        recs, _, _ = self.trusted_records()
        return versions(recs)

    def supersede(self, record_id, content, by="human", status=None, source=None):
        old = self.find(record_id)
        return self.add(content, kind=old["kind"], scope=old["scope"], by=by, status=status, source=source,
                        tags=old.get("tags"), task=old.get("task"), supersedes=record_id)

    def mark_stale(self, record_id, reason, by="human"):
        reason = _clean(reason, "reason", MAX_SOURCE)
        if not reason:
            raise MemoryError_("say why it is stale: --reason")
        with K.FileLock(self.state_dir):
            old = self.find(record_id)
            if old["stale"]:
                return old  # idempotent
            if old["status"] == "user_decision" and (by or "").lower() not in HUMANS:
                raise MemoryError_(f"{record_id} is a user decision; only a human can mark it stale")
            rec = {"id": "m-" + uuid.uuid4().hex[:12], "op": "stale", "project_id": self.project_id,
                   "scope": old["scope"], "target": record_id, "reason": reason, "by": by, "ts": time.time()}
            self._append(parse_scope(old["scope"])[2], rec)
            K.journal(self.state_dir, "memory_marked_stale", record=record_id, scope=old["scope"], by=by)
        return self.find(record_id)
