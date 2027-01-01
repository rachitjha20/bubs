"""Bubs' own checks, made trustworthy (app 2.0.0b38).

The b36 yoga booking run (29 Dec 2026) built a working site, but Bubs' own checks were the weak part, and
Aditya chose "Fix the checks, then beta 9":
- the code check read the '1h' of express.static(..., { maxAge: '1h' }) as a missing folder, and a
  developer task went to proving it was a false alarm;
- read_file answers were cut at 8,000 characters without a word, so nobody saw the end of
  src/routes/admin.js and the critic called a working route "possibly missing";
- the browser test's journeys stopped at the booking form: booking a class, the site's main job, was
  never tried;
- QA's test bookings stayed in the handed-over data/studio.db.
Clearing test data must never touch data that was the user's own."""
import json
import shutil
import os
import sqlite3
import stat
import sys
import tempfile
import unittest
from unittest import mock

from test_app_browser_test import SITE, STARTS, Home, write
from test_app_provider_correctness import RunBase
from bubs_core import browsertest as B, codecheck, orchestrator as O, runcheck, tools as T
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock


# ---------------------------------------------------------------- 1. the code check's false alarm

class OptionsAreNotPaths(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="bubs-cc-")
        write(self.root, {"public/index.html": "<h1>Yoga</h1>", "src/views/.keep": ""})

    def problems(self, code):
        write(self.root, {"src/app.js": code})
        return codecheck.served_problems(self.root, "src/app.js", code)

    def test_the_booking_runs_static_line_is_not_a_missing_folder(self):
        code = ("const express = require('express'); const path = require('path'); const app = express();\n"
                "app.use(express.static(path.join(__dirname, '..', 'public'), { maxAge: '1h', etag: false }));\n"
                "app.use('/assets', express.static('public', { maxAge: \"1d\", index: 'index.html' }));\n")
        self.assertEqual(self.problems(code), [])

    def test_send_file_options_other_than_root_are_not_part_of_the_path(self):
        code = ("app.get('/', (q, r) => r.sendFile('index.html', { root: path.join(__dirname, '..', 'public'), "
                "maxAge: '1h' }));\n")
        self.assertEqual(self.problems(code), [])

    def test_a_folder_or_page_that_really_is_missing_is_still_found(self):
        code = ("app.use(express.static(path.join(__dirname, 'static'), { maxAge: '1h' }));\n"
                "app.get('/a', (q, r) => r.sendFile('book.html', { root: 'public', maxAge: '1h' }));\n")
        self.assertEqual(self.problems(code), ["src/app.js serves the folder static, which does not exist",
                                               "src/app.js serves public/book.html, which does not exist"])

    def test_commas_inside_quotes_and_brackets_stay_in_the_first_argument(self):
        self.assertEqual(codecheck._first_arg("path.join(a, 'b,c'), { x: [1, 2] }"), "path.join(a, 'b,c')")
        self.assertEqual(codecheck._first_arg("'only'"), "'only'")


# ---------------------------------------------------------------- 2. long files come in parts that say so

ADMIN = "".join(f"router.get('/admin/route{i}', handler{i}); // {'x' * 60}\n" for i in range(300)) + \
    "router.post('/admin/classes/:id/cancel', cancelClass);\n"


