"""Bubs' team can run the code it builds (app 2.0.0b29).

The pet food critic wrote "Nothing was run: I have no tool that executes code", and Aditya: "it cant test the
code due to unavability of the skill and tool". With running code on (the run_check setting, or the run's
own permissions from the project's setup), the developer, tester and critic get tools to run the build's own
install and test scripts, start it on a local port, open its pages and stop it. How often that asks is the
person's choice (run_check_ask: never, once per run, every command; 28 Dec Aditya picked "never" and said it
depends on the user's setting). With it off, the tools aren't offered and the review says how to turn it on.
A fake npm only: nothing real is installed or started."""
import os
import stat
import sys
import unittest

from test_app_core_starts import PKG, SERVE, tree
from test_app_provider_correctness import RunBase
from bubs_core import runcheck, tools as T
from bubs_core.providers.mock import Mock

NPM = """#!/bin/sh
case "$1" in
  install) echo "added 3 packages"; exit 0;;
  run) if [ "$2" = test ]; then echo "1 passing"; echo "1 failing: cart total" >&2; exit 1; fi; echo "ran $2"; exit 0;;
  start) exec {py} {serve} $PORT;;
esac
exit 2
"""
GOAL = "Build a pet food ordering app"


@unittest.skipIf(os.name == "nt", "the fake npm is a shell script")
class Base(RunBase):
    def setUp(self):
        super().setUp()
        self.npm = os.path.join(self.tmp, "npm")
        serve = os.path.join(self.tmp, "serve.py")
        with open(serve, "w") as f:
            f.write(SERVE)
        with open(self.npm, "w") as f:
            f.write(NPM.replace("{py}", sys.executable).replace("{serve}", serve))
        os.chmod(self.npm, os.stat(self.npm).st_mode | stat.S_IEXEC)
        self.ws = os.path.join(self.tmp, "ws")
        pkg = dict(PKG, scripts={"start": "node src/server.js", "test": "node --test", "seed": "node src/seed.js"})
        tree(self.ws, {"package.json": pkg, "index.html": "<h1>Pet food</h1>"})
        self.runner = runcheck.Runner(self.ws, npm=self.npm)
        self.addCleanup(self.runner.stop)


class RunnerTest(Base):
    def test_project_scripts_run_and_report_their_exit_and_output(self):
        out = self.runner.run_script("install")
        self.assertEqual((out["ok"], out["exit"]), (True, 0))
        self.assertIn("added 3 packages", out["output"])
        out = self.runner.run_script("test")
        self.assertEqual((out["ok"], out["exit"]), (False, 1))
        self.assertIn("1 failing: cart total", out["output"])
        self.assertTrue(self.runner.run_script("seed")["ok"])

    def test_only_the_projects_own_scripts_run(self):
        out = self.runner.run_script("rm -rf /")
        self.assertFalse(out["ran"])
        self.assertIn("has no 'rm -rf /' script; it has: seed, start, test", out["detail"])

    def test_a_proxy_in_the_environment_is_not_used_for_the_local_app(self):
        # The macOS runner has one; the page request went to it and came back as an error (PR 137's first run).
        from unittest import mock
        with mock.patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9",
                                          "no_proxy": "", "NO_PROXY": ""}):
            started = self.runner.start(wait_seconds=10)
            self.assertTrue(started["started"], started)
            page = self.runner.open_page("/index.html")
            self.assertEqual(page.get("status"), 200, (started, page))

    def test_the_app_starts_its_pages_open_and_it_stops(self):
        out = self.runner.start(wait_seconds=10)
        self.assertTrue(out["started"], out)
        page = self.runner.open_page("/index.html")
        self.assertEqual(page.get("status"), 200, (out, page))
        self.assertIn("Pet food", page["body"])
        self.assertEqual(self.runner.open_page("/missing")["status"], 404)
        self.assertIn("error", self.runner.open_page("http://example.com/"))      # local app only
        self.assertTrue(self.runner.stop()["stopped"])
        self.assertIn("not running", self.runner.open_page("/")["error"])


class HowOftenItAsks(Base):
    def registry(self, mode="restricted"):
        reg = T.builtin(T.Registry(self.db, mode), self.ws, self.store)
        runcheck.register_team(reg, self.ws, self.runner)
        self.asked = []
        reg.approver = lambda tool, args: self.asked.append(tool.name) or True
        return reg

    def test_never_runs_without_asking(self):
        from unittest import mock
        from bubs_core import fence
        with mock.patch.object(fence, "available", return_value=True):   # inside the fence
            out = self.registry().call("run_project_script", {"script": "install"}, ask_mode="never")
        self.assertTrue(out["result"]["ok"])
        self.assertEqual(self.asked, [])

    def test_never_still_asks_without_the_fence(self):
        from unittest import mock
        from bubs_core import fence
        with mock.patch.object(fence, "available", return_value=False):
            self.registry().call("run_project_script", {"script": "install"}, ask_mode="never")
        self.assertEqual(self.asked, ["run_project_script"])

    def test_each_and_run_ask_first(self):
        reg = self.registry()
        for mode in ("each", "run"):
            reg.call("run_project_script", {"script": "install"}, ask_mode=mode)
        self.assertEqual(self.asked, ["run_project_script", "run_project_script"])

    def test_off_for_the_run_or_read_only_mode_never_runs(self):
        out = self.registry().call("run_project_script", {"script": "install"})
        self.assertIn("not permitted", out["error"])
        out = self.registry("read-only").call("run_project_script", {"script": "install"}, ask_mode="never")
        self.assertIn("not permitted", out["error"])
        self.assertEqual(self.asked, [])


