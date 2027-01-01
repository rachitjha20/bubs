"""The fifth real cafe-system run (app 2.0.0b23, Anthropic, Haiku 5.5, $0.24 of a $0.25 limit, 16 minutes)
wrote 47 files and every role ran, but `npm start` crashed at once: routes/offers.js took `requireRole` from
auth.js, which doesn't export it. Three developers wrote code side by side with no shared contract (db.js
kept data in memory while 13 files took `query` from it as if it were Postgres), the "core" task wrote only
package.json, the Captain gave the work to 10 roles where a squad allows 4, and a timed-out call had no
price. The common cause: code was judged task by task, by reading; nothing looked at it as one program.
Local fakes only; nothing here installs or runs a generated app unless a test says so."""
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest

from test_app_cut_off import CAFE
from test_app_provider_correctness import RunBase
from bubs_core import codecheck, planning, runcheck
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock


def tree(root, files):
    for rel, text in files.items():
        full = os.path.join(root, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))


PKG = {"name": "cafe", "main": "src/server.js", "scripts": {"start": "node src/server.js"},
       "dependencies": {"express": "4.21.2"}}
# A tiny file server for the fake "npm start". Not `python -m http.server`: its HTTPServer looks up the
# machine's full name when it binds, and on the macOS runner that took longer than the test waits, so the
# app never answered (PR 137's first runs).
SERVE = """import socketserver, sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

class Server(ThreadingHTTPServer):
    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]

print("serving", flush=True)
Server(("127.0.0.1", int(sys.argv[1])), SimpleHTTPRequestHandler).serve_forever()
"""

B23 = {   # the b23 crash, cut down: the same names and the same mismatch
    "package.json": PKG,
    "src/server.js": "const express = require('express');\nconst offers = require('./routes/offers');\n"
                     "const { createStore } = require('./db');\n",
    "src/auth.js": "function checkLogin() {}\nfunction requireStaff() {}\n"
                   "module.exports = { checkLogin, startStaffSession: () => {}, requireStaff };\n",
    "src/db.js": "function createStore() { return {}; }\nmodule.exports = { createStore, id: () => 1 };\n",
    "src/routes/offers.js": "const { requireRole } = require('../auth');\nconst { query } = require('../db');\n"
                            "module.exports = function offers() {};\n",
}


