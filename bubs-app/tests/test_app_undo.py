"""2.0.0b40: see what a request changed in its folder, and undo it. People asked AI builders for both (the
30 Dec research), and Bubs had neither. Undo must never lose a person's own later edit, nor touch a file Bubs
didn't change; projects need not be git repositories. Local only: a mock model and a temporary folder."""
import json
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, changes
from bubs_core import tools as T
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock
from bubs_core.usage import Ledger

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


def writer(calls, after=None):
    """A developer that makes the given tool calls in its first reply, then says it's done. after(): run on
    the next reply, before answering (to change the folder the way a command or the person would)."""
    state = {"n": 0}

    def responder(req):
        state["n"] += 1
        if state["n"] == 1:
            return Result("", Usage(), tool_calls=[{"id": str(i), "name": n, "arguments": a} for i, (n, a) in enumerate(calls)])
        if after and state["n"] == 2:
            after()
        return "Done."
    return Mock(responder=responder)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-undo-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)
        self.ws = os.path.realpath(os.path.join(self.tmp, "ws"))
        self.tools = T.builtin(T.Registry(self.db, "full", approver=lambda tool, args: True), self.ws, self.store)
        self.put("a.txt", "one\ntwo\nthree\n")
        self.put("b.txt", "the person's notes\n")
        self.put("keep.txt", "Bubs never touches this\n")

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, rel, text):
        p = os.path.join(self.ws, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:      # line ends as write_file makes them (CRLF on Windows)
            f.write(text)

    def get(self, rel):
        with open(os.path.join(self.ws, rel), encoding="utf-8") as f:
            return f.read()

    def has(self, rel):
        return os.path.lexists(os.path.join(self.ws, rel))

    def run_with(self, calls, after=None):
        o = Orchestrator(Catalog(), writer(calls, after), self.db, self.store, self.ledger, tools=self.tools,
                         streaming=False, revise=False, synthesize=False)
        r = o.run({"goal": "g", "tasks": [{"id": "a", "role": "developer", "task": "build", "deps": []}]})
        return r["id"]

    BUILD = [("write_file", {"path": "a.txt", "content": "one\nTWO\nthree\nfour\n"}),
             ("write_file", {"path": "src/new/app.js", "content": "console.log(1)\n"}),
             ("delete_file", {"path": "b.txt"})]


class ChangeViewTest(Base):
    def test_what_a_request_changed(self):
        rid = self.run_with(self.BUILD)
        s = changes.summary(self.db, rid)
        files = {f["path"]: f for f in s["files"]}
        self.assertEqual(set(files), {"a.txt", "src/new/app.js", "b.txt"})
        self.assertEqual(files["a.txt"]["change"], "changed")
        self.assertEqual((files["a.txt"]["added_lines"], files["a.txt"]["removed_lines"]), (2, 1))
        self.assertEqual(files["src/new/app.js"]["change"], "added")
        self.assertEqual(files["b.txt"]["change"], "deleted")
        self.assertEqual(s["counts"], {"added": 1, "changed": 1, "deleted": 1})
        self.assertEqual(s["state"], "changes")
        self.assertEqual(sorted(s["can_undo"]), ["a.txt", "b.txt", "src/new/app.js"])
        self.assertEqual({f["path"] for f in s["folders"]}, {"src", "src/new"})
        self.assertTrue(all(f["by"] == "developer:a" for f in s["files"]))
        self.assertTrue(s["other"]["checked"])
        self.assertEqual(s["other"]["files"], [])
        d = changes.diff(self.db, rid, "a.txt")
        self.assertIn("-two", d["diff"])
        self.assertIn("+TWO", d["diff"])
        self.assertIn("+four", d["diff"])
        self.assertIn("-the person's notes", changes.diff(self.db, rid, "b.txt")["diff"])
        with self.assertRaises(BubsError):
            changes.diff(self.db, rid, "keep.txt")

    def test_a_file_written_back_unchanged_is_not_a_change(self):
        rid = self.run_with([("write_file", {"path": "a.txt", "content": "one\ntwo\nthree\n"})])
        self.assertEqual(changes.summary(self.db, rid)["files"], [])
        self.assertEqual(changes.summary(self.db, rid)["state"], "none")

    def test_files_changed_by_a_command_or_the_person_are_listed_but_not_undone(self):
        rid = self.run_with(self.BUILD[:1], after=lambda: (self.put("package-lock.json", "{}"),
                                                           self.put("keep.txt", "edited by the person\n")))
        s = changes.summary(self.db, rid)
        self.assertEqual({f["path"]: f["change"] for f in s["other"]["files"]},
                         {"package-lock.json": "added", "keep.txt": "changed"})
        out = changes.undo(self.db, rid)
        self.assertEqual(out["restored"], ["a.txt"])
        self.assertEqual(self.get("keep.txt"), "edited by the person\n")
        self.assertTrue(self.has("package-lock.json"))

    def test_tool_folders_are_not_listed(self):
        rid = self.run_with(self.BUILD[:1], after=lambda: self.put("node_modules/x/index.js", "1"))
        self.assertEqual(changes.summary(self.db, rid)["other"]["files"], [])

    def test_no_record_for_an_unknown_run(self):
        self.assertIsNone(changes.summary(self.db, "nope"))
        with self.assertRaises(BubsError):
            changes.undo(self.db, "nope")


class UndoTest(Base):
    def test_undo_puts_everything_back_and_leaves_the_rest_alone(self):
        rid = self.run_with(self.BUILD)
        out = changes.undo(self.db, rid)
        self.assertEqual(sorted(out["restored"]), ["a.txt", "b.txt"])
        self.assertIn("src/new/app.js", out["removed"])
        self.assertEqual(out["skipped"], [])
        self.assertEqual(self.get("a.txt"), "one\ntwo\nthree\n")
        self.assertEqual(self.get("b.txt"), "the person's notes\n")
        self.assertFalse(self.has("src"))           # the folders Bubs made, empty again, are gone
        self.assertEqual(self.get("keep.txt"), "Bubs never touches this\n")
        s = changes.summary(self.db, rid)
        self.assertEqual(s["state"], "undone")
        self.assertEqual(s["can_undo"], [])
        self.assertEqual(s["redo"], out["undo"])

    def test_redo_takes_the_undo_back(self):
        rid = self.run_with(self.BUILD)
        changes.undo(self.db, rid)
        changes.redo(self.db, rid)
        self.assertEqual(self.get("a.txt"), "one\nTWO\nthree\nfour\n")
        self.assertEqual(self.get("src/new/app.js"), "console.log(1)\n")
        self.assertFalse(self.has("b.txt"))
        s = changes.summary(self.db, rid)
        self.assertEqual(s["state"], "changes")
        self.assertIsNone(s["redo"])
        changes.undo(self.db, rid)                  # and it can be undone again
        self.assertEqual(self.get("a.txt"), "one\ntwo\nthree\n")
        with self.assertRaises(BubsError):
            changes.redo(self.db, "nope")

    def test_a_file_the_person_edited_since_is_kept(self):
        rid = self.run_with(self.BUILD)
        self.put("a.txt", "my own edit\n")
        out = changes.undo(self.db, rid)
        self.assertEqual([s["path"] for s in out["skipped"]], ["a.txt"])
        self.assertTrue(out["skipped"][0]["changed_since"])
        self.assertEqual(self.get("a.txt"), "my own edit\n")
        self.assertEqual(self.get("b.txt"), "the person's notes\n")     # the rest went back
        s = changes.summary(self.db, rid)
        self.assertEqual(s["state"], "partly-undone")
        self.assertEqual(s["changed_since"], ["a.txt"])
        a = [f for f in s["files"] if f["path"] == "a.txt"][0]
        self.assertFalse(a["can_undo"])
        self.assertEqual(a["now"], "changed-since")

    def test_undo_anyway_keeps_the_persons_version_for_redo(self):
        rid = self.run_with(self.BUILD)
        self.put("a.txt", "my own edit\n")
        changes.undo(self.db, rid, paths=["a.txt"], anyway=["a.txt"])
        self.assertEqual(self.get("a.txt"), "one\ntwo\nthree\n")
        self.assertFalse(self.has("b.txt"))          # only the path asked for
        changes.redo(self.db, rid)
        self.assertEqual(self.get("a.txt"), "my own edit\n")   # nothing the person wrote is lost

    def test_a_new_file_the_person_edited_is_not_deleted(self):
        rid = self.run_with(self.BUILD)
        self.put("src/new/app.js", "my code\n")
        self.put("src/new/mine.js", "also mine\n")
        out = changes.undo(self.db, rid)
        self.assertEqual(self.get("src/new/app.js"), "my code\n")
        self.assertTrue(self.has("src/new/mine.js"))
        self.assertNotIn("src/", out["removed"])

    def test_a_folder_with_the_persons_files_stays(self):
        rid = self.run_with(self.BUILD)
        self.put("src/mine.txt", "mine\n")
        changes.undo(self.db, rid)
        self.assertFalse(self.has("src/new"))
        self.assertEqual(self.get("src/mine.txt"), "mine\n")

    def test_a_later_request_on_the_same_file(self):
        first = self.run_with(self.BUILD[:1])
        second = self.run_with([("write_file", {"path": "a.txt", "content": "second\n"})])
        out = changes.undo(self.db, first)
        self.assertEqual([s["path"] for s in out["skipped"]], ["a.txt"])
        self.assertEqual(self.get("a.txt"), "second\n")
        changes.undo(self.db, second)
        self.assertEqual(self.get("a.txt"), "one\nTWO\nthree\nfour\n")
        changes.undo(self.db, first)                 # now it is as the first left it
        self.assertEqual(self.get("a.txt"), "one\ntwo\nthree\n")

    def test_a_file_written_twice_goes_back_to_before_the_first(self):
        rid = self.run_with([("write_file", {"path": "a.txt", "content": "x\n"}),
                             ("write_file", {"path": "a.txt", "content": "y\n"})])
        changes.undo(self.db, rid)
        self.assertEqual(self.get("a.txt"), "one\ntwo\nthree\n")

    def test_binary_and_large_files(self):
        with open(os.path.join(self.ws, "logo.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n\0\0data")
        big = os.path.join(self.ws, "big.bin")
        with open(big, "wb") as f:
            f.write(b"x" * (changes.KEEP_BYTES + 10))
        rid = self.run_with([("delete_file", {"path": "logo.png"}), ("delete_file", {"path": "big.bin"}),
                             ("write_file", {"path": "huge.txt", "content": "y" * (changes.KEEP_BYTES + 10)})])
        s = changes.summary(self.db, rid)
        files = {f["path"]: f for f in s["files"]}
        self.assertFalse(files["logo.png"]["text"])
        self.assertFalse(files["big.bin"]["can_undo"])
        self.assertIn("too large", files["big.bin"]["why"])
        self.assertTrue(files["huge.txt"]["can_undo"])         # a new big file can still be removed
        self.assertIn("nothing to show line by line", changes.diff(self.db, rid, "logo.png")["note"])
        out = changes.undo(self.db, rid)
        with open(os.path.join(self.ws, "logo.png"), "rb") as f:
            self.assertEqual(f.read(), b"\x89PNG\r\n\x1a\n\0\0data")
        self.assertFalse(self.has("huge.txt"))
        self.assertEqual([x["path"] for x in out["skipped"]], ["big.bin"])

    def test_undo_never_leaves_the_folder(self):
        rid = self.run_with(self.BUILD[:1])
        self.db.x("UPDATE file_changes SET path = '../outside.txt' WHERE set_id = ?", (rid,))
        out = changes.undo(self.db, rid)
        self.assertEqual(out["restored"], [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "outside.txt")))

    def test_a_running_request_cant_be_undone(self):
        rec = self.tools.changes
        self.db.x("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES (?,?,?,?,?,?,?)",
                  ("r1", "g", "mock", "m", "running", "2026-12-30T00:00:00Z", "{}"))
        rec.begin("r1", self.ws)
        self.tools.call("write_file", {"path": "a.txt", "content": "x"})
        self.assertTrue(changes.summary(self.db, "r1")["running"])
        with self.assertRaises(BubsError):
            changes.undo(self.db, "r1")
        # A run stopped by a crash is marked by recovery, and can then be undone.
        self.db.x("UPDATE runs SET status = 'interrupted' WHERE id = 'r1'")
        changes.undo(self.db, "r1")
        self.assertEqual(self.get("a.txt"), "one\ntwo\nthree\n")

    def test_no_record_outside_a_run(self):
        self.tools.call("write_file", {"path": "a.txt", "content": "x"})
        self.assertEqual(self.db.q("SELECT COUNT(*) FROM file_changes")[0][0], 0)

    def test_a_retry_keeps_the_first_before(self):
        rec = self.tools.changes
        rec.begin("r2", self.ws)
        self.tools.call("write_file", {"path": "a.txt", "content": "first try\n"})
        rec.end("r2")
        rec.begin("r2", self.ws)                    # the retry of the same run
        self.tools.call("write_file", {"path": "a.txt", "content": "second try\n"})
        rec.end("r2")
        changes.undo(self.db, "r2")
        self.assertEqual(self.get("a.txt"), "one\ntwo\nthree\n")


class CliUndoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-undocli-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_core.app import Bubs
        self.ws = os.path.join(self.tmp, "proj")
        os.makedirs(self.ws)
        with open(os.path.join(self.ws, "a.txt"), "w") as f:
            f.write("old\n")
        b = Bubs()
        b.use_workspace(self.ws)
        b.tools.mode = "full"
        b.tools.changes.begin("abcdef012345", b.tools.workspace)
        b.tools.call("write_file", {"path": "a.txt", "content": "new\n"})
        b.tools.changes.end("abcdef012345")
        b.close()

    def tearDown(self):
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cli(self, *argv):
        from bubs_core import cli
        out = []
        code = cli.main(list(argv), ask=lambda q: "", say=out.append)
        return code, "\n".join(out)

    def test_changes_undo_redo(self):
        code, out = self.cli("changes", "abcdef012345")
        self.assertEqual(code, 0, out)
        self.assertIn("changed  a.txt +1 -1", out)
        self.assertIn("+new", self.cli("changes", "abcdef012345", "a.txt")[1])
        self.assertIn("put back  a.txt", self.cli("undo", "abcdef012345")[1])
        with open(os.path.join(self.ws, "a.txt")) as f:
            self.assertEqual(f.read(), "old\n")
        self.assertIn("Redo with: redo abcdef012345", self.cli("changes", "abcdef012345")[1])
        self.cli("redo", "abcdef012345")
        with open(os.path.join(self.ws, "a.txt")) as f:
            self.assertEqual(f.read(), "new\n")
        self.assertEqual(self.cli("changes", "000000000000")[0], 1)


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class WebUndoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-undoweb-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}
        self.ws = os.path.realpath(os.path.join(self.tmp, "proj"))
        os.makedirs(self.ws)
        with open(os.path.join(self.ws, "index.html"), "w") as f:
            f.write("<h1>old</h1>\n")
        self.b.use_workspace(self.ws)
        self.b.tools.mode = "full"         # the saves below need no yes
        rec = self.b.tools.changes
        rec.begin("abcdef012345", self.ws)
        self.b.tools.call("write_file", {"path": "index.html", "content": "<h1>new</h1>\n"}, actor="developer:t2")
        self.b.tools.call("write_file", {"path": "css/site.css", "content": "body{}\n"}, actor="designer:t1")
        rec.end("abcdef012345")

    def tearDown(self):
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_view_diff_undo_redo(self):
        r = self.c.get("/api/runs/abcdef012345/changes", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["counts"], {"added": 1, "changed": 1, "deleted": 0})
        d = self.c.get("/api/runs/abcdef012345/changes/diff", params={"path": "index.html"}, headers=self.h).json()
        self.assertIn("+<h1>new</h1>", d["diff"])
        r = self.c.post("/api/runs/abcdef012345/undo", json={}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["changes"]["state"], "undone")
        with open(os.path.join(self.ws, "index.html")) as f:
            self.assertEqual(f.read(), "<h1>old</h1>\n")
        self.assertFalse(os.path.exists(os.path.join(self.ws, "css")))
        r = self.c.post("/api/runs/abcdef012345/redo", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(os.path.exists(os.path.join(self.ws, "css", "site.css")))
        audit = [a["action"] for a in self.b.tools.log()]
        self.assertIn("undo", audit)
        self.assertIn("redo", audit)

    def test_refused_while_a_run_goes_and_bad_input(self):
        self.app.state.run_state["running"] = "fffffffffff0"
        self.assertEqual(self.c.post("/api/runs/abcdef012345/undo", json={}, headers=self.h).status_code, 409)
        self.app.state.run_state["running"] = None
        self.assertEqual(self.c.post("/api/runs/abcdef012345/undo", json={"paths": "x"}, headers=self.h).status_code, 400)
        self.assertEqual(self.c.post("/api/runs/abcdef012345/undo", json={"paths": ["nope.txt"]}, headers=self.h).status_code, 404)
        self.assertEqual(self.c.get("/api/runs/000000000000/changes", headers=self.h).status_code, 404)
        self.assertEqual(self.c.post("/api/runs/abcdef012345/undo", json={}).status_code in (401, 403), True)

    def test_a_run_cant_start_while_undoing(self):
        self.app.state.run_state["undoing"] = True
        r = self.c.post("/api/runs", json={"goal": "write a haiku"}, headers=self.h)
        self.assertEqual(r.status_code, 409)
        self.app.state.run_state["undoing"] = False


if __name__ == "__main__":
    unittest.main()