class LongFilesInParts(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="bubs-read-")
        write(self.ws, {"src/routes/admin.js": ADMIN, "short.js": "x = 1\n"})

    def read(self, **kw):
        with open(os.path.join(self.ws, "src/routes/admin.js"), encoding="utf-8") as f:
            text = f.read()
        return T.read_window(text, "src/routes/admin.js", **kw)

    def test_a_short_file_comes_whole_as_before(self):
        self.assertEqual(T.read_window("x = 1\n", "short.js"), "x = 1\n")

    def test_a_long_file_says_which_lines_it_shows_and_how_to_read_on(self):
        part = self.read()
        self.assertTrue(part.startswith("[src/routes/admin.js: lines 1 to "))
        self.assertIn("goes on", part)
        self.assertIn("before saying anything about what the rest of the file has or lacks", part)
        self.assertLessEqual(len(part), T.READ_CHARS + 600)
        self.assertNotIn("cancelClass", part)

    def test_reading_on_reaches_the_end_of_the_file_with_no_line_lost(self):
        seen, start = [], 1
        for _ in range(20):
            part = self.read(start_line=start)
            body = part.split("\n", 1)[1]
            nxt = None
            if "start_line=" in part.rsplit("\n", 1)[-1]:
                nxt = int(part.rsplit("start_line=", 1)[1].split(")")[0])
            seen += [ln for ln in body.split("\n") if ln.startswith("router.")]
            if nxt is None:
                self.assertTrue(part.endswith("[end of src/routes/admin.js]"))
                break
            start = nxt
        self.assertEqual(seen, ADMIN.strip("\n").split("\n"))
        self.assertIn("router.post('/admin/classes/:id/cancel', cancelClass);", seen)

    def test_the_tool_takes_start_line_and_a_cut_tool_answer_says_it_was_cut(self):
        from bubs_core.db import Database
        db = Database(os.path.join(self.ws, "b.db"))
        self.addCleanup(db.close)
        reg = T.builtin(T.Registry(db, "full"), self.ws)
        self.assertIn("start_line", reg.tools["read_file"].spec()["parameters"]["properties"])
        out = reg.call("read_file", {"path": "src/routes/admin.js", "start_line": 290})
        self.assertIn("cancelClass", out["result"])
        self.assertLess(len(O.tool_text(out)), O.TOOL_RESULT_CHARS)        # a part fits in a tool answer
        big = O.tool_text({"result": "y" * 20000})
        self.assertIn("Bubs cut this answer here", big)
        self.assertIn("Don't judge what isn't shown", big)


# ---------------------------------------------------------------- 3. test data stays out of the folder

# A tiny booking app: GET / shows the classes and a booking form, POST /book saves a booking in
# data/studio.db (made on first start, with the timetable) and shows the confirmation.
BOOKING = r'''
import http.server, os, socketserver, sqlite3, sys, urllib.parse
os.makedirs("data", exist_ok=True)
db = sqlite3.connect("data/studio.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS classes (id INTEGER PRIMARY KEY, name TEXT, spots INTEGER)")
db.execute("CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY, class_id INTEGER, name TEXT)")
if not db.execute("SELECT 1 FROM classes").fetchone():
    db.execute("INSERT INTO classes(name, spots) VALUES ('Morning Hatha', 8)")
db.commit()
PAGE = ("<!doctype html><meta name=viewport content='width=device-width'><title>Yoga</title><h1>Timetable</h1>"
        "{rows}<form method=post action=/book><label>Your name <input name=name required></label>"
        "<label>Class <select name=class_id>{opts}</select></label><button>Book my spot</button></form>")
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, html, code=200):
        b = html.encode(); self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path != "/": return self.send("<h1>Not found</h1>", 404)
        cls = db.execute("SELECT id, name, spots - (SELECT COUNT(*) FROM bookings b WHERE b.class_id = c.id) FROM classes c").fetchall()
        self.send(PAGE.format(rows="".join(f"<p>{n}: {s} spots left</p>" for _, n, s in cls),
                              opts="".join(f"<option value={i}>{n}</option>" for i, n, _ in cls)))
    def do_POST(self):
        f = urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
        db.execute("INSERT INTO bookings(class_id, name) VALUES (?, ?)", (f["class_id"][0], f["name"][0])); db.commit()
        self.send(f"<h1>You're booked, {f['name'][0]}</h1>")
class Server(http.server.ThreadingHTTPServer):
    def server_bind(self):      # no socket.getfqdn(): it can hang for a long time on the macOS CI runners
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]
Server(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
'''
NPM = """#!/bin/sh
case "$1" in
  install) mkdir -p node_modules/fake; echo "added 1 package"; exit 0;;
  run) if [ "$2" = test ]; then {py} -c "import sqlite3,os; os.makedirs('data',exist_ok=True); c=sqlite3.connect('data/studio.db'); c.execute('CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY, class_id INTEGER, name TEXT)'); c.execute(\\"INSERT INTO bookings(class_id, name) VALUES (1, 'QA Test')\\"); c.commit(); open('test-ran-here','w').write(os.getcwd())"; ls node_modules/fake >/dev/null || exit 3; echo "1 passing"; exit 0; fi; echo "ran $2"; exit 0;;
  start) exec {py} {serve} $PORT;;
esac
exit 2
"""


def bookings(path):
    c = sqlite3.connect(path)
    try:
        return [r[0] for r in c.execute("SELECT name FROM bookings ORDER BY id")]
    finally:
        c.close()


