"""Local web app: JSON API + one static page. Binds to 127.0.0.1; every API call needs the API token (the
X-Bubs-Token header), or, from the web page, its sign-in cookie and a localhost Host header (blocks other sites in your browser and DNS-rebinding).
`serve` uses the persistent token in BUBS_HOME/api-token, so scripts can call the API across restarts; see
docs/API.md. GET /health answers without a token and holds nothing private."""
import hashlib
import hmac
import json
import re
import os
import shutil
import sys
import secrets as pysecrets
import threading
import time
import uuid

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse

from bubs_core import BubsError, __version__, context, keys, providers, security
from bubs_core import tools as tools_mod
from bubs_core import projects as projects_mod
from bubs_core import voice as voice_mod
from bubs_core import remember
from bubs_core import fence
from bubs_core import config as cfgmod
from bubs_core.app import Bubs, doctor
from bubs_core.memory import CATEGORIES, extract
from bubs_core.orchestrator import card
from bubs_core.tools import MODES

STREAM_KEEPALIVE = 15.0     # seconds between keepalive comments on an idle event stream

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "testserver"}
MAX_GOAL_CHARS = 20_000   # a goal is a request in words; long material goes in as a document

# How the web page signs in (2.0.0b41). The page itself holds no secret. `bubs-app open` (or the link `serve`
# prints) opens it with a one-time sign-in code in the address's #fragment, which never reaches a server log;
# the page trades the code for a cookie that only this browser keeps (HttpOnly, SameSite=Strict). The cookie is
# signed with the API token, so it lasts across restarts and ends when the token is rotated. A page call that
# signs in with the cookie must also send X-Bubs-Web: a form or link from another site can't add that header.
WEB_COOKIE = "bubs_web"
WEB_COOKIE_DAYS = 30
WEB_CODE_SECONDS = 120          # a code from `bubs-app open` is used within seconds
WEB_PRINTED_CODE_SECONDS = 900  # the link `serve` prints waits for the person to click it
WEB_HEADER = "x-bubs-web"

# Person-only actions (2.0.0b54). The API token (BUBS_HOME/api-token) is for programs: the MCP server, scripts,
# the command line. Everything that changes something also needs the person: the person key in X-Bubs-Person
# (Bubs Desktop, `bubs-app open`) or the web page signed in with a one-time code or the person key. This is the
# default for every write: a new POST/PUT/PATCH/DELETE route is person-only unless it is listed here, and a
# test lists every route so a new one can't pass by without a decision.
PERSON_HEADER = "x-bubs-person"
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
TOKEN_WRITES = {
    ("POST", "/api/runs"),                 # the MCP server's bubs_start_run (only goal/team/workflow/size/after)
    ("POST", "/api/runs/{rid}/cancel"),    # the MCP server's bubs_cancel_run: stopping is always safe
}
RUN_TOKEN_KEYS = {"goal", "team", "workflow", "size", "after"}
PERSON_ONLY = ("Only the person can do that: open Bubs Desktop, or sign the web page in with `bubs-app open`. "
               "(The API token alone can read Bubs and start or stop runs.)")


def web_cookie(token, issued=None):
    issued = str(int(issued if issued is not None else time.time()))
    sig = hmac.new(token.encode(), b"bubs-web-session:" + issued.encode(), hashlib.sha256).hexdigest()
    return f"{issued}.{sig}"


def web_cookie_ok(token, value, now=None):
    issued, _, sig = (value or "").partition(".")
    if not issued.isdigit() or not sig:
        return False
    now = time.time() if now is None else now
    if not (-60 <= now - int(issued) <= WEB_COOKIE_DAYS * 86400):
        return False
    return pysecrets.compare_digest(web_cookie(token, int(issued)).encode(), value.encode())


class WebCodes:
    """One-time sign-in codes for the web page. Each works once, and only for a short time."""

    def __init__(self):
        self.codes, self.lock = {}, threading.Lock()

    def mint(self, seconds=WEB_CODE_SECONDS):
        code = pysecrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            for c in [c for c, t in self.codes.items() if t < now]:
                del self.codes[c]
            if len(self.codes) > 50:            # nobody needs 50 open sign-ins: drop the oldest
                del self.codes[min(self.codes, key=self.codes.get)]
            self.codes[code] = now + seconds
        return code

    def use(self, code):
        if not isinstance(code, str) or not code:
            return False
        with self.lock:
            until = self.codes.pop(code, None)
        return until is not None and until >= time.time()


class Approvals:
    """Bridges a run thread waiting for a yes/no to the UI. Unanswered requests are denied after a timeout."""

    def __init__(self, timeout=600):
        self.pending, self.timeout, self.lock = {}, timeout, threading.Lock()

    def ask(self, kind, summary, detail, should_stop=None, folder=None, run_scope=False, scoped=False):
        """Wait for the user's answer. Returns None when nobody answered before the timeout (2.0.0b28: an
        unanswered question is not a no; the pet food run logged one as "deny-by-user"), and False as soon as
        should_stop() says the run was cancelled or the task was stopped (the request then disappears from the
        UI). With scoped=True the answer comes as (answer, scope)."""
        aid = uuid.uuid4().hex[:8]
        ev = threading.Event()
        with self.lock:
            self.pending[aid] = {"id": aid, "kind": kind, "summary": summary, "detail": security.redact(detail),
                                 "event": ev, "answer": False, "asked_at": time.time(),
                                 "folder": folder, "run_scope": bool(run_scope), "scope": None}
        end = time.monotonic() + self.timeout
        while not ev.wait(0.2):
            if time.monotonic() >= end or (should_stop and should_stop()):
                break
        with self.lock:
            p = self.pending.pop(aid)
        if not ev.is_set() and not (should_stop and should_stop()):
            return (None, None) if scoped else None        # nobody answered in time
        ok = p["answer"] is True
        return (ok, p["scope"] if ok else None) if scoped else ok

    def list(self):
        with self.lock:
            return [{k: v for k, v in p.items() if k not in ("event", "scope")} for p in self.pending.values()]

    def answer(self, aid, allow, scope=None):
        """scope "run" (2.0.0b27): yes to this and to every later request like it in the same run, offered only
        where the request says run_scope (file saves in the run's folder)."""
        if not isinstance(allow, bool):
            raise ValueError("allow must be true or false")
        if scope not in (None, "once", "run"):
            raise ValueError('scope must be "once" or "run"')
        with self.lock:
            p = self.pending.get(aid)
            if not p:
                return False
            if scope == "run" and not p.get("run_scope"):
                raise ValueError("this request can only be allowed once")
            p["scope"] = scope if allow else None
            p["answer"] = allow
            p["event"].set()
            return True



class _Latest(dict):
    """A dict that keeps only the latest KEEP keys (in the order they were set)."""
    KEEP = 20

    def __setitem__(self, key, value):
        super().pop(key, None)
        super().__setitem__(key, value)
        while len(self) > self.KEEP:
            del self[next(iter(self))]

