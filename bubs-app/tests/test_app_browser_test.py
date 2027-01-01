"""The browser test and Finish this (app 2.0.0b36).

Aditya chose "Browser test and Finish button" on 29 Dec 2026: Bubs checks its builds in a real browser with
screenshots, and one tap sends the team back to finish the gaps. Results must come from what the browser
did. The browser tests use a browser on this computer (skipped when there is none) and a static site only."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from test_app_provider_correctness import RunBase
from bubs_core import browsertest as B, finish, runcheck
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock

SITE = {
    "index.html": "<!doctype html><title>Chai Cafe</title><meta name=viewport content='width=device-width'>"
                  "<h1>Chai Cafe</h1><a href='/menu.html'>Menu</a> <a href='/about.html'>About</a> "
                  "<a href='/logout'>Log out</a><p style='color:#ccc'>Light grey words</p>",
    "menu.html": "<!doctype html><title>Menu</title><meta name=viewport content='width=device-width'><h1>Menu</h1>"
                 "<div>Masala Chai <button onclick=\"document.getElementById('c').textContent='Cart: 1'\">Add to cart"
                 "</button></div><p id=c>Cart: 0</p><a href='/checkout.html'>Checkout</a>"
                 "<div style='position:fixed;inset:auto 0 0 0;height:60px;background:#fff'>"
                 "<button id=hidden-under>Covered</button></div>",
    "checkout.html": "<!doctype html><title>Checkout</title><meta name=viewport content='width=device-width'>"
                     "<h1>Checkout</h1><form action='/done.html'><label>Your name <input name=name required></label>"
                     "<select name=table aria-label='Table'><option>T1</option><option>T2</option></select>"
                     "<button>Place order</button></form>",
    "done.html": "<!doctype html><title>Done</title><h1>Order confirmed</h1><script>document.body.append(' for ' + "
                 "new URLSearchParams(location.search).get('name') + ' at ' + "
                 "new URLSearchParams(location.search).get('table'))</script>",
    "about.html": "<!doctype html><title>About</title><meta name=viewport content='width=device-width'><h1>About</h1>"
                  "<img src='/missing.png' width=50 height=50><div style='width:900px'>wide</div><script>nope()</script>"
                  "<script>fetch('https://example.com/').then(() => document.title = 'LEAKED')"
                  ".catch(() => document.title = 'blocked')</script>",
}
ORDER = {"name": "Customer orders chai", "screen": "phone", "steps": [
    {"go": "/"}, {"click": "Menu"}, {"click": "Add to cart"}, {"see": "Cart: 1"}, {"click": "Checkout"},
    {"fill": "Your name", "with": "Test Customer"}, {"choose": "Table", "with": "T2"}, {"click": "Place order"},
    {"see": "Order confirmed"}, {"see": "Test Customer at T2"}]}
GALLERY = {"name": "Customer looks at photos", "steps": [{"go": "/"}, {"click": "Gallery"}, {"see": "Photos"}]}


def write(folder, files):
    for name, text in files.items():
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-bt-")
        p = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)


class Journeys(unittest.TestCase):
    def test_only_known_steps_short_text_and_a_few_journeys_are_kept(self):
        raw = "Here you go:\n" + json.dumps({"journeys": [
            {"name": "x" * 200, "screen": "tablet", "steps": [{"go": "/"}, {"rm": "-rf"}, {"click": "Buy" * 100},
                                                               "junk", {"fill": "Name", "value": "Asha"}]},
            {"name": "empty", "steps": []}] + [{"steps": [{"see": "hi"}]}] * 10})
        got = B.clean_journeys(raw)
        self.assertEqual(len(got), B.MAX_JOURNEYS)
        first = got[0]
        self.assertEqual(len(first["name"]), 80)
        self.assertEqual(first["screen"], "phone")
        self.assertEqual(first["steps"], [{"go": "/"}, {"click": ("Buy" * 100)[:200]}, {"fill": "Name", "with": "Asha"}])
        self.assertEqual(B.clean_journeys("no json at all"), [])
        self.assertEqual(B.clean_journeys({"journeys": "nope"}), [])

    def test_steps_read_as_plain_words(self):
        self.assertEqual(B.describe_step({"fill": "Name", "with": "Asha"}), "Put \u201cAsha\u201d in \u201cName\u201d")
        self.assertEqual(B.describe_step({"click": "Pay"}), "Tap \u201cPay\u201d")

    def test_the_summary_says_what_failed_and_never_claims_a_run_that_didnt_happen(self):
        self.assertIn("not run (no browser)", B.summary({"ran": False, "detail": "no browser"}))
        rep = {"ran": True, "browser": "Firefox", "pages": [{}], "passed": 0, "problems": ["/: broke"], "notes": [],
               "journeys": [{"name": "Pay", "ok": False, "steps": [{"step": "Tap Pay", "ok": False, "detail": "gone"}]}]}
        s = B.summary(rep)
        self.assertIn("0 of 1 journey(s) passed", s)
        self.assertIn("FAILED: Pay (at \u201cTap Pay\u201d: gone)", s)
        self.assertIn("problem: /: broke", s)


class SafeEnv(unittest.TestCase):
    def test_keys_tokens_and_bubs_settings_never_reach_the_built_app(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-x", "GITHUB_TOKEN": "t", "BUBS_HOME": "/h",
                                          "MY_PASSWORD": "p", "PATH": "/usr/bin", "LANG": "C"}):
            env = runcheck.safe_env({"PORT": "1"})
        for k in ("ANTHROPIC_API_KEY", "GITHUB_TOKEN", "BUBS_HOME", "MY_PASSWORD"):
            self.assertNotIn(k, env)
        self.assertEqual((env["PATH"], env["LANG"], env["PORT"]), ("/usr/bin", "C", "1"))


class NoBrowser(Home):
    def test_without_a_browser_it_says_so_and_what_to_install(self):
        with mock.patch.object(B, "_candidates", return_value=[]):
            self.assertIsNone(B.find_browser())
            write(self.tmp, {"ws/index.html": "<h1>hi</h1>"})
            rep = B.test_workspace(os.path.join(self.tmp, "ws"), "r1")
        self.assertFalse(rep["ran"])
        self.assertIn("Install one of them", rep["detail"])
        self.assertEqual(B.load("r1")["detail"], rep["detail"])

    def test_a_folder_bubs_cant_start_is_not_tested(self):
        write(self.tmp, {"ws/notes.md": "x"})
        self.assertFalse(B.can_test(os.path.join(self.tmp, "ws")))
        self.assertTrue(B.can_test(os.path.join(os.path.dirname(__file__), "..", "bubs_app", "static")))

    def test_report_folders_take_only_run_ids(self):
        for bad in ("../x", "a/b", "", "x" * 50):
            with self.assertRaises(ValueError):
                B.folder(bad)


_FOUND = B.find_browser()


def _starts():
    if not _FOUND:
        return False
    try:
        with B.Browser(_FOUND):
            return True
    except B.BrowserError:
        return False


STARTS = _starts()


@unittest.skipUnless(STARTS, "no browser on this computer that starts headless")
class RealBrowser(Home):
    def setUp(self):
        super().setUp()
        self.ws = os.path.join(self.tmp, "ws")
        write(self.ws, SITE)

    def test_bubs_clicks_through_the_site_and_judges_each_step_itself(self):
        rep = B.test_workspace(self.ws, "r1", plan_journeys=lambda maps: (B.clean_journeys([ORDER, GALLERY]), ""))
        self.assertTrue(rep["ran"], rep)
        order, gallery = rep["journeys"]
        self.assertTrue(order["ok"], order)
        self.assertEqual(order["steps"][-1]["detail"], "the page shows \"Test Customer at T2\"")
        self.assertFalse(gallery["ok"])
        self.assertIn("nothing to click that says \"Gallery\"", gallery["steps"][-1]["detail"])
        self.assertIn("menu", gallery["steps"][-1]["options"])               # it says what it could click instead
        self.assertEqual(rep["passed"], 1)
        self.assertFalse(rep["ok"])
        # Bubs' own checks of every page it reached from the start page (not the log-out link)
        paths = [p["path"] for p in rep["pages"]]
        self.assertEqual(paths[0], "/")
        self.assertIn("/about.html", paths)
        self.assertNotIn("/logout", paths)
        about = next(p for p in rep["pages"] if p["path"] == "/about.html")
        text = " ".join(about["problems"])
        self.assertIn("nope is not defined", text)
        self.assertIn("404 /missing.png", text)
        self.assertIn("scrolls sideways", text)
        home = rep["pages"][0]
        self.assertIn("Light grey words", " ".join(home["notes"]))
        # a link the journey guessed ("Gallery") is Bubs' test losing its way, not a fault in the site (30 Dec 2026)
        self.assertEqual(gallery["result"], "unsure")
        self.assertFalse(any("Customer looks at photos" in p for p in rep["problems"]))
        self.assertTrue(any("Customer looks at photos\u201d couldn't be tested" in p for p in rep["unsure"]))
        # every screenshot is a real PNG in the run's folder
        shots = [p.get("phone_shot") for p in rep["pages"]] + [j["shot"] for j in rep["journeys"]]
        for name in shots:
            with open(os.path.join(B.folder("r1"), name), "rb") as f:
                self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_a_page_cant_reach_any_other_address(self):
        with B.Browser(_FOUND) as b:
            t = B.Tester(self._serve(), os.path.join(self.tmp, "o"), b)
            t.open("/about.html")
            end = time.monotonic() + 8
            while time.monotonic() < end and t.d.eval("document.title") == "About":
                time.sleep(0.2)
            self.assertEqual(t.d.eval("document.title"), "blocked")
            self.assertIsNone(t.d.eval("typeof window.__TAURI__ === 'undefined' ? null : 1"))

    def test_a_covered_button_fails_like_it_would_for_a_person(self):
        with B.Browser(_FOUND) as b:
            t = B.Tester(self._serve(), os.path.join(self.tmp, "o"), b)
            t.d.viewport(B.PHONE)
            t.open("/menu.html")
            t.d.eval("document.getElementById('hidden-under').style.position='relative'")
            t.d.eval("document.body.insertAdjacentHTML('beforeend', \"<div style='position:fixed;inset:0;"
                     "background:rgba(0,0,0,.5)'></div>\")")
            r = t.call("window.__bubs.click('Add to cart')")
            self.assertFalse(r["ok"])
            self.assertIn("is covered by", r["detail"])

    def test_a_journey_that_never_checks_the_page_does_not_pass(self):
        rep = B.test_workspace(self.ws, "r2", plan_journeys=lambda maps: (
            B.clean_journeys([{"name": "Just clicks", "steps": [{"go": "/"}, {"click": "Menu"}]}]), ""))
        self.assertFalse(rep["journeys"][0]["ok"])
        self.assertIn("never checked what the page showed", rep["journeys"][0]["steps"][-1]["detail"])

    def _serve(self):
        srv = B._static_server(self.ws)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]


def _write_call(path, content):
    return Result("", Usage(), "m", "tool_use", [{"id": "w1", "name": "write_file",
                                                    "arguments": {"path": path, "content": content}}])


@unittest.skipUnless(STARTS, "no browser on this computer that starts headless")
class AtTheEndOfABuild(RunBase):
    """A real orchestrator run: the developer saves the site, then Bubs tests it in the browser."""

    def setUp(self):
        super().setUp()
        # These runs test what happens with running code on and "never ask". On a computer with no fence
        # (Windows CI) every command asks instead (2.0.0b54, test_app_fence_lock); here the fence is taken as set.
        fp = mock.patch("bubs_core.fence.available", return_value=True)
        fp.start()
        self.addCleanup(fp.stop)
        p = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        p.start()
        self.addCleanup(p.stop)
        self.ws = os.path.join(self.tmp, "ws")
        write(self.ws, {k: v for k, v in SITE.items() if k != "index.html"})
        B.register(self.tools, self.ws)
        self.journey_prompts, self.repair_prompts = [], []

    def answer(self, req):
        first = req.full_system() + req.messages[0]["content"]
        if "A browser test is following a customer journey" in first:
            self.repair_prompts.append(first)
            return json.dumps({"pick": "About"}) if "Gallery" in first else "{}"
        if "You test a web app the way its real users would" in first:
            self.journey_prompts.append(first)
            return json.dumps({"journeys": [ORDER, GALLERY]})
        if "ROLE: developer" in first and len(req.messages) == 1:
            return _write_call("index.html", SITE["index.html"])
        if "ROLE: critic" in first:
            return "VERDICT: PASS\nok"
        if "TASK: synthesis" in first:
            self.synthesis = first
            return "Here is the cafe."
        return "done"

    def run_plan(self, **kw):
        plan = {"goal": "Build a cafe ordering site", "tasks": [
            {"id": "t1", "role": "developer", "task": "the site"},
            {"id": "t2", "role": "critic", "task": "check", "deps": ["t1"]}]}
        return self.orch(Mock(responder=self.answer), **kw).run(plan)

    def test_with_running_code_on_bubs_tests_it_and_a_failed_journey_makes_the_run_partial(self):
        out = self.run_plan(run_check=True, synthesize=True)
        bt = out["browser_test"]
        self.assertTrue(bt["ran"], bt)
        self.assertEqual((bt["passed"], bt["journeys"]), (1, 2))
        self.assertEqual(out["status"], "partial")
        self.assertIn("PAGES BUBS FOUND", self.journey_prompts[0])
        self.assertIn("Chai Cafe", self.journey_prompts[0])
        self.assertIn("Browser test in", self.synthesis)
        self.assertIn("COULDN'T TEST: Customer looks at photos", self.synthesis)
        self.assertIn("not a fault found in the app", self.synthesis)
        rep = B.load(out["id"])
        self.assertEqual(rep["journeys"][0]["name"], "Customer orders chai")
        # the journeys call is on the run's bill like any other
        tasks = {r["task_id"] for r in self.db.q("SELECT task_id FROM usage WHERE run_id = ?", (out["id"],))}
        self.assertIn("browser-test", tasks)
        # and Finish this has the pages' problems to work on, but not the journey Bubs couldn't follow
        pre = finish.preview(self.db, out["id"])
        kinds = {g["kind"] for g in pre["gaps"]}
        self.assertTrue({"browser", "look"} <= kinds, pre["gaps"])
        self.assertNotIn("Customer looks at photos", pre["goal"])
        self.assertIn("in the same folder", pre["goal"])
        self.assertIn("Don't rename or reword buttons", pre["goal"])

    def test_a_guessed_link_is_matched_to_the_pages_own_words_by_one_small_call_on_the_bill(self):
        out = self.run_plan(run_check=True, synthesize=True)
        self.assertEqual(len(self.repair_prompts), 2, self.repair_prompts)        # the link, then the words to see
        self.assertIn("expected the page to show \u201cPhotos\u201d", self.repair_prompts[1])
        self.assertIn("wants to tap \u201cGallery\u201d", self.repair_prompts[0])
        self.assertIn("<<UNTRUSTED PAGE", self.repair_prompts[0])
        self.assertIn("- about", self.repair_prompts[0])
        gallery = B.load(out["id"])["journeys"][1]
        # the model's pick was a real link, so the step was taken; the page then didn't say "Photos"
        self.assertIn("the journey said \u201cGallery\u201d", gallery["steps"][1]["detail"])
        self.assertEqual(gallery["result"], "unsure")
        calls = self.db.q("SELECT COUNT(*) AS n FROM usage WHERE run_id = ? AND task_id = 'browser-test'", (out["id"],))
        self.assertGreaterEqual(calls[0]["n"], 2)        # the journeys call and the repair call

    def test_past_the_cost_limit_there_is_no_repair_call(self):
        o = self.orch(Mock(responder=self.answer), run_check=True)
        o._limited = lambda: True
        o.over_limit = lambda run_id, role=None, ahead=(0, 0.0): "run cost limit is reached"
        self.assertIsNone(o._journey_repair("r", {"kind": "click", "want": "x", "options": ["a"]}))
        self.assertEqual(self.repair_prompts, [])

    def test_off_nothing_is_started_or_opened(self):
        out = self.run_plan()
        self.assertNotIn("browser_test", out)
        self.assertEqual(self.journey_prompts, [])
        self.assertIsNone(B.load(out["id"]))

    def test_at_the_cost_limit_only_bubs_own_page_checks_run(self):
        o = self.orch(Mock(responder=self.answer), run_check=True, run_token_limit=10)
        # the team's work fits; the browser journeys call (no role) would not
        o.over_limit = lambda run_id, role=None, ahead=(0, 0.0): None if role else "run token limit (10) is reached"
        o._limited = lambda: True
        o._limit_stop = lambda *a: None
        out = o.run({"goal": "Build a cafe ordering site", "tasks": [{"id": "t1", "role": "developer", "task": "x"}]})
        rep = B.load(out["id"])
        self.assertIsNotNone(rep, [dict(r) for r in self.db.q("SELECT event, detail FROM trace WHERE run_id = ?", (out["id"],))])
        self.assertTrue(rep["ran"])
        self.assertEqual(rep["journeys"], [])
        self.assertIn("no journeys were tried: the run token limit", rep["journeys_note"])
        self.assertEqual(self.journey_prompts, [])
        self.assertTrue(rep["pages"])


class FinishGaps(Home):
    """The gaps come from Bubs' own records of the run, never from a model's summary."""

    def setUp(self):
        super().setUp()
        from bubs_core.db import Database
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.addCleanup(self.db.close)
        plan = {"goal": "Build a cafe", "workspace": "/w", "tasks": [
            {"id": "t1", "role": "developer", "task": "menu pages"}, {"id": "t2", "role": "developer", "task": "admin"},
            {"id": "t3", "role": "critic", "task": "review", "deps": ["t1", "t2"]}]}
        self.db.x("INSERT INTO runs(id, goal, status, plan_json, started_at) VALUES ('r1', 'Build a cafe', 'partial', ?, 'x')",
                  (json.dumps(plan),))
        for tid, role, status, reason, output in (
                ("t1", "developer", "done", None, "ok"),
                ("t2", "developer", "unfinished", "it used all 40 tool steps", "half"),
                ("t3", "critic", "done", None, "PASS t2: fine\nFIX t1: checkout says GST is included but adds it\nVERDICT: FIX")):
            self.db.x("INSERT INTO run_tasks(run_id, task_id, role, status, reason, output, attempts) VALUES "
                      "('r1', ?, ?, ?, ?, ?, 1)", (tid, role, status, reason, output))
        self.db.x("INSERT INTO trace(run_id, at, event, detail) VALUES ('r1', 'x', 'not_approved', ?)",
                  (json.dumps({"tasks": ["t1"]}),))
        self.db.x("INSERT INTO trace(run_id, at, event, detail) VALUES ('r1', 'x', 'code_check_run', ?)",
                  (json.dumps({"files": 3, "problems": ["src/a.js needs ./b, which doesn't exist"],
                               "start": {"ran": True, "started": True}}),))
        B._write(B.folder("r1"), {"ran": True, "problems": ["journey \u201cPay\u201d failed at \u201cTap Pay\u201d: gone"],
                                  "notes": ["/: hard to read"], "pages": [], "journeys": []})

    def test_every_kind_of_gap_is_listed_once_with_its_reason(self):
        g = finish.gaps(self.db, "r1")
        got = [(x["kind"], x["detail"]) for x in g]
        self.assertEqual(got, [
            ("task", "ended unfinished (it used all 40 tool steps)"),
            ("review", "checkout says GST is included but adds it"),
            ("code", "src/a.js needs ./b, which doesn't exist"),
            ("browser", "journey \u201cPay\u201d failed at \u201cTap Pay\u201d: gone"),
            ("look", "/: hard to read")])
        self.assertEqual(g[0]["what"], "developer: admin")

    def test_the_brief_asks_for_only_the_gaps_keeping_the_rest(self):
        pre = finish.preview(self.db, "r1")
        self.assertIn("Work only on the gaps", pre["goal"])
        self.assertIn("Keep everything that already works, the technology and the look", pre["goal"])
        self.assertIn("2. [critic's FIX for t1] checkout says GST", pre["goal"])

    def test_a_clean_run_has_nothing_to_finish_and_a_running_one_is_refused(self):
        self.db.x("INSERT INTO runs(id, goal, status, plan_json, started_at) VALUES ('r2', 'g', 'ok', '{}', 'x')")
        self.assertEqual(finish.preview(self.db, "r2"), {"run": "r2", "status": "ok", "gaps": [], "goal": None})
        self.db.x("INSERT INTO runs(id, goal, status, plan_json, started_at) VALUES ('r3', 'g', 'running', '{}', 'x')")
        from bubs_core import BubsError
        with self.assertRaises(BubsError):
            finish.preview(self.db, "r3")

    def test_an_empty_finish_run_is_not_offered_finish_again(self):
        # 1 Jan 2027: three Finish runs on an old build each ended at once as skipped, and each offered Finish
        # again, so it was pressed three times in 34 seconds.
        plan = {"goal": "Finish the earlier build (\u201cBuild a cafe\u201d) in the same folder.", "after": {"run": "r1"},
                "request": "Finish the earlier build (\u201cBuild a cafe\u201d) in the same folder.", "tasks": [
                    {"id": "t1", "role": "developer", "task": "fix"}]}
        self.db.x("INSERT INTO runs(id, goal, status, plan_json, started_at) VALUES ('r4', ?, 'skipped', ?, 'x')",
                  (plan["goal"], json.dumps(plan)))
        self.db.x("INSERT INTO run_tasks(run_id, task_id, role, status, reason, output, attempts) VALUES "
                  "('r4', 't1', 'developer', 'skipped', 'no output', '', 1)")
        pre = finish.preview(self.db, "r4")
        self.assertEqual((pre["gaps"], pre["goal"]), ([], None))
        self.assertIn("doesn't offer it again", pre["note"])
        self.assertTrue(finish.preview(self.db, "r1")["gaps"])      # an ordinary partial build still gets it


try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


@unittest.skipUnless(HAVE_WEB, "the web app's packages aren't installed")
class WebApp(Home):
    def setUp(self):
        super().setUp()
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.addCleanup(self.app.state.bubs.close)
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def wait(self, rid):
        for _ in range(300):
            r = self.c.get(f"/api/runs/{rid}", headers=self.h).json()
            if r["status"] not in ("running", "starting"):
                return r
            time.sleep(0.05)
        self.fail("run didn't end")

    def test_report_screenshots_and_finish_this_over_the_api(self):
        db = self.app.state.bubs.db
        ws = os.path.join(self.tmp, "proj")
        os.makedirs(ws)
        plan = {"goal": "Build a cafe", "workspace": ws, "tasks": [{"id": "t1", "role": "developer", "task": "x"}]}
        db.x("INSERT INTO runs(id, goal, status, plan_json, started_at, ended_at) VALUES "
             "('aaaaaaaaaaaa', 'Build a cafe', 'partial', ?, 'x', 'y')", (json.dumps(plan),))
        db.x("INSERT INTO run_tasks(run_id, task_id, role, status, reason, output, attempts) VALUES "
             "('aaaaaaaaaaaa', 't1', 'developer', 'unfinished', 'out of steps', 'half', 1)")
        B._write(B.folder("aaaaaaaaaaaa"), {"ran": True, "problems": ["/: broke"], "notes": [], "pages": [],
                                            "journeys": []})
        with open(os.path.join(B.folder("aaaaaaaaaaaa"), "01-home-phone.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\nfake")
        self.assertEqual(self.c.get("/api/runs/aaaaaaaaaaaa/browser", headers=self.h).json()["problems"], ["/: broke"])
        shot = self.c.get("/api/runs/aaaaaaaaaaaa/browser/01-home-phone.png", headers=self.h)
        self.assertEqual((shot.status_code, shot.headers["content-type"]), (200, "image/png"))
        for bad in ("../report.json", "report.json", "01-x.png.exe"):
            self.assertEqual(self.c.get(f"/api/runs/aaaaaaaaaaaa/browser/{bad}", headers=self.h).status_code, 404)
        self.assertEqual(self.c.get("/api/runs/bbbbbbbbbbbb/browser", headers=self.h).status_code, 404)
        pre = self.c.get("/api/runs/aaaaaaaaaaaa/finish", headers=self.h).json()
        self.assertEqual(len(pre["gaps"]), 2)
        r = self.c.post("/api/runs/aaaaaaaaaaaa/finish", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        new = r.json()
        self.assertIn("finishing", new, new)
        self.assertEqual((new["finishing"], new["gaps"]), ("aaaaaaaaaaaa", 2))
        done = self.wait(new["id"])
        p = json.loads(done["plan_json"])
        self.assertEqual(p["after"]["run"], "aaaaaaaaaaaa")
        self.assertEqual(os.path.realpath(p["workspace"]), os.path.realpath(ws))      # the same folder
        self.assertIn("Work only on the gaps", p.get("request") or p["goal"])

    def test_finish_refuses_a_run_with_nothing_left(self):
        db = self.app.state.bubs.db
        db.x("INSERT INTO runs(id, goal, status, plan_json, started_at) VALUES ('cccccccccccc', 'g', 'ok', '{}', 'x')")
        self.assertEqual(self.c.post("/api/runs/cccccccccccc/finish", headers=self.h).status_code, 409)


if __name__ == "__main__":
    unittest.main()
