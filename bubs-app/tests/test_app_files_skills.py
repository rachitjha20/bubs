"""2.0.0b45: the Files tab in the web app (list, read, save, new, rename, delete in a chat's folder) and the
Skills page (every teammate's skills, the words that load them, your own skills, turning one off, and which
ones a run was really sent). Aditya asked on 30 Dec to improve the file system, the editor and the skills
section. The files rules are Desktop's (files.rs): nothing leaves the folder, no link is followed, nothing is
replaced without a yes. Local only: a mock model and temporary folders."""
import json
import os
import shutil
import tempfile
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, skills, workfiles
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
from bubs_core.usage import Ledger

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


class HomeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-files-skills-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)


class WorkFilesTest(HomeCase):
    def setUp(self):
        super().setUp()
        self.ws = os.path.realpath(os.path.join(self.tmp, "proj"))
        os.makedirs(os.path.join(self.ws, "src"))
        os.makedirs(os.path.join(self.ws, "node_modules", "x"))
        with open(os.path.join(self.ws, "src", "app.js"), "w", newline="") as f:
            f.write("let a = 1;\n")
        with open(os.path.join(self.ws, "logo.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n\0\0")
        self.outside = os.path.join(self.tmp, "secret.txt")
        with open(self.outside, "w", newline="") as f:
            f.write("keep out\n")
        self.root = workfiles.root_of(self.ws)

    def test_list_leaves_out_tool_folders_and_links(self):
        os.symlink(self.outside, os.path.join(self.ws, "link.txt"))
        paths = [e["path"] for e in workfiles.listing(self.root)["entries"]]
        self.assertEqual(paths, ["src", "src/app.js", "logo.png"])

    def test_paths_never_leave_the_folder(self):
        os.symlink(os.path.dirname(self.outside), os.path.join(self.ws, "up"))
        for bad in ("../secret.txt", "src/../../secret.txt", "/etc/passwd", "up/secret.txt", "src\\app.js", "C:/x", "", "a\0b"):
            with self.assertRaises(BubsError, msg=bad):
                workfiles.read(self.root, bad)
        with self.assertRaises(BubsError):
            workfiles.create(self.root, "up/new.txt")
        with self.assertRaises(BubsError):
            workfiles.rename(self.root, "src/app.js", "../moved.js")
        with open(self.outside, newline="") as f:
            self.assertEqual(f.read(), "keep out\n")

    def test_read_save_and_conflict(self):
        r = workfiles.read(self.root, "src/app.js")
        self.assertEqual((r["text"], r["kind"]), ("let a = 1;\n", "text"))
        self.assertEqual(workfiles.read(self.root, "logo.png")["kind"], "image")
        s = workfiles.save(self.root, "src/app.js", "let a = 2;\n", r["mtime"])
        self.assertTrue(s["saved"])
        time.sleep(0.02)
        with open(os.path.join(self.ws, "src", "app.js"), "w", newline="") as f:     # the team writes it again
            f.write("let a = 3;\n")
        c = workfiles.save(self.root, "src/app.js", "let a = 4;\n", s["mtime"])
        self.assertTrue(c["conflict"])
        self.assertEqual(workfiles.read(self.root, "src/app.js")["text"], "let a = 3;\n")
        self.assertTrue(workfiles.save(self.root, "src/app.js", "let a = 4;\n", s["mtime"], force=True)["saved"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.ws, "src"))), ["app.js"])   # no hidden temp file left

    def test_new_and_rename_never_replace(self):
        self.assertEqual(workfiles.create(self.root, "src/routes/orders.js")["path"], "src/routes/orders.js")
        self.assertTrue(workfiles.create(self.root, "docs", folder=True)["dir"])
        with self.assertRaises(BubsError):
            workfiles.create(self.root, "src/app.js")
        with self.assertRaises(BubsError):
            workfiles.rename(self.root, "src/routes/orders.js", "src/app.js")
        self.assertEqual(workfiles.read(self.root, "src/app.js")["text"], "let a = 1;\n")
        self.assertEqual(workfiles.rename(self.root, "src/app.js", "src/main.js")["path"], "src/main.js")
        self.assertFalse(os.path.exists(os.path.join(self.ws, "src", "app.js")))
        with self.assertRaises(BubsError):
            workfiles.rename(self.root, "src", "src/inner")

    def test_delete_keeps_a_copy_and_leaves_full_folders(self):
        keep = os.path.join(self.tmp, "home", "deleted")
        with self.assertRaises(BubsError):
            workfiles.delete(self.root, "src", keep)
        out = workfiles.delete(self.root, "src/app.js", keep)
        self.assertFalse(os.path.exists(os.path.join(self.ws, "src", "app.js")))
        with open(out["kept"], newline="") as f:
            self.assertEqual(f.read(), "let a = 1;\n")
        self.assertEqual(workfiles.delete(self.root, "src", keep)["deleted"], "src")

    def test_raw_is_for_pictures_only(self):
        data, ctype = workfiles.raw(self.root, "logo.png")
        self.assertEqual(ctype, "image/png")
        with self.assertRaises(BubsError):
            workfiles.raw(self.root, "src/app.js")


