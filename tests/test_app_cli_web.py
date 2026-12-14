"""Application Mode wizard, CLI, Skill Mode install, and the optional web app (skipped without FastAPI)."""
import io
import json
import os
import shutil
import tempfile
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, cli, install
from bubs_core import config as cfgmod

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except ImportError:
    HAVE_WEB = False


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-cli-")
        self.old = {k: os.environ.get(k) for k in ("BUBS_HOME", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")}
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        os.environ.pop("OPENAI_API_KEY", None)
        os.environ.pop("ANTHROPIC_API_KEY", None)

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def drive(self, answers, fn=None, **kw):
        it, out = iter(answers), []
        asked = []

        def ask(q):
            asked.append(q)
            return next(it)
        result = (fn or cli.wizard)(ask=ask, say=out.append, **kw)
        return result, "\n".join(out), asked


class WizardTest(Home):
    def test_skill_mode_needs_no_key_and_upload_hosts_get_steps(self):
        cfg, out, asked = self.drive(["1", "1"])
        self.assertEqual((cfg["mode"], cfg["runtime"]), ("skill", "chatgpt"))
        self.assertIn("How would you like to use Bubs?", out)
        self.assertIn("bubs-v2-skill.zip", out)
        self.assertFalse(any("key" in q.lower() for q in asked))
        self.assertTrue(os.path.exists(cfgmod.path()))

    def test_codex_copy_only_on_yes(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        _, out, _ = self.drive(["1", "4", "n"], project_dir=proj)
        self.assertIn("Nothing was copied", out)
        self.assertFalse(os.path.exists(os.path.join(proj, ".agents")))
        _, out, _ = self.drive(["1", "4", "y"], project_dir=proj)
        self.assertTrue(os.path.isfile(os.path.join(proj, ".agents", "skills", "bubs", "SKILL.md")))
        self.assertEqual(len(os.listdir(os.path.join(proj, ".agents", "skills", "bubs", "roles"))), 31)

    def test_copy_refuses_to_replace_a_foreign_folder(self):
        dest = os.path.join(self.tmp, "taken")
        os.makedirs(dest)
        with open(os.path.join(dest, "mine.txt"), "w") as f:
            f.write("keep")
        with self.assertRaises(FileExistsError):
            install.copy_skill("other", dest=dest)

    def test_app_mode_reports_missing_key_without_asking_for_it(self):
        cfg, out, asked = self.drive(["2", "1", "", "", "", "2"])
        self.assertEqual((cfg["provider"], cfg["model"]), ("anthropic", "claude-opus-5-5"))
        self.assertIn("ANTHROPIC_API_KEY", out)
        self.assertIn("never writes keys", out)
        with open(cfgmod.path()) as f:
            self.assertNotIn("key", json.load(f).get("provider", ""))

    def test_config_refuses_secrets(self):
        with self.assertRaises(BubsError):
            cfgmod.save({**cfgmod.load(), "model": "sk-proj-abcdefghijklmnopqrstuvwx"})


class CliTest(Home):
    def run_cli(self, *argv, answers=()):
        out, it = [], iter(answers)
        code = cli.main(list(argv), ask=lambda q: next(it), say=out.append)
        return code, "\n".join(out)

    def test_offline_run_memory_and_usage(self):
        self.assertEqual(self.run_cli("roles")[1].count("\n"), 30)
        code, out = self.run_cli("memory", "add", "We chose Postgres", "--category", "decision")
        self.assertEqual(code, 0)
        self.assertIn("Postgres", self.run_cli("memory", "search", "postgres")[1])
        code, out = self.run_cli("run", "Plan a bakery launch", "--team", "company")
        self.assertEqual(code, 0)
        self.assertIn("Status: ok", out)
        self.assertIn("estimated by Bubs", out)
        usage = json.loads(self.run_cli("usage")[1])
        self.assertGreater(usage["totals"]["estimated"]["calls"], 0)
        self.assertEqual(usage["totals"]["actual"]["calls"], 0)
        exp = os.path.join(self.tmp, "m.json")
        self.run_cli("memory", "export", exp)
        with open(exp) as f:
            self.assertEqual(json.load(f)["format"], "bubs-memory")
        self.assertIn("deleted 1", self.run_cli("memory", "wipe")[1])

    def test_doctor_and_errors(self):
        d = json.loads(self.run_cli("doctor")[1])
        self.assertEqual(d["provider"], "mock")
        self.assertIn("not encrypted", d["encryption"])
        code, out = self.run_cli("memory", "add", "token: abcdefghijklmnop123", "--category", "fact")
        self.assertEqual(code, 1)
        self.assertIn("refused", out)


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class WebTest(Home):
    def setUp(self):
        super().setUp()
        from bubs_app.server import create_app
        self.app = create_app(token="t0k")
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k"}

    def tearDown(self):
        self.app.state.bubs.close()
        super().tearDown()

    def get(self, path, **kw):
        r = self.c.get("/api" + path, headers=self.h, **kw)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def send(self, method, path, body=None, status=200):
        r = self.c.request(method, "/api" + path, headers=self.h, json=body)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def test_guard_token_and_host(self):
        self.assertEqual(self.c.get("/api/status").status_code, 401)
        self.assertEqual(self.c.get("/api/status", headers={**self.h, "host": "evil.example"}).status_code, 403)
        page = self.c.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn('const TOKEN="t0k"', page.text)
        for sid in ("dashboard", "new", "runs", "approvals", "team", "workflows", "memory", "context", "usage",
                    "tools", "providers", "settings"):
            self.assertIn(f'<section id="{sid}"', page.text)

    def test_catalog_status_providers(self):
        c = self.get("/catalog")
        self.assertEqual((len(c["roles"]), len(c["teams"]), len(c["workflows"])), (31, 11, 10))
        self.assertNotIn("text", c["roles"][0])
        self.assertEqual(self.get("/status")["provider"], "mock")
        names = {p["name"] for p in self.get("/providers")}
        self.assertEqual(len(names), 7)
        self.assertTrue(self.send("POST", "/providers/health", {"name": "mock"})["ok"])

    def test_run_with_approval_from_the_ui(self):
        plan = {"goal": "Post the launch", "tasks": [
            {"id": "a", "role": "marketer", "task": "post the launch", "side_effect": True},
            {"id": "b", "role": "critic", "task": "check", "deps": ["a"]}]}
        rid = self.send("POST", "/runs", {"plan": plan})["id"]
        for _ in range(100):
            pend = self.get("/approvals")
            if pend:
                break
            time.sleep(0.05)
        self.assertEqual(len(pend), 1)
        self.send("POST", f"/approvals/{pend[0]['id']}", {"allow": True})
        for _ in range(100):
            r = self.get(f"/runs/{rid}")
            if r.get("status") not in ("running", "starting"):
                break
            time.sleep(0.05)
        self.assertEqual(r["status"], "ok")
        self.assertEqual({t["task_id"]: t["status"] for t in r["tasks"]}, {"a": "verified", "b": "done"})
        self.assertIn("estimated by Bubs", r["card"])
        self.assertTrue(r["trace"])
        self.assertEqual(self.get(f"/usage?run_id={rid}")["totals"]["actual"]["calls"], 0)
        self.assertTrue(any(a["action"] == "approve-task" for a in self.get("/audit")))

    def test_memory_api(self):
        m = self.send("POST", "/memory", {"content": "We decided on Razorpay for payments", "category": "decision"})
        self.assertEqual(self.get("/memory?q=razorpay")[0]["id"], m["id"])
        self.send("POST", "/memory", {"content": "api_key=sk-abcdefghijklmnopqrstuvwx", "category": "fact"}, status=400)
        new = self.send("PATCH", f"/memory/{m['id']}", {"content": "We decided on Stripe for payments", "pinned": True})
        self.assertEqual(new["supersedes"], m["id"])
        prev = self.send("POST", "/memory/extract", {"text": "I prefer short answers. Just this time use bullets, I prefer that."})
        self.assertEqual(len(prev["candidates"]), 1)
        self.assertEqual(self.get("/memory?status=candidate"), [])   # preview saved nothing
        self.send("PUT", "/memory-settings", {"retention_days.summary": 30})
        self.send("PUT", "/memory-settings", {"bogus": 1}, status=400)
        exp = self.get("/memory-export")
        self.assertEqual(exp["format"], "bubs-memory")
        self.send("POST", "/memory-wipe", {"confirm": "yes"}, status=400)
        self.assertEqual(self.send("POST", "/memory-wipe", {"confirm": "DELETE"})["deleted"], 2)
        self.assertEqual(self.send("POST", "/memory-import", exp)["added"], 1)   # superseded rows are not re-imported
        self.assertFalse(self.get("/memory-settings")["storage"]["encrypted"])

    def test_context_preview_redacts(self):
        self.send("POST", "/memory", {"content": "Bakery opens at 7am in Pune", "category": "fact"})
        r = self.send("POST", "/context/preview", {"role": "researcher", "task": "bakery Pune hours password=hunter2hunter2"})
        names = [s["name"] for s in r["sections"]]
        self.assertEqual(names[0], "Security policy")
        self.assertIn("Memory", names)
        self.assertNotIn("hunter2hunter2", json.dumps(r))
        self.assertTrue(r["report"]["estimate"])

    def test_tools_and_settings(self):
        t = self.send("PUT", "/tools", {"mode": "read-only"})
        self.assertEqual({x["name"]: x["decision"] for x in t["tools"]}["write_file"], "deny")
        self.send("PUT", "/tools", {"mode": "root"}, status=400)
        self.send("PUT", "/settings", {"model": "sk-proj-abcdefghijklmnopqrstuvwx"}, status=400)
        self.send("PUT", "/settings", {"api_key": "x"}, status=400)
        self.assertEqual(self.send("PUT", "/settings", {"budget_tokens": 5000})["budget_tokens"], 5000)
        self.assertEqual(self.app.state.bubs.orch.budget, 5000)


class ReleaseZipTest(unittest.TestCase):
    def test_zip_is_self_contained(self):
        import subprocess
        import sys
        import zipfile
        sys.path.insert(0, os.path.join(app_helpers.REPO, "tools"))
        import make_bubs_app
        tmp = tempfile.mkdtemp(prefix="bubs-zip-")
        try:
            path = make_bubs_app.build(tmp)
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                z.extractall(tmp)
            self.assertIn("bubs-app/bubs_core/skill/SKILL.md", names)
            self.assertIn("bubs-app/bubs_app/static/index.html", names)
            self.assertIn("bubs-app/docs/VERIFICATION_REPORT.md", names)
            self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".db")])
            env = {k: v for k, v in os.environ.items() if k != "BUBS_SKILL_DIR"}
            env["BUBS_HOME"] = os.path.join(tmp, "home")
            out = subprocess.run([sys.executable, "-m", "bubs_core", "roles"], cwd=os.path.join(tmp, "bubs-app"),
                                 env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(len(out.stdout.strip().splitlines()), 31)
            self.assertEqual(make_bubs_app.build(tmp), path)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
