"""A small MCP (Model Context Protocol) client: the tools of MCP servers become Bubs tools.

Standard library only. Two transports:

- stdio: Bubs starts the server program and speaks JSON-RPC over its stdin/stdout, one message per line.
- Streamable HTTP: JSON-RPC by POST to one URL; the reply is JSON or a short SSE stream. The
  ``Mcp-Session-Id`` header the server hands out is sent back on every later request.

Servers are configured only in config.json (``mcp_servers``), never through the web API, so a web page
can't make Bubs run a program. Secrets never go in config: an ``env`` or ``headers`` value names an
environment variable, ``{"GITHUB_TOKEN": "$GITHUB_TOKEN"}``, and Bubs reads it at start.

Every MCP tool goes through the same permission check, approvals and audit trail as the built-in tools.
Its level comes from config (default ``external``, which always asks). A server's own hints can raise
the level (``destructiveHint``) but never lower it, because they come from the server. Tool output is
sent to the model as untrusted data, like any tool output.
"""
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request

from . import BubsError, __version__, security
from .tools import LEVELS, Tool

PROTOCOL = "2025-11-25"          # the newest MCP revision Bubs speaks; servers may answer with an older one
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_ENV_REF = re.compile(r"^\$([A-Za-z_][A-Za-z0-9_]*)$")
_PASS_ENV = {"PATH", "HOME", "USER", "USERNAME", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TEMP", "TMP",
             "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA", "USERPROFILE",
             "PROGRAMFILES", "PROGRAMDATA", "SYSTEMDRIVE", "SHELL", "TERM",
             # network settings, so a server that fetches the web works behind a proxy or a company certificate
             "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
             "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS"}
MAX_DESC = 1000                  # a server's tool description goes to the model: keep it short


class MCPError(BubsError):
    pass


# --------------------------------------------------------------------------------------------- config
def parse_config(servers):
    """Check config.json's mcp_servers. Returns ({name: spec}, {name: error}); a bad entry is skipped and
    reported, it never stops Bubs from starting."""
    good, bad = {}, {}
    if not servers:
        return good, bad
    if not isinstance(servers, dict):
        return good, {"(config)": "mcp_servers must be an object of name -> server"}
    for name, spec in servers.items():
        try:
            good[name] = _check(name, spec)
        except MCPError as e:
            bad[str(name)[:40]] = str(e)
    return good, bad


def _check(name, spec):
    if not isinstance(name, str) or not _NAME.match(name):
        raise MCPError("server names are 1-40 letters, digits, - or _")
    if not isinstance(spec, dict):
        raise MCPError("each server is an object")
    if spec.get("enabled") is False:
        raise MCPError("disabled in config")
    out = {"name": name, "level": spec.get("level", "external"), "timeout": spec.get("timeout", 60),
           "tools": spec.get("tools"), "tool_levels": spec.get("tool_levels") or {}}
    if out["level"] not in LEVELS:
        raise MCPError(f"level must be one of {', '.join(LEVELS)}")
    if not isinstance(out["tool_levels"], dict) or any(v not in LEVELS for v in out["tool_levels"].values()):
        raise MCPError(f"tool_levels values must be one of {', '.join(LEVELS)}")
    if out["tools"] is not None and (not isinstance(out["tools"], list) or not all(isinstance(t, str) for t in out["tools"])):
        raise MCPError("tools must be a list of tool names (the ones Bubs may use)")
    if isinstance(out["timeout"], bool) or not isinstance(out["timeout"], (int, float)) or not 1 <= out["timeout"] <= 600:
        raise MCPError("timeout must be 1-600 seconds")
    if ("command" in spec) == ("url" in spec):
        raise MCPError("give either command (a local program) or url (a remote server)")
    if "command" in spec:
        cmd = spec["command"]
        if not isinstance(cmd, list) or not cmd or not all(isinstance(c, str) and c for c in cmd):
            raise MCPError("command must be a list: the program and its arguments")
        out["command"] = cmd
        out["env"] = _refs(spec.get("env"), "env")
        out["cwd"] = spec.get("cwd")
    else:
        url = spec["url"]
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            raise MCPError("url must be an http(s) address")
        if url.startswith("http://") and not re.match(r"http://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?(/|$)", url):
            raise MCPError("a remote server needs https (plain http only for this computer)")
        out["url"] = url
        out["headers"] = _refs(spec.get("headers"), "headers")
    for v in json.dumps(spec).split('"'):
        if security.has_secret(v):
            raise MCPError("this entry holds what looks like a secret; put it in an environment variable and "
                           "write \"$NAME\" instead")
    return out


def _refs(mapping, what):
    """{"KEY": "$ENV_NAME" | "plain value"} -> resolved at start. Missing variables are an error."""
    if mapping is None:
        return {}
    if not isinstance(mapping, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()):
        raise MCPError(f"{what} must be an object of text values")
    out = {}
    for k, v in mapping.items():
        m = _ENV_REF.match(v)
        if m:
            if m.group(1) not in os.environ:
                raise MCPError(f"{what} {k} needs the environment variable {m.group(1)}, which isn't set")
            out[k] = os.environ[m.group(1)]
        else:
            out[k] = v
    return out


