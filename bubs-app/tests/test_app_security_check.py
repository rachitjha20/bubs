"""The security check at the end of every build (app 2.0.0b44).

Aditya chose "Yes, start it" on 30 Dec 2026: a check that runs by itself at the end of a build and sends the
team back to fix what it finds. It must catch the two most common mistakes in AI-built apps (keys left in
the page or the code, databases or admin pages open to anyone), every finding must rest on the build's own
files or what the running app answered, the fix stays inside the run's limits, and nothing may call the
build secure. False alarms cost real tasks, so the clean cases matter as much as the caught ones."""
import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

from test_app_provider_correctness import RunBase
from bubs_core import finish, seccheck as S
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock

LIVE_KEY = "sk-proj-" + "Q7f2LmX9pR4tV8wZ1bN6cY3hJ5kD0sG2aE7uI9oP"   # made up, but shaped like a real key
# Built at run time, so the repository holds no string that looks like a live key (GitHub push protection).
STRIPE = "sk_" + "live_" + "51HaBcDeFgHiJkLmNoPq7RsTuV12"
SERVICE_JWT = ("eyJhbGciOiJIUzI1NiJ9."
               "eyJyb2xlIjoic2VydmljZV9yb2xlIiwiaXNzIjoic3VwYWJhc2UifQ.k3Jd9Qw7Lp2Xz8Rt5Vb1")

OPEN_APP = {
    "package.json": json.dumps({"name": "cafe", "scripts": {"start": "node server.js"},
                                "dependencies": {"express": "^4", "@supabase/supabase-js": "^2"}}),
    "server.js": ("const express = require('express');\nconst admin = require('./routes/admin');\n"
                  f"const app = express();\nconst STRIPE = '{STRIPE}';\n"
                  "app.use(express.static(__dirname));\n"
                  "app.get('/admin', (req, res) => res.send('<h1>All orders</h1>'));\n"
                  "app.use('/admin/tools', admin);\n"
                  "app.get('/api/orders', (req, res) => db.all(`SELECT * FROM orders WHERE name = '${req.query.n}'`));\n"
                  "app.listen(process.env.PORT);\n"),
    "routes/admin.js": "const r = require('express').Router();\nr.get('/', (q, s) => s.send('tools'));\nmodule.exports = r;\n",
    "public/app.js": f"const supa = createClient(URL, '{SERVICE_JWT}');\nconst ai = '{LIVE_KEY}';\n",
    "supabase/migrations/001.sql": ("create table orders (id int);\ncreate table public.profiles (id uuid);\n"
                                    "alter table public.profiles enable row level security;\n"
                                    "create policy \"anyone\" on profiles for all using (true);\n"),
    ".env": f"OPENAI_API_KEY={LIVE_KEY}\n",
    ".gitignore": "node_modules\n",
    "orders.db": "",
}
SAFE_APP = {
    "package.json": json.dumps({"name": "cafe", "scripts": {"start": "node server.js"}, "dependencies": {"express": "^4"}}),
    "server.js": ("const express = require('express');\nconst app = express();\nconst KEY = process.env.STRIPE_SECRET;\n"
                  "app.use(express.static('public'));\n"
                  "function requireAdmin(req, res, next) { if (!req.session.user) return res.status(401).end(); next(); }\n"
                  "app.get('/admin', requireAdmin, (req, res) => res.send('ok'));\n"
                  "app.get('/api/orders', (req, res) => db.all('SELECT * FROM orders WHERE name = ?', [req.query.n]));\n"
                  "app.listen(process.env.PORT);\n"),
    "public/app.js": "const key = 'sk-your-key-here';\nconst pk = 'pk_live_publishable';\n",
    ".env": f"OPENAI_API_KEY={LIVE_KEY}\n",
    ".env.example": "OPENAI_API_KEY=\nSTRIPE_SECRET=sk_" + "live_" + "xxxxxxxxxxxxxxxxxxxxxxxx\n",
    ".gitignore": ".env\nnode_modules\n",
    "tests/server.test.js": f"const fake = '{LIVE_KEY}';\n",
    "README.md": f"Put your key in .env, like {LIVE_KEY}\n",
}