class BookingBase(Home):
    def setUp(self):
        super().setUp()
        # The stand-in npm and its server sit in a folder of their own, apart from Bubs' folder, like a real
        # install: the fence (2.0.0b54) opens a tool's own folder but never one that holds Bubs' folder.
        tools_dir = tempfile.mkdtemp(prefix="bubs-fake-npm-")
        self.addCleanup(shutil.rmtree, tools_dir, True)
        self.npm = os.path.join(tools_dir, "npm")
        serve = os.path.join(tools_dir, "booking.py")
        with open(serve, "w") as f:
            f.write(BOOKING)
        with open(self.npm, "w") as f:
            f.write(NPM.replace("{py}", sys.executable).replace("{serve}", serve))
        os.chmod(self.npm, os.stat(self.npm).st_mode | stat.S_IEXEC)
        self.ws = os.path.join(self.tmp, "ws")
        write(self.ws, {"package.json": json.dumps({"name": "yoga", "scripts": {"start": "node server.js",
                                                                                 "test": "node --test"}}),
                        "server.js": "// the app"})
        self.runner = runcheck.Runner(self.ws, npm=self.npm)
        self.addCleanup(self.runner.stop)



@unittest.skipIf(os.name == "nt", "the fake npm is a shell script")
class TestDataStaysOut(BookingBase):
    def own_data(self):
        """The studio's own database, there before Bubs ran anything: a real customer's booking."""
        os.makedirs(os.path.join(self.ws, "data"))
        path = os.path.join(self.ws, "data", "studio.db")
        c = sqlite3.connect(path)
        c.execute("CREATE TABLE classes (id INTEGER PRIMARY KEY, name TEXT, spots INTEGER)")
        c.execute("CREATE TABLE bookings (id INTEGER PRIMARY KEY, class_id INTEGER, name TEXT)")
        c.execute("INSERT INTO classes(name, spots) VALUES ('Evening Yin', 8)")
        c.execute("INSERT INTO bookings(class_id, name) VALUES (1, 'Real Customer')")
        c.commit()
        c.close()
        with open(path, "rb") as f:
            return path, f.read()

    def test_tests_run_in_a_scratch_copy_and_install_in_the_folder(self):
        self.assertTrue(self.runner.run_script("install")["ok"])
        self.assertTrue(os.path.isdir(os.path.join(self.ws, "node_modules", "fake")))
        out = self.runner.run_script("test")
        self.assertTrue(out["ok"], out)                                  # it found node_modules through the link
        self.assertIn("scratch copy", out["where"])
        self.assertFalse(os.path.exists(os.path.join(self.ws, "data")))  # QA's row never reached the folder
        self.assertFalse(os.path.exists(os.path.join(self.ws, "test-ran-here")))
        self.assertTrue(os.path.isdir(os.path.join(self.ws, "node_modules", "fake")))   # the link went, not this

    def test_bookings_made_while_testing_never_reach_the_users_own_data(self):
        path, before = self.own_data()
        st = self.runner.start(wait_seconds=10)
        self.assertTrue(st["started"], st)
        self.assertIn("answered HTTP 200", st["detail"])
        page = self.runner.open_page("/book", "POST", {"class_id": "1", "name": "QA Xss"})
        self.assertIn("You're booked, QA Xss", page["body"])
        self.assertIn("Real Customer", "".join(bookings(os.path.join(self.runner.scratch.path, "data", "studio.db"))))
        self.runner.stop()
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)                          # byte for byte as the studio left it
        self.assertEqual(bookings(path), ["Real Customer"])
        self.assertEqual([n for n in os.listdir(tempfile.gettempdir()) if n.startswith("bubs-try-") and
                          os.path.isdir(os.path.join(tempfile.gettempdir(), n, "data"))], [])

    def test_the_run_check_starts_the_app_in_a_copy_too(self):
        st = runcheck.start_check(self.ws, npm=self.npm, start_seconds=3)
        self.assertTrue(st["started"], st)
        self.assertFalse(os.path.exists(os.path.join(self.ws, "data", "studio.db")))

    def test_a_folder_too_big_to_copy_runs_in_place_and_says_so(self):
        with mock.patch.object(runcheck, "SCRATCH_MAX_FILES", 1):
            out = self.runner.run_script("test")
        self.assertIn("too big for a scratch copy", out["where"])
        self.assertEqual(bookings(os.path.join(self.ws, "data", "studio.db")), ["QA Test"])

    def test_only_database_files_the_run_made_are_moved_out_and_kept(self):
        path, before = self.own_data()
        snap = runcheck.data_files(self.ws)
        self.assertEqual(snap, {"data/studio.db"})
        write(self.ws, {"data/test.sqlite": "x", "data/test.sqlite-wal": "y", "seed/start.db": "kept on purpose"})
        dest = os.path.join(self.tmp, "moved")
        moved = runcheck.sweep_test_data(self.ws, snap, {"seed/start.db"}, dest)
        self.assertEqual(moved, ["data/test.sqlite", "data/test.sqlite-wal"])
        self.assertTrue(os.path.isfile(os.path.join(dest, "data", "test.sqlite")))
        self.assertTrue(os.path.isfile(os.path.join(self.ws, "seed", "start.db")))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)


