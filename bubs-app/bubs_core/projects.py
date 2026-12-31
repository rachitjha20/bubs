"""Projects (2.0.0b30): chats that share one folder, one set of permissions and one shared knowledge base.

A project is chosen when a run starts (POST /api/runs "project"). Its folder and permissions are the run's
defaults, and its knowledge goes to every task as documents, the same untrusted-data path as attached files.
The knowledge is things the person chose to keep: notes they wrote, messages they added from a chat, and
text files. Nothing is added on its own.
"""
import json
import re
import uuid

from . import BubsError
from .memory import now

PERMISSION_KEYS = {"save_files": bool, "run_check": bool, "run_check_ask": str}
RUN_CHECK_ASK = ("never", "run", "each")
KINDS = ("note", "message", "file")
MAX_PROJECTS = 200
MAX_ITEMS = 60                 # per project
MAX_ITEM_CHARS = 200_000
MAX_SHARED_CHARS = 400_000     # what one run takes from the knowledge, newest first
COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def check_permissions(p):
    """Only known keys, in their types. Deletes and anything outward always ask, whatever is set here."""
    if p in (None, {}):
        return {}
    if not isinstance(p, dict):
        raise BubsError("permissions must be an object")
    out = {}
    for k, v in p.items():
        if k not in PERMISSION_KEYS:
            raise BubsError(f"unknown permission {k!r}; known: {', '.join(PERMISSION_KEYS)}")
        if not isinstance(v, PERMISSION_KEYS[k]):
            raise BubsError(f"permission {k} has the wrong type")
        if k == "run_check_ask" and v not in RUN_CHECK_ASK:
            raise BubsError(f"run_check_ask must be one of {', '.join(RUN_CHECK_ASK)}")
        out[k] = v
    return out


def _name(raw, what="name", limit=80):
    if not isinstance(raw, str) or not raw.strip():
        raise BubsError(f"a project needs a {what}")
    return " ".join(raw.split())[:limit]


def _row(r):
    d = dict(r)
    d["permissions"] = json.loads(d.get("permissions") or "{}")
    try:
        d["tech"] = json.loads(d["tech"]) if d.get("tech") else None   # 2.0.0b33: the answer to "which technology?"
    except ValueError:
        d["tech"] = None
    return d


def _tech(raw):
    """A project's technology answer, stored as JSON {"id", "label", "parts"} plus "style" (2.0.0b35) when a look
    was chosen, "db" / "cache" (2.0.0b46) when a database or cache was, and "services" (2.0.0b53: payments,
    email, WhatsApp) when any were, or None."""
    from .tech import check_saved
    t = check_saved(raw)
    return json.dumps({k: t[k] for k in ("id", "label", "parts", "style", "db", "cache", "services") if k in t}) if t else None


