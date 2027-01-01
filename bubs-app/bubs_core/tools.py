"""Tool registry with permission levels, modes, per-tool rules, approvals and an audit trail."""
import inspect
import json
import os
import re
import threading

from . import BubsError, security
from .memory import now

LEVELS = ("read", "write", "external", "destructive", "financial")
# Levels that always need a yes from the user, whatever the mode.
ALWAYS_ASK = {"external", "destructive", "financial"}
MODES = {
    "read-only": {"read": "allow", "write": "deny", "external": "deny", "destructive": "deny", "financial": "deny"},
    "restricted": {"read": "allow", "write": "ask", "external": "ask", "destructive": "ask", "financial": "deny"},
    "full": {"read": "allow", "write": "allow", "external": "ask", "destructive": "ask", "financial": "ask"},
}


class Tool:
    def __init__(self, name, description, parameters, level, fn):
        if level not in LEVELS:
            raise BubsError(f"bad tool level {level}")
        self.name, self.description, self.parameters, self.level, self.fn = name, description, parameters, level, fn

    def spec(self):
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def _fenced():
    from . import fence
    return fence.available()


def _no_one(tool, args):
    return False


class Granted(str):
    """An approver's automatic yes from a standing grant (2.0.0b31): the person said yes once (a project's "save
    files", "allow for this run"), and this request falls under it. It is audited as Bubs applying that grant,
    with the reason, never as if the person had clicked yes again (the b30 cafe run's audit showed 24 "user
    approve allow" rows for one grant). The string is the reason."""


