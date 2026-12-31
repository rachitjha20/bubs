"""Bubs as an MCP server: AI apps on this computer (Claude Desktop, Cursor, Claude Code and others) can start a
Bubs team, follow it and read its results. Run with `bubs-app mcp-server`; the AI app starts it over stdio.

It is a thin bridge to the Bubs app already on this computer (the web app or Bubs Desktop's built-in engine),
over its local API with the token in BUBS_HOME/api-token. So it is local only: nothing is hosted, the person's
own keys and files stay where they are, and everything the app enforces still holds (cost and token limits,
tool permissions, the audit trail, one run at a time).

Two rules on top:
- Runs spend the person's money. A run started from another app is refused unless a cost limit
  (run_cost_limit) is set, or every AI Bubs would call runs on this computer (the offline demo model,
  Ollama, LM Studio).
- Approvals stay with the person. No tool here answers, lists the details of or skips an approval; a run
  that waits for a yes says so, and the person answers in Bubs Desktop or the web app. An approval nobody
  answers is refused after ten minutes, as in the app.

Standard library only. Speaks MCP 2025-11-25 (older revisions a client asks for are accepted) as
newline-delimited JSON-RPC on stdin/stdout; logs go to stderr."""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

PROTOCOL = "2025-11-25"
SUPPORTED = (PROTOCOL, "2025-06-18", "2025-03-26", "2024-11-05")
ADDRESS_FILE = "app-address.json"           # written by `serve` (bubs_app.server): where the app answers
LOCAL_PROVIDERS = {"mock", "ollama", "lmstudio"}  # cost nothing to call; no cost limit needed
GOING = {"running", "starting"}       # any other status means the run is over (ok, partial, cancelled, ...)
MAX_WAIT = 50          # seconds a get_run call may wait; MCP clients often time out a call at 60 s
MAX_RESULT = 200_000   # characters of a report returned in one call
MAX_GOAL = 20_000      # the app's own limit on a goal


class AppError(Exception):
    """Something the AI app should be told in words (Bubs not running, a refused run, a 4xx from the app)."""


# ------------------------------------------------------------------------------------------- the local app
def _home():
    from .db import home
    return home()


def _read_address(home):
    try:
        with open(os.path.join(home, ADDRESS_FILE), encoding="utf-8") as f:
            d = json.load(f)
        url = d.get("url")
        if isinstance(url, str) and url.startswith(("http://127.0.0.1:", "http://localhost:")):
            return url.rstrip("/")
    except (OSError, ValueError, AttributeError):
        pass
    return None


class App:
    """The Bubs app's local API. Loopback only, never through a proxy (an HTTP_PROXY in the environment
    would otherwise get the token)."""

    def __init__(self, url=None, token=None, home=None, start=None, timeout=15.0):
        self._url, self._token, self.home = url, token, home
        self.start, self.timeout = start, timeout
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # where the app is: the address `serve` wrote, else the configured port
    def candidates(self):
        if self._url:
            return [self._url]
        home = self.home or _home()
        out = []
        a = _read_address(home)
        if a:
            out.append(a)
        try:
            from . import config as cfgmod
            port = int(cfgmod.load().get("port") or 8765)
        except Exception:
            port = 8765
        out.append(f"http://127.0.0.1:{port}")
        return list(dict.fromkeys(out))

    def _healthy(self, url):
        try:
            with self.opener.open(url + "/health", timeout=1.5) as r:
                return json.loads(r.read() or b"{}").get("ok") is True
        except Exception:
            return False

    def url(self):
        for u in self.candidates():
            if self._healthy(u):
                self._url = u
                return u
        if self.start:
            u = self.start()
            if u and self._healthy(u):
                self._url = u
                return u
        raise AppError("Bubs isn't running on this computer. Ask the person to open Bubs Desktop, or to run "
                       "`bubs-app serve` (or `bubs-app service install` to keep it running), then try again.")

    def token(self):
        if self._token is None:
            from . import service as svc
            self._token = svc.api_token()
        return self._token

    def call(self, method, path, body=None, raw=False):
        base = self.url()
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base + "/api" + path, data=data, method=method,
                                     headers={"x-bubs-token": self.token(), "content-type": "application/json"})
        try:
            with self.opener.open(req, timeout=self.timeout) as r:
                payload = r.read()
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read() or b"{}").get("detail") or ""
            except Exception:
                pass
            if e.code == 401:
                raise AppError("Bubs refused the API token. The app may have a new one: ask the person to "
                               "restart the AI app so this server reads it again.") from None
            raise AppError(f"Bubs said: {detail or e.reason} (HTTP {e.code})") from None
        except (urllib.error.URLError, OSError) as e:
            self._url = None
            raise AppError(f"couldn't reach Bubs at {base}: {getattr(e, 'reason', e)}") from None
        if raw:
            return payload.decode("utf-8", "replace")
        return json.loads(payload or b"null")


