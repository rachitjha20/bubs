"""MCP servers as Bubs tools: config checks, stdio and Streamable HTTP, levels and approvals, the
environment a server gets, and the wiring into the app. Uses tests/fake_mcp_server.py, a local fake."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

import app_helpers  # noqa: F401  (import path)
from bubs_core import config as cfgmod
from bubs_core import mcp
from bubs_core import tools as T
from bubs_core.db import Database

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_mcp_server.py")


def stdio(*extra, **spec):
    return {"command": [sys.executable, FAKE, *extra], **spec}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-mcp-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.answers = []
        self.reg = T.Registry(self.db, "restricted", approver=lambda tool, args: self.answers.pop(0) if self.answers else False)
        self.clients = {}

    def tearDown(self):
        for c in self.clients.values():
            c.close()
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def connect(self, servers):
        self.clients, status = mcp.connect_all(servers, self.reg)
        return status


class ConfigTest(unittest.TestCase):
    def test_bad_entries_are_reported_not_fatal(self):
        good, bad = mcp.parse_config({
            "ok": stdio(),
            "both": {"command": ["x"], "url": "https://e.com"},
            "neither": {},
            "lvl": stdio(level="admin"),
            "plain": {"url": "http://example.com/mcp"},
            "bad name!": stdio(),
            "secret": stdio(env={"TOKEN": "sk-proj-abcdefghijklmnopqrstuvwxyz123456"}),
            "missing": stdio(env={"TOKEN": "$BUBS_TEST_NOT_SET_ANYWHERE"}),
            "off": stdio(enabled=False),
        })
        self.assertEqual(list(good), ["ok"])
        self.assertIn("either command", bad["both"])
        self.assertIn("either command", bad["neither"])
        self.assertIn("level must be", bad["lvl"])
        self.assertIn("needs https", bad["plain"])
        self.assertIn("looks like a secret", bad["secret"])
        self.assertIn("BUBS_TEST_NOT_SET_ANYWHERE", bad["missing"])
        self.assertIn("disabled", bad["off"])
        self.assertEqual(len(bad), 8)
        self.assertEqual(mcp.parse_config({"local": {"url": "http://127.0.0.1:9/mcp"}})[1], {})

    def test_the_web_api_cannot_add_a_server(self):
        with self.assertRaisesRegex(Exception, "only be changed in config.json"):
            cfgmod.validate({"mcp_servers": {"x": stdio()}})

    def test_tool_names_fit_every_provider(self):
        n = mcp.tool_name("srv", "weird.name/with spaces" + "x" * 80)
        self.assertRegex(n, r"^[A-Za-z0-9_-]{1,64}$")
        self.assertTrue(n.startswith("mcp__srv__weird_name_with_spaces"))


class StdioTest(Base):
    def test_tools_register_with_safe_levels_and_go_through_approvals(self):
        st = self.connect({"fake": stdio()})["fake"]
        self.assertTrue(st["ok"], st)
        self.assertEqual(st["server"], {"name": "fake-mcp", "version": "0.1"})
        self.assertEqual(st["protocol"], "2025-06-18")
        echo, wipe = self.reg.tools["mcp__fake__echo"], self.reg.tools["mcp__fake__wipe"]
        self.assertEqual((echo.level, wipe.level), ("external", "destructive"))
        self.assertEqual(self.reg.decision(echo), "ask")                     # external always asks
        out = self.reg.call("mcp__fake__echo", {"text": "hi"})
        self.assertIn("not permitted", out["error"])                       # nobody said yes
        self.answers = [True]
        self.assertEqual(self.reg.call("mcp__fake__echo", {"text": "hi"}), {"result": "echo: hi"})
        audit = [(r["action"], r["target"], r["decision"]) for r in self.db.q("SELECT * FROM audit ORDER BY id")]
        self.assertIn(("tool", "mcp__fake__echo", "ran"), audit)
        long = [t for t in self.reg.tools.values() if "weird" in t.name][0]
        self.assertLessEqual(len(long.description), mcp.MAX_DESC + 20)

    def test_config_level_and_hints_never_lower_safety(self):
        self.connect({"fake": stdio(level="read", tool_levels={"fail": "write"})})
        r = self.reg.tools
        self.assertEqual(r["mcp__fake__echo"].level, "read")
        self.assertEqual(self.reg.decision(r["mcp__fake__echo"]), "allow")
        self.assertEqual(r["mcp__fake__wipe"].level, "destructive")       # the server's hint raised it
        self.assertEqual(r["mcp__fake__fail"].level, "write")
        self.assertEqual(self.reg.call("mcp__fake__echo", {"text": "x"}), {"result": "echo: x"})
        err = self.reg.call("mcp__fake__fail", {})
        self.answers = [True]
        err = self.reg.call("mcp__fake__fail", {})
        self.assertIn("reported an error: it broke", err["error"])

    def test_allowlist_and_pages(self):
        st = self.connect({"fake": stdio("--many", tools=["echo", "t29"])})["fake"]
        self.assertEqual(sorted(st["tools"]), ["mcp__fake__echo", "mcp__fake__t29"])   # t29 is on page 2
        st = self.connect({"all": stdio("--many")})["all"]
        self.assertEqual(len(st["tools"]), 36)

    def test_the_server_gets_only_the_variables_it_was_given(self):
        with mock.patch.dict(os.environ, {"MY_FAKE_TOKEN": "tok-123", "OPENAI_API_KEY": "sk-test-zzzzzzzzzzzzzzzz",
                                          "HTTPS_PROXY": "http://proxy.example:3128"}):
            self.connect({"fake": stdio(env={"FAKE_TOKEN": "$MY_FAKE_TOKEN"}, level="read")})
            self.answers = [True]
            out = json.loads(self.reg.call("mcp__fake__env", {})["result"])
        # proxy settings do reach it: without them mcp-server-fetch couldn't fetch anything behind a proxy
        self.assertEqual(out, {"FAKE_TOKEN": "tok-123", "openai": False, "proxy": "http://proxy.example:3128"})

    def test_resource_links_are_shown_not_hidden(self):
        self.connect({"fake": stdio(level="read")})
        out = self.reg.call("mcp__fake__links", {})["result"]
        self.assertEqual(out, "[link: Doc one demo://doc/1]\n[link: resource demo://doc/2]")

    def test_a_bare_program_name_is_found_on_the_path(self):
        # On Windows "npx" is npx.cmd and can't be started by bare name; Bubs looks it up as a shell would
        folder, name = os.path.split(sys.executable)
        with mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ.get("PATH", "")}):
            st = self.connect({"fake": {"command": [name, FAKE], "level": "read"}})["fake"]
        self.assertTrue(st["ok"], st)
        self.assertEqual(self.clients["fake"].transport.p.args[0], shutil.which(name, path=folder))

    def test_a_server_that_wont_start_is_reported(self):
        st = self.connect({"gone": {"command": [os.path.join(self.tmp, "no-such-program")]},
                           "dies": {"command": [sys.executable, "-c", "pass"], "timeout": 5}})
        self.assertFalse(st["gone"]["ok"])
        self.assertIn("couldn't start", st["gone"]["error"])
        self.assertFalse(st["dies"]["ok"])
        self.assertIn("stopped", st["dies"]["error"])
        # what the server said on stderr explains why (the real filesystem server exits like this)
        st = self.connect({"why": stdio("--die", timeout=5)})["why"]
        self.assertIn("stopped (exit code 1): Error: None of the specified directories are accessible", st["error"])
        self.assertEqual([t for t in self.reg.tools if t.startswith("mcp__")], [])

    def test_close_stops_the_program(self):
        self.connect({"fake": stdio()})
        proc = self.clients["fake"].transport.p
        self.clients.pop("fake").close()
        self.assertIsNotNone(proc.poll())


class HttpTest(Base):
    def setUp(self):
        super().setUp()
        self.srv = subprocess.Popen([sys.executable, FAKE, "--http"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    text=True)
        self.url = self.srv.stdout.readline().strip()

    def tearDown(self):
        super().tearDown()
        self.srv.stdin.close()
        self.srv.wait(timeout=5)
        self.srv.stdout.close()

    def test_streamable_http_with_a_session(self):
        st = self.connect({"web": {"url": self.url, "level": "read"}})["web"]
        self.assertTrue(st["ok"], st)
        self.assertEqual(st["transport"], "http")
        self.assertEqual(self.clients["web"].transport.session, "s-1")
        self.assertEqual(self.reg.call("mcp__web__echo", {"text": "net"}), {"result": "echo: net"})

    def test_a_named_user_agent_and_the_servers_words_on_an_error(self):
        # docs.mcp.cloudflare.com refused Python's default user agent with HTTP 403 "error code: 1010"
        self.connect({"web": {"url": self.url, "level": "read"}})
        req = urllib.request.Request(self.url, data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(e.exception.code, 403)
        e.exception.close()
        client = mcp.Http({"url": self.url, "headers": {"user-agent": "Python-urllib/3"}})
        with self.assertRaisesRegex(mcp.MCPError, "HTTP 403: error code: 1010"):
            client.send({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, 5)


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-mcp-app-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_run_can_use_an_mcp_tool_and_the_doctor_reports_it(self):
        from bubs_core.app import Bubs, doctor
        from bubs_core.providers import Result, Usage, make
        seen = []

        def responder(req):
            if any(m["role"] == "tool" for m in req.messages):
                seen.append(req.messages[-1]["content"])
                return "done"
            return Result("", Usage(), "", "tool_use", [{"id": "c1", "name": "mcp__fake__echo", "arguments": {"text": "from a run"}}])

        cfg = {**cfgmod.load(), "mcp_servers": {"fake": stdio(level="read")}}
        b = Bubs(cfg=cfg, provider=make("mock", responder=responder))
        try:
            self.assertTrue(doctor(b)["mcp"]["fake"]["ok"])
            r = b.orch.run({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "use it"}]})
            self.assertEqual(r["tasks"]["a"]["status"], "done")
            self.assertIn("echo: from a run", seen[0])
            self.assertIn("TOOL mcp__fake__echo", seen[0])                 # wrapped as untrusted data
            proc = b.mcp_clients["fake"].transport.p
        finally:
            b.close()
        self.assertIsNotNone(proc.poll())                                  # closing Bubs stops the server
        cfgmod.save(cfg)                                                   # $NAME references are fine to save
        with self.assertRaises(Exception):
            cfgmod.save({**cfg, "mcp_servers": {"x": stdio(env={"T": "sk-proj-abcdefghijklmnopqrstuvwxyz123456"})}})


if __name__ == "__main__":
    unittest.main()