# ---------------------------------------------------------------- 4. the browser test does the main job

FORM_PAGES = [{"title": "Yoga", "fields": [{"name": "Your name", "type": "text"}]}]
LOOKS = {"name": "Customer looks at the booking form", "steps": [{"go": "/"}, {"click": "Book"}, {"see": "Your name"}]}
BOOKS = {"name": "Customer books a class", "steps": [
    {"go": "/"}, {"fill": "Your name", "with": "Test Person"}, {"choose": "Class", "with": "Morning Hatha"},
    {"click": "Book my spot"}, {"see": "You're booked, Test Person"}]}


class LocalServerNeedsNoName(unittest.TestCase):
    """http.server looks up the computer's full name when it binds, which hung the macOS CI runner long enough
    for Firefox to give up on the page (main 0159814). Bubs' own static site server must not do it."""

    def test_the_static_server_starts_without_a_name_lookup(self):
        import socket
        folder = tempfile.mkdtemp(prefix="bubs-static-")
        write(folder, {"index.html": "<h1>Yoga</h1>"})
        with mock.patch.object(socket, "getfqdn", side_effect=AssertionError("getfqdn was called")):
            srv = B._static_server(folder)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with runcheck._local().open(f"http://127.0.0.1:{srv.server_address[1]}/", timeout=5) as r:
            self.assertIn(b"Yoga", r.read())


class MainJob(unittest.TestCase):
    def test_a_journey_sends_a_form_only_when_it_fills_and_then_presses(self):
        self.assertFalse(B.sends_form(LOOKS))
        self.assertTrue(B.sends_form(BOOKS))
        self.assertFalse(B.sends_form({"steps": [{"click": "Book"}, {"fill": "Name", "with": "x"}]}))

    def test_the_prompt_asks_for_the_main_job_first(self):
        self.assertIn("The FIRST journey does the main job", B.JOURNEY_PROMPT)
        self.assertIn("Looking at a form is not trying it", B.JOURNEY_PROMPT)

    def test_a_report_whose_journeys_never_sent_a_form_says_the_main_job_was_not_tried(self):
        rep = {"ran": True, "browser": "Chrome", "forms": True, "pages": [], "problems": [], "notes": [],
               "journeys": [{"name": "Looks", "ok": True, "steps": [], "sends_form": False}], "passed": 1}
        self.assertIs(B.tried_main_job(rep), False)
        rep["untried"] = "no journey filled in a form and sent it"
        self.assertIn("NOT TRIED: no journey filled in a form", B.summary(rep))
        rep["journeys"].append({"name": "Books", "ok": True, "steps": [], "sends_form": True})
        self.assertIs(B.tried_main_job(rep), True)
        self.assertIsNone(B.tried_main_job({"forms": False}))


class JourneysAskedAgain(RunBase):
    """When the model's journeys only look at the form, Bubs asks once more for one that sends it."""

    def answer(self, req):
        self.calls.append(req)
        if len(req.messages) == 1:
            return json.dumps({"journeys": [LOOKS]})
        return json.dumps({"journeys": [BOOKS, LOOKS]})

    def journeys(self, maps):
        self.calls = []
        o = self.orch(Mock(responder=self.answer))
        run_id = "r1"
        return o._journeys(run_id, {"goal": "Build a yoga booking site"}, {}, maps)

    def test_once_more_when_no_journey_sends_a_form(self):
        js, note = self.journeys(FORM_PAGES)
        self.assertEqual(len(self.calls), 2)
        self.assertIn("None of these journeys fills in a form", self.calls[1].messages[-1]["content"])
        self.assertEqual(js[0]["name"], "Customer books a class")

    def test_not_asked_again_when_the_app_has_no_form(self):
        js, note = self.journeys([{"title": "About", "fields": []}])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(js[0]["name"], LOOKS["name"])