class SkillsTest(HomeCase):
    def setUp(self):
        super().setUp()
        self.catalog = Catalog(custom=False)
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)

    def tearDown(self):
        self.db.close()
        super().tearDown()

    def run_one(self, goal, role, task="the work"):
        prompts = []
        o = Orchestrator(self.catalog, make("mock", responder=lambda req: prompts.append(
            req.cache_prefix + req.system + json.dumps(req.messages, ensure_ascii=False)) or "done"),
            self.db, self.store, self.ledger)
        rid = o.run({"goal": goal, "tasks": [{"id": "a", "role": role, "task": task}]})["id"]
        return prompts[-1], rid

    def test_the_page_lists_every_role_with_its_packs_and_load_words(self):
        p = skills.page(self.catalog, self.db)
        dev = next(r for r in p["roles"] if r["id"] == "developer")
        ids = [k["id"] for k in dev["packs"]]
        self.assertEqual(ids[0], "developer")
        self.assertIn("developer-web", ids)
        web = next(k for k in dev["packs"] if k["id"] == "developer-web")
        self.assertIn("react", web["words"])
        self.assertIn("Chrome", web["credit"])
        self.assertEqual(len(p["roles"]), 31)
        self.assertTrue(all(r["packs"] and r["packs"][0]["kind"] == "core" for r in p["roles"]))
        self.assertEqual(skills.pack_text(self.catalog, "developer-web")["kind"], "topic")
        for bad in ("../x", "nobody-here", "own:developer-none", "Developer"):
            with self.assertRaises(BubsError, msg=bad):
                skills.pack_text(self.catalog, bad)

    def test_a_topic_pack_turned_off_is_not_sent_and_core_stays_on(self):
        prompt, _ = self.run_one("Build a cafe website", "developer")
        self.assertIn("Expertise: expertise/developer-web.md", prompt)
        skills.set_off("developer-web", True)
        prompt, _ = self.run_one("Build a cafe website", "developer")
        self.assertNotIn("Expertise: expertise/developer-web.md", prompt)
        self.assertIn("Expertise: expertise/developer.md", prompt)
        with self.assertRaises(BubsError):
            skills.set_off("developer", True)
        skills.set_off("developer-web", False)
        self.assertEqual(skills.prefs()["off"], [])

    def test_own_skills_go_with_their_role_and_by_their_own_words(self):
        s = skills.save_own("developer", "House rules", "Use tabs. Name files in kebab case.")
        self.assertEqual(s["id"], "own:developer-house-rules")
        skills.save_own("developer", "Stripe", "Load words: stripe, payments.\nUse Stripe Checkout, never raw card fields.")
        prompt, rid = self.run_one("Fix the CSV export", "developer")
        self.assertIn("Use tabs. Name files in kebab case.", prompt)
        self.assertNotIn("Stripe Checkout", prompt)
        self.assertIn("own:developer-house-rules", skills.used_in(self.db, [rid])["developer"])
        prompt, _ = self.run_one("Take payments with Stripe", "developer")
        self.assertIn("Stripe Checkout", prompt)
        prompt, _ = self.run_one("Fix the CSV export", "designer")
        self.assertNotIn("Use tabs.", prompt)
        skills.set_off("own:developer-house-rules", True)
        prompt, _ = self.run_one("Fix the CSV export", "developer")
        self.assertNotIn("Use tabs.", prompt)
        skills.delete_own("developer", "house-rules")
        self.assertEqual([x["slug"] for x in skills.own("developer")], ["stripe"])
        self.assertEqual(skills.prefs()["off"], [])
        for bad in (("developer", "", "x"), ("developer", "T", ""), ("../x", "T", "x"), ("developer", "T", "x" * 5000)):
            with self.assertRaises(BubsError, msg=bad[:2]):
                skills.save_own(*bad)

    def test_the_trace_says_which_packs_a_run_was_sent(self):
        _, rid = self.run_one("Build a cafe website", "developer")
        self.assertEqual(skills.used_in(self.db, [rid]), {"developer": ["developer", "developer-web"]})
        dev = next(r for r in skills.page(self.catalog, self.db, [], [rid])["roles"] if r["id"] == "developer")
        self.assertEqual(dev["used"], ["developer", "developer-web"])


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class WebTest(HomeCase):
    def setUp(self):
        super().setUp()
        from bubs_app.server import create_app
        self.ws = os.path.realpath(os.path.join(self.tmp, "proj"))
        os.makedirs(self.ws)
        with open(os.path.join(self.ws, "index.html"), "w", newline="") as f:
            f.write("<h1>Cafe</h1>\n")
        with open(os.path.join(self.ws, "pic.svg"), "w", newline="") as f:
            f.write("<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>")
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs
        self.b.cfg["workspace"] = self.ws
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def tearDown(self):
        self.b.close()
        super().tearDown()

    def test_files_round_trip(self):
        self.assertEqual(self.c.get("/api/files").status_code, 401)
        l = self.c.get("/api/files", headers=self.h).json()
        self.assertEqual([e["path"] for e in l["entries"]], ["index.html", "pic.svg"])
        r = self.c.get("/api/files/read", params={"path": "index.html"}, headers=self.h).json()
        s = self.c.put("/api/files", json={"path": "index.html", "text": "<h1>Chai</h1>\n", "seen": r["mtime"]}, headers=self.h)
        self.assertTrue(s.json()["saved"], s.text)
        self.assertEqual(self.c.post("/api/files", json={"path": "css/site.css"}, headers=self.h).status_code, 200)
        self.assertEqual(self.c.post("/api/files", json={"path": "index.html"}, headers=self.h).status_code, 400)
        self.assertEqual(self.c.post("/api/files/rename", json={"path": "css/site.css", "to": "css/main.css"}, headers=self.h).status_code, 200)
        d = self.c.post("/api/files/delete", json={"path": "css/main.css"}, headers=self.h)
        self.assertEqual(d.status_code, 200, d.text)
        self.assertTrue(d.json()["kept"].startswith(os.path.join(self.tmp, "home", "deleted")))
        self.assertEqual(self.c.get("/api/files/read", params={"path": "../etc/passwd"}, headers=self.h).status_code, 400)
        raw = self.c.get("/api/files/raw", params={"path": "pic.svg"}, headers=self.h)
        self.assertEqual(raw.headers["content-type"], "image/svg+xml")
        self.assertIn("sandbox", raw.headers["content-security-policy"])
        self.assertEqual(self.c.get("/api/files/raw", params={"path": "index.html"}, headers=self.h).status_code, 400)

    def test_skills_endpoints(self):
        p = self.c.get("/api/skills", headers=self.h).json()
        self.assertEqual(len(p["roles"]), 31)
        self.assertEqual(self.c.get("/api/skills/packs/designer-apple", headers=self.h).json()["kind"], "topic")
        self.assertEqual(self.c.get("/api/skills/packs/..%2Fx", headers=self.h).status_code, 404)
        self.assertEqual(self.c.put("/api/skills/off", json={"pack": "designer-apple", "off": True}, headers=self.h).json()["off"], ["designer-apple"])
        self.assertEqual(self.c.put("/api/skills/off", json={"pack": "designer", "off": True}, headers=self.h).status_code, 400)
        o = self.c.post("/api/skills/own/designer", json={"title": "Brand", "text": "Coral and navy only."}, headers=self.h)
        self.assertEqual(o.json()["id"], "own:designer-brand", o.text)
        self.assertEqual(self.c.post("/api/skills/own/nobody", json={"title": "x", "text": "y"}, headers=self.h).status_code, 404)
        des = next(r for r in self.c.get("/api/skills", headers=self.h).json()["roles"] if r["id"] == "designer")
        self.assertIn("own:designer-brand", [k["id"] for k in des["packs"]])
        self.assertEqual(self.c.delete("/api/skills/own/designer/brand", headers=self.h).status_code, 200)


if __name__ == "__main__":
    unittest.main()


class VendorCopiesTest(unittest.TestCase):
    """The web page serves the same helper files as Bubs Desktop: the copies must not drift apart."""

    def test_web_copies_match_desktop(self):
        import pathlib
        repo = pathlib.Path(__file__).resolve().parents[2]
        desk, web = repo / "desktop" / "src", repo / "bubs-app" / "bubs_app" / "static" / "vendor"
        if not desk.is_dir():
            self.skipTest("desktop sources are not in this checkout")
        pairs = {"codemirror.js": desk / "vendor" / "codemirror.js", "codemirror-LICENSES.txt": desk / "vendor" / "codemirror-LICENSES.txt",
                 "fileshelp.js": desk / "fileshelp.js", "skillsview.js": desk / "skillsview.js",
                 "skillfind.js": desk / "skillfind.js", "jobsview.js": desk / "jobsview.js"}
        for name, src in pairs.items():
            self.assertEqual(src.read_bytes(), (web / name).read_bytes(), name + " differs from the Desktop copy")