class Projects:
    def __init__(self, db):
        self.db = db

    # ------------------------------------------------------------ projects
    def list(self):
        rows = self.db.q("SELECT p.*, (SELECT COUNT(*) FROM project_knowledge k WHERE k.project_id = p.id) AS items"
                         " FROM projects p ORDER BY p.updated_at DESC")
        return [_row(r) for r in rows]

    def get(self, pid):
        if not isinstance(pid, str) or not re.fullmatch(r"[0-9a-f]{12}", pid):
            raise BubsError("no such project")
        rows = self.db.q("SELECT * FROM projects WHERE id = ?", (pid,))
        if not rows:
            raise BubsError("no such project")
        return _row(rows[0])

    def create(self, body):
        from .tools import check_workspace
        if len(self.db.q("SELECT id FROM projects")) >= MAX_PROJECTS:
            raise BubsError(f"at most {MAX_PROJECTS} projects")
        name = _name(body.get("name"))
        color = body.get("color") or "#3E8E7E"
        if not isinstance(color, str) or not COLOR.match(color):
            raise BubsError("color must look like #3E8E7E")
        folder = check_workspace(body["folder"]) if body.get("folder") else None
        perms = check_permissions(body.get("permissions"))
        tech = _tech(body.get("tech"))
        pid, at = uuid.uuid4().hex[:12], now()
        self.db.x("INSERT INTO projects(id, name, color, folder, permissions, tech, created_at, updated_at)"
                  " VALUES (?,?,?,?,?,?,?,?)",
                  (pid, name, color, folder, json.dumps(perms), tech, at, at))
        return self.get(pid)

    def update(self, pid, body):
        from .tools import check_workspace
        cur = self.get(pid)
        name = _name(body["name"]) if "name" in body else cur["name"]
        color = body.get("color", cur["color"])
        if not isinstance(color, str) or not COLOR.match(color):
            raise BubsError("color must look like #3E8E7E")
        folder = cur["folder"]
        if "folder" in body:
            folder = check_workspace(body["folder"]) if body["folder"] else None
        perms = {**cur["permissions"], **check_permissions(body.get("permissions"))} if "permissions" in body else cur["permissions"]
        # "tech": null forgets the answer, so the next build asks again.
        tech = _tech(body.get("tech")) if "tech" in body else (json.dumps(cur["tech"]) if cur.get("tech") else None)
        self.db.x("UPDATE projects SET name = ?, color = ?, folder = ?, permissions = ?, tech = ?, updated_at = ? WHERE id = ?",
                  (name, color, folder, json.dumps(perms), tech, now(), pid))
        return self.get(pid)

    def delete(self, pid):
        """Removes the project and its knowledge. Its chats stay, as chats outside any project."""
        self.get(pid)
        self.db.x("DELETE FROM project_knowledge WHERE project_id = ?", (pid,))
        self.db.x("DELETE FROM projects WHERE id = ?", (pid,))

    def set_tech(self, pid, tech):
        """Remember a run's technology answer for the project (the question's "use this for every build")."""
        self.get(pid)
        self.db.x("UPDATE projects SET tech = ?, updated_at = ? WHERE id = ?", (_tech(tech), now(), pid))

    def touch(self, pid):
        self.db.x("UPDATE projects SET updated_at = ? WHERE id = ?", (now(), pid))

    # ------------------------------------------------------------ knowledge
    def knowledge(self, pid):
        self.get(pid)
        return [dict(r) for r in self.db.q("SELECT id, kind, title, body, source, created_at FROM project_knowledge"
                                           " WHERE project_id = ? ORDER BY created_at DESC, rowid DESC", (pid,))]

    def add(self, pid, body):
        self.get(pid)
        kind = body.get("kind")
        if kind not in KINDS:
            raise BubsError(f"kind must be one of {', '.join(KINDS)}")
        text = body.get("body")
        if not isinstance(text, str) or not text.strip():
            raise BubsError("there's nothing to keep: the text is empty")
        if len(text) > MAX_ITEM_CHARS:
            raise BubsError(f"that's over {MAX_ITEM_CHARS:,} characters; keep a shorter part")
        if len(self.db.q("SELECT id FROM project_knowledge WHERE project_id = ?", (pid,))) >= MAX_ITEMS:
            raise BubsError(f"a project keeps at most {MAX_ITEMS} items; remove one first")
        title = _name(body.get("title") or text.strip().splitlines()[0], "title", 120)
        source = body.get("source")
        source = " ".join(source.split())[:200] if isinstance(source, str) and source.strip() else None
        kid = uuid.uuid4().hex[:12]
        self.db.x("INSERT INTO project_knowledge(id, project_id, kind, title, body, source, created_at) VALUES (?,?,?,?,?,?,?)",
                  (kid, pid, kind, title, text, source, now()))
        self.touch(pid)
        return {"id": kid, "kind": kind, "title": title, "source": source}

    def remove(self, pid, kid):
        self.get(pid)
        if not self.db.q("SELECT id FROM project_knowledge WHERE id = ? AND project_id = ?", (kid, pid)):
            raise BubsError("no such item in this project")
        self.db.x("DELETE FROM project_knowledge WHERE id = ? AND project_id = ?", (kid, pid))

    def as_document(self, pid):
        """The project's knowledge as one document for a run, newest first, cut to MAX_SHARED_CHARS. None if empty."""
        items = self.knowledge(pid)
        if not items:
            return None
        proj, parts, total = self.get(pid), [], 0
        for k in items:
            head = f"## {k['title']} ({k['kind']}{', from ' + k['source'] if k['source'] else ''})"
            piece = f"{head}\n{k['body'].strip()}\n"
            if total + len(piece) > MAX_SHARED_CHARS:
                parts.append("[... older items left out: the project's knowledge is longer than one run takes]")
                break
            parts.append(piece)
            total += len(piece)
        return {"name": f"Project knowledge - {proj['name']}.md",
                "text": f"What the person keeps for the project \"{proj['name']}\", for every chat in it.\n\n" + "\n".join(parts)}
