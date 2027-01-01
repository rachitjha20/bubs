"""2.0.0b27: a client can pick the folder one run works in (Bubs Desktop asks where to save files). The
folder is checked, kept with the run, shown with a tool's approval, and never carries over to a run that
picked none."""
import os
import shutil
import tempfile
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError
from bubs_core import tools as T

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


class CheckWorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-ws-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_folder_or_a_new_one_inside_a_folder(self):
        self.assertEqual(T.check_workspace(self.tmp), os.path.realpath(self.tmp))
        new = os.path.join(self.tmp, "cafe")
        self.assertEqual(T.check_workspace(new), os.path.realpath(new))

    def test_refused(self):
        f = os.path.join(self.tmp, "file.txt")
        open(f, "w").close()
        for bad in ["", "relative/path", os.path.abspath(os.sep), os.path.expanduser("~"), f, os.path.join(self.tmp, "a", "b"), 5, None,
                    "x" * 2000]:
            with self.subTest(bad=bad), self.assertRaises(BubsError):
                T.check_workspace(bad)


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class RunFolderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-wsapp-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def tearDown(self):
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, body, status=200):
        r = self.c.post("/api/runs", headers=self.h, json=body)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def wait(self, rid):
        for _ in range(200):
            if not self.app.state.bubs.orch.run_lock.locked() and self.c.get(f"/api/runs/{rid}", headers=self.h).json().get("status") not in ("running", "starting"):
                return
            time.sleep(0.05)

    def test_the_run_uses_and_keeps_its_folder(self):
        folder = os.path.join(self.tmp, "cafe")
        rid = self.start({"goal": "Write a menu", "workspace": folder})["id"]
        self.wait(rid)
        self.assertEqual(self.b.tools.workspace, os.path.realpath(folder))
        self.assertTrue(os.path.isdir(folder))
        runs = self.c.get("/api/runs", headers=self.h).json()
        self.assertEqual(runs[0]["workspace"], os.path.realpath(folder))
        # A run that picks no folder goes back to the configured one: one chat's folder never leaks.
        rid2 = self.start({"goal": "Another thing"})["id"]
        self.wait(rid2)
        self.assertEqual(self.b.tools.workspace, self.b.cfg["workspace"])

    def test_a_bad_folder_is_refused_before_anything_runs(self):
        root = os.path.abspath(os.sep)       # "/" here, "C:\\" on Windows (where "/" alone isn't a full path)
        r = self.c.post("/api/runs", headers=self.h, json={"goal": "x", "workspace": root})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("not the whole disk", r.text)
        self.assertEqual(self.c.get("/api/runs", headers=self.h).json(), [])

    def test_a_tool_approval_names_the_folder(self):
        folder = os.path.realpath(os.path.join(self.tmp, "site"))
        self.b.use_workspace(folder)
        import threading
        done = {}
        tool = self.b.tools.tools["write_file"]
        th = threading.Thread(target=lambda: done.update(ok=self.b.tools.approver(tool, {"path": "index.html", "content": "<h1>Hi</h1>"}, lambda: False)))
        th.start()
        for _ in range(100):
            a = self.c.get("/api/approvals", headers=self.h).json()
            if a:
                break
            time.sleep(0.02)
        self.assertEqual(a[0]["folder"], folder)
        self.assertEqual(a[0]["detail"], {"path": "index.html", "content": "<h1>Hi</h1>"})
        self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": False})
        th.join(5)
        self.assertFalse(done["ok"])


    def ask_in_bg(self, tool_name, args):
        import threading
        out = {}
        tool = self.b.tools.tools[tool_name]
        th = threading.Thread(target=lambda: out.update(ok=self.b.tools.approver(tool, args, lambda: False)))
        th.start()
        for _ in range(150):
            a = self.c.get("/api/approvals", headers=self.h).json()
            if a or not th.is_alive():
                break
            time.sleep(0.02)
        return th, out, a

    def test_allow_file_saves_for_the_run(self):
        self.b.use_workspace(os.path.join(self.tmp, "build"))
        st = self.app.state.run_state      # pretend a run holds the slot, as it does while tools run
        st["running"] = "run1"
        th, out, a = self.ask_in_bg("write_file", {"path": "a.js", "content": "x"})
        self.assertTrue(a[0]["run_scope"])
        r = self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": True, "scope": "run"})
        self.assertEqual(r.status_code, 200, r.text)
        th.join(5)
        self.assertTrue(out["ok"])
        # The next save in the same run doesn't ask.
        th, out, a = self.ask_in_bg("write_file", {"path": "b.js", "content": "y"})
        th.join(5)
        self.assertTrue(out["ok"])
        self.assertEqual(a, [])
        # A delete still asks, and can't be allowed for the run.
        th, out, a = self.ask_in_bg("delete_file", {"path": "a.js"})
        self.assertFalse(a[0]["run_scope"])
        r = self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": True, "scope": "run"})
        self.assertEqual(r.status_code, 400)
        self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": False})
        th.join(5)
        self.assertFalse(out["ok"])
        # A new run asks again.
        st["running"] = "run2"
        th, out, a = self.ask_in_bg("write_file", {"path": "c.js", "content": "z"})
        self.assertEqual(len(a), 1)
        self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": False})
        th.join(5)
        st["running"] = None


    def test_a_picked_folder_saves_and_replaces_files_without_asking_but_deletes_ask(self):
        folder = os.path.join(self.tmp, "shop")
        os.makedirs(folder)
        with open(os.path.join(folder, "old.txt"), "w") as f:
            f.write("mine")
        import unittest.mock as um
        # Hold the run in planning so the grant can be checked while the run owns the slot.
        gate = __import__("threading").Event()
        real = self.b.orch.run
        with um.patch.object(self.b.orch, "run", side_effect=lambda p, run_id=None: gate.wait(5) or real(p, run_id=run_id)):
            rid = self.start({"goal": "Build the shop", "workspace": folder, "save_files": True,
                              "tech": {"choice": "node-sqlite"}})["id"]
            th, out, a = self.ask_in_bg("write_file", {"path": "new.js", "content": "x"})
            th.join(5)
            self.assertTrue(out["ok"])
            self.assertEqual(a, [])
            # Replacing a file goes ahead too (2.0.0b31: one yes covers the build's file saves), and the file
            # that was there is kept in Bubs' own folder first.
            th, out, a = self.ask_in_bg("write_file", {"path": "old.txt", "content": "replaced"})
            th.join(5)
            self.assertTrue(out["ok"])
            self.assertEqual(a, [])
            self.assertIsInstance(out["ok"], T.Granted)
            kept = os.path.join(os.environ["BUBS_HOME"], "replaced", rid, "old.txt")
            with open(kept, encoding="utf-8") as f:
                self.assertEqual(f.read(), "mine")
            # Outside the folder is never covered (the tool refuses it anyway).
            th, out, a = self.ask_in_bg("write_file", {"path": "../escape.txt", "content": "x"})
            self.assertEqual(len(a), 1)
            self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": False})
            th.join(5)
            self.assertFalse(out["ok"])
            th, out, a = self.ask_in_bg("delete_file", {"path": "old.txt"})
            self.assertEqual(len(a), 1)                  # and so does a delete
            self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": False})
            th.join(5)
            gate.set()
            self.wait(rid)

    def test_save_files_without_a_folder_grants_nothing(self):
        rid = self.start({"goal": "x", "save_files": True})["id"]
        self.wait(rid)
        self.app.state.run_state["running"] = rid
        th, out, a = self.ask_in_bg("write_file", {"path": "n.txt", "content": "x"})
        self.assertEqual(len(a), 1)
        self.c.post(f"/api/approvals/{a[0]['id']}", headers=self.h, json={"allow": False})
        th.join(5)
        self.app.state.run_state["running"] = None


if __name__ == "__main__":
    unittest.main()