class TheTeamUsesThem(Base):
    def setUp(self):
        super().setUp()
        runcheck.register_team(self.tools, self.ws, self.runner)
        self.seen = []

    def answer(self, req):
        first = req.messages[0]["content"]
        self.seen.append({"first": first, "tools": [t["name"] for t in (req.tools or [])]})
        if "ROLE: developer" in first and len(req.messages) == 1 and any(
                t["name"] == "start_app_for_testing" for t in (req.tools or [])):
            return _call("start_app_for_testing", {})
        if "ROLE: critic" in first:
            return "VERDICT: PASS\nok"
        return "done"

    def run_plan(self, **kw):
        plan = {"goal": GOAL, "tasks": [{"id": "t2", "role": "developer", "task": "core"},
                                        {"id": "t5", "role": "critic", "task": "check", "deps": ["t2"]}]}
        plan.update(kw.pop("plan", {}))
        return self.orch(Mock(responder=self.answer), **kw).run(plan)

    def test_off_the_tools_are_not_offered_and_the_review_says_how_to_turn_it_on(self):
        self.run_plan()
        self.assertFalse(any(n in runcheck.TEAM_TOOLS for q in self.seen for n in q["tools"]))
        critic = [q for q in self.seen if "ROLE: critic" in q["first"]][0]
        self.assertIn("turn on Run code in Settings", critic["first"])

    def test_on_the_developer_is_told_to_test_and_can_start_the_app(self):
        self.run_plan(run_check=True)
        dev = [q for q in self.seen if "ROLE: developer" in q["first"]][0]
        self.assertIn("start_app_for_testing", dev["tools"])
        self.assertIn("You can run this build", dev["first"])
        self.assertIn("fix the file, then run the same command", dev["first"])
        critic = [q for q in self.seen if "ROLE: critic" in q["first"]][0]
        self.assertIn("don't fix them yourself", critic["first"])
        self.assertIsNone(self.runner.proc)                     # the app the developer started was stopped

    def test_the_runs_own_permissions_win_over_the_setting(self):
        self.run_plan(plan={"permissions": {"run_check": True, "run_check_ask": "never"}})
        self.assertTrue(any("open_app_page" in q["tools"] for q in self.seen))
        self.seen.clear()
        self.run_plan(run_check=True, plan={"permissions": {"run_check": False}})
        self.assertFalse(any(n in runcheck.TEAM_TOOLS for q in self.seen for n in q["tools"]))


def _call(name, args):
    from bubs_core.providers.base import Result, Usage
    return Result("", Usage(), "m", "tool_use", [{"id": "c1", "name": name, "arguments": args}])



try:
    from fastapi.testclient import TestClient  # noqa: F401
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


@unittest.skipUnless(HAVE_WEB, "the web app's packages aren't installed")
class OncePerRunInTheWebApp(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="bubs-runask-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_app.server import create_app
        from unittest import mock
        from bubs_core import fence
        # A run-wide yes only counts where commands run inside the fence (on Windows every command asks).
        self._fence = mock.patch.object(fence, "available", return_value=True)
        self._fence.start()
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs

    def tearDown(self):
        import shutil
        self._fence.stop()
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def answer_next(self, allow=True):
        import threading
        import time

        def go():
            for _ in range(100):
                pend = self.app.state.approvals.list()
                if pend:
                    self.app.state.approvals.answer(pend[0]["id"], allow)
                    return
                time.sleep(0.02)
        th = threading.Thread(target=go)
        th.start()
        return th

    def test_one_yes_covers_the_rest_of_the_run(self):
        tool = self.b.tools.tools["run_project_script"]
        self.app.state.run_state["running"] = "r1"
        self.b.orch.run_ask_now = "run"
        th = self.answer_next()
        self.assertTrue(self.b.tools.approver(tool, {"script": "test"}, lambda: False))
        th.join()
        self.assertTrue(self.b.tools.approver(tool, {"script": "install"}, lambda: False))   # no second card
        self.assertEqual(self.app.state.approvals.list(), [])
        self.app.state.run_state["running"] = "r2"                                       # a new run asks again
        th = self.answer_next(False)
        self.assertFalse(self.b.tools.approver(tool, {"script": "test"}, lambda: False))
        th.join()


if __name__ == "__main__":
    unittest.main()