class CodeCheck(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="bubs-cc-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def check(self, files):
        tree(self.root, files)
        return codecheck.check(self.root)["problems"]

    def test_finds_the_b23_crash_and_the_two_data_layers(self):
        found = self.check(B23)
        self.assertIn("src/routes/offers.js takes requireRole from ../auth, but src/auth.js does not export it", found)
        self.assertIn("src/routes/offers.js takes query from ../db, but src/db.js does not export it", found)
        self.assertEqual(len(found), 2, found)

    def test_code_that_fits_together_has_no_problems(self):
        fixed = dict(B23)
        fixed["src/auth.js"] = B23["src/auth.js"].replace("requireStaff };", "requireStaff, requireRole: () => {} };")
        fixed["src/db.js"] = "exports.createStore = () => ({});\nexports.query = async () => [];\n"
        self.assertEqual(self.check(fixed), [])

    def test_missing_files_start_script_and_packages(self):
        found = self.check({"package.json": dict(PKG, main="src/index.js", scripts={"start": "node src/main.js"}),
                            "src/server.js": "const pg = require('pg');\nconst fs = require('node:fs');\n"
                                             "const path = require('path');\nconst a = require('./app');\n"})
        self.assertIn('package.json "main" is src/index.js, which does not exist', found)
        self.assertIn("the start script runs src/main.js, which does not exist", found)
        self.assertIn("src/server.js imports ./app, which does not exist", found)
        self.assertIn("src/server.js requires the package pg, which package.json does not list", found)
        self.assertEqual(len(found), 4, found)      # node:fs and path are Node's own

    def test_es_modules_and_typescript_endings(self):
        found = self.check({"src/a.ts": "export const one = 1;\nexport function two() {}\nexport { one as uno };\n",
                            "src/b.ts": "import { one, two, uno } from './a.js';\nimport { three } from './a';\n"
                                        "export default 3;\n",
                            "src/c.js": "import b from './b';\nimport * as all from './a';\n"})
        self.assertEqual(found, ["src/b.ts takes three from ./a, but src/a.ts does not export it"])

    def test_exports_built_at_run_time_are_not_judged(self):
        self.assertEqual(self.check({"src/a.js": "module.exports = makeThings();\n",
                                     "src/b.js": "const { anything } = require('./a');\n"}), [])

    def test_python_imports(self):
        found = self.check({"app/__init__.py": "", "app/db.py": "def connect():\n    pass\nPOOL = None\n",
                            "app/main.py": "from .db import connect, POOL, query\nfrom .models import User\n"
                                           "from os import path\n"})
        self.assertEqual(found, ["app/main.py imports query from .db, but app/db.py does not define it",
                                 "app/main.py imports from .models, which does not exist"])

    def test_code_map_lists_files_and_exports(self):
        tree(self.root, B23)
        cmap = codecheck.code_map(self.root)
        self.assertIn("src/auth.js: checkLogin, requireStaff, startStaffSession", cmap)
        self.assertIn("package.json: main src/server.js; start: node src/server.js; dependencies: express", cmap)


def tool_call(path, content, n=1):
    return Result("", Usage(), "m", "tool_use", [{"id": f"w{n}", "name": "write_file",
                                                   "arguments": {"path": path, "content": content}}])


class CodeTasksFixWhatTheCheckFinds(RunBase):
    def run_dev(self, fixes=True):
        seen = []

        def answer(req):
            text = req.messages[0]["content"]
            # The request object is reused across a task's steps, so keep what each call actually sent.
            seen.append({"first": text, "last": req.messages[-1]["content"], "system": req.system or "",
                         "all": json.dumps([m.get("content") for m in req.messages])})
            if "ROLE: developer" not in text:
                return "VERDICT: PASS\nok" if "ROLE: critic" in text else "done"
            steps = sum(1 for m in req.messages if m["role"] == "tool")
            if steps < len(B23):
                path = list(B23)[steps]
                content = B23[path]
                return tool_call(path, content if isinstance(content, str) else json.dumps(content), steps)
            last = req.messages[-1]["content"]
            if fixes and isinstance(last, str) and last.startswith("CODE CHECK") and steps == len(B23):
                return Result("", Usage(), "m", "tool_use", [
                    {"id": "f1", "name": "write_file", "arguments": {"path": "src/auth.js", "content":
                     "module.exports = { checkLogin() {}, requireStaff() {}, requireRole() {} };\n"}},
                    {"id": "f2", "name": "write_file", "arguments": {"path": "src/db.js", "content":
                     "exports.createStore = () => ({});\nexports.query = async () => [];\n"}}])
            return "Wrote the core."
        r = self.orch(Mock(responder=answer), synthesize=True).run({"goal": CAFE, "tasks": [
            {"id": "t5", "role": "developer", "task": "build the core"},
            {"id": "t9", "role": "critic", "task": "check", "deps": ["t5"]}]})
        return r, seen

    def test_the_developer_is_shown_the_problems_once_and_fixes_them(self):
        r, seen = self.run_dev()
        dev = [q for q in seen if "ROLE: developer" in q["first"]]
        asked = [q["last"] for q in dev if str(q["last"]).startswith("CODE CHECK")]
        self.assertEqual(len(asked), 1)
        self.assertIn("takes requireRole from ../auth", asked[0])
        self.assertEqual(r["tasks"]["t5"]["status"], "verified")
        self.assertNotIn("code_problems", r["tasks"]["t5"])
        self.assertEqual(r["code_check"]["problems"], [])
        self.assertEqual(r["status"], "ok")
        critic = [q for q in seen if "ROLE: critic" in q["first"]][0]
        self.assertIn("found no missing files, imports, exported names or packages", critic["all"])

    def test_problems_left_make_the_run_partial_and_reach_the_final_answer(self):
        r, seen = self.run_dev(fixes=False)
        self.assertEqual(len(r["tasks"]["t5"]["code_problems"]), 2)
        self.assertEqual(r["status"], "partial")
        text = json.dumps(seen[-1])                              # the last call writes the final answer
        self.assertIn("would stop it from starting, so the build is not done", text)
        critic = [q for q in seen if "ROLE: critic" in q["first"]][0]
        self.assertIn("takes requireRole from ../auth", critic["all"])

    def test_a_later_code_task_gets_the_code_map(self):
        tree(os.path.join(self.tmp, "ws"), B23)
        seen = []

        def answer(req):
            seen.append(req.messages[0]["content"])
            return "done"
        self.orch(Mock(responder=answer)).run({"goal": CAFE, "tasks": [
            {"id": "t7", "role": "developer", "task": "build offers on the core"}]})
        self.assertIn("Code so far (files and the names they export)", seen[0])
        self.assertIn("src/auth.js: checkLogin, requireStaff, startStaffSession", seen[0])
        self.assertIn("never write a second entry file, server or data layer", seen[0])


class OneCodeTaskAtATime(unittest.TestCase):
    def test_code_tasks_are_chained_in_plan_order(self):
        plan = {"tasks": [{"id": "t2", "role": "architect", "task": "a", "deps": []},
                          {"id": "t5", "role": "developer", "task": "core", "deps": ["t2"]},
                          {"id": "t6", "role": "developer", "task": "pages", "deps": ["t2"]},
                          {"id": "t3", "role": "db-engineer", "task": "schema", "deps": ["t2"]},
                          {"id": "t7", "role": "developer", "task": "offers", "deps": ["t6"]},
                          {"id": "t9", "role": "critic", "task": "c", "deps": ["t7"]}]}
        added = planning.chain_code(plan)
        deps = {t["id"]: t["deps"] for t in plan["tasks"]}
        self.assertEqual(deps["t6"], ["t2", "t5"])
        self.assertEqual(deps["t3"], ["t2", "t6"])
        self.assertEqual(deps["t7"], ["t6", "t3"])
        self.assertEqual(len(added), 3)

    def test_already_ordered_tasks_are_left_alone(self):
        plan = {"tasks": [{"id": "a", "role": "developer", "task": "x", "deps": []},
                          {"id": "b", "role": "developer", "task": "y", "deps": ["a"]}]}
        self.assertEqual(planning.chain_code(plan), [])

    def test_the_captain_is_told_one_core_and_no_added_limits(self):
        self.assertIn("Exactly one code task builds that core", planning.PLAN_RULES)
        self.assertIn("never add limits, redactions or conditions they did not ask for", planning.PLAN_RULES)


class CaptainPlans(RunBase):
    def test_a_build_plan_gets_its_code_tasks_chained(self):
        text = json.dumps({"goal": "Cafe", "tasks": [
            {"id": "t1", "role": "architect", "task": "a", "deps": []},
            {"id": "t2", "role": "developer", "task": "core", "deps": ["t1"]},
            {"id": "t3", "role": "developer", "task": "pages", "deps": ["t1"]},
            {"id": "t4", "role": "critic", "task": "c", "deps": ["t2", "t3"]}]})
        plan = self.orch(Mock(responder=lambda req: text)).plan(CAFE, size="squad")
        self.assertEqual({t["id"]: t["deps"] for t in plan["tasks"]}["t3"], ["t1", "d1", "t2"])   # d1: the designer
        self.assertIn("t3 now waits for t2 (one code task at a time)", plan["tidied"])


class TimedOutCallsHaveAPrice(RunBase):
    def test_a_call_given_up_on_is_recorded_as_an_estimate(self):
        def slow(req):
            time.sleep(1.0)
            return "late"
        o = self.orch(Mock(responder=slow), task_timeout=0.2, task_retries=0)
        o.task_timeout = 0.2
        r = o.run({"goal": "g", "tasks": [{"id": "t6", "role": "researcher", "task": "x" * 4000}]})
        self.assertEqual(r["tasks"]["t6"]["reason"], "timed out")
        rows = [dict(x) for x in self.db.q("SELECT kind, input_tokens FROM usage WHERE run_id = ?", (r["id"],))]
        self.assertEqual([x["kind"] for x in rows if x["kind"] != "actual"][:1], ["estimated"])
        self.assertGreater(rows[0]["input_tokens"], 1000)        # the 4,000-character task and its brief


@unittest.skipIf(os.name == "nt", "the fake npm is a POSIX shell script")
class RunCheck(RunBase):
    """The opt-in start check, with a fake npm: nothing real is installed or started."""

    def fake_npm(self, start_body):
        path = os.path.join(self.tmp, "npm")
        with open(path, "w") as f:
            f.write("#!/bin/sh\nif [ \"$1\" = install ]; then echo installed; exit 0; fi\n" + start_body + "\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return path

    def ws(self):
        ws = os.path.join(self.tmp, "ws")
        tree(ws, {"package.json": PKG, "src/server.js": "require('express');\n"})
        return ws

    def test_an_app_that_keeps_running_started(self):
        serve = os.path.join(self.tmp, "serve.py")
        with open(serve, "w") as f:
            f.write(SERVE)
        npm = self.fake_npm(f"exec {sys.executable} {serve} $PORT")
        out = runcheck.start_check(self.ws(), start_seconds=3, npm=npm)
        self.assertTrue(out["started"], out)
        self.assertIn("still running after 3 s", out["detail"])
        self.assertIn("it answered on port", out["detail"])

    def test_a_crash_is_reported_with_its_output(self):
        npm = self.fake_npm("echo \"Error: Cannot find module './app'\" >&2; exit 1")
        out = runcheck.start_check(self.ws(), start_seconds=3, npm=npm)
        self.assertFalse(out["started"])
        self.assertIn("crashed (exit 1)", out["detail"])
        self.assertIn("Cannot find module './app'", out["output"])

    def test_the_setting_off_runs_nothing_and_on_it_asks_first(self):
        ws = self.ws()
        runcheck.register(self.tools, ws)
        asked = []
        self.tools.approver = lambda tool, args: asked.append(tool.name) or False
        self.assertNotIn("start_app", [t["name"] for t in self.tools.specs()])     # never offered to a model

        def answer(req):
            if len(req.messages) == 1:
                return tool_call("src/app.js", "module.exports = { a: 1 };\n")
            return "done"
        r = self.orch(Mock(responder=answer)).run({"goal": CAFE, "tasks": [{"id": "t5", "role": "developer", "task": "x"}]})
        self.assertEqual(asked, [])
        self.assertIsNone(r["code_check"].get("start"))
        r = self.orch(Mock(responder=answer), run_check=True, run_check_ask="each").run(
            {"goal": CAFE, "tasks": [{"id": "t5", "role": "developer", "task": "x"}]})
        self.assertEqual(asked, ["start_app"])                 # asked, said no: nothing ran
        self.assertFalse(r["code_check"]["start"]["ran"])
        self.assertIn("not permitted", r["code_check"]["start"]["detail"])