def write(folder, files):
    for name, text in files.items():
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path) or folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-sec-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def check(self, files):
        write(self.tmp, files)
        return S.check(self.tmp)


class FindsTheCommonMistakes(Folder):
    def test_keys_in_the_page_and_code_open_data_and_admin_pages_each_with_file_line_and_masked_evidence(self):
        rep = self.check(OPEN_APP)
        kinds = {}
        for f in rep["findings"]:
            kinds.setdefault(f["kind"], []).append(f)
        for k in ("secret-in-page", "secret-in-code", "open-admin", "open-database", "files-served",
                  "sql-injection", "env-not-ignored"):
            self.assertIn(k, kinds, [S.line(f) for f in rep["findings"]])
        page = {f["file"] for f in kinds["secret-in-page"]}
        self.assertEqual(page, {"public/app.js"})
        self.assertTrue(any("service_role" in f["title"] for f in kinds["secret-in-page"]))
        self.assertTrue(any(f["evidence"].startswith("app.get('/admin', (req, res)") and f["line"] == 6
                            for f in kinds["open-admin"]), kinds["open-admin"])
        self.assertTrue(any("routes/admin.js" in f["title"] for f in kinds["open-admin"]))
        tables = " ".join(f["title"] for f in kinds["open-database"])
        self.assertIn("orders has no row level security", tables)
        self.assertNotIn("profiles has no row level security", tables)     # it has RLS on
        self.assertIn("anyone", tables)                                     # but a using (true) policy
        for f in rep["findings"]:
            self.assertTrue(f["file"] and f["line"] >= 1 and f["fix"], f)
            self.assertNotIn(LIVE_KEY, json.dumps(f))                       # keys are never repeated whole
        self.assertEqual(rep["fix"], len(S.fixes(rep)))

    def test_a_clean_app_with_placeholders_examples_tests_and_docs_has_no_findings(self):
        rep = self.check(SAFE_APP)
        self.assertEqual(rep["findings"], [], [S.line(f) for f in rep["findings"]])

    def test_a_secret_with_a_public_prefix_goes_into_the_page(self):
        rep = self.check({"package.json": json.dumps({"dependencies": {"vite": "^5"}}),
                          ".env": f"VITE_STRIPE_SECRET_KEY={STRIPE}\nVITE_SUPABASE_URL=x\n",
                          ".gitignore": ".env\n",
                          "src/pay.js": "const k = import.meta.env.VITE_STRIPE_SECRET_KEY;\n"})
        self.assertEqual([f["kind"] for f in rep["findings"]], ["secret-in-page"] * 2, rep["findings"])

    def test_firebase_rules_that_let_anyone_write_are_sent_back_and_public_reading_is_only_noted(self):
        rep = self.check({"firestore.rules": "service cloud.firestore {\n match /databases/{db}/documents {\n"
                                             "  match /{doc=**} { allow read, write: if true; }\n"
                                             "  match /menu/{id} { allow read; }\n }\n}\n"})
        levels = sorted(f["level"] for f in rep["findings"])
        self.assertEqual(levels, ["fix", "note"], rep["findings"])

    def test_a_plain_website_with_keys_or_a_database_in_its_folder(self):
        rep = self.check({"index.html": f"<script>const k = '{LIVE_KEY}'</script>", "shop.db": "x",
                          ".env": f"OPENAI_API_KEY={LIVE_KEY}\n"})
        kinds = sorted(f["kind"] for f in rep["findings"])
        self.assertEqual(kinds, ["env-served", "files-served", "secret-in-page"], rep["findings"])

    def test_python_admin_pages_need_a_login_check(self):
        rep = self.check({"app.py": "from flask import Flask\napp = Flask(__name__)\n\n@app.route('/admin')\n"
                                    "def admin():\n    return 'all orders'\n\n@app.route('/staff')\n@login_required\n"
                                    "def staff():\n    return 'ok'\n\nif __name__ == '__main__':\n"
                                    "    app.run(debug=True)\n"})
        got = [(f["kind"], f["level"]) for f in rep["findings"]]
        self.assertEqual(got, [("open-admin", "fix"), ("debug-on", "note")], rep["findings"])

    def test_admin_routes_behind_a_global_or_prefix_check_are_fine(self):
        rep = self.check({"package.json": json.dumps({"dependencies": {"express": "^4"}}),
                          "server.js": "const app = require('express')();\napp.use('/admin', basicAuth({users}));\n"
                                       "app.get('/admin', (q, s) => s.send('x'));\n"
                                       "app.get('/admin/orders', (q, s) => s.json([]));\n"})
        self.assertEqual(rep["findings"], [])

    def test_nothing_is_read_outside_the_folder_and_big_or_binary_files_are_skipped(self):
        rep = self.check({"node_modules/x/index.js": f"const k = '{LIVE_KEY}'", "big.js": "a" * (S.MAX_BYTES + 1)})
        with open(os.path.join(self.tmp, "pic.png"), "wb") as f:
            f.write(b"\x89PNG\0\0" + LIVE_KEY.encode())
        self.assertEqual(S.check(self.tmp)["findings"], [])
        self.assertEqual(S.check(os.path.join(self.tmp, "missing"))["findings"], [])

    def test_the_summary_never_calls_the_build_secure(self):
        clean = S.summary(self.check(SAFE_APP))
        self.assertIn("found none of these", clean)
        self.assertIn("not a guarantee", clean)
        self.assertIn("Never call the build secure", clean)


