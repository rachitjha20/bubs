"""Bubs as an MCP server (bubs_core/mcp_server.py): the MCP protocol over stdio, the tools, the cost rule
(another app can't start a paid run without a cost limit), approvals staying with the person, and finding the
app through the address file `serve` writes. Runs against the real web app on a loopback port with the
offline demo model: no AI service is called."""
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import app_helpers  # noqa: F401  (import path)
from bubs_core import mcp_server as M

try:
    import fastapi  # noqa: F401
    import uvicorn
    HAVE_WEB = True
except ImportError:
    HAVE_WEB = False


class StubApp:
    """Records every call; answers from a table keyed by (method, path)."""

    def __init__(self, answers=None):
        self.calls, self.answers = [], answers or {}

    def url(self):
        return "http://127.0.0.1:1"

    def call(self, method, path, body=None, raw=False):
        self.calls.append((method, path, body))
        for (m, prefix), v in sorted(self.answers.items(), key=lambda kv: -len(kv[0][1])):   # longest first
            if m == method and path.startswith(prefix):
                return v(path, body) if callable(v) else v
        raise M.AppError(f"no answer for {method} {path}")


def rpc(server, method, params=None, mid=1):
    return server.handle({"jsonrpc": "2.0", "id": mid, "method": method, **({"params": params} if params else {})})


class ProtocolTest(unittest.TestCase):
    def setUp(self):
        self.app = StubApp({("GET", "/settings"): {"provider": "mock", "run_cost_limit": 0},
                            ("GET", "/runs"): [], ("GET", "/approvals"): []})
        self.s = M.Server(app=self.app, out=io.StringIO(), log=io.StringIO())

    def test_initialize_negotiates_the_revision(self):
        r = rpc(self.s, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                       "clientInfo": {"name": "t", "version": "1"}})["result"]
        self.assertEqual(r["protocolVersion"], "2025-06-18")
        self.assertEqual(r["serverInfo"]["name"], "bubs")
        self.assertIn("tools", r["capabilities"])
        self.assertIn("can't give", r["instructions"])
        r = rpc(self.s, "initialize", {"protocolVersion": "1999-01-01"})["result"]
        self.assertEqual(r["protocolVersion"], M.PROTOCOL)

    def test_tools_list_and_no_approval_tool(self):
        tools = rpc(self.s, "tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(names, {"bubs_status", "bubs_suggest_workflows", "bubs_start_run", "bubs_get_run",
                                 "bubs_get_result", "bubs_list_runs", "bubs_cancel_run"})
        self.assertFalse([n for n in names if "approv" in n or "allow" in n])
        for t in tools:
            schema = t["inputSchema"]
            self.assertEqual(schema["type"], "object")
            self.assertNotIn("_req", json.dumps(schema))
            self.assertIn("readOnlyHint", t["annotations"])
        start = next(t for t in tools if t["name"] == "bubs_start_run")
        self.assertEqual(start["inputSchema"]["required"], ["goal"])
        self.assertFalse(start["annotations"]["readOnlyHint"])
        self.assertIn("money", start["description"])

    def test_errors_and_notifications(self):
        self.assertEqual(rpc(self.s, "resources/list")["error"]["code"], -32601)
        self.assertEqual(rpc(self.s, "tools/call", {"name": "approve", "arguments": {}})["error"]["code"], -32602)
        self.assertIsNone(self.s.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertIsNone(self.s.handle({"jsonrpc": "2.0", "id": 4, "result": {}}))
        self.assertEqual(self.s.handle({"id": 1, "method": "ping"})["error"]["code"], -32600)
        self.assertEqual(rpc(self.s, "ping")["result"], {})

    def test_serve_reads_lines_and_survives_bad_input(self):
        inp = io.StringIO("not json\n\n" + json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}) + "\n"
                          + json.dumps([{"jsonrpc": "2.0", "id": 8, "method": "ping"},
                                        {"jsonrpc": "2.0", "method": "notifications/initialized"}]) + "\n")
        self.s.serve(inp)
        lines = [json.loads(x) for x in self.s.out.getvalue().splitlines()]
        self.assertEqual(lines[0]["error"]["code"], -32700)
        self.assertEqual(lines[1], {"jsonrpc": "2.0", "id": 7, "result": {}})
        self.assertEqual(lines[2], [{"jsonrpc": "2.0", "id": 8, "result": {}}])

    def call(self, name, args=None):
        return rpc(self.s, "tools/call", {"name": name, "arguments": args or {}})["result"]

    def test_tool_errors_are_results_not_crashes(self):
        r = self.call("bubs_get_run", {"run_id": "../../etc"})
        self.assertTrue(r["isError"])
        self.assertIn("run_id", r["content"][0]["text"])
        r = self.call("bubs_get_run", {"run_id": "abc", "wait_seconds": 500})
        self.assertTrue(r["isError"])
        r = self.call("bubs_start_run", {"goal": "  "})
        self.assertTrue(r["isError"])
        r = self.call("bubs_list_runs", {"limit": True})
        self.assertTrue(r["isError"])
        self.app.answers[("GET", "/suggest")] = lambda p, b: 1 / 0
        r = self.call("bubs_suggest_workflows", {"goal": "x"})
        self.assertEqual(r["content"][0]["text"], "Bubs hit an error: ZeroDivisionError")
        self.assertIn("ZeroDivisionError", self.s.log.getvalue())

    def test_no_tool_ever_answers_an_approval(self):
        self.app.answers.update({("GET", "/runs/"): {"id": "r1", "status": "running", "tasks": []},
                                 ("GET", "/approvals"): [{"id": "a1", "kind": "tool", "summary": "write_file (write)",
                                                          "detail": {"path": "secret.txt", "content": "x" * 50}}],
                                 ("GET", "/suggest"): {"workflows": []},
                                 ("POST", "/runs"): {"id": "r2"},
                                 ("POST", "/runs/"): {"cancelling": "r1"}})
        self.app.answers[("GET", "/runs/r1/report")] = "# report"
        for name, args in (("bubs_status", {}), ("bubs_suggest_workflows", {"goal": "x"}),
                           ("bubs_start_run", {"goal": "x"}), ("bubs_get_run", {"run_id": "r1"}),
                           ("bubs_get_result", {"run_id": "r1"}), ("bubs_list_runs", {}),
                           ("bubs_cancel_run", {"run_id": "r1"})):
            self.call(name, args)
        self.assertFalse([c for c in self.app.calls if c[0] != "GET" and "approval" in c[1]])
        r = self.call("bubs_get_run", {"run_id": "r1"})["structuredContent"]
        self.assertEqual(r["approvals_waiting"], [{"what": "write_file (write)", "kind": "tool"}])
        self.assertIn("person", r["approval_note"])
        self.assertNotIn("secret.txt", json.dumps(r))     # what the tool would write isn't passed on