class Registry:
    def __init__(self, db, mode="restricted", approver=None, rules=None):
        if mode not in MODES:
            raise BubsError(f"unknown tool mode {mode!r}; use one of {', '.join(MODES)}")
        self.db, self.mode, self.tools = db, mode, {}
        self.rules = dict(rules or {})          # per-tool override: allow | ask | deny
        self.approver = approver or _no_one   # default: nobody to ask (the web app sets its own later)
        self._who = threading.local()         # who is calling the running tool, for the change record

    def actor(self):
        return getattr(self._who, "actor", None)

    @property
    def can_ask(self):
        """False when no approver was ever set (a run from a script or a non-interactive terminal): an "ask"
        action is then refused as "no-one-to-ask", never logged as if a person had said no."""
        return self.approver is not _no_one

    def register(self, tool):
        self.tools[tool.name] = tool

    def specs(self):
        # A hidden tool (the opt-in run check) is called by Bubs itself, never offered to a model.
        return [t.spec() for t in self.tools.values() if self.decision(t) != "deny" and not getattr(t, "hidden", False)]

    def decision(self, tool):
        d = self.rules.get(tool.name) or MODES[self.mode][tool.level]
        if tool.level in ALWAYS_ASK and d == "allow":
            d = "ask"   # a per-tool rule can't remove the approval for destructive, external or financial actions
        if MODES[self.mode][tool.level] == "deny":
            d = "deny"  # nor can it widen the mode
        return d

    def audit(self, actor, action, target, decision, detail=None):
        self.db.x("INSERT INTO audit(at, actor, action, target, decision, detail) VALUES (?,?,?,?,?,?)",
                  (now(), actor, action, target, decision,
                   json.dumps(security.redact(detail), ensure_ascii=False)[:2000] if detail is not None else None))

    def _ask(self, tool, args, should_stop):
        try:
            params = len(inspect.signature(self.approver).parameters)
        except (TypeError, ValueError):
            params = 2
        answer = self.approver(tool, args, should_stop) if params >= 3 else self.approver(tool, args)
        if isinstance(answer, Granted):
            return answer
        return True if answer is True else (None if answer is None else False)   # only a real yes counts

    def call(self, name, args, actor="agent", should_stop=None, waiting=None, ask_mode=None):
        """Run a tool if permitted. should_stop() is checked before asking, after the answer, and before
        running, so a cancelled or timed-out task never acts. waiting(True) / waiting(False) is called around
        the wait for a person's answer, so the caller can stop its clock meanwhile. ask_mode is the run's
        run_check_ask setting for the team's run tools: "never" runs them without asking (the person chose
        that for their project), "run" and "each" ask (the web app turns a yes "for this run" into a grant)."""
        should_stop = should_stop or (lambda: False)
        if should_stop():
            self.audit(actor, "tool", name, "stopped")
            return {"error": f"{name} not run: the task was stopped"}
        tool = self.tools.get(name)
        if tool is None:
            self.audit(actor, "tool", name, "unknown")
            return {"error": f"no tool named {name}"}
        d = self.decision(tool)
        if getattr(tool, "run_tool", False):
            if ask_mode is None:
                d = "deny"           # run tools only work in a run whose person turned running code on
            elif d != "deny":
                # Without a fence on this computer (fence.py: Windows, or a kernel without Landlock), code the
                # AI wrote would run as the person, so every command asks, whatever the setting says (b54).
                d = "allow" if ask_mode == "never" and _fenced() else "ask"
        if d == "ask" and not self.can_ask:
            self.audit(actor, "tool", name, "no-one-to-ask", args)
            return {"error": f"{name} needs a person's yes in {self.mode} mode, and nobody is here to ask (this run "
                             "has no approver, for example it was started from a script). It was not run. Don't "
                             "try it again in this task: put what it would have done in your reply instead."}
        if d == "ask":
            if waiting:
                waiting(True)
            try:
                answer = self._ask(tool, args, should_stop)
            finally:
                if waiting:
                    waiting(False)
            if isinstance(answer, Granted):
                # A standing grant covered it: nobody was asked, so it isn't logged as the person's answer.
                self.audit("bubs", "approve", name, "auto-allow", {"grant": str(answer), "args": args})
                answer, d = None, "allow"
            # Only a real no is a denial: a task stopped while asking, or a question nobody answered, is not
            # (the pet food run logged an unanswered file save as "deny-by-user").
            else:
                d = "allow" if answer is True else ("stopped" if should_stop() else
                                                     "no-answer" if answer is None else "deny-by-user")
                self.audit("user", "approve", name, d, args)
            if d == "stopped":
                self.audit(actor, "tool", name, "stopped", args)
                return {"error": f"{name} not run: the task was stopped"}
            if d == "no-answer":
                self.audit(actor, "tool", name, d, args)
                return {"error": f"{name} was not run: nobody answered the request for a yes. Don't try it again "
                                 "in this task: put what it would have done in your reply instead."}
        if d == "allow" and should_stop():
            self.audit(actor, "tool", name, "stopped", args)
            return {"error": f"{name} not run: the task was stopped"}
        if d != "allow":
            self.audit(actor, "tool", name, d, args)
            return {"error": f"{name} not permitted ({d}) in {self.mode} mode"}
        try:
            self._who.actor = actor
            try:
                out = tool.fn(**(args or {}))
            finally:
                self._who.actor = None
            self.audit(actor, "tool", name, "ran", args)
            return {"result": out}
        except Exception as e:  # tool errors go back to the model, not up the stack
            self.audit(actor, "tool", name, "error", {"args": args, "error": str(e)})
            return {"error": f"{type(e).__name__}: {e}"}

    def log(self, limit=200):
        return [dict(r) for r in self.db.q("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))]


def _inside(root, path):
    full = os.path.realpath(os.path.join(root, path))
    if not (full == os.path.realpath(root) or full.startswith(os.path.realpath(root) + os.sep)):
        raise PermissionError(f"{path} is outside the workspace")
    return full


# Service keys for the apps Bubs builds (2.0.0b54) live outside the workspace, in Bubs' own store
# (appsecrets.py). A .env file in the workspace is where a person or an old build might still keep real ones,
# so the AI's file tools neither read nor write it. The example file with names only stays open.
_ENV_FILE = re.compile(r"^\.env(\..+)?$", re.I)
_ENV_OPEN = {".env.example", ".env.sample", ".env.template", ".env.dist"}


def _not_secrets(path):
    name = os.path.basename(str(path).replace("\\", "/").rstrip("/"))
    if _ENV_FILE.match(name) and name.lower() not in _ENV_OPEN:
        raise PermissionError(f"{path} may hold real keys, so Bubs' AI helpers can't open it. Keys are typed in "
                              "Bubs' Services panel; write names only in .env.example")
    return path


def _not_git(path):
    """The git folder is Bubs' own to change (github.py commits and pushes from it, planned 2.0.0b60): a
    hook or a setting written there could run a program the next time git runs, so the AI's file tools
    don't write or delete inside it."""
    parts = [x for x in str(path).replace("\\", "/").split("/") if x not in ("", ".")]
    if any(x.lower() == ".git" for x in parts):
        raise PermissionError(f"{path} is inside the git folder (.git), which Bubs' AI helpers don't change")
    return path


def check_workspace(raw):
    """A folder a client picked for one run's files (2.0.0b27; Bubs Desktop asks which folder to work in).
    It must be an absolute path to a folder, or a new one inside a folder that exists. Never the root of
    the file system or the home folder itself, so a slip can't put the team's files all over the disk."""
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 1024 or "\0" in raw:
        raise BubsError("the work folder must be a folder path")
    path = os.path.expanduser(raw.strip())
    if not os.path.isabs(path):
        raise BubsError("the work folder must be a full path, such as /home/you/Projects/cafe")
    real = os.path.realpath(path)
    # The top of any disk (/, C:\, D:\ ...) or the home folder itself is too wide for one piece of work.
    if os.path.dirname(real) == real or real == os.path.realpath(os.path.expanduser("~")):
        raise BubsError("pick a folder for this work, not the whole disk or your whole home folder")
    if os.path.exists(real) and not os.path.isdir(real):
        raise BubsError(f"{raw} is a file, not a folder")
    if not os.path.exists(real) and not os.path.isdir(os.path.dirname(real)):
        raise BubsError(f"{raw} doesn't exist, and neither does the folder it would go in")
    return real


# How much of a file one read_file answer holds. The tool answer a role sees is cut at TOOL_RESULT_CHARS
# (orchestrator.py) after JSON escaping, so a part stays well under it. In the b36 booking run a 20,000
# character read was cut to 8,000 without a word, nobody saw the end of src/routes/admin.js, and the critic
# called a working route "possibly missing".
READ_CHARS = 8000


def read_window(text, path, start_line=1):
    """The whole text if it fits, else the lines from start_line that fit in READ_CHARS, with a note that says
    which lines these are and how to read on. A part never ends in the middle of a line (unless one line alone
    is longer than a part)."""
    if len(text) <= READ_CHARS and (start_line or 1) <= 1:
        return text
    lines = text.splitlines(keepends=True)
    total = len(lines)
    try:
        first = max(1, int(start_line or 1))
    except (TypeError, ValueError):
        first = 1
    if first > total:
        return f"[{path} has {total} lines; there is nothing from line {first}]"
    out, size, last = [], 0, first - 1
    for line in lines[first - 1:]:
        if out and size + len(line) > READ_CHARS:
            break
        out.append(line if len(line) <= READ_CHARS else line[:READ_CHARS] + " [this line goes on]\n")
        size += len(out[-1])
        last += 1
    body = "".join(out)
    if not body.endswith("\n"):
        body += "\n"
    head = f"[{path}: lines {first} to {last} of {total}]\n"
    if last < total:
        return head + body + (f"[{path} goes on: lines {last + 1} to {total} are not shown. Read them with "
                              f"read_file(path=\"{path}\", start_line={last + 1}) before saying anything about "
                              f"what the rest of the file has or lacks.]")
    return head + body + f"[end of {path}]"


def builtin(registry, workspace, store=None):
    """File tools confined to one workspace folder, plus memory search."""
    os.makedirs(workspace, exist_ok=True)
    registry.workspace = workspace     # the code check (codecheck.py) reads what the tools wrote here
    if getattr(registry, "changes", None) is None:
        from .changes import Recorder
        registry.changes = Recorder(registry.db)   # what each run changed, to show it and undo it (2.0.0b40)
    rec = registry.changes
    s = {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}

    def read_file(path, start_line=1):
        with open(_inside(workspace, _not_secrets(path)), encoding="utf-8") as f:
            return read_window(f.read(), path, start_line)

    def list_files(path="."):
        return sorted(os.listdir(_inside(workspace, path)))

    def write_file(path, content):
        full = _inside(workspace, _not_git(_not_secrets(path)))
        _not_git(os.path.relpath(full, os.path.realpath(workspace)))
        rec.before(workspace, full, registry.actor())
        try:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(content)
        finally:
            rec.after(workspace, full, registry.actor())
        return f"wrote {len(content)} characters to {path}"

    def delete_file(path):
        full = _inside(workspace, _not_git(_not_secrets(path)))
        _not_git(os.path.relpath(full, os.path.realpath(workspace)))
        rec.before(workspace, full, registry.actor())
        try:
            os.remove(full)
        finally:
            rec.after(workspace, full, registry.actor())
        return f"deleted {path}"

    registry.register(Tool("read_file", "Read a text file in the workspace. A long file comes in parts: the "
                           "answer then says which lines it shows and the start_line to read the next part",
                           {"type": "object", "properties": {"path": {"type": "string"},
                                                             "start_line": {"type": "integer"}},
                            "required": ["path"]}, "read", read_file))
    registry.register(Tool("list_files", "List a folder in the workspace",
                           {"type": "object", "properties": {"path": {"type": "string"}}}, "read", list_files))
    registry.register(Tool("write_file", "Create or overwrite a text file in the workspace",
                           {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                            "required": ["path", "content"]}, "write", write_file))
    registry.register(Tool("delete_file", "Delete a file in the workspace", s, "destructive", delete_file))
    if store is not None:
        def memory_search(query):
            return [{"id": m["id"], "category": m["category"], "content": m["content"]}
                    for m in store.search(query, limit=5)]
        registry.register(Tool("memory_search", "Search the user's local Bubs memory",
                               {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
                               "read", memory_search))
    return registry