def create_app(bubs=None, token=None, person=None):
    approvals = Approvals()
    b = bubs or Bubs()
    b.orch.approver = lambda t: approvals.ask("task", f"{t['id']} [{t['role']}] {t['task']}", t,
                                              should_stop=b.orch.cancelled.is_set)
    token = token or pysecrets.token_urlsafe(24)
    person = person or pysecrets.token_urlsafe(32)      # never the token: the two must differ
    if pysecrets.compare_digest(person.encode(), token.encode()):
        raise ValueError("the person key must differ from the API token")
    # The latest runs' results and errors, for their Bubs Card. Bounded: a web app left running for weeks
    # would otherwise keep every run's whole output in memory (the database has it all anyway).
    state = {"running": None, "undoing": False, "race": None, "results": _Latest(), "errors": _Latest()}
    # "Allow file saves in this folder for this run" (2.0.0b27): a build writes dozens of files, and a yes to
    # each one stalled real runs. The person can say yes once for the run's write-level tools (saving files,
    # confined to the run's folder). Deletes and external or financial tools still ask every time. The yes
    # ends with the run, or if the folder changes.
    # A client may also start a run with "save_files" (a project's "save files without asking"): the person
    # picked its folder for this work, so saving there goes ahead from the start. Since 2.0.0b31 that covers
    # replacing a file too: in the b30 cafe run two developers each waited the full ten minutes to rewrite a
    # file the team itself had written, and the admin panel was never built. A file that was there before is
    # copied to Bubs' own folder first (replaced/<run>/...), so nothing the person had is lost.
    grant = {"run": None, "folder": None, "why": None, "files_only": False}
    backed_up = {"run": None, "paths": set()}
    # Running the build (2.0.0b29), with run_check_ask "run": one yes for the team's run tools in this run.
    run_tools = {"run": None}

    def keep_copy(folder, target):
        """Copy a file about to be replaced into BUBS_HOME/replaced/<run>/, once per file per run. Returns
        False when the copy couldn't be made (then the person is asked, as before)."""
        rid = state["running"]
        try:
            full = tools_mod._inside(folder, target)
        except (PermissionError, OSError, ValueError):
            return False
        if not os.path.isfile(full):
            return True
        if backed_up["run"] != rid:
            backed_up.update(run=rid, paths=set())
        if full in backed_up["paths"]:
            return True
        home = os.path.dirname(os.path.abspath(b.db.path)) if b.db.path != ":memory:" else None
        if not home:
            return True
        dest = os.path.join(home, "replaced", str(rid), os.path.relpath(full, folder))
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(full, dest)
        except OSError:
            return False
        backed_up["paths"].add(full)
        return True

    def tool_approver(tool, args, should_stop):
        folder = getattr(b.tools, "workspace", None)
        writes = tool.level == "write"
        if writes and grant["run"] and grant["run"] == state["running"] and grant["folder"] == folder:
            target = (args or {}).get("path") if isinstance(args, dict) else None
            if tool.name != "write_file":
                if not grant["files_only"]:
                    return tools_mod.Granted(grant["why"])
            elif isinstance(target, str) and keep_copy(folder, target):
                return tools_mod.Granted(grant["why"])
        runs_code = getattr(tool, "run_tool", False) and b.orch.run_ask_now == "run"
        # With no fence on this computer each command asks on its own: a yes for the run doesn't carry (b54).
        fenced = fence.available() if getattr(tool, "run_tool", False) else True
        if runs_code and fenced and run_tools["run"] and run_tools["run"] == state["running"]:
            return tools_mod.Granted("the yes to running the build for this run")
        ok, scope = approvals.ask("tool", f"{tool.name} ({tool.level})", args, should_stop=should_stop,
                                  folder=folder, run_scope=(writes or runs_code) and bool(state["running"]),
                                  scoped=True)
        if ok and scope == "run" and writes:
            grant.update(run=state["running"], folder=folder, why="the yes to saving files in this folder for this run",
                         files_only=False)
        if ok and runs_code and fenced:          # "once per run": the first yes covers the rest of the run
            run_tools["run"] = state["running"]
        return ok        # True, False, or None when nobody answered (the registry logs that as "no-answer")
    b.tools.approver = tool_approver
    run_lock = threading.Lock()
    # The OpenAPI schema is under /api/, so it needs the token like every other API call.
    app = FastAPI(title="Bubs", version=__version__, docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
    app.state.bubs, app.state.token, app.state.approvals, app.state.run_state = b, token, approvals, state
    app.state.person = person
    codes = app.state.web_codes = WebCodes()

    def is_person(request):
        """The person key in its header (with the token), or the page signed in as the person."""
        sent = (request.headers.get(PERSON_HEADER) or "").encode()
        if sent and pysecrets.compare_digest(sent, person.encode()):
            return True
        return bool(request.headers.get(WEB_HEADER)) and web_cookie_ok(person, request.cookies.get(WEB_COOKIE))

    def signed_in(request):
        """The token in its header (scripts, Desktop, the MCP server), or the page's cookie plus X-Bubs-Web."""
        sent = (request.headers.get("x-bubs-token") or "").encode()
        if sent and pysecrets.compare_digest(sent, token.encode()):
            return True
        if not request.headers.get(WEB_HEADER):
            return False
        cookie = request.cookies.get(WEB_COOKIE)
        return web_cookie_ok(person, cookie) or web_cookie_ok(token, cookie)

    def route_of(request):
        from starlette.routing import Match
        for r in app.router.routes:
            m, _ = r.matches(request.scope)
            if m == Match.FULL:
                return getattr(r, "path", None)
        return None

    def needs_person(request):
        if request.method not in WRITE_METHODS or not request.url.path.startswith("/api/"):
            return False
        return (request.method, route_of(request)) not in TOKEN_WRITES
    app.state.needs_person, app.state.is_person = needs_person, is_person

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in ALLOWED_HOSTS:
            return JSONResponse({"detail": "Bubs only answers on localhost"}, status_code=403)
        if request.url.path.startswith("/api/") and not signed_in(request):
            return JSONResponse({"detail": "missing or wrong token"}, status_code=401)
        if needs_person(request) and not is_person(request):
            return JSONResponse({"detail": PERSON_ONLY, "person_only": True}, status_code=403)
        resp = await call_next(request)
        resp.headers["cache-control"] = "no-store"
        resp.headers["x-content-type-options"] = "nosniff"
        if "content-security-policy" not in resp.headers:    # a file from the Files tab brings a stricter one
            resp.headers["content-security-policy"] = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                                                       "img-src 'self' blob:")   # blob: the browser test's screenshots and pictures
        return resp

    @app.exception_handler(BubsError)
    async def bubs_error(_, e):
        return JSONResponse({"detail": str(e)}, status_code=400)

    @app.get("/", response_class=HTMLResponse)
    def index():
        with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as f:
            return f.read()

    @app.post("/api/web/code")
    def web_code():
        """A one-time code that signs a browser in to the web page (for `bubs-app open`)."""
        return {"code": codes.mint(), "seconds": WEB_CODE_SECONDS}

    @app.post("/web/session")
    def web_session(request: Request, body: dict = Body(default={})):
        """Trade a one-time code (or the API token, pasted by hand) for this browser's sign-in cookie."""
        if not request.headers.get(WEB_HEADER):
            raise HTTPException(400, "sign in from the Bubs page")
        code, pasted = body.get("code"), body.get("token")
        pasted = pasted.strip() if isinstance(pasted, str) else ""
        # A one-time code (made only for the person) or the pasted person key signs the page in as the person.
        # The pasted API token still works, but only to look: changes then need `bubs-app open` (2.0.0b54).
        as_person = codes.use(code) or (bool(pasted) and pysecrets.compare_digest(pasted.encode(), person.encode()))
        ok = as_person or (bool(pasted) and pysecrets.compare_digest(pasted.encode(), token.encode()))
        if not ok:
            return JSONResponse({"detail": "That sign-in link or token didn't work. Run `bubs-app open` for a new link."},
                                status_code=401)
        resp = JSONResponse({"ok": True, "person": bool(as_person)})
        resp.set_cookie(WEB_COOKIE, web_cookie(person if as_person else token), max_age=WEB_COOKIE_DAYS * 86400,
                        httponly=True, samesite="strict", path="/")
        return resp

    @app.post("/web/signout")
    def web_signout(request: Request):
        if not request.headers.get(WEB_HEADER):
            raise HTTPException(400, "sign out from the Bubs page")
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(WEB_COOKIE, path="/", httponly=True, samesite="strict")
        return resp

    VENDOR = ("codemirror.js", "fileshelp.js", "skillsview.js", "skillfind.js", "jobsview.js")

    @app.get("/vendor/{name}")
    def vendor(name: str):
        """The Files tab's editor (CodeMirror 6, MIT) and the Files and Skills code Bubs Desktop uses too: the same
        files as desktop/src (a test checks they are identical). Only these names; nothing else is served."""
        from fastapi.responses import FileResponse
        if name not in VENDOR:
            raise HTTPException(404, "not here")
        return FileResponse(os.path.join(STATIC, "vendor", name), media_type="text/javascript")

    @app.get("/health")
    def health():
        """For a service manager or a monitor: is it up, which version. No token, nothing private."""
        return {"ok": True, "version": __version__, "running": bool(state["running"])}

    # ---------------------------------------------------------------- status, catalog
    @app.get("/api/version")
    def version(check: bool = False):
        """This version, the latest one on GitHub (checked at most once a day; ?check=true checks now)."""
        from bubs_core import updates
        return updates.status(b.cfg, force=check)

    @app.get("/api/profile")
    def get_profile():
        from bubs_core import profile
        return {"profile": profile.get(b.store), "fields": profile.FIELDS}

    @app.put("/api/profile")
    def put_profile(body: dict = Body(...)):
        from bubs_core import profile
        return {"profile": profile.update(b.store, body), "fields": profile.FIELDS}

    @app.get("/api/status")
    def status():
        d = doctor(b)
        d["version"] = __version__
        d["running"] = state["running"]
        d["pending_approvals"] = len(approvals.list())
        return d

    @app.get("/api/squad")
    def squad_view():
        """The squad of the run going now (else the latest run): roles, states, tasks, tokens per role,
        efficiency and recent trace, in the plugin widget's status.json shape. Read only."""
        from bubs_core import squad
        return squad.snapshot(b, running_id=state["running"], pending_approvals=len(approvals.list()))

    @app.get("/api/suggest")
    def suggest_for(goal: str = ""):
        """Workflows that fit a goal, best first (offline word matching, no tokens). The page asks the
        user whether to use the best one; nothing is chosen for them."""
        from bubs_core import suggest
        return {"goal": goal[:2000], "workflows": suggest.workflows(b.catalog, goal[:2000])}

    @app.get("/api/catalog")
    def catalog():
        roles = [{k: v for k, v in r.items() if k != "text"} for r in b.catalog.roles().values()]
        from bubs_core.app import custom_roles
        wfs = []
        for wid in b.catalog.workflows():
            w = b.catalog.workflow(wid)
            wfs.append({k: w[k] for k in ("id", "title", "roles", "entry", "acceptance", "deliverables")})
        return {"roles": roles, "teams": b.catalog.teams(), "workflows": wfs, "custom": custom_roles(b)}

    @app.post("/api/roles/reload")
    def reload_roles():
        """Read the role cards again (after you add or edit one of your own)."""
        b.orch.reload_catalog()
        from bubs_core.app import custom_roles
        return custom_roles(b)

    @app.get("/api/roles/{rid}")
    def role(rid: str):
        return b.catalog.role(rid)

    # ---------------------------------------------------------------- runs
    @app.post("/api/documents/text")
    def document_text(body: dict = Body(...)):
        """The text of an uploaded PDF, Word, Excel or PowerPoint file (base64), for the New run picker.
        Nothing is stored: the page keeps the text and sends it with the run like any text file."""
        import base64
        import binascii
        from bubs_core import extract
        name, data = body.get("name"), body.get("data")
        if not isinstance(name, str) or not isinstance(data, str):
            raise HTTPException(400, "send the file's name and its data (base64)")
        name = os.path.basename(name)[:120]
        if not extract.supported(name):
            raise HTTPException(400, f"{name}: only PDF, Word, Excel and PowerPoint files need this")
        if len(data) > extract.MAX_FILE * 4 // 3 + 8:
            raise HTTPException(400, f"{name} is over {extract.MAX_FILE // (1024 * 1024)} MB")
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(400, "the file data isn't valid base64") from None
        try:
            text = extract.text_of(name, raw)
        except BubsError as e:
            raise HTTPException(400, str(e)) from None
        return {"name": name, "text": text, "chars": len(text)}

    def _reply_to(raw):
        """A reply to one teammate's message (2.0.0b30): {"run", "task"}. Returns the earlier run, the task,
        and a document that tells the team what the reply is about, or None."""
        if not raw:
            return None
        if not (isinstance(raw, dict) and isinstance(raw.get("run"), str) and isinstance(raw.get("task"), str)):
            raise HTTPException(400, "reply_to must name the run and the task the reply is about")
        rows = b.db.q("SELECT t.role, t.output, t.status, r.status AS run_status FROM run_tasks t JOIN runs r ON r.id = t.run_id"
                      " WHERE t.run_id = ? AND t.task_id = ?", (raw["run"], raw["task"]))
        if not rows:
            raise HTTPException(400, "the message this replies to isn't in Bubs any more")
        if rows[0]["run_status"] in ("running", "starting"):
            raise HTTPException(409, "that request is still going; reply once it ends")
        role, out = rows[0]["role"], (rows[0]["output"] or "").strip()
        task = next((t for t in json.loads((b.db.q("SELECT plan_json FROM runs WHERE id = ?", (raw["run"],))[0]["plan_json"]) or "{}").get("tasks", [])
                     if t.get("id") == raw["task"]), {})
        text = (f"The person is replying to ONE part of the earlier run: the {role}'s task \"{task.get('task', raw['task'])}\".\n"
                "Work only on what the reply asks about that part, and keep everything else as it was.\n\n"
                f"That part's output, as it was:\n{out[:60000] or '(it had no output)'}")
        return {"run": raw["run"], "task": raw["task"], "role": role, "doc": {"name": "The part this reply is about.md", "text": text}}

    def _goal(body):
        """A run or plan needs a goal in words: refused here with a 400, before any slot or model is used."""
        g = body.get("goal", "")
        if not isinstance(g, str):
            raise HTTPException(400, "goal must be text")
        g = "".join(ch for ch in g if ch in "\n\t" or ord(ch) >= 32).strip()   # no NULs or terminal codes
        if not g:
            raise HTTPException(400, "say what you want done: goal is empty")
        if len(g) > MAX_GOAL_CHARS:
            raise HTTPException(400, f"goal is over {MAX_GOAL_CHARS:,} characters; attach long text as a document")
        return g

    @app.post("/api/plan")
    def plan(body: dict = Body(...)):
        return b.orch.plan(_goal(body), team=body.get("team") or None, size=body.get("size") or "auto",
                           docs=body.get("documents"),
                           workflow=body.get("workflow") or None,
                           after=body.get("after") or None)

    def _tech_for(body, goal, proj, after, ws):
        """tech.resolve() for a new run: ("use", tech, learn) or ("ask", question)."""
        from bubs_core import planning as planning_mod, tech as tech_mod
        answer = body.get("tech")
        if answer is not None and not isinstance(answer, dict):
            raise HTTPException(400, 'tech must be an object like {"choice": "node-sqlite"}')
        earlier = None
        if after:
            rows = b.db.q("SELECT plan_json FROM runs WHERE id = ?", (after,))
            if rows:
                try:
                    earlier = (json.loads(rows[0]["plan_json"] or "{}") or {}).get("tech")
                except ValueError:
                    earlier = None
        # A follow-up or a reply keeps the earlier run's choice; only a new build in words is asked.
        # Finish this (2.0.0b36) never asks: it carries on with whatever the earlier build used.
        build = planning_mod.is_build(goal) and not body.get("workflow") and not body.get("finish")
        try:
            return tech_mod.resolve(goal, answer=answer, project=proj and proj.get("tech"),
                                    earlier=earlier if isinstance(earlier, dict) else None, folder=ws,
                                    knows=b.orch.learned.knows, can_learn=b.orch.can_learn(), build=build)
        except BubsError as e:
            raise HTTPException(400, str(e))

    # ---------------------------------------------------------------- two AIs race (2.0.0b59)
    def _race_check(body):
        """A race is the person's to start, only with the setting on, and only for a whole request."""
        if body.get("race") is not True:
            return
        if not b.cfg.get("race"):
            raise HTTPException(400, "turn on \"Two AIs race\" in Settings first: a race costs about twice as much")
        if body.get("reply_to") or body.get("finish") is True or body.get("workflow"):
            raise HTTPException(400, "a reply, Finish this or a workflow can't race; send a new request")

    def _race_start(rid, p, goal, ws, proj, grant_ok):
        """Start a race in the slot reserved as rid. Returns what POST /api/runs answers. Each racer is a normal
        run in its own copy of the folder; the slot is held by the race until the pick is made."""
        import copy
        from bubs_core import race as race_mod
        second = b.race_provider()
        try:
            race_id = race_mod.create(b.db, goal or p.get("goal") or "", ws, proj and proj["id"],
                                      race_mod.ai_label(b.orch.provider),
                                      race_mod.ai_label(second or b.orch.provider), auto_apply=grant_ok)
        except (BubsError, OSError) as e:
            raise HTTPException(400, security.redact(str(e)))
        runs = {"a": rid, "b": uuid.uuid4().hex[:12]}
        race_mod.set_fields(b.db, race_id, run_a=runs["a"], run_b=runs["b"])
        state["race"] = {"id": race_id, "cancelled": False}

        def work():
            results = {}
            try:
                for side in race_mod.SIDES:
                    if state["race"]["cancelled"]:
                        break
                    q = copy.deepcopy(p)
                    # The real folder goes with it, so the chat's next request works there, not in the copy.
                    q["race"] = {"id": race_id, "side": side, "workspace": ws}
                    with run_lock:
                        state["running"] = runs[side]
                    q["workspace"] = b.use_workspace(race_mod.folder(b.db, race_id, side))
                    # The copy is Bubs' own: saving files there asks nothing. What reaches the person's folder
                    # is decided after the race, by the pick.
                    grant.update(run=runs[side], folder=q["workspace"], files_only=True,
                                 why="saving files in this racer's own copy of the folder")
                    try:
                        with race_mod.racer_b(b.orch, second if side == "b" else None):
                            results[side] = state["results"][runs[side]] = b.orch.run(q, run_id=runs[side])
                    except Exception as e:
                        state["errors"][runs[side]] = security.redact(str(e))
                        results[side] = None
                with run_lock:
                    state["running"] = race_id
                if state["race"]["cancelled"]:
                    race_mod.set_fields(b.db, race_id, status="cancelled", ended_at=race_mod.now())
                    return
                v = race_mod.check(b.db, b.ledger, b.orch.provider, race_id, results)
                if v["winner"] and grant_ok:
                    try:
                        race_mod.apply(b.db, race_id, v["winner"])
                    except BubsError as e:
                        race_mod.set_fields(b.db, race_id, note=security.redact(str(e))[:300])
            except Exception as e:     # recorded for the page, never raised into the server
                race_mod.set_fields(b.db, race_id, status="failed", ended_at=race_mod.now(),
                                    note=security.redact(str(e))[:300])
            finally:
                with run_lock:
                    state["running"] = None
                    state["race"] = None
        threading.Thread(target=work, daemon=True).start()
        return {"id": rid, "race": race_id}

    @app.get("/api/races")
    def races():
        from bubs_core import race as race_mod
        return race_mod.listing(b.db)

    @app.get("/api/races/{race_id}")
    def race_view(race_id: str):
        from bubs_core import race as race_mod
        try:
            out = race_mod.view(b.db, b.ledger, race_id)
        except BubsError as e:
            raise HTTPException(404, str(e))
        live = state.get("race")
        out["running"] = state["running"] if live and live["id"] == race_id else None
        return out

    @app.post("/api/races/{race_id}/pick")
    def race_pick(race_id: str, body: dict = Body(default={})):
        """Copy racer "side"'s work into the folder (the other racer's, if it is in, is undone first). A file
        changed since the race began is left alone unless it is in "anyway"."""
        from bubs_core import race as race_mod
        body = body if isinstance(body, dict) else {}
        with run_lock:
            if state["running"] or state["undoing"]:
                raise HTTPException(409, "a run is going; pick when it has finished or been stopped")
            state["undoing"] = True
        try:
            out = race_mod.apply(b.db, race_id, body.get("side"), anyway=_paths(body.get("anyway"), "anyway") or ())
        except BubsError as e:
            raise HTTPException(409 if "going" in str(e) or "changed" in str(e) else 400, str(e))
        finally:
            with run_lock:
                state["undoing"] = False
        b.tools.audit("user", "race-pick", race_id, "done", {"side": body.get("side"), "copied": len(out["copied"]),
                                                             "skipped": len(out["skipped"])})
        out["race"] = race_mod.view(b.db, b.ledger, race_id)
        return out

    @app.post("/api/races/{race_id}/cancel")
    def race_cancel(race_id: str):
        with run_lock:
            live = state.get("race")
            if not live or live["id"] != race_id:
                raise HTTPException(409, "that race is not going")
            live["cancelled"] = True
            if state["running"] and state["running"] != race_id:
                b.orch.cancel(state["running"])
        return {"cancelling": race_id, "note": "The racer at work stops; the other one won't start."}

    @app.delete("/api/races/{race_id}/copies")
    def race_delete_copies(race_id: str):
        from bubs_core import race as race_mod
        live = state.get("race")
        if live and live["id"] == race_id:
            raise HTTPException(409, "the race is still going")
        try:
            return race_mod.delete_copies(b.db, race_id)
        except BubsError as e:
            raise HTTPException(409 if "going" in str(e) else 404, str(e))

    @app.post("/api/runs")
    def start(body: dict = Body(...), request: Request = None):
        return _begin(body, request)

    def _begin(body, request=None, job=None):
        # job (2.0.0b63): a scheduled job is starting this run (jobs.py). The person made the job, so it runs
        # as the person's own request, inside the job's cost limit, and the run says which job started it.
        # With the API token alone (the MCP server, a script), a run takes only a goal and how to staff it: a
        # project, folder, permissions, a plan or "save files" are the person's to give (2.0.0b54).
        # (request is None when another person-only route, like Finish this, starts the run itself.)
        if request is not None and isinstance(body, dict) and not is_person(request) and set(body) - RUN_TOKEN_KEYS:
            raise HTTPException(403, PERSON_ONLY)
        # Reserve the run slot atomically BEFORE the slow part (planning may call the model). Two requests
        # at once: exactly one gets the slot, the other a 409. Any failure before the worker starts
        # releases the slot.
        _race_check(body)
        if isinstance(body, dict) and isinstance(body.get("after"), str):
            from bubs_core import race as race_mod
            body["after"] = race_mod.follow_up_of(b.db, body["after"])    # after a race: the pick's run
        goal = None if body.get("plan") else _goal(body)
        from bubs_core import pictures as pics_mod
        try:   # checked before the run slot: a bad picture is the person's to fix, not a failed run
            checked = pics_mod.check(body.get("pictures"))
        except BubsError as e:
            raise HTTPException(400, str(e))
        rid = uuid.uuid4().hex[:12]
        with run_lock:
            if state["running"]:
                raise HTTPException(409, "a run is already going; cancel it or wait")
            if state["undoing"]:
                raise HTTPException(409, "Bubs is undoing a request; try again in a moment")
            state["running"] = rid
        started = False
        if job:
            b.orch.job_cost_limit = _job_limit(job)
        try:
            # A project (2.0.0b30) gives the run its folder, permissions and shared knowledge, unless the
            # request says otherwise. A reply is about one message of an earlier run: only that part is redone.
            proj = b.projects.get(body["project"]) if body.get("project") else None
            perms = projects_mod.check_permissions(body.get("permissions"))
            if proj:
                perms = {**proj["permissions"], **perms}
            docs = list(body.get("documents") or [])
            if proj and (kd := b.projects.as_document(proj["id"])):
                docs.insert(0, kd)
            reply = _reply_to(body.get("reply_to"))
            if reply:
                docs.insert(0, reply["doc"])
            # The folder the team works in for this run: the one the client picked, else the project's, else
            # the configured one.
            ws = b.use_workspace(body.get("workspace") or (proj and proj["folder"]) or None)
            # Which technology a build uses (2.0.0b33): asked once, before the team starts, unless the
            # request, the project, an earlier run or the folder already says. Asking starts no run.
            tech, learn = None, False
            if not body.get("plan"):
                after = body.get("after") or (reply and reply["run"]) or None
                kind, val, *more = _tech_for(body, goal, proj, after, ws)
                if kind == "ask":
                    return {"ask": val}
                tech, learn = val, more[0]
                if tech and proj and isinstance(body.get("tech"), dict) and body["tech"].get("remember") is True:
                    b.projects.set_tech(proj["id"], tech)
            shown = pics_mod.save(rid, checked) if checked else None
            p = body.get("plan") or b.orch.plan(goal, team=body.get("team") or None,
                                                size=body.get("size") or "auto", docs=docs or None,
                                                workflow=body.get("workflow") or None,
                                                after=body.get("after") or (reply and reply["run"]) or None,
                                                tech=tech, learn=learn, finish=body.get("finish") is True,
                                                pictures=shown, pictures_run=rid if shown else None)
            if body.get("plan") and isinstance(p, dict):
                p.pop("pictures", None)              # a client-sent plan names no pictures of its own:
                p.pop("pictures_run", None)          # only the ones sent with this request, checked above
                if shown:
                    p["pictures"], p["pictures_run"] = shown, rid
            if isinstance(p, dict) and p.get("documents"):
                from bubs_core import documents
                p["documents"] = documents.check(p["documents"])
            from bubs_core.planning import validate
            validate(p, b.catalog.roles())
            b.orch.check_extras(p)        # a bad workflow / follow-up / documents: refused now, not mid-run
            p["workspace"] = ws           # kept with the run, so a follow-up and a retry use the same folder
            if proj:
                p["project"] = proj["id"]
                b.projects.touch(proj["id"])
            # Memory (2.0.0b43): a project's chats use and offer that project's memories plus the ones for every chat.
            b.orch.scope = f"project:{proj['id']}" if proj else "global"
            if perms:
                p["permissions"] = perms
            p.pop("ai_pictures", None)               # AI pictures only on the person's yes sent with this request
            if body.get("ai_pictures") is True:
                p["ai_pictures"] = True
            if reply:
                p["reply_to"] = {"run": reply["run"], "task": reply["task"], "role": reply["role"]}
            p.pop("job", None)                       # only the scheduler names a job
            if job:
                p["job"] = {"id": job["id"], "name": job["name"], "cost_limit": job["cost_limit"]}
            picked = body.get("workspace") or (proj and proj["folder"])
            if picked and (body.get("save_files") is True or perms.get("save_files") is True):
                grant.update(run=rid, folder=ws, why="the project's choice to save files in its folder without asking", files_only=True)

            if body.get("race") is True:
                race_info = _race_start(rid, p, goal, ws, proj, grant_ok=bool(
                    picked and (body.get("save_files") is True or perms.get("save_files") is True)))
                started = True
                return race_info

            def work():
                try:
                    state["results"][rid] = b.orch.run(p, run_id=rid)
                except Exception as e:  # recorded for the UI, never raised into the server
                    state["errors"][rid] = security.redact(str(e))
                finally:
                    with run_lock:
                        if state["running"] == rid:
                            state["running"] = None
                            b.orch.job_cost_limit = 0.0
            threading.Thread(target=work, daemon=True).start()
            started = True
        finally:
            if not started:
                if checked:
                    pics_mod.delete_run(rid)
                if job:
                    b.orch.job_cost_limit = 0.0
                with run_lock:
                    if state["running"] == rid:
                        state["running"] = None
        return {"id": rid}

    @app.get("/api/runs")
    def runs():
        # after: the earlier run this one follows up on (POST /api/runs with "after"), so a client can show
        # a run and its follow-ups as one conversation. Null for a run that starts a new one.
        return [dict(r) for r in b.db.q("SELECT id, goal, provider, model, status, started_at, ended_at,"
                                        " json_extract(plan_json, '$.after.run') AS after,"
                                        " COALESCE(json_extract(plan_json, '$.race.workspace'), json_extract(plan_json, '$.workspace')) AS workspace,"
                                        " json_extract(plan_json, '$.race.id') AS race,"
                                        " json_extract(plan_json, '$.race.side') AS race_side,"
                                        " json_extract(plan_json, '$.project') AS project,"
                                        " json_extract(plan_json, '$.reply_to.run') AS reply_run,"
                                        " json_extract(plan_json, '$.reply_to.task') AS reply_task,"
                                        " json_extract(plan_json, '$.reply_to.role') AS reply_role,"
                                        " json_extract(plan_json, '$.job.id') AS job,"
                                        " json_extract(plan_json, '$.job.name') AS job_name FROM runs"
                                        " ORDER BY started_at DESC LIMIT 100")]

    @app.get("/api/runs/{rid}")
    def run(rid: str):
        row = b.db.q("SELECT * FROM runs WHERE id = ?", (rid,))
        if not row:
            if rid == state["running"]:
                return {"id": rid, "status": "starting"}
            if rid in state["errors"]:
                return {"id": rid, "status": "error", "error": state["errors"][rid]}
            raise HTTPException(404, "no such run")
        out = dict(row[0])
        out["live"] = b.orch.events.snapshot(rid)     # read this, then stream from live.last_id: no gaps, no repeats
        out["attempt_history"] = [dict(t) for t in b.db.q("SELECT task_id, round, status, attempts, output, reason,"
                                                          " archived_at FROM task_attempts WHERE run_id = ?"
                                                          " ORDER BY id", (rid,))]
        if rid in state["errors"] and rid != state["running"]:
            out["error"] = state["errors"][rid]
        if rid == state["running"] and rid not in state["results"] and rid not in state["errors"]:
            # The run row is written before the worker thread stores the result (and its card); until it
            # has, the run is still running as far as a caller can tell.
            out["status"] = "running"
        out["tasks"] = [dict(t) for t in b.db.q("SELECT * FROM run_tasks WHERE run_id = ? ORDER BY rowid", (rid,))]
        out["revisions"] = [dict(t) for t in b.db.q("SELECT task_id, critic_id, feedback, original_output, revised_output,"
                                                    " status, reason, review_verdict, at FROM task_revisions"
                                                    " WHERE run_id = ? ORDER BY id", (rid,))]
        out["trace"] = [dict(t) for t in b.db.q("SELECT at, event, detail FROM trace WHERE run_id = ? ORDER BY id", (rid,))]
        out["usage"] = b.ledger.summary(rid)
        out["board"] = b.orch.board.summary(rid)
        if rid in state["results"]:
            out["card"] = card(state["results"][rid], b.ledger)
        out["context"] = b.orch.last_context if rid == _last_run(b) else {}
        if rid in state["results"]:
            out["size"] = state["results"][rid].get("size")
            out["trimmed"] = state["results"][rid].get("trimmed")
        return out

    @app.get("/api/runs/{rid}/board")
    def run_board(rid: str, after: int = 0):
        """The run's task board as stored: Kanban counts, every task with its owner and lease, the workers
        with their load and history, assignments, critic decisions, average times, and board events after
        ``after`` (an event id). Read-only: tasks are created only by the orchestrator."""
        if not b.db.q("SELECT 1 FROM runs WHERE id = ?", (rid,)):
            raise HTTPException(404, "no such run")
        out = b.orch.board.summary(rid)
        out["events"] = b.orch.board.events(rid, after=max(0, after), limit=500)
        return out

    @app.get("/api/board")
    def board_overview(limit: int = 20):
        """Totals over the latest runs' boards, for the Home page."""
        limit = max(1, min(int(limit), 200))
        ids = [r["id"] for r in b.db.q("SELECT id FROM runs ORDER BY started_at DESC LIMIT ?", (limit,))]
        totals, workers, ex, rv = {}, {"busy": 0, "idle": 0, "total": 0}, [], []
        for rid in ids:
            sm = b.orch.board.summary(rid)
            for k, v in sm["counts"].items():
                totals[k] = totals.get(k, 0) + v
            if sm["avg_exec_seconds"] is not None:
                ex.append(sm["avg_exec_seconds"])
            if sm["avg_review_seconds"] is not None:
                rv.append(sm["avg_review_seconds"])
            for k in workers:
                workers[k] += sm["workers"].get(k, 0)
        return {"runs": len(ids), "counts": totals, "workers": workers,
                "avg_exec_seconds": round(sum(ex) / len(ex), 2) if ex else None,
                "avg_review_seconds": round(sum(rv) / len(rv), 2) if rv else None}

    @app.get("/api/runs/{rid}/events")
    def run_events(rid: str, request: Request, after: int = 0):
        """Server-sent events for one run: task_start, text (as it arrives), task_end, approval_wanted,
        cancel_requested, run_end (with the Captain's final answer). Each event has an id; reconnect with
        ?after=<last id> or a Last-Event-ID header to carry on without repeats. Closing the connection never
        cancels the run. Only this run's events are sent."""
        if not b.db.q("SELECT 1 FROM runs WHERE id = ?", (rid,)) and rid != state["running"]:
            raise HTTPException(404, "no such run")
        try:
            last = int(request.headers.get("last-event-id") or after or 0)
        except ValueError:
            last = 0
        bus = b.orch.events

        def stream():
            nonlocal last
            yield "retry: 2000\n\n"
            while True:
                evs, done = bus.wait(rid, after=last, timeout=STREAM_KEEPALIVE)
                for e in evs:
                    last = max(last, e["id"])
                    yield f"id: {e['id']}\nevent: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"
                if done:
                    return
                if not evs:
                    # A run that isn't going any more and has nothing buffered (finished before the bus
                    # existed, or the app restarted) ends the stream instead of waiting forever.
                    if state["running"] != rid and bus.snapshot(rid)["done"] is not False:
                        yield "event: idle\ndata: {}\n\n"
                        return
                    yield ": keepalive\n\n"
        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"cache-control": "no-store", "x-accel-buffering": "no"})

    @app.get("/api/runs/{rid}/report.md")
    def report_md(rid: str, brief: bool = False):
        from bubs_core import report
        if not b.db.q("SELECT 1 FROM runs WHERE id = ?", (rid,)):
            raise HTTPException(404, "no such run")
        return PlainTextResponse(report.run_markdown(b.db, rid, details=not brief),
                                 media_type="text/markdown; charset=utf-8",
                                 headers={"content-disposition": f'attachment; filename="bubs-run-{rid}.md"'})

    @app.get("/api/runs/{rid}/retry")
    def retry_preview(rid: str):
        """What 'Retry failed tasks' would rerun and reuse. Nothing runs until the preview's token is posted."""
        from bubs_core import recovery
        try:
            return recovery.retry_plan(b.db, rid)
        except BubsError as e:
            raise HTTPException(409, str(e))

    @app.post("/api/runs/{rid}/retry")
    def retry(rid: str, body: dict = Body(...)):
        from bubs_core import recovery
        token = body.get("token")
        if not isinstance(token, str):
            raise HTTPException(400, "token from the retry preview is required")
        with run_lock:      # same slot as a new run: one run or retry at a time
            if state["running"] or state["undoing"]:
                raise HTTPException(409, "a run is already going; cancel it or wait")
            try:
                if not pysecrets.compare_digest(str(recovery.retry_plan(b.db, rid)["token"]).encode(), token.encode()):
                    raise HTTPException(409, "this run changed since the retry was previewed; preview it again")
            except BubsError as e:
                raise HTTPException(409, str(e))
            state["running"] = rid
            try:              # a retry works in the folder the run had
                from bubs_core import recovery as _rec
                b.use_workspace(_rec.load_plan(b.db.q("SELECT * FROM runs WHERE id = ?", (rid,))[0]).get("workspace"))
            except (BubsError, IndexError):
                b.use_workspace(None)
            state["results"].pop(rid, None)
            state["errors"].pop(rid, None)

        def work():
            try:
                state["results"][rid] = b.orch.retry(rid, token)
            except Exception as e:
                state["errors"][rid] = security.redact(str(e))
            finally:
                with run_lock:
                    if state["running"] == rid:
                        state["running"] = None
        threading.Thread(target=work, daemon=True).start()
        return {"id": rid, "retrying": True}

    # ---------------------------------------------------------------- browser test and Finish this (2.0.0b36)
    # ------------------------------------------------------------ choosing a folder (web app)
    # A browser never tells a page the real path of a folder the person picks, so the web app asks Bubs,
    # which runs on this computer, for folder NAMES to click through. Names only: no files, no contents.
    @app.get("/api/folders")
    def folders(path: str = ""):
        return _folder_list(path)

    @app.post("/api/folders")
    def new_folder(body: dict = Body(...)):
        parent, name = body.get("parent"), str(body.get("name") or "").strip()
        if not isinstance(parent, str) or not os.path.isabs(parent) or not os.path.isdir(parent):
            raise HTTPException(400, "pick the folder to make it in first")
        if not name or len(name) > 120 or name in (".", "..") or any(c in name for c in '/\\\0:*?"<>|') or name.startswith("."):
            raise HTTPException(400, "a folder name can't be empty, start with a dot or hold / \\ : * ? \" < > |")
        target = os.path.join(os.path.realpath(parent), name)
        try:
            os.mkdir(target)
        except FileExistsError:
            raise HTTPException(409, "a folder with that name is already there")
        except OSError as e:
            raise HTTPException(400, f"couldn't make the folder ({e.strerror or e})")
        return _folder_list(target)

    def _folder_list(path):
        home = os.path.expanduser("~")
        p = os.path.realpath(path) if isinstance(path, str) and path.strip() and os.path.isabs(path.strip()) else home
        if not os.path.isdir(p):
            raise HTTPException(404, "that folder isn't there")
        names = []
        try:
            with os.scandir(p) as it:
                for e in it:
                    if e.name.startswith(".") or e.name in ("node_modules", "__pycache__"):
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            names.append(e.name)
                    except OSError:
                        continue
        except PermissionError:
            raise HTTPException(403, "Bubs isn't allowed to look in that folder")
        names.sort(key=str.lower)
        crumbs, cur = [], p
        while True:
            crumbs.append({"name": os.path.basename(cur) or cur, "path": cur})
            if cur == home or os.path.dirname(cur) == cur:
                break
            cur = os.path.dirname(cur)
        crumbs.reverse()
        if crumbs and crumbs[0]["path"] == home:
            crumbs[0]["name"] = "Home"
        parent = os.path.dirname(p)
        return {"path": p, "home": home, "parent": parent if parent != p else None, "crumbs": crumbs,
                "folders": names[:500], "more": max(0, len(names) - 500)}

    # ------------------------------------------------------------ pictures (show what you mean)
    @app.get("/api/pictures/support")
    def picture_support():
        """Can the main AI look at pictures? sees: true, false, or null (Bubs doesn't know; it sends them,
        and a refusal means the words only). Plus the limits the pages keep to before sending."""
        from bubs_core import pictures as pics_mod
        prov = b.orch.provider
        name, model = getattr(prov, "name", ""), getattr(prov, "model", "") or ""
        if (name, model) in b.orch.pictures_refused:
            sees = False
        else:
            sees = pics_mod.can_see(name, model)
        return {"provider": name, "model": model, "sees": sees, "max_pictures": pics_mod.MAX_PICTURES,
                "max_bytes": pics_mod.MAX_BYTES, "long_edge": pics_mod.LONG_EDGE}

    @app.get("/api/look/pictures")
    def look_pictures():
        """Where the pictures of the apps Bubs builds can come from (app 2.0.0b51): which stock photo keys are
        set (true/false, never a key) and whether AI pictures can be made (an OpenAI key is set)."""
        from bubs_core import photos as photos_mod
        return {"photo_keys": {n: bool(photos_mod.photo_key(n)) for n in photos_mod.PHOTO_KEYS},
                "ai_pictures": {"possible": bool(keys.get("openai")), "max": photos_mod.MAX_AI,
                                "model": b.orch.ai_picture_model}}

    @app.post("/api/pictures/estimate")
    def picture_estimate(body: dict = Body(...)):
        """About how many tokens pictures of these sizes cost the main AI: [{w, h}] -> tokens and dollars."""
        from bubs_core import pictures as pics_mod, prices
        sizes = body.get("sizes") if isinstance(body.get("sizes"), list) else []
        prov = b.orch.provider
        name, model = getattr(prov, "name", ""), getattr(prov, "model", "") or ""
        toks = sum(pics_mod.tokens_for(int(x.get("w") or 0), int(x.get("h") or 0), name)
                   for x in sizes[:pics_mod.MAX_PICTURES] if isinstance(x, dict))
        usd = None
        try:
            pr, _ = prices.lookup(model, b.ledger.prices)
            if pr and pr.get("input") is not None:
                usd = round(toks * pr["input"] / 1_000_000, 5)
        except Exception:
            usd = None
        return {"tokens": toks, "usd_per_call": usd, "provider": name, "model": model}

    @app.get("/api/runs/{rid}/pictures")
    def run_pictures(rid: str):
        from bubs_core import pictures as pics_mod
        try:
            return {"pictures": pics_mod.listing(rid)}
        except ValueError:
            raise HTTPException(404, "no such run")

    @app.get("/api/runs/{rid}/pictures/{name}")
    def run_picture(rid: str, name: str):
        from fastapi.responses import Response
        from bubs_core import pictures as pics_mod
        try:
            got = pics_mod.read(rid, name)
        except ValueError:
            got = None
        if not got:
            raise HTTPException(404, "no such picture")
        return Response(got[0], media_type=got[1], headers={"cache-control": "no-store", "x-content-type-options": "nosniff"})

    @app.post("/api/point")
    def point(body: dict = Body(...)):
        """Open a page the team built (a file in the run's folder, or an app on 127.0.0.1) in a headless
        browser and return a screenshot plus the visible parts' boxes, for the person to point at."""
        from bubs_core import pointing
        ws = _point_folder(body.get("run"))
        try:
            return pointing.snapshot(body.get("address") or "", ws, body.get("width"), body.get("height"))
        except pointing.PointError as e:
            raise HTTPException(400, str(e))

    @app.post("/api/point/where")
    def point_where(body: dict = Body(...)):
        """The file (and line) a pointed-at part most likely comes from, found by its id, classes and words."""
        from bubs_core import pointing
        ws = _point_folder(body.get("run"))
        return {"found": pointing.where(ws, body if isinstance(body, dict) else {})}

    def _point_folder(run_id):
        """The folder of the run the page belongs to, else the configured workspace."""
        if run_id and isinstance(run_id, str) and run_id.isalnum() and len(run_id) <= 40:
            row = b.db.q("SELECT plan_json FROM runs WHERE id=?", (run_id,))
            if row:
                try:
                    ws = json.loads(row[0]["plan_json"] or "{}").get("workspace")
                    if ws and os.path.isdir(ws):
                        return ws
                except (ValueError, TypeError, AttributeError):
                    pass
        return b.cfg.get("workspace")

    @app.get("/api/runs/{rid}/browser")
    def browser_report(rid: str):
        """The run's browser test: what Bubs opened and tried, each step's result, and screenshot names."""
        from bubs_core import browsertest
        try:
            rep = browsertest.load(rid)
        except ValueError:
            raise HTTPException(404, "no such run")
        if rep is None:
            raise HTTPException(404, "this run has no browser test")
        return rep

    @app.get("/api/runs/{rid}/security")
    def security_report(rid: str):
        """The run's security check (2.0.0b44): what Bubs found in the files, what the fix round fixed, and what
        the running app showed a visitor who never signed in. A check, not a guarantee."""
        from bubs_core import seccheck
        try:
            rep = seccheck.load(rid)
        except ValueError:
            raise HTTPException(404, "no such run")
        if rep is None:
            raise HTTPException(404, "this run has no security check")
        return rep | {"caveat": seccheck.CAVEAT}

    @app.get("/api/runs/{rid}/browser/{name}")
    def browser_shot(rid: str, name: str):
        from fastapi.responses import FileResponse
        from bubs_core import browsertest
        import re as _re
        if not _re.fullmatch(r"[0-9]{2}-[a-z0-9-]{0,40}\.png", name):
            raise HTTPException(404, "no such screenshot")
        try:
            path = os.path.join(browsertest.folder(rid), name)
        except ValueError:
            raise HTTPException(404, "no such run")
        if not os.path.isfile(path):
            raise HTTPException(404, "no such screenshot")
        return FileResponse(path, media_type="image/png", headers={"cache-control": "no-store"})

    @app.get("/api/runs/{rid}/finish")
    def finish_preview(rid: str):
        """What 'Finish this' would send the team back for: the run's gaps, from Bubs' own records."""
        from bubs_core import finish
        try:
            return finish.preview(b.db, rid)
        except BubsError as e:
            raise HTTPException(409 if "still going" in str(e) else 404, str(e))

    @app.post("/api/runs/{rid}/finish")
    def finish_run(rid: str):
        """Start a follow-up run for only the gaps, in the same folder, project, permissions and technology."""
        from bubs_core import finish
        try:
            pre = finish.preview(b.db, rid)
        except BubsError as e:
            raise HTTPException(409 if "still going" in str(e) else 404, str(e))
        if not pre["gaps"]:
            raise HTTPException(409, "Bubs found nothing left to finish in this run")
        try:
            plan = json.loads(b.db.q("SELECT plan_json FROM runs WHERE id = ?", (rid,))[0]["plan_json"] or "{}") or {}
        except (ValueError, IndexError):
            plan = {}
        body = {"goal": pre["goal"], "after": rid, "finish": True}
        if plan.get("workspace"):
            body["workspace"] = plan["workspace"]
        if plan.get("project"):
            try:
                b.projects.get(plan["project"])
                body["project"] = plan["project"]
            except BubsError:
                pass           # the project was deleted since: the run keeps its folder and permissions
        if isinstance(plan.get("permissions"), dict):
            body["permissions"] = plan["permissions"]
        out = start(body)
        if isinstance(out, dict) and out.get("id"):
            out["finishing"] = rid
            out["gaps"] = len(pre["gaps"])
        return out

    # What a request changed in its folder, and undoing it (2.0.0b40). See bubs_core/changes.py.
    def _paths(raw, name):
        if raw is None:
            return None
        if not isinstance(raw, list) or len(raw) > 5000 or not all(isinstance(p, str) and 0 < len(p) <= 1024 for p in raw):
            raise HTTPException(400, f"{name} must be a list of file paths")
        return raw

    @app.get("/api/runs/{rid}/changes")
    def run_changes(rid: str):
        out = b.changes(rid)
        if out is None:
            raise HTTPException(404, "Bubs kept no record of what this run changed")
        return out

    @app.get("/api/runs/{rid}/changes/diff")
    def run_change_diff(rid: str, path: str):
        from bubs_core import changes
        try:
            return changes.diff(b.db, rid, path)
        except BubsError as e:
            raise HTTPException(404, str(e))

    def _undo(rid, **kw):
        # The same slot as a run: no run can start in the folder while it is being put back.
        with run_lock:
            if state["running"] or state["undoing"]:
                raise HTTPException(409, "a run is going; undo when it has finished or been stopped")
            state["undoing"] = True
        try:
            out = b.undo(rid, **kw)
        except BubsError as e:
            raise HTTPException(409 if "going" in str(e) else 404, str(e))
        finally:
            with run_lock:
                state["undoing"] = False
        b.tools.audit("user", "undo" if not kw.get("redo") else "redo", rid, "done",
                      {"restored": len(out["restored"]), "removed": len(out["removed"]), "skipped": len(out["skipped"])})
        out["changes"] = b.changes(rid)
        return out

    @app.post("/api/runs/{rid}/undo")
    def run_undo(rid: str, body: dict = Body(default={})):
        """Put the run's files back as they were before it: all, or only "paths". A file changed since is left
        alone unless it is in "anyway"."""
        body = body if isinstance(body, dict) else {}
        return _undo(rid, paths=_paths(body.get("paths"), "paths"), anyway=_paths(body.get("anyway"), "anyway") or ())

    @app.post("/api/runs/{rid}/redo")
    def run_redo(rid: str):
        """Take back the latest undo of the run: its changes stand again."""
        return _undo(rid, redo=True)

    @app.post("/api/runs/{rid}/feedback")
    def feedback(rid: str, body: dict = Body(...)):
        rating = body.get("rating")
        if rating is not None and (not isinstance(rating, int) or not 1 <= rating <= 5):
            raise HTTPException(400, "rating must be 1 to 5")
        return b.store.feedback(rid, str(body.get("text", ""))[:4000], rating)

    @app.post("/api/runs/{rid}/cancel")
    def cancel(rid: str):
        # Checked and applied under the same lock as the reservation, and scoped to this run id, so a cancel
        # can never land on a different run. A cancel during planning is applied when the run starts.
        with run_lock:
            if state["running"] != rid:
                raise HTTPException(409, "that run is not going")
            b.orch.cancel(rid)
        return {"cancelling": rid, "note": "Nothing new will start. A step already under way may still finish."}

    # ---------------------------------------------------------------- technologies (2.0.0b33)
    @app.get("/api/tech")
    def tech_list():
        """The technologies the question offers, for a project's settings."""
        from bubs_core import tech as tech_mod
        return [{k: s[k] for k in ("id", "label", "why", "runs")} for s in tech_mod.STACKS]

    @app.get("/api/skills/learned")
    def learned_list():
        for s in (rows := b.orch.learned.list()):
            s["sources"] = json.loads(s.get("sources") or "[]")
        return rows

    @app.get("/api/skills/learned/{sid}")
    def learned_get(sid: str):
        s = b.orch.learned.get(sid)
        s["sources"] = json.loads(s.get("sources") or "[]")
        return s

    @app.post("/api/skills/learned/{sid}/keep")
    def learned_keep(sid: str):
        """The person read it and keeps it: later runs with this technology get it (still as outside content)."""
        s = b.orch.learned.keep(sid)
        return {k: s[k] for k in ("id", "label", "status", "kept_at")}

    @app.delete("/api/skills/learned/{sid}")
    def learned_remove(sid: str):
        b.orch.learned.remove(sid)
        return {"removed": sid}

    # ---------------------------------------------------------------- Skills page (2.0.0b45)
    from bubs_core import skills as skills_mod

    def _skills_call(fn, *a):
        try:
            return fn(*a)
        except BubsError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/skills")
    def skills_page(runs: str = ""):
        """Every teammate's skills: core, topic packs with the words that load them, your own, which are off,
        and which ones the given runs (comma separated; default the latest run) were sent."""
        ids = [r for r in runs.split(",") if r and len(r) <= 64 and r.isalnum()][:20] if runs else []
        if not ids and (last := _last_run(b)):
            ids = [last]
        learned = learned_list()
        return skills_mod.page(b.catalog, b.db, learned, ids)

    @app.get("/api/skills/packs/{pid}")
    def skills_pack(pid: str):
        try:
            return skills_mod.pack_text(b.catalog, pid)
        except BubsError as e:
            raise HTTPException(404, str(e))

    @app.put("/api/skills/off")
    def skills_off(body: dict = Body(...)):
        """Turn a topic pack or one of your own skills off for you ({"pack", "off"}), or on again."""
        return _skills_call(skills_mod.set_off, body.get("pack"), bool(body.get("off")))

    @app.post("/api/skills/own/{role}")
    def skills_own_save(role: str, body: dict = Body(...)):
        """Write (or, with "slug", replace) a skill of your own for one teammate: {"title", "text"}."""
        if role not in b.catalog.roles():
            raise HTTPException(404, "That isn't a teammate Bubs knows.")
        slug = body.get("slug") if isinstance(body.get("slug"), str) else None
        return _skills_call(skills_mod.save_own, role, body.get("title"), body.get("text"), slug)

    @app.delete("/api/skills/own/{role}/{slug}")
    def skills_own_delete(role: str, slug: str):
        _skills_call(skills_mod.delete_own, role, slug)
        return {"removed": slug}

    # ---------------------------------------------------------------- Find more skills
    # The free search (Bubs' own list + GitHub's public search), the review a person reads before installing,
    # install for one project or all, and suggestions for a request. The paid AI search runs only with
    # "yes": true after the cost was shown (GET /api/skills/find/ai-cost). Reviews are kept here for 30
    # minutes, and an install uses the kept copy, so what is installed is exactly what was read.
    from bubs_core import prices as prices_mod, skillfind
    reviews = {}

    def _find(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except BubsError as e:
            raise HTTPException(400, str(e))

    def _ai_cost():
        name = b.provider.name
        model = b.provider.model or ""

        def price_of(m):
            p, _ = prices_mod.lookup(m, b.ledger.prices)
            return (p["input"], p["output"]) if p and "input" in p and "output" in p else None
        if not (getattr(b.provider, "capabilities", {}) or {}).get("web_search"):
            return None
        return skillfind.ai_cost(name, model, price_of)

    @app.get("/api/skills/find")
    def skills_find(q: str = ""):
        return _find(skillfind.search, q, token=skillfind.github_token())

    @app.get("/api/skills/find/ai-cost")
    def skills_find_ai_cost():
        c = _ai_cost()
        return c or {"usd": None, "why": "The AI you use here can't search the web, so only the free search is on."}

    @app.post("/api/skills/find/ai")
    def skills_find_ai(body: dict = Body(...)):
        """The paid search. Needs {"q", "yes": true}; the yes is the person's answer to the cost shown."""
        if body.get("yes") is not True:
            raise HTTPException(400, "Bubs asks before an AI search because it costs money.")
        c = _ai_cost()
        if not c:
            raise HTTPException(400, "The AI you use here can't search the web.")
        out, res = _find(skillfind.ai_search, body.get("q") or "", b.provider, b.provider.model,
                         token=skillfind.github_token())
        try:
            b.ledger.record(res)
        except Exception:
            pass
        out["cost"] = c
        return out

    @app.get("/api/skills/find/review")
    def skills_find_review(repo: str = "", path: str = "", q: str = ""):
        r = _find(skillfind.review, repo, path, token=skillfind.github_token(), query=q[:200])
        now_ = time.time()
        for k in [k for k, v in reviews.items() if now_ - v[0] > 1800]:
            reviews.pop(k, None)
        reviews[(r["repo"].lower(), r["path"], r["sha"])] = (now_, r)
        while len(reviews) > 50:
            reviews.pop(next(iter(reviews)))
        cur = next((m for m in skillfind.installed() if m.get("repo", "").lower() == r["repo"].lower()
                    and m.get("path", "") == r["path"]), None)
        if cur:
            r["installed"] = {"slug": cur["slug"], "sha": cur.get("sha"), "scope": cur.get("scope")}
            if cur.get("sha") != r["sha"]:
                r["changes"] = skillfind.changes(cur["slug"], r)
        return r

    @app.post("/api/skills/installed")
    def skills_install(body: dict = Body(...)):
        """{"repo", "path", "sha", "scope": "project"|"all", "project"}: install the copy that was reviewed."""
        key = (str(body.get("repo") or "").lower(), str(body.get("path") or ""), str(body.get("sha") or ""))
        kept = reviews.get(key)
        if not kept:
            raise HTTPException(409, "Read the skill again before installing it: the review is gone or out of date.")
        project = body.get("project") if isinstance(body.get("project"), str) else None
        if body.get("scope") == "project":
            if not project:
                raise HTTPException(400, "Pick a project to install it for, or install it for all projects.")
            try:
                b.projects.get(project)
            except Exception:
                raise HTTPException(404, "That project isn't there any more.")
        return _find(skillfind.install, kept[1], body.get("scope"), project)

    @app.get("/api/skills/installed")
    def skills_installed(project: str = ""):
        return {"installed": skillfind.installed(project or None)}

    @app.put("/api/skills/installed/{slug}/scope")
    def skills_installed_scope(slug: str, body: dict = Body(...)):
        project = body.get("project") if isinstance(body.get("project"), str) else None
        if body.get("scope") == "project":
            if not project:
                raise HTTPException(400, "Pick a project, or choose all projects.")
            try:
                b.projects.get(project)
            except Exception:
                raise HTTPException(404, "That project isn't there any more.")
        return _find(skillfind.set_scope, slug, body.get("scope"), project)

    @app.delete("/api/skills/installed/{slug}")
    def skills_uninstall(slug: str, project: str = ""):
        _find(skillfind.uninstall, slug, project or None)
        return {"removed": slug}

    @app.get("/api/skills/suggest")
    def skills_suggest(goal: str = "", project: str = ""):
        """Free and local: skills on Bubs' own list that a request's words name, minus those installed."""
        return {"suggestions": skillfind.suggest(goal[:2000], skillfind.installed(project or None))}

    # ---------------------------------------------------------------- Files tab (2.0.0b45)
    from bubs_core import workfiles

    def _files_root(run):
        ws = None
        if run:
            row = b.db.q("SELECT json_extract(plan_json, '$.workspace') AS w FROM runs WHERE id = ?", (run,))
            ws = row[0]["w"] if row and row[0]["w"] else None
        try:
            return workfiles.root_of(ws or b.cfg["workspace"])
        except BubsError as e:
            raise HTTPException(404, str(e))

    def _files(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except BubsError as e:
            raise HTTPException(400, str(e))
        except PermissionError:
            raise HTTPException(403, "Bubs may not change that file.")
        except FileNotFoundError:
            raise HTTPException(404, "That isn't there any more.")

    @app.get("/api/files")
    def files_list(run: str = ""):
        return _files(workfiles.listing, _files_root(run))

    @app.get("/api/files/read")
    def files_read(path: str, run: str = ""):
        return _files(workfiles.read, _files_root(run), path)

    @app.get("/api/files/raw")
    def files_raw(path: str, run: str = ""):
        from fastapi.responses import Response
        data, ctype = _files(workfiles.raw, _files_root(run), path)
        # A picture only, and never run as a page: an SVG with script stays inert.
        return Response(data, media_type=ctype, headers={"content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
                                                          "x-content-type-options": "nosniff", "cache-control": "no-store"})

    @app.put("/api/files")
    def files_save(body: dict = Body(...)):
        """Save a file the person edited: {"path", "text", "seen" (mtime it was read at), "force", "run"}."""
        seen = body.get("seen") if isinstance(body.get("seen"), int) else 0
        out = _files(workfiles.save, _files_root(body.get("run") or ""), body.get("path"), body.get("text"),
                     seen, bool(body.get("force")))
        if out.get("saved"):
            b.tools.audit("user", "save_file", out["path"], "done", {})
        return out

    @app.post("/api/files")
    def files_create(body: dict = Body(...)):
        """A new empty file, or a folder with "folder": true. Never replaces anything."""
        out = _files(workfiles.create, _files_root(body.get("run") or ""), body.get("path"), bool(body.get("folder")))
        b.tools.audit("user", "create_file", out["path"], "done", {})
        return out

    @app.post("/api/files/rename")
    def files_rename(body: dict = Body(...)):
        out = _files(workfiles.rename, _files_root(body.get("run") or ""), body.get("path"), body.get("to"))
        b.tools.audit("user", "rename_file", out["path"], "done", {"from": str(body.get("path"))[:300]})
        return out

    @app.post("/api/files/delete")
    def files_delete(body: dict = Body(...)):
        """Delete a file (a copy is kept in <BUBS_HOME>/deleted first) or an empty folder."""
        from bubs_core.db import home
        out = _files(workfiles.delete, _files_root(body.get("run") or ""), body.get("path"), os.path.join(home(), "deleted"))
        b.tools.audit("user", "delete_file", out["deleted"], "done", {})
        return out

    # ---------------------------------------------------------------- projects (2.0.0b30)
    @app.get("/api/projects")
    def project_list():
        return b.projects.list()

    @app.post("/api/projects")
    def project_create(body: dict = Body(...)):
        return b.projects.create(body)

    @app.get("/api/projects/{pid}")
    def project_get(pid: str):
        return {**b.projects.get(pid), "knowledge": b.projects.knowledge(pid)}

    @app.patch("/api/projects/{pid}")
    def project_update(pid: str, body: dict = Body(...)):
        return b.projects.update(pid, body)

    @app.delete("/api/projects/{pid}")
    def project_delete(pid: str):
        b.projects.delete(pid)
        from bubs_core import appsecrets
        appsecrets.forget(pid)
        return {"ok": True}

    # ---------------------------------------------------------------- services of a built app (2.0.0b54)
    # Keys for the app's payments, email and WhatsApp. They go in, never come out: answers show names,
    # whether each is set and the last 4 characters. Going live is the person's own press, with words.
    def _services_of(pid):
        p = b.projects.get(pid)
        return ((p.get("tech") or {}).get("services")) or None

    @app.get("/api/projects/{pid}/services")
    def services_view(pid: str):
        from bubs_core import appsecrets, appservices
        chosen = _services_of(pid)
        return {"chosen": chosen, "choices": appservices.question_part(""), "names": appsecrets.NAMES,
                **appsecrets.view(pid, chosen)}

    @app.put("/api/projects/{pid}/services/keys")
    def services_keys(pid: str, body: dict = Body(...)):
        from bubs_core import appsecrets
        b.projects.get(pid)
        appsecrets.set_keys(pid, body.get("provider"), body.get("mode", "test"), body.get("values"))
        return services_view(pid)

    @app.post("/api/projects/{pid}/services/live")
    def services_live(pid: str, body: dict = Body(...)):
        from bubs_core import appsecrets
        b.projects.get(pid)
        appsecrets.go_live(pid, body.get("provider"), body.get("confirm"), body.get("tested"))
        return services_view(pid)

    @app.post("/api/projects/{pid}/services/test")
    def services_test(pid: str, body: dict = Body(...)):
        from bubs_core import appsecrets
        b.projects.get(pid)
        appsecrets.back_to_test(pid, body.get("provider"))
        return services_view(pid)

    @app.put("/api/projects/{pid}/services/address")
    def services_address(pid: str, body: dict = Body(...)):
        from bubs_core import appsecrets
        b.projects.get(pid)
        appsecrets.set_public_url(pid, body.get("public_url"))
        return services_view(pid)

    @app.post("/api/projects/{pid}/knowledge")
    def knowledge_add(pid: str, body: dict = Body(...)):
        return b.projects.add(pid, body)

    # ---------------------------------------------------------------- put it online (2.0.0b54)
    # Only these endpoints publish, and only the person's own press in the web app or Bubs Desktop calls them:
    # there is no tool, plan step or MCP call for it. Tokens come in once and never go back out.
    from bubs_core import publish

    @app.get("/api/hosting")
    def hosting_list():
        return {"hosts": publish.hosting(), "prices_as_of": publish.PRICES_AS_OF}

    @app.post("/api/hosting/{host}/token")
    def hosting_token(host: str, body: dict = Body(...)):
        """Save a hosting token (sent once, when the person presses Save) and check it. Never echoed."""
        tok = body.get("token")
        if tok is not None and not isinstance(tok, str):
            raise BubsError("the token must be text")
        return publish.connect(host, tok, body.get("account_id") or None)

    @app.delete("/api/hosting/{host}/token")
    def hosting_forget(host: str):
        publish.forget_token(host)
        return {"host": host, "token": publish.where(host)}

    @app.post("/api/hosting/fly/tool")
    def hosting_fly_tool(body: dict = Body(default={})):
        if body.get("confirm") is not True:
            raise BubsError("getting flyctl needs the person's own press")
        return publish.fetch_fly_tool()

    def _project(pid):
        p = b.projects.get(pid)
        if state.get("running"):
            raise BubsError("a run is still working: put it online when it's finished")
        return p

    @app.get("/api/projects/{pid}/publish")
    def publish_state(pid: str):
        b.projects.get(pid)
        st = publish.state(pid)
        if st.get("online"):
            st = {**st, "online": {k: v for k, v in st["online"].items() if k != "files"}}
        return st

    @app.post("/api/projects/{pid}/publish/review")
    def publish_review(pid: str, body: dict = Body(default={})):
        return publish.public(publish.review(_project(pid), name=body.get("name"), host=body.get("host"),
                                             copy_data=bool(body.get("copy_data"))))

    @app.post("/api/projects/{pid}/publish")
    def publish_go(pid: str, body: dict = Body(...)):
        return publish.start(_project(pid), body)

    @app.post("/api/projects/{pid}/publish/offline")
    def publish_offline(pid: str, body: dict = Body(...)):
        return publish.take_offline(b.projects.get(pid), body)

    @app.post("/api/projects/{pid}/publish/delete")
    def publish_delete(pid: str, body: dict = Body(...)):
        return publish.delete_online(b.projects.get(pid), body)

    # ---------------------------------------------------------------- GitHub projects (planned 2.0.0b60)
    # Opening a repository and "Get latest" only read from GitHub. Sending (commit, push a bubs/ branch, open
    # the pull request) is only the person's own press after a review: no tool, plan step or MCP call.
    from bubs_core import github

    @app.get("/api/github")
    def github_account():
        return github.account()

    @app.post("/api/github/token")
    def github_token(body: dict = Body(...)):
        """Save a GitHub token (sent once, when the person presses Save) and check it. Never echoed."""
        tok = body.get("token")
        if tok is not None and not isinstance(tok, str):
            raise BubsError("the token must be text")
        return github.connect(tok)

    @app.delete("/api/github/token")
    def github_forget():
        github.forget_token()
        return github.account()

    @app.post("/api/github/repo")
    def github_repo(body: dict = Body(...)):
        """Look a repository up before opening it: name, who can see it, default branch, can you push."""
        return github.repo_info(*github.parse_repo(body.get("repo")))

    @app.post("/api/github/open")
    def github_open(body: dict = Body(...)):
        """Clone a repository into a new folder and make it a project. Reads from GitHub only."""
        if state.get("running"):
            raise BubsError("a run is still working: open the repository when it's finished")
        folder, info = github.clone(body.get("repo"), body.get("parent"), body.get("folder_name") or None)
        try:
            p = b.projects.create({"name": body.get("name") or info["repo"], "folder": folder,
                                   "color": body.get("color") or "#3E8E7E",
                                   "permissions": body.get("permissions") or {}})
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        github.attach(p["id"], folder, info)
        return {"project": p, "github": github.state(p)}

    def _goals_since(pid):
        rec = github.link(pid) or {}
        since = rec.get("last_sent_at") or 0
        rows = b.db.q("SELECT goal, started_at FROM runs WHERE json_extract(plan_json, '$.project') = ?"
                      " ORDER BY started_at DESC LIMIT 20", (pid,))
        out = []
        for r in rows:
            try:
                from datetime import datetime
                at = datetime.fromisoformat(str(r["started_at"]).replace("Z", "+00:00")).timestamp()
            except ValueError:
                at = 0
            if at >= since:
                out.append(r["goal"])
        return list(reversed(out))

    @app.get("/api/projects/{pid}/github")
    def github_state(pid: str, refresh: bool = False):
        return github.state(b.projects.get(pid), refresh=refresh)

    @app.post("/api/projects/{pid}/github/link")
    def github_link(pid: str):
        p = b.projects.get(pid)
        github.attach(pid, p.get("folder"))
        return github.state(p)

    @app.delete("/api/projects/{pid}/github/link")
    def github_unlink(pid: str):
        github.unlink(b.projects.get(pid)["id"])
        return {"linked": False}

    @app.post("/api/projects/{pid}/github/review")
    def github_review(pid: str, body: dict = Body(default={})):
        return github.public(github.review(_project(pid), title=body.get("title"), body=body.get("body"),
                                           branch=body.get("branch"), goals=_goals_since(pid)))

    @app.get("/api/projects/{pid}/github/diff")
    def github_diff(pid: str, path: str):
        return github.file_diff(b.projects.get(pid), path)

    @app.post("/api/projects/{pid}/github/send")
    def github_send(pid: str, body: dict = Body(...)):
        return github.send(_project(pid), body, goals=_goals_since(pid))

    @app.post("/api/projects/{pid}/github/latest")
    def github_latest(pid: str, body: dict = Body(...)):
        return github.get_latest(_project(pid), body)

    @app.get("/api/voice")
    def voice_status():
        return voice_mod.status(b.cfg)

    @app.post("/api/voice/model")
    def voice_model():
        """Download the on-computer speech model (about 80 MB, once). Free; nothing is sent anywhere."""
        voice_mod.download()
        return voice_mod.status(b.cfg)

    @app.post("/api/transcribe")
    def transcribe(body: dict = Body(...)):
        """16 kHz 16-bit WAV, base64, as {"audio": ..., "mode": "local"|"provider"}. Audio is never kept."""
        mode = body.get("mode")
        if mode is not None and mode not in ("local", "provider"):
            raise HTTPException(400, 'mode must be "local" or "provider"')
        return voice_mod.transcribe(b.cfg, body.get("audio"), mode)

    @app.delete("/api/projects/{pid}/knowledge/{kid}")
    def knowledge_remove(pid: str, kid: str):
        b.projects.remove(pid, kid)
        return {"ok": True}

    # ---------------------------------------------------------------- approvals
    @app.get("/api/approvals")
    def pending():
        return approvals.list()

    @app.post("/api/approvals/{aid}")
    def answer(aid: str, body: dict = Body(...)):
        try:
            found = approvals.answer(aid, body.get("allow"), body.get("scope"))
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        if not found:
            raise HTTPException(404, "no such pending approval")
        return {"ok": True}

    # ---------------------------------------------------------------- memory
    @app.get("/api/memory")
    def memories(q: str = "", scope: str = "", category: str = "", status: str = "active"):
        if q:
            return b.store.search(q, scope=scope or None, limit=50, touch=False)
        return b.store.list(scope=scope or None, category=category or None, status=status or None)

    @app.post("/api/memory")
    def add_memory(body: dict = Body(...)):
        mid = b.store.add(body.get("content", ""), body.get("category", "fact"), body.get("scope") or "global",
                          "user", pinned=bool(body.get("pinned")))
        b.orch.cache.bump("memory")
        return b.store.get(mid)

    @app.patch("/api/memory/{mid}")
    def edit_memory(mid: int, body: dict = Body(...)):
        if "content" in body:
            mid = b.store.correct(mid, body["content"])
        if "pinned" in body:
            b.store.pin(mid, bool(body["pinned"]))
        if body.get("confirm"):
            b.store.confirm(mid)
        fields = {k: body[k] for k in ("importance", "confidence", "scope", "expires_at") if k in body}
        if fields:
            b.store.update(mid, **fields)
        b.orch.cache.bump("memory")
        return b.store.get(mid)

    @app.delete("/api/memory/{mid}")
    def delete_memory(mid: int):
        return {"deleted": mid, "checkpoint": b.store.delete(mid)}

    # Memory that asks first (2.0.0b43): offers made at the end of a request, kept only on a yes.
    @app.get("/api/memory-offers")
    def memory_offers(run: str = ""):
        return {"offers": remember.pending(b.store, run or None), "on": remember.enabled(b.store)}

    @app.post("/api/memory-offers")
    def answer_memory_offers(body: dict = Body(...)):
        """{"keep": [{"id", "content"?, "scope"?}], "drop": [id], "add": [{"content", "scope"?}], "run"?}"""
        if not isinstance(body, dict) or not all(isinstance(body.get(k, []), list) for k in ("keep", "drop", "add")):
            raise HTTPException(400, 'send {"keep": [...], "drop": [...], "add": [...]}')
        run = body.get("run") if isinstance(body.get("run"), str) and re.fullmatch(r"[0-9a-f]{12}", body.get("run") or "") else None
        scope = "global"
        if run:
            rows = b.db.q("SELECT json_extract(plan_json, '$.project') AS project FROM runs WHERE id = ?", (run,))
            if rows and rows[0]["project"]:
                scope = f"project:{rows[0]['project']}"
        try:
            r = remember.answer(b.store, body.get("keep") or [], body.get("drop") or [], body.get("add") or [],
                                run_id=run, scope=scope)
        except (BubsError, TypeError, ValueError) as e:
            raise HTTPException(400, str(e)) from None
        b.orch.cache.bump("memory")
        return r

    @app.get("/api/memory-kept")
    def memory_kept(scope: str = ""):
        return {"memories": remember.kept(b.store, scope or None), "on": remember.enabled(b.store),
                "offers_on": b.store.setting(remember.SETTING, "true") != "false",
                "memory_on": b.store.enabled()}

    @app.patch("/api/memory-kept/{mid}")
    def memory_kept_edit(mid: int, body: dict = Body(...)):
        try:
            r = remember.edit(b.store, mid, body.get("content"), body.get("scope"))
        except BubsError as e:
            raise HTTPException(400, str(e)) from None
        b.orch.cache.bump("memory")
        return r

    @app.get("/api/memory-conflicts")
    def memory_conflicts(scope: str = ""):
        return {"conflicts": b.store.conflicts(scope or None), "health": b.store.health(scope or None)}

    @app.post("/api/memory-conflicts")
    def settle_conflict(body: dict = Body(...)):
        """{"keep": id, "over": id} supersedes `over`; {"both": [id, id]} keeps both and stops listing them."""
        try:
            if "both" in body:
                a, c = body["both"]
                b.store.both(int(a), int(c))
            else:
                b.store.keep(int(body["keep"]), int(body["over"]))
        except (KeyError, TypeError, ValueError):
            raise HTTPException(400, 'send {"keep": id, "over": id} or {"both": [id, id]}')
        b.orch.cache.bump("memory")
        return {"ok": True, "conflicts": b.store.conflicts()}

    @app.get("/api/memory/{mid}/history")
    def memory_history(mid: int):
        return b.store.history(mid)

    @app.post("/api/memory/extract")
    def extract_memory(body: dict = Body(...)):
        """Preview by default; saves only with save=true."""
        if body.get("save"):
            r = b.store.ingest(body.get("text", ""), scope=body.get("scope") or "global", source="user")
            b.orch.cache.bump("memory")
            return r
        cands, rejected = extract(body.get("text", ""), allow_sensitive=b.store.setting("allow_sensitive") == "true")
        return {"candidates": cands, "rejected": rejected}

    @app.get("/api/memory-export")
    def export_memory(scope: str = ""):
        return b.store.export(scope or None)

    @app.post("/api/memory-import")
    def import_memory(body: dict = Body(...)):
        r = b.store.import_(body)
        b.orch.cache.bump("memory")
        return r

    @app.post("/api/memory-wipe")
    def wipe(body: dict = Body(...)):
        if body.get("confirm") != "DELETE":
            raise HTTPException(400, "send confirm: DELETE")
        n = b.store.delete_all(body.get("scope") or None)
        return {"deleted": n, "purge": b.store.purge()}

    @app.post("/api/memory-purge")
    def purge():
        return b.store.purge()

    @app.get("/api/memory-settings")
    def memory_settings():
        rows = b.db.q("SELECT key, value FROM settings ORDER BY key")
        return {"settings": {r["key"]: r["value"] for r in rows}, "categories": CATEGORIES,
                "stats": b.store.stats(), "integrity": b.store.integrity(),
                "storage": {"path": b.db.path, "encrypted": False}}

    @app.put("/api/memory-settings")
    def set_memory_settings(body: dict = Body(...)):
        allowed = {"memory_enabled", "auto_extract", "allow_sensitive", "summarize_runs", "memory_offers"} | \
            {f"retention_days.{c}" for c in CATEGORIES}
        for k, v in body.items():
            if k not in allowed:
                raise HTTPException(400, f"unknown setting {k}")
            b.store.set_setting(k, v)
        b.orch.cache.bump("memory")
        return memory_settings()

    # ---------------------------------------------------------------- context viewer
    @app.post("/api/context/preview")
    def context_preview(body: dict = Body(...)):
        """What a role would be sent for a task, with secrets redacted. Nothing is sent anywhere."""
        task = {"id": "preview", "role": body.get("role", "researcher"), "task": body.get("task", ""), "deps": []}
        p = {"goal": body.get("goal", "")}
        secs = b.orch.sections(task, p, {})
        kept, report = context.fit(secs, int(body.get("budget") or b.orch.budget))
        prefix, suffix, h = context.split_for_cache(kept)
        return {"sections": [{"name": s.name, "kind": s.kind, "stable": s.stable, "required": s.required,
                              "tokens_est": s.tokens, "text": security.redact(s.text)} for s in kept],
                "report": report, "prefix_hash": h, "prefix_tokens_est": context.estimate_tokens(prefix),
                "suffix_tokens_est": context.estimate_tokens(suffix)}

    # ---------------------------------------------------------------- scheduled jobs (2.0.0b63)
    from bubs_core import jobs as jobs_mod
    from bubs_core import mcp_server as mcp_server_mod
    jobs = app.state.jobs = jobs_mod.Jobs(b.db, b.projects)

    def _local_only():
        """True when every AI a run can call is on this computer: nothing is billed, and no price is needed."""
        return mcp_server_mod.spend_check({**b.cfg, "run_cost_limit": 0}) is None

    def _job_limit(job):
        return 0.0 if _local_only() else float(job["cost_limit"])

    def _job_start(job, due):
        body = {"goal": job["goal"], "size": job["size"]}
        if job.get("project"):
            body["project"] = job["project"]
        try:
            out = _begin(body, None, job=job)
        except HTTPException as e:
            raise BubsError(str(e.detail)) from None
        if isinstance(out, dict) and out.get("ask"):
            raise BubsError("Bubs wants to ask which technology to use before it builds. Name it in the job's "
                            "request (for example \"with Python and SQLite\"), or start it once by hand and answer.")
        return out["id"]

    def _busy():
        return bool(state["running"] or state["undoing"])

    def _spent(run_ids):
        return sum(b.orch.spent_usd(r) for r in run_ids)

    def _paused():
        return b.store.setting(jobs_mod.PAUSE_SETTING) == "true"

    def _run_status(rid):
        rows = b.db.q("SELECT status FROM runs WHERE id = ?", (rid,))
        return rows[0]["status"] if rows else None

    clock = app.state.jobs_clock = jobs_mod.Scheduler(jobs, _job_start, _busy, _spent, _paused, run_status=_run_status)

    def _job_view(j, t):
        month = t.astimezone().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return {**j, "month_spent": round(_spent(jobs.run_ids(j["id"], since=month)), 4),
                "history": jobs.history(j["id"], limit=5)}

    @app.get("/api/jobs")
    def job_list():
        t = jobs.clock()
        return {"jobs": [_job_view(j, t) for j in jobs.list()], "paused": _paused(), "upcoming": clock.upcoming(t),
                "local_only": _local_only(), "runs_while": "Bubs is open", "max_cost": jobs_mod.MAX_COST}

    @app.post("/api/jobs")
    def job_create(body: dict = Body(...)):
        try:
            return _job_view(jobs.create(body), jobs.clock())
        except BubsError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/jobs/{jid}")
    def job_get(jid: str):
        try:
            return {**jobs.get(jid), "history": jobs.history(jid, limit=60)}
        except BubsError as e:
            raise HTTPException(404, str(e))

    @app.put("/api/jobs/{jid}")
    def job_update(jid: str, body: dict = Body(...)):
        try:
            jobs.get(jid)
        except BubsError as e:
            raise HTTPException(404, str(e))
        try:
            return _job_view(jobs.update(jid, body), jobs.clock())
        except BubsError as e:
            raise HTTPException(400, str(e))

    @app.delete("/api/jobs/{jid}")
    def job_delete(jid: str):
        try:
            jobs.delete(jid)
        except BubsError as e:
            raise HTTPException(404, str(e))
        return {"ok": True}

    @app.post("/api/jobs/{jid}/run")
    def job_run_now(jid: str):
        try:
            jobs.get(jid)
        except BubsError as e:
            raise HTTPException(404, str(e))
        try:
            return {"id": clock.run_now(jid)}
        except BubsError as e:
            raise HTTPException(409, str(e))

    @app.put("/api/jobs-paused")
    def jobs_pause(body: dict = Body(...)):
        if not isinstance(body.get("paused"), bool):
            raise HTTPException(400, 'send {"paused": true} or {"paused": false}')
        b.store.set_setting(jobs_mod.PAUSE_SETTING, "true" if body["paused"] else "false")
        return job_list()

    # ---------------------------------------------------------------- usage
    @app.get("/api/usage")
    def usage(run_id: str = ""):
        s = b.ledger.summary(run_id or None)
        s["per_run"] = [dict(r) for r in b.db.q(
            "SELECT run_id, kind, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens"
            " FROM usage GROUP BY run_id, kind ORDER BY MAX(at) DESC LIMIT 60")]
        return s

    @app.get("/api/prices")
    def price_list():
        from bubs_core import prices as pricing
        mine = b.ledger.prices
        rows = []
        for m in sorted(set(pricing.BUILT_IN) | set(mine)):
            p, src = pricing.lookup(m, mine)
            rows.append({"model": m, **p, "source": src})
        return {"prices": rows, "yours": mine, "as_of": pricing.PRICES_AS_OF}

    # ---------------------------------------------------------------- tools and audit
    @app.get("/api/tools")
    def tools():
        return {"mode": b.tools.mode, "modes": MODES, "rules": b.tools.rules, "mcp": b.mcp_status,
                "tools": [{"name": t.name, "level": t.level, "description": t.description,
                           "decision": b.tools.decision(t)} for t in b.tools.tools.values()]}

    @app.put("/api/tools")
    def set_tools(body: dict = Body(...)):
        bad = set(body) - {"mode", "rules"}
        if bad:
            raise HTTPException(400, f"unknown fields: {', '.join(sorted(bad))}")
        b.set_tool_settings(body.get("mode"), body.get("rules"))
        return tools()

    @app.get("/api/audit")
    def audit(limit: int = 200):
        return b.tools.log(limit)

    # ---------------------------------------------------------------- providers and settings
    @app.get("/api/providers")
    def provider_list():
        from bubs_core.providers.base import KEY_PAGES
        return [{"name": n, "capabilities": c.capabilities, "needs_key": c.needs_key,
                 "key": keys.where(n), "key_env": keys.ENV_NAMES.get(n), "key_page": KEY_PAGES.get(n),
                 "default_model": providers.DEFAULT_MODELS.get(n),
                 "active": n == b.provider.name} for n, c in providers.REGISTRY.items()]

    @app.post("/api/providers/health")
    def provider_health(body: dict = Body(default={})):
        name = body.get("name") or b.provider.name
        p = b.provider if name == b.provider.name else providers.make(name, base_url=body.get("base_url"))
        h = p.health()
        if p is b.provider:       # is the chosen model one the key can use? (from the list, no tokens)
            from bubs_core.app import model_check
            h["model"], h["model_check"] = p.model, model_check(p.model, h)
        return {"name": name, **h}

    @app.post("/api/keys/reload")
    def reload_keys():
        """Read the keys file (service.env) again: names only come back, never a value (2.0.0b17)."""
        return b.reload_keys()

    @app.post("/api/shutdown")
    def shutdown():
        """Stop this app, as Ctrl+C would (2.0.0b17; Bubs Desktop's Stop button). Refused while a run is going,
        so no work is cut off; cancel the run first."""
        if state["running"]:
            raise HTTPException(409, "a run is going; cancel it or wait, then stop the app")

        def later():
            import signal
            import time
            time.sleep(0.3)               # let this answer reach the caller first
            signal.raise_signal(signal.SIGINT)
        threading.Thread(target=later, daemon=True).start()
        return {"stopping": True}

    @app.get("/api/settings")
    def settings():
        return {k: v for k, v in b.cfg.items() if k in cfgmod.DEFAULTS}

    @app.put("/api/settings")
    def set_settings(body: dict = Body(...)):
        return b.update_settings(body)

    return app


def _last_run(b):
    row = b.db.q("SELECT id FROM runs ORDER BY started_at DESC, rowid DESC LIMIT 1")
    return row[0]["id"] if row else None


def serve(port=None, host=None, service=False):
    import uvicorn
    from bubs_core import service as svc
    from bubs_core import updates
    loaded = svc.load_env_file()        # keys for a service, from the file you wrote (names only are printed)
    cfg = cfgmod.load()
    host = host or cfg.get("host") or "127.0.0.1"
    if os.environ.get("BUBS_CONTAINER") == "1":
        # Inside the Docker image the app must listen on the container's own interface, or the published
        # port can't reach it. The Host check and the token still apply, and the image's docs publish the
        # port on the computer's 127.0.0.1 only.
        host = "0.0.0.0"
    elif host not in ("127.0.0.1", "localhost"):
        raise BubsError("Bubs serves on 127.0.0.1 only")
    app = create_app(token=svc.api_token(), person=svc.person_key())
    clock = getattr(getattr(app, "state", None), "jobs_clock", None)
    if clock is not None:
        clock.start_thread()                # scheduled jobs start only while this app is open (jobs.py)
    port = port or int(cfg.get("port") or 8765)
    print(f"Bubs {__version__} is running at http://127.0.0.1:{port}/  (Ctrl+C to stop)", flush=True)
    # Only to a person at a terminal: Bubs Desktop's engine and services write this to a log file.
    if not service and os.environ.get("BUBS_CONTAINER") != "1" and sys.stdout.isatty():
        code = app.state.web_codes.mint(WEB_PRINTED_CODE_SECONDS)
        print(f"Open it signed in (link works once, for 15 minutes): http://127.0.0.1:{port}/#code={code}"
              f"  or run `bubs-app open` any time", flush=True)
    print(f"API: send the token in {svc.token_path()} as the X-Bubs-Token header (see docs/API.md)")
    if loaded:
        print(f"Read {', '.join(loaded)} from {svc.env_file()}")
    if not service:
        threading.Thread(target=lambda: _say_update(updates, cfg), daemon=True).start()
    # Not in the container: the address inside it means nothing to an AI app on the computer.
    address = None if os.environ.get("BUBS_CONTAINER") == "1" else _write_address(port)
    # uvicorn re-raises SIGTERM after a clean shutdown, so a `finally` alone would never run on a service stop
    router = getattr(app, "router", None)
    if address and router is not None:
        router.on_shutdown.append(lambda: _remove_address(address))
    try:
        uvicorn.run(app, host=host, port=port, log_level="warning")
    finally:
        _remove_address(address)


def _write_address(port):
    """Say where this app answers, in BUBS_HOME/app-address.json (yours alone), so `bubs-app mcp-server`
    finds it on any port: Bubs Desktop's built-in engine picks a free one. Holds no secret."""
    from bubs_core.db import home
    from bubs_core.mcp_server import ADDRESS_FILE
    path = os.path.join(home(), ADDRESS_FILE)
    try:
        tmp = path + f".{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"url": f"http://127.0.0.1:{port}", "pid": os.getpid(), "version": __version__}, f)
        os.replace(tmp, path)
        return path
    except OSError:
        return None


def _remove_address(path):
    """Remove the address file if it is still this process's (another app may have started since)."""
    if not path:
        return
    try:
        with open(path, encoding="utf-8") as f:
            if json.load(f).get("pid") == os.getpid():
                os.remove(path)
    except (OSError, ValueError, AttributeError):
        pass


def _say_update(updates, cfg):
    line = updates.notice(cfg)
    if line:
        print(line)