def start_in_background(wait=10.0):
    """Start `serve` in the background, as `bubs-app open` does, when the web extra is installed.
    Returns its address or None."""
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError:
        return None
    import subprocess
    from . import config as cfgmod
    port = int(cfgmod.load().get("port") or 8765)
    home = _home()
    flags = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x00000008}
    with open(os.path.join(home, "serve.log"), "ab") as log:
        subprocess.Popen([sys.executable, "-m", "bubs_core", "serve", "--port", str(port)], stdout=log,
                         stderr=log, stdin=subprocess.DEVNULL, **flags)
    url = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    end = time.time() + wait
    while time.time() < end:
        try:
            with opener.open(url + "/health", timeout=0.5) as r:
                if json.loads(r.read() or b"{}").get("ok") is True:
                    return url
        except Exception:
            pass
        time.sleep(0.3)
    return None


# ------------------------------------------------------------------------------------------- tools
def _s(desc, **props):
    return {"type": "object", "properties": props, "required": [k for k, v in props.items() if v.pop("_req", False)],
            "additionalProperties": False, "description": desc}


def _str(desc, required=False, **more):
    d = {"type": "string", "description": desc, **more}
    if required:
        d["_req"] = True
    return d


TOOLS = [
    {"name": "bubs_status",
     "title": "Bubs status",
     "description": "Is Bubs running on this computer, which AI it uses, its cost and token limits, the run "
                    "going now and how many approvals wait for the person. Costs nothing.",
     "inputSchema": _s("No arguments."),
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "bubs_suggest_workflows",
     "title": "Suggest Bubs workflows",
     "description": "Bubs workflows that fit a goal, best first (offline word matching, costs nothing).",
     "inputSchema": _s("A goal in words.", goal=_str("what the person wants done", True, maxLength=2000)),
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "bubs_start_run",
     "title": "Start a Bubs team run",
     "description": "Start a Bubs team on a goal. This spends the person's money on their AI service, up to "
                    "the cost limit they set in Bubs; only start a run the person asked for. Bubs runs one "
                    "job at a time. Steps with side effects (writing files, running commands, other "
                    "programs' tools) wait for the PERSON's yes in Bubs Desktop or the web app; you can't "
                    "answer them. Follow the run with bubs_get_run.",
     "inputSchema": _s("The job for the team.",
                       goal=_str("what the team should do, in words", True, maxLength=MAX_GOAL),
                       team=_str("a team id (e.g. startup, engineering); default: Bubs picks"),
                       workflow=_str("a workflow id from bubs_suggest_workflows; default: none"),
                       size=_str("how big a team", enum=["auto", "small", "medium", "large"]),
                       after=_str("the id of an earlier run this one follows up on")),
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
                     "openWorldHint": True}},
    {"name": "bubs_get_run",
     "title": "Follow a Bubs run",
     "description": "A run's status, its tasks, the cost so far, whether it waits for the person's approval, "
                    "and the final answer once it's finished. wait_seconds (up to 50) waits for the run to "
                    "finish or change first.",
     "inputSchema": _s("Which run.", run_id=_str("the run id from bubs_start_run or bubs_list_runs", True),
                       wait_seconds={"type": "integer", "minimum": 0, "maximum": MAX_WAIT,
                                     "description": "wait up to this many seconds for the run to finish"}),
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "bubs_get_result",
     "title": "Read a Bubs run's report",
     "description": "The whole run as Markdown: the final answer, each task's output, checks and cost.",
     "inputSchema": _s("Which run.", run_id=_str("the run id", True),
                       brief={"type": "boolean", "description": "only the final answer and a summary"}),
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "bubs_list_runs",
     "title": "List Bubs runs",
     "description": "The latest runs, newest first: id, goal, status and when.",
     "inputSchema": _s("How many.", limit={"type": "integer", "minimum": 1, "maximum": 50,
                                           "description": "how many runs (default 10)"}),
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "bubs_cancel_run",
     "title": "Stop a Bubs run",
     "description": "Stop a run that's going: nothing new starts; a step already under way may finish.",
     "inputSchema": _s("Which run.", run_id=_str("the run id", True)),
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
                     "openWorldHint": False}},
]
for _t in TOOLS:   # drop the private marker used to build the required lists
    for _p in _t["inputSchema"]["properties"].values():
        _p.pop("_req", None)

APPROVAL_NOTE = ("waiting for the person's yes in Bubs Desktop or the Bubs web app. You can't answer it: tell the "
                 "person what it waits for. If nobody answers within ten minutes, Bubs refuses it.")


def _rid(args):
    rid = args.get("run_id")
    if not isinstance(rid, str) or not rid or len(rid) > 64 or not all(c.isalnum() or c in "-_" for c in rid):
        raise AppError("run_id must be a run id such as the one bubs_start_run returned")
    return rid