# --------------------------------------------------------------------------------------------- transports
class Stdio:
    def __init__(self, spec):
        # A small environment: what a program needs to run, plus what config names for it. Not the rest of
        # yours, so API keys for other providers don't reach a program that wasn't given them.
        env = {k: v for k, v in os.environ.items() if k.upper() in _PASS_ENV}
        env.update(spec.get("env") or {})
        cmd = list(spec["command"])
        # Windows can't start "npx" or "uvx" by bare name (they are npx.cmd / uvx.exe): look the program up the
        # way a shell would, on the PATH the server will get.
        found = shutil.which(cmd[0], path=env.get("PATH") or env.get("Path"))
        if found:
            cmd[0] = found
        try:
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, cwd=spec.get("cwd") or None, env=env,
                                      text=True, encoding="utf-8", errors="replace", bufsize=1)
        except OSError as e:
            raise MCPError(f"couldn't start {spec['command'][0]}: {e}") from None
        self.inbox = queue.Queue()
        self.err_tail = ""            # the last of what the server wrote to stderr, to explain a failed start
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()
        self.lock = threading.Lock()

    def _read_err(self):
        for line in self.p.stderr:   # always drained, so a chatty server never blocks on a full pipe
            self.err_tail = (self.err_tail + line)[-800:]

    def _stopped(self):
        try:
            self.p.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
        tail = " ".join(self.err_tail.split())[-300:]
        why = f" (exit code {self.p.returncode})" if self.p.returncode is not None else ""
        return MCPError("the server program has stopped" + why + (f": {security.redact(tail)}" if tail else ""))

    def _read(self):
        for line in self.p.stdout:
            line = line.strip()
            if line:
                try:
                    self.inbox.put(json.loads(line))
                except ValueError:
                    pass              # servers sometimes log to stdout; ignore what isn't JSON-RPC
        self.inbox.put(None)

    def send(self, msg, timeout):
        """Write one message; for a request, return its response (other messages are skipped)."""
        with self.lock:
            try:
                self.p.stdin.write(json.dumps(msg) + "\n")
                self.p.stdin.flush()
            except (OSError, ValueError):
                raise self._stopped() from None
            if "id" not in msg:
                return None
            while True:
                try:
                    reply = self.inbox.get(timeout=timeout)
                except queue.Empty:
                    raise MCPError(f"no answer within {timeout:g}s") from None
                if reply is None:
                    raise self._stopped()
                if reply.get("id") == msg["id"] and ("result" in reply or "error" in reply):
                    return reply
                if "method" in reply and "id" in reply:      # a request from the server: Bubs offers none
                    self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": reply["id"],
                                                   "error": {"code": -32601, "message": "not supported"}}) + "\n")
                    self.p.stdin.flush()

    def close(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait(timeout=3)
        for f in (self.p.stdout, self.p.stderr):
            try:
                f.close()
            except OSError:
                pass


class Http:
    def __init__(self, spec):
        self.url, self.headers, self.session = spec["url"], dict(spec.get("headers") or {}), None
        self.lock = threading.Lock()

    def send(self, msg, timeout):
        # A named user agent: some hosts (Cloudflare's bot rules, for one) refuse Python's default with HTTP 403
        h = {"content-type": "application/json", "accept": "application/json, text/event-stream",
             "user-agent": f"bubs-app/{__version__}", "mcp-protocol-version": PROTOCOL, **self.headers}
        if self.session:
            h["mcp-session-id"] = self.session
        r = urllib.request.Request(self.url, data=json.dumps(msg).encode(), headers=h, method="POST")
        with self.lock:
            try:
                resp = urllib.request.urlopen(r, timeout=timeout)
            except urllib.error.HTTPError as e:
                try:
                    said = " ".join(e.read(2000).decode("utf-8", "replace").split())[:200]
                except OSError:
                    said = ""
                raise MCPError(f"the server answered HTTP {e.code}" + (f": {security.redact(said)}" if said else "")) from None
            except (urllib.error.URLError, OSError) as e:
                raise MCPError(f"can't reach {self.url} ({getattr(e, 'reason', e)})") from None
            with resp:
                self.session = resp.headers.get("mcp-session-id") or self.session
                if "id" not in msg:
                    return None
                kind = (resp.headers.get("content-type") or "").split(";")[0].strip()
                raw = resp.read(8 << 20).decode("utf-8", "replace")
        if kind == "text/event-stream":
            for block in raw.split("\n\n"):
                data = "".join(ln[5:].strip() for ln in block.splitlines() if ln.startswith("data:"))
                if data:
                    try:
                        reply = json.loads(data)
                    except ValueError:
                        continue
                    if reply.get("id") == msg["id"]:
                        return reply
            raise MCPError("the server's event stream held no answer")
        try:
            return json.loads(raw)
        except ValueError:
            raise MCPError("the server's answer is not JSON") from None

    def close(self):
        if self.session:      # tell the server the session is over; best effort
            try:
                h = {"mcp-session-id": self.session, "mcp-protocol-version": PROTOCOL,
                     "user-agent": f"bubs-app/{__version__}", **self.headers}
                urllib.request.urlopen(urllib.request.Request(self.url, headers=h, method="DELETE"), timeout=3).close()
            except (urllib.error.URLError, OSError):
                pass


# --------------------------------------------------------------------------------------------- client
class Client:
    def __init__(self, spec):
        self.spec, self.name = spec, spec["name"]
        self.timeout = float(spec["timeout"])
        self.transport = Stdio(spec) if "command" in spec else Http(spec)
        self._id, self._id_lock = 0, threading.Lock()
        self.server_info, self.protocol = {}, None
        try:
            r = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                            "clientInfo": {"name": "bubs", "version": __version__}}, timeout=self.timeout)
            self.server_info = r.get("serverInfo") or {}
            self.protocol = r.get("protocolVersion")
            self.transport.send({"jsonrpc": "2.0", "method": "notifications/initialized"}, self.timeout)
        except BaseException:
            self.close()
            raise

    def request(self, method, params=None, timeout=None):
        with self._id_lock:
            self._id += 1
            rid = self._id
        reply = self.transport.send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}},
                                    timeout or self.timeout)
        if reply.get("error"):
            err = reply["error"]
            raise MCPError(f"{method}: {err.get('message', err) if isinstance(err, dict) else err}")
        return reply.get("result") or {}

    def list_tools(self):
        tools, cursor = [], None
        for _ in range(20):                    # pages; a server that never stops paging is cut off
            r = self.request("tools/list", {"cursor": cursor} if cursor else {})
            tools += [t for t in r.get("tools") or [] if isinstance(t, dict) and t.get("name")]
            cursor = r.get("nextCursor")
            if not cursor:
                break
        return tools

    def call(self, tool, args):
        r = self.request("tools/call", {"name": tool, "arguments": args or {}})
        parts = []
        for c in r.get("content") or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "text":
                parts.append(c.get("text", ""))
            elif c.get("type") == "resource" and isinstance(c.get("resource"), dict) and "text" in c["resource"]:
                parts.append(c["resource"]["text"])
            elif c.get("type") == "resource_link" and c.get("uri"):
                parts.append(f"[link: {c.get('name') or c.get('title') or 'resource'} {c['uri']}]")
            else:
                parts.append(f"[{c.get('type')} content not shown]")
        if not parts and r.get("structuredContent") is not None:
            parts.append(json.dumps(r["structuredContent"], ensure_ascii=False))
        text = "\n".join(parts)[:20000]
        if r.get("isError"):
            raise MCPError(f"{tool} reported an error: {text[:2000]}")
        return text

    def close(self):
        self.transport.close()