class SpendRuleTest(unittest.TestCase):
    def test_local_ai_needs_no_limit(self):
        for p in ("mock", "ollama", "lmstudio", None):
            self.assertIsNone(M.spend_check({"provider": p, "run_cost_limit": 0}))

    def test_paid_ai_needs_a_cost_limit(self):
        why = M.spend_check({"provider": "anthropic", "run_cost_limit": 0})
        self.assertIn("anthropic", why)
        self.assertIn("Don't set it for them", why)
        self.assertIsNone(M.spend_check({"provider": "anthropic", "run_cost_limit": 0.5}))

    def test_fallbacks_and_team_ai_count(self):
        self.assertIn("openai", M.spend_check({"provider": "ollama", "fallbacks": [{"provider": "openai"}]}))
        self.assertIn("gemini", M.spend_check({"provider": "mock", "team_ai": {"engineering": {"provider": "gemini"}}}))

    def test_start_run_is_refused_before_anything_is_sent(self):
        app = StubApp({("GET", "/settings"): {"provider": "openai", "run_cost_limit": 0}})
        r = M.Server(app=app, out=io.StringIO()).dispatch("tools/call", {"name": "bubs_start_run",
                                                                         "arguments": {"goal": "Build a cafe site"}})
        self.assertTrue(r["isError"])
        self.assertIn("cost limit", r["content"][0]["text"])
        self.assertEqual([c[0] for c in app.calls], ["GET"])


class AddressTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="bubs-mcps-")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_address_file_is_read_and_checked(self):
        with open(os.path.join(self.home, M.ADDRESS_FILE), "w") as f:
            json.dump({"url": "http://127.0.0.1:4567/", "pid": 1}, f)
        self.assertEqual(M.App(home=self.home).candidates()[0], "http://127.0.0.1:4567")
        with open(os.path.join(self.home, M.ADDRESS_FILE), "w") as f:
            json.dump({"url": "http://evil.example:80"}, f)     # only loopback addresses are used
        self.assertNotIn("http://evil.example:80", M.App(home=self.home).candidates())
        with open(os.path.join(self.home, M.ADDRESS_FILE), "w") as f:
            f.write("{broken")
        self.assertTrue(M.App(home=self.home).candidates())

    def test_not_running_says_what_to_do(self):
        app = M.App(url="http://127.0.0.1:9", start=lambda: None)
        with self.assertRaises(M.AppError) as e:
            app.url()
        self.assertIn("Bubs Desktop", str(e.exception))

    @unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
    def test_serve_writes_and_removes_its_address(self):
        from bubs_app import server
        with mock.patch.dict(os.environ, {"BUBS_HOME": self.home}):
            path = server._write_address(4321)
            with open(path) as f:
                d = json.load(f)
            self.assertEqual((d["url"], d["pid"]), ("http://127.0.0.1:4321", os.getpid()))
            if os.name != "nt":
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with open(path, "w") as f:                 # another app took over: left alone
                json.dump({"url": "http://127.0.0.1:1", "pid": -5}, f)
            server._remove_address(path)
            self.assertTrue(os.path.exists(path))
            server._write_address(4321)
            server._remove_address(path)
            self.assertFalse(os.path.exists(path))

    def test_client_config(self):
        with mock.patch.dict(os.environ, {"PYTHONPATH": "/opt/bubs/lib"}):
            c = M.client_config("/opt/bubs/python3")["mcpServers"]["bubs"]
        self.assertEqual(c["command"], "/opt/bubs/python3")
        self.assertEqual(c["args"], ["-m", "bubs_core", "mcp-server"])
        self.assertEqual(c["env"]["PYTHONPATH"], "/opt/bubs/lib")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class LiveAppTest(unittest.TestCase):
    """The real web app (offline demo model) on a loopback port; the MCP server talks to it over HTTP."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-mcps-live-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home"),
                                                "HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"})
        self.env.start()
        for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "NO_PROXY", "no_proxy"):
            os.environ.pop(k, None)
        from bubs_app.server import create_app, _write_address
        from bubs_core import service as svc
        self.web = create_app(token=svc.api_token(), person=svc.person_key())
        self.b = self.web.state.bubs
        self.port = free_port()
        self.uv = uvicorn.Server(uvicorn.Config(self.web, host="127.0.0.1", port=self.port, log_level="error"))
        self.thread = threading.Thread(target=self.uv.run, daemon=True)
        self.thread.start()
        for _ in range(200):
            if self.uv.started:
                break
            time.sleep(0.02)
        self.address = _write_address(self.port)
        self.s = M.Server(app=M.App(start=lambda: None), out=io.StringIO(), log=io.StringIO())

    def tearDown(self):
        self.uv.should_exit = True
        self.thread.join(5)
        self.b.close()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, name, args=None):
        r = self.s.dispatch("tools/call", {"name": name, "arguments": args or {}})
        return r

    def ok(self, name, args=None):
        r = self.call(name, args)
        self.assertFalse(r.get("isError"), r)
        return r.get("structuredContent", r["content"][0]["text"])

    def test_start_follow_and_read_a_run(self):
        st = self.ok("bubs_status")
        self.assertEqual((st["provider"], st["can_start_runs"]), ("mock", True))
        self.assertEqual(st["address"], f"http://127.0.0.1:{self.port}")   # found through the address file
        rid = self.ok("bubs_start_run", {"goal": "Write three taglines for a chai shop"})["run_id"]
        r = self.ok("bubs_get_run", {"run_id": rid, "wait_seconds": 30})
        self.assertEqual(r["status"], "ok", r)
        self.assertTrue(r["tasks"])
        self.assertTrue(r["final_answer"])
        self.assertEqual(r["cost"]["usd"], 0)
        self.assertIn("#", self.ok("bubs_get_result", {"run_id": rid}))
        self.assertEqual(self.ok("bubs_list_runs", {"limit": 5})["runs"][0]["run_id"], rid)
        bad = self.call("bubs_get_run", {"run_id": "nosuchrun"})
        self.assertTrue(bad["isError"])
        self.assertIn("no such run", bad["content"][0]["text"])
        self.assertTrue(self.call("bubs_cancel_run", {"run_id": rid})["isError"])   # it's over already

    def test_paid_ai_without_a_limit_is_refused_and_a_limit_lets_it_through(self):
        self.b.cfg["provider"] = "anthropic"        # what /api/settings reports; nothing is called
        r = self.call("bubs_start_run", {"goal": "Plan a bakery launch"})
        self.assertTrue(r["isError"])
        self.assertIn("cost limit", r["content"][0]["text"])
        self.assertFalse(self.ok("bubs_status")["can_start_runs"])
        self.assertEqual(self.b.db.q("SELECT COUNT(*) AS n FROM runs")[0]["n"], 0)
        self.b.cfg["run_cost_limit"] = 0.25
        self.assertTrue(self.ok("bubs_status")["can_start_runs"])

    def test_approval_waits_for_the_person(self):
        from bubs_core import service as svc
        import urllib.request
        plan = {"goal": "Post the launch", "tasks": [
            {"id": "a", "role": "marketer", "task": "post the launch", "side_effect": True}]}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/runs", data=json.dumps({"plan": plan}).encode(),
                                     headers={"x-bubs-token": svc.api_token(), "x-bubs-person": svc.person_key(),
                                              "content-type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        rid = json.load(opener.open(req))["id"]
        r = self.ok("bubs_get_run", {"run_id": rid, "wait_seconds": 10})
        self.assertEqual(r["status"], "running")
        self.assertEqual(len(r["approvals_waiting"]), 1)
        self.assertIn("Bubs Desktop", r["approval_note"])
        pend = self.web.state.approvals.list()            # still waiting: the MCP call answered nothing
        self.assertEqual(len(pend), 1)
        self.web.state.approvals.answer(pend[0]["id"], False)   # the person says no in the app
        r = self.ok("bubs_get_run", {"run_id": rid, "wait_seconds": 30})
        self.assertNotIn(r["status"], M.GOING)
        self.assertNotIn("approvals_waiting", r)

    def test_stdio_process_end_to_end(self):
        env = {**os.environ, "PYTHONPATH": app_helpers.APP}
        p = subprocess.Popen([sys.executable, "-m", "bubs_core", "mcp-server"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True, encoding="utf-8")
        try:
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                     "params": {"protocolVersion": M.PROTOCOL, "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "bubs_status", "arguments": {}}}]
            out, err = p.communicate("".join(json.dumps(m) + "\n" for m in msgs), timeout=60)
        finally:
            if p.poll() is None:
                p.kill()
        replies = [json.loads(x) for x in out.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2], err)
        self.assertEqual(replies[0]["result"]["protocolVersion"], M.PROTOCOL)
        st = replies[1]["result"]["structuredContent"]
        self.assertEqual((st["bubs"], st["provider"]), ("running", "mock"))
        self.assertIn("MCP server ready", err)
        with open(os.path.join(os.environ["BUBS_HOME"], "api-token")) as f:
            self.assertNotIn(f.read().strip(), out)


class CliTest(unittest.TestCase):
    def test_print_config(self):
        from bubs_core import cli
        out = []
        self.assertEqual(cli.main(["mcp-server", "--print-config"], say=out.append), 0)
        self.assertEqual(json.loads(out[0])["mcpServers"]["bubs"]["args"], ["-m", "bubs_core", "mcp-server"])


if __name__ == "__main__":
    unittest.main()