def _money(usage):
    c = (usage or {}).get("cost") or {}
    total = (c.get("actual_usd") or 0) + (c.get("estimated_usd") or 0)
    out = {"usd": round(total, 4), "estimated_part_usd": c.get("estimated_usd") or 0}
    if c.get("unpriced_models"):
        out["unpriced_models"] = c["unpriced_models"]
    return out


def spend_check(settings):
    """None if another app may start a run, else why not. Every AI a run can call must be local, or a cost
    limit must be set."""
    if float(settings.get("run_cost_limit") or 0) > 0:
        return None
    ais = {settings.get("provider") or "mock"}
    ais |= {f.get("provider") for f in settings.get("fallbacks") or [] if isinstance(f, dict)}
    from .config import split_on
    if split_on(settings):
        for k in ("team_ai", "role_ai"):
            ais |= {e.get("provider") for e in (settings.get(k) or {}).values() if isinstance(e, dict)}
    paid = sorted(p for p in ais if p not in LOCAL_PROVIDERS)
    if not paid:
        return None
    return (f"Bubs has no cost limit, and it would call {', '.join(paid)}, which bills the person. A run "
            "started from another app needs one. Ask the person to set a cost limit per run (in dollars) in Bubs "
            "Desktop's or the web app's Settings, then try again. Don't set it for them.")


class Tools:
    def __init__(self, app):
        self.app = app

    def bubs_status(self, args):
        s = self.app.call("GET", "/settings")
        running = self.app.call("GET", "/runs")
        going = next((r["id"] for r in running if r.get("status") in ("running", "starting")), None)
        pending = self.app.call("GET", "/approvals")
        why = spend_check(s)
        return {"bubs": "running", "address": self.app.url(), "provider": s.get("provider"), "model": s.get("model"),
                "run_cost_limit_usd": s.get("run_cost_limit") or None, "run_token_limit": s.get("run_token_limit") or None,
                "run_going": going, "approvals_waiting": len(pending),
                "can_start_runs": why is None, **({"why_not": why} if why else {}),
                "note": "Approvals are answered by the person in Bubs, never through this server."}

    def bubs_suggest_workflows(self, args):
        goal = args.get("goal")
        if not isinstance(goal, str) or not goal.strip():
            raise AppError("goal must be text")
        return self.app.call("GET", "/suggest?" + urllib.parse.urlencode({"goal": goal[:2000]}))

    def bubs_start_run(self, args):
        goal = args.get("goal")
        if not isinstance(goal, str) or not goal.strip():
            raise AppError("say what the team should do: goal is empty")
        if len(goal) > MAX_GOAL:
            raise AppError(f"goal is over {MAX_GOAL:,} characters")
        why = spend_check(self.app.call("GET", "/settings"))
        if why:
            raise AppError(why)
        body = {"goal": goal}
        for k in ("team", "workflow", "size", "after"):
            v = args.get(k)
            if v is not None:
                if not isinstance(v, str) or len(v) > 200:
                    raise AppError(f"{k} must be short text")
                body[k] = v
        if body.get("after"):
            _rid({"run_id": body["after"]})
        rid = self.app.call("POST", "/runs", body)["id"]
        return {"run_id": rid, "status": "starting",
                "next": "Follow it with bubs_get_run (wait_seconds up to 50). Steps with side effects wait for "
                        "the person's yes in Bubs Desktop or the web app."}

    def bubs_get_run(self, args):
        rid = _rid(args)
        wait = args.get("wait_seconds") or 0
        if not isinstance(wait, int) or isinstance(wait, bool) or not 0 <= wait <= MAX_WAIT:
            raise AppError(f"wait_seconds must be a whole number from 0 to {MAX_WAIT}")
        end = time.monotonic() + wait
        while True:
            r = self.app.call("GET", f"/runs/{rid}")
            pending = self.app.call("GET", "/approvals") if r.get("status") in GOING else []
            if r.get("status") not in GOING or pending or time.monotonic() >= end:
                break
            time.sleep(min(2.0, max(0.1, end - time.monotonic())))
        out = {"run_id": rid, "status": r.get("status"), "goal": r.get("goal"),
               "started_at": r.get("started_at"), "ended_at": r.get("ended_at"),
               "cost": _money(r.get("usage")),
               "tasks": [{"id": t.get("task_id"), "role": t.get("role"), "status": t.get("status"),
                          **({"reason": t["reason"]} if t.get("reason") else {})} for t in r.get("tasks") or []]}
        if r.get("error"):
            out["error"] = r["error"]
        if pending:
            out["approvals_waiting"] = [{"what": p.get("summary"), "kind": p.get("kind")} for p in pending]
            out["approval_note"] = APPROVAL_NOTE
        if r.get("status") not in GOING:
            final = r.get("final_output") or ""
            out["final_status"] = r.get("final_status")
            out["final_answer"] = final[:8000] + ("\n\n[cut: read it all with bubs_get_result]" if len(final) > 8000 else "")
        elif not pending:
            out["next"] = "Still going: call bubs_get_run again with wait_seconds."
        return out

    def bubs_get_result(self, args):
        rid = _rid(args)
        q = "?brief=true" if args.get("brief") is True else ""
        text = self.app.call("GET", f"/runs/{rid}/report.md{q}", raw=True)
        if len(text) > MAX_RESULT:
            text = text[:MAX_RESULT] + f"\n\n[cut at {MAX_RESULT:,} characters; the whole report is in Bubs]"
        return text

    def bubs_list_runs(self, args):
        n = args.get("limit") or 10
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 50:
            raise AppError("limit must be 1 to 50")
        return {"runs": [{"run_id": r.get("id"), "goal": (r.get("goal") or "")[:300], "status": r.get("status"),
                 "started_at": r.get("started_at"), "follows": r.get("after")}
                         for r in self.app.call("GET", "/runs")[:n]]}

    def bubs_cancel_run(self, args):
        return self.app.call("POST", f"/runs/{_rid(args)}/cancel", {})