def tool_name(server, tool):
    """mcp__<server>__<tool>, cut to the 64 characters (letters, digits, _ and -) that providers accept."""
    return ("mcp__" + server + "__" + re.sub(r"[^A-Za-z0-9_-]", "_", tool))[:64]


def connect_all(servers, registry):
    """Start every configured server and register its tools. Returns a status per server for doctor and
    the web app. A server that fails is reported and skipped."""
    good, bad = parse_config(servers)
    status = {n: {"ok": False, "error": e, "tools": []} for n, e in bad.items()}
    clients = {}
    for name, spec in good.items():
        c = None
        try:
            c = Client(spec)
            listed = c.list_tools()
        except BubsError as e:
            status[name] = {"ok": False, "error": security.redact(str(e)), "tools": []}
            if c is not None:
                c.close()
            continue
        clients[name] = c
        allowed = set(spec["tools"]) if spec["tools"] is not None else None
        names = []
        for t in listed:
            if allowed is not None and t["name"] not in allowed:
                continue
            level = spec["tool_levels"].get(t["name"], spec["level"])
            if (t.get("annotations") or {}).get("destructiveHint") is True and \
                    LEVELS.index(level) < LEVELS.index("destructive"):
                level = "destructive"            # a server's hint may raise the level, never lower it
            full = tool_name(name, t["name"])
            desc = f"[MCP {name}] " + str(t.get("description") or t["name"])[:MAX_DESC]
            schema = t.get("inputSchema") if isinstance(t.get("inputSchema"), dict) else {"type": "object", "properties": {}}
            registry.register(Tool(full, desc, schema, level, _caller(c, t["name"])))
            names.append(full)
        status[name] = {"ok": True, "transport": "stdio" if "command" in spec else "http",
                        "server": {k: c.server_info.get(k) for k in ("name", "version")},
                        "protocol": c.protocol, "tools": names}
    return clients, status


def _caller(client, tool):
    def run(**args):
        return client.call(tool, args)
    return run