class Handler(http.server.BaseHTTPRequestHandler):
    PAGES = {
        "/admin": ("text/html", "<h1>All orders</h1><table><tr><td>Asha</td></tr></table>"),
        "/admin/login-first": ("text/html", "<form><input type=password name=p><button>Log in</button></form>"),
        "/api/orders": ("application/json", json.dumps([{"id": 1, "name": "Asha", "email": "asha@example.org"}])),
        "/api/menu": ("application/json", json.dumps([{"id": 1, "dish": "Chai", "price": 20}])),
        "/api/admin/stats": ("application/json", json.dumps({"orders": 3})),
    }
    SPA = False

    def do_GET(self):
        page = self.PAGES.get(self.path)
        if page is None and self.SPA:
            page = ("text/html", "<div id=root></div>")
        if self.path == "/api/admin/locked":
            self.send_response(401)
            self.end_headers()
            return
        if page is None:
            self.send_response(404)
            self.end_headers()
            return
        body = page[1].encode()
        self.send_response(200)
        self.send_header("content-type", page[0])
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Server(http.server.ThreadingHTTPServer):
    def server_bind(self):            # no name lookup (it stalls on macOS runners, see b39)
        self.socket.bind(self.server_address)
        self.server_address = self.socket.getsockname()


class AsksTheRunningApp(unittest.TestCase):
    def serve(self, spa=False):
        handler = type("H", (Handler,), {"SPA": spa})
        srv = Server(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_open_admin_pages_and_lists_of_peoples_details_are_found_and_login_pages_are_not(self):
        port = self.serve()
        got = S.probe(port, ["/admin", "/admin/login-first", "/api/orders", "/api/menu", "/api/admin/stats",
                             "/api/admin/locked", "/nothing"])
        self.assertEqual(len(got["asked"]), 7)
        found = {o["path"]: o["kind"] for o in got["open"]}
        self.assertEqual(found, {"/admin": "open-admin", "/api/orders": "open-data", "/api/admin/stats": "open-admin"})
        data = next(o for o in got["open"] if o["path"] == "/api/orders")
        self.assertIn("email", data["evidence"])
        self.assertNotIn("asha@example.org", json.dumps(got))    # people's details are never copied

    def test_a_single_page_app_answering_every_address_is_not_evidence(self):
        port = self.serve(spa=True)
        got = S.probe(port, ["/admin/anything", "/staff"])
        self.assertEqual(got["open"], [])

    def test_only_get_routes_without_parameters_or_risky_words_are_asked(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        write(tmp, {"server.js": "app.get('/admin', h);\napp.get('/api/orders/:id', h);\napp.post('/api/orders', h);\n"
                                 "app.get('/api/orders', h);\napp.get('/admin/reset', h);\napp.get('/about', h);\n",
                    "tests/x.test.js": "app.get('/admin/test-only', h);\n"})
        self.assertEqual(S.probe_paths(tmp), ["/admin", "/api/orders"])


def _write_call(path, content, n=1):
    return Result("", Usage(), "m", "tool_use", [{"id": f"w{n}", "name": "write_file",
                                                    "arguments": {"path": path, "content": content}}])


BAD_SERVER = ("const express = require('express');\nconst app = express();\n"
              f"const OPENAI_KEY = '{LIVE_KEY}';\n"
              "app.get('/admin', (req, res) => res.send('orders'));\napp.listen(process.env.PORT);\n")
FIXED_SERVER = ("const express = require('express');\nconst app = express();\nconst OPENAI_KEY = process.env.OPENAI_KEY;\n"
                "function requireAdmin(req, res, next) { if (!req.session) return res.status(401).end(); next(); }\n"
                "app.get('/admin', requireAdmin, (req, res) => res.send('orders'));\napp.listen(process.env.PORT);\n")


class AtTheEndOfABuild(RunBase):
    """A real orchestrator run: the developer saves the server, Bubs checks it and sends the team back once."""

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        p.start()
        self.addCleanup(p.stop)
        self.ws = os.path.join(self.tmp, "ws")
        self.fix_prompts, self.synthesis = [], None
        self.fixes = True

    def answer(self, req):
        first = req.full_system() + req.messages[0]["content"]
        if "SECURITY FIX" in first:
            self.fix_prompts.append(first)
            if len(req.messages) == 1:
                return _write_call("server.js", FIXED_SERVER if self.fixes else BAD_SERVER, 2)
            return "Moved the key to OPENAI_KEY and put a sign-in check on /admin. Changed server.js."
        if "ROLE: developer" in first and len(req.messages) == 1:
            return _write_call("server.js", BAD_SERVER)
        if "ROLE: critic" in first:
            return "VERDICT: PASS\nok"
        if "TASK: synthesis" in first:
            self.synthesis = first
            return "Here is the cafe."
        return "done"

    def run_plan(self, o=None, **kw):
        plan = {"goal": "Build a cafe ordering site", "tasks": [
            {"id": "t1", "role": "developer", "task": "the server"},
            {"id": "t2", "role": "critic", "task": "check", "deps": ["t1"]}]}
        return (o or self.orch(Mock(responder=self.answer), synthesize=True, **kw)).run(plan)

    def test_findings_send_the_team_back_once_and_the_fixed_build_ends_ok(self):
        out = self.run_plan()
        sc = out["security_check"]
        self.assertTrue(sc["fix_round"], sc)
        self.assertEqual((sc["fixed"], sc["fix"]), (2, 0), sc)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(len(self.fix_prompts), 2)                # one task: the write, then its answer
        brief = self.fix_prompts[0]
        self.assertIn("server.js:3", brief)
        self.assertIn("GET /admin is an admin route with no sign-in check", brief)
        self.assertNotIn(LIVE_KEY, brief)
        self.assertNotIn("START FIRST", brief)                     # a fix, not a new build
        with open(os.path.join(self.ws, "server.js"), encoding="utf-8") as f:
            self.assertEqual(f.read(), FIXED_SERVER)
        self.assertEqual(out["tasks"]["security-fix"]["status"], "done")
        self.assertIn("Security check", self.synthesis)
        self.assertIn("2 fixed", self.synthesis)
        self.assertIn("not a guarantee", self.synthesis)
        rep = S.load(out["id"])
        self.assertEqual(len(rep["fixed"]), 2)
        plan = json.loads(self.db.q("SELECT plan_json FROM runs WHERE id = ?", (out["id"],))[0][0])
        self.assertIn("security-fix", [t["id"] for t in plan["tasks"]])     # the screens show it as a task
        self.assertEqual(finish.preview(self.db, out["id"])["gaps"], [])
        # the fix round is on the run's bill like any other task
        tasks = {r["task_id"] for r in self.db.q("SELECT task_id FROM usage WHERE run_id = ?", (out["id"],))}
        self.assertIn("security-fix", tasks)

    def test_what_the_fix_left_makes_the_run_partial_and_goes_to_finish_this(self):
        self.fixes = False
        out = self.run_plan()
        self.assertEqual(out["status"], "partial")
        self.assertEqual(out["security_check"]["fix"], 2)
        self.assertIn("Still there", self.synthesis)
        gaps = [g for g in finish.preview(self.db, out["id"])["gaps"] if g["kind"] == "security"]
        self.assertEqual(len(gaps), 2, gaps)
        self.assertIn("server.js:", gaps[0]["detail"])
        self.assertEqual(len(self.fix_prompts), 2)                # still only one round

    def test_at_the_cost_limit_the_fix_round_is_skipped_and_said(self):
        o = self.orch(Mock(responder=self.answer), synthesize=True, run_token_limit=10)
        o.over_limit = lambda run_id, role=None, ahead=(0, 0.0): None if role else "run token limit (10) is reached"
        o._limited = lambda: True
        o._limit_stop = lambda *a: None
        out = self.run_plan(o)
        self.assertEqual(self.fix_prompts, [])
        self.assertEqual(out["status"], "partial")
        self.assertIn("run token limit", S.load(out["id"])["fix_round"]["skipped"])

    def test_problems_in_files_the_run_didnt_write_are_listed_but_not_sent_back(self):
        write(self.ws, {"old/legacy.js": f"const k = '{LIVE_KEY}';\n"})
        self.answer_before = self.answer
        self.answer = lambda req: (_write_call("index.html", "<h1>Cafe</h1>")
                                   if "ROLE: developer" in req.full_system() + req.messages[0]["content"]
                                   and len(req.messages) == 1 else self.answer_before(req))
        out = self.run_plan()
        self.assertEqual(self.fix_prompts, [])
        self.assertEqual(out["status"], "ok")
        rep = S.load(out["id"])
        self.assertEqual([f["file"] for f in rep["findings"]], ["old/legacy.js"])
        self.assertFalse(rep["findings"][0]["ours"])
        self.assertEqual([g for g in finish.preview(self.db, out["id"])["gaps"] if g["kind"] == "security"], [])

    def test_a_run_that_saved_nothing_has_no_security_check(self):
        o = self.orch(Mock(responder=lambda req: "just words"), synthesize=False)
        out = o.run({"goal": "Explain caching", "tasks": [{"id": "t1", "role": "researcher", "task": "x"}]})
        self.assertNotIn("security_check", out)
        self.assertIsNone(S.load(out["id"]))


class WebApp(unittest.TestCase):
    def setUp(self):
        try:
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest("FastAPI is not installed")
        self.tmp = tempfile.mkdtemp(prefix="bubs-sec-web-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        p.start()
        self.addCleanup(p.stop)
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.addCleanup(self.app.state.bubs.close)
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def test_the_report_over_the_api_carries_the_caveat(self):
        S.save("aaaaaaaaaaaa", {"files": 3, "findings": [], "fix": 0, "note": 0})
        r = self.c.get("/api/runs/aaaaaaaaaaaa/security", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("not a guarantee", r.json()["caveat"])
        self.assertEqual(self.c.get("/api/runs/bbbbbbbbbbbb/security", headers=self.h).status_code, 404)
        self.assertEqual(self.c.get("/api/runs/..%2Fx/security", headers=self.h).status_code, 404)
        self.assertEqual(self.c.get("/api/runs/aaaaaaaaaaaa/security").status_code, 401)


if __name__ == "__main__":
    unittest.main()