# ------------------------------------------------------------------------------------------- JSON-RPC
class Server:
    def __init__(self, app=None, out=None, log=None):
        self.tools = Tools(app or App(start=start_in_background))
        self.out = out or sys.stdout
        self.log = log or sys.stderr
        self.names = {t["name"] for t in TOOLS}

    def send(self, msg):
        self.out.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.out.flush()

    def handle(self, msg):
        """One message in; the reply (or None for a notification or a reply to us)."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a JSON-RPC 2.0 request"}}
        method, mid = msg.get("method"), msg.get("id")
        if method is None:          # a reply to something we never send
            return None
        if mid is None:             # notifications: initialized, cancelled, ...
            return None
        params = msg.get("params") or {}
        try:
            result = self.dispatch(method, params)
        except _RpcError as e:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": e.code, "message": str(e)}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def dispatch(self, method, params):
        if method == "initialize":
            asked = params.get("protocolVersion")
            return {"protocolVersion": asked if asked in SUPPORTED else PROTOCOL,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "bubs", "title": "Bubs", "version": __version__},
                    "instructions": "Bubs runs a team of AI roles on the person's own computer with their own AI "
                                    "keys. Start a run only when the person asks; it spends their money up to "
                                    "the cost limit they set. Side effects wait for the person's yes in Bubs, "
                                    "which you can't give."}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            if name not in self.names:
                raise _RpcError(-32602, f"unknown tool: {name}")
            if not isinstance(args, dict):
                raise _RpcError(-32602, "arguments must be an object")
            try:
                value = getattr(self.tools, name)(args)
            except AppError as e:
                return {"content": [{"type": "text", "text": str(e)}], "isError": True}
            except Exception as e:     # never let one call end the server
                print(f"bubs mcp-server: {name} failed: {type(e).__name__}: {e}", file=self.log, flush=True)
                return {"content": [{"type": "text", "text": f"Bubs hit an error: {type(e).__name__}"}], "isError": True}
            if isinstance(value, str):
                return {"content": [{"type": "text", "text": value}]}
            res = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, indent=1)}]}
            if isinstance(value, dict):
                res["structuredContent"] = value
            return res
        raise _RpcError(-32601, f"method not found: {method}")

    def serve(self, inp=None):
        inp = inp or sys.stdin
        print(f"Bubs {__version__} MCP server ready (stdio)", file=self.log, flush=True)
        for line in inp:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                self.send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
                continue
            if isinstance(msg, list):     # a batch (2025-03-26 only); answered as a batch
                replies = [r for r in (self.handle(m) for m in msg) if r]
                if replies:
                    self.send(replies)
                continue
            reply = self.handle(msg)
            if reply:
                self.send(reply)
        return 0


class _RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def client_config(python=None):
    """The entry an AI app's MCP settings need (Claude Desktop's claude_desktop_config.json, Cursor's
    mcp.json and others use this shape)."""
    entry = {"command": python or sys.executable, "args": ["-m", "bubs_core", "mcp-server"]}
    env = {k: os.environ[k] for k in ("PYTHONPATH", "BUBS_HOME") if os.environ.get(k)}
    if env:      # e.g. Bubs Desktop's built-in engine, which finds its packages through PYTHONPATH
        entry["env"] = env
    return {"mcpServers": {"bubs": entry}}


def main():
    # stdout is the protocol channel: make sure it's UTF-8 and line-buffered whatever the platform says.
    try:
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        sys.stdin.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        return Server().serve()
    except KeyboardInterrupt:
        return 0