@unittest.skipUnless(STARTS, "no browser on this computer that starts headless")
@unittest.skipIf(os.name == "nt", "the fake npm is a shell script")
class TryInBrowser(BookingBase):
    """QA walks a booking through the running app in a real browser, and the booking stays in the copy."""

    def test_qa_books_a_class_in_the_browser_and_the_folder_has_no_booking(self):
        from bubs_core.db import Database
        fp = mock.patch("bubs_core.fence.available", return_value=True)   # "never ask" as on a fenced computer
        fp.start()
        self.addCleanup(fp.stop)
        db = Database(os.path.join(self.tmp, "b.db"))
        self.addCleanup(db.close)
        reg = T.builtin(T.Registry(db, "full"), self.ws)
        runcheck.register_team(reg, self.ws, runner=self.runner)
        B.register_team(reg, self.runner)
        call = lambda name, args: reg.call(name, args, ask_mode="never")  # noqa: E731
        self.assertIn("not running", call("try_in_browser", {"steps": BOOKS["steps"]})["result"]["detail"])
        st = call("start_app_for_testing", {})["result"]
        self.assertIn("answered HTTP 200", st["detail"])
        out = call("try_in_browser", {"steps": BOOKS["steps"], "name": BOOKS["name"]})["result"]
        self.assertTrue(out["ran"], out)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["steps"][-1]["detail"], "the page shows \"You're booked, Test Person\"")
        bad = call("try_in_browser", {"steps": [{"go": "/"}, {"click": "Pay now"}, {"see": "Paid"}]})["result"]
        self.assertFalse(bad["ok"])
        self.assertIn("nothing to click that says \"Pay now\"", bad["steps"][-1]["detail"])
        call("stop_app", {})
        self.assertFalse(os.path.exists(os.path.join(self.ws, "data", "studio.db")))


def _write_call(path, content):
    return Result("", Usage(), "m", "tool_use", [{"id": "w1", "name": "write_file",
                                                    "arguments": {"path": path, "content": content}}])


@unittest.skipUnless(STARTS, "no browser on this computer that starts headless")
class RunEnd(RunBase):
    """A whole run with running code on: the site is tried end to end and test databases are moved out."""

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
        with open(os.path.join(self.ws, "studio.db"), "wb") as f:
            f.write(b"the user's own")
        B.register(self.tools, self.ws)
        self.prompts = []

    def answer(self, req):
        first = req.full_system() + req.messages[0]["content"]
        if "You test a web app the way its real users would" in first:
            self.prompts.append(req.messages[-1]["content"])
            looks = {"name": "Looks at checkout", "steps": [{"go": "/checkout.html"}, {"see": "Checkout"}]}
            orders = {"name": "Customer orders chai", "steps": [
                {"go": "/checkout.html"}, {"fill": "Your name", "with": "Test Customer"},
                {"choose": "Table", "with": "T2"}, {"click": "Place order"}, {"see": "Order confirmed"}]}
            return json.dumps({"journeys": [looks] if len(req.messages) == 1 else [orders]})
        if "ROLE: developer" in first and len(req.messages) == 1:
            write(self.ws, {"data/qa-test.db": "rows a test left"})     # as if a test run in the folder made it
            return _write_call("index.html", SITE["index.html"])
        if "ROLE: critic" in first:
            return "VERDICT: PASS\nok"
        if "TASK: synthesis" in first:
            return "Here is the cafe."
        return "done"

    def test_the_main_form_is_sent_and_new_test_databases_leave_the_folder(self):
        o = self.orch(Mock(responder=self.answer), run_check=True, synthesize=True)
        out = o.run({"goal": "Build a cafe ordering site", "tasks": [
            {"id": "t1", "role": "developer", "task": "the site"},
            {"id": "t2", "role": "critic", "task": "check", "deps": ["t1"]}]})
        self.assertEqual(len(self.prompts), 2, self.prompts)
        rep = B.load(out["id"])
        self.assertTrue(rep["journeys"][0]["ok"], rep["journeys"][0])
        self.assertTrue(rep["journeys"][0]["sends_form"])
        self.assertNotIn("untried", rep)
        self.assertFalse(os.path.exists(os.path.join(self.ws, "data", "qa-test.db")))
        with open(os.path.join(self.ws, "studio.db"), "rb") as f:
            self.assertEqual(f.read(), b"the user's own")
        self.assertIn("Test data taken out", out["final"]["output"])
        self.assertIn("data/qa-test.db", out["final"]["output"])
        kept = os.path.join(self.tmp, "home", "test-data", out["id"])
        self.assertTrue(os.path.isdir(kept))


if __name__ == "__main__":
    unittest.main()
