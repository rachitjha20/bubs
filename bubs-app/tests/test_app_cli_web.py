"""Application Mode wizard, CLI, Skill Mode install, and the optional web app (skipped without FastAPI)."""
import io
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, cli, install
from bubs_core import config as cfgmod

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):   # RuntimeError: Starlette 1.x without its test client package (httpx2)
    HAVE_WEB = False



def pick(provider):
    """The setup menu number of a provider, so tests don't break when the list grows."""
    return str([k for k, _ in cli.PROVIDERS].index(provider) + 1)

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

    def foreign_skill(self, name="taken"):
        dest = os.path.join(self.tmp, name)
        os.makedirs(dest)
        with open(os.path.join(dest, "SKILL.md"), "w") as f:
            f.write("---\nname: unrelated-user-skill\ndescription: mine\n---\nkeep me\n")
        return dest

    def test_installer_never_touches_a_foreign_skill_even_with_skill_md(self):
        dest = self.foreign_skill()
        with self.assertRaises(BubsError):
            install.copy_skill("claude-code", dest=dest)
        with open(os.path.join(dest, "SKILL.md")) as f:
            self.assertIn("unrelated-user-skill", f.read())
        self.assertEqual(os.listdir(dest), ["SKILL.md"])

    def test_installer_refuses_symlinks_files_and_unmarked_bubs_copies(self):
        real = self.foreign_skill("real")
        link = os.path.join(self.tmp, "link")
        try:
            os.symlink(real, link)
        except OSError:            # Windows without symlink rights
            link = None
        if link:
            with self.assertRaises(BubsError):
                install.copy_skill("other", dest=link)
            self.assertTrue(os.path.islink(link))
        f = os.path.join(self.tmp, "afile")
        open(f, "w").close()
        with self.assertRaises(BubsError):
            install.copy_skill("other", dest=f)
        legacy = os.path.join(self.tmp, "legacy")
        shutil.copytree(install.skill_dir(), legacy)        # a Bubs copied by hand: no marker
        with self.assertRaises(BubsError):
            install.copy_skill("other", dest=legacy)

    def test_reinstall_backs_up_and_restore_puts_it_back(self):
        dest = os.path.join(self.tmp, "skills", "bubs")
        first = install.copy_skill("other", dest=dest)
        self.assertIsNone(first["backup"])
        self.assertEqual(install.inspect(dest)[0], "bubs")
        with open(os.path.join(dest, "note.txt"), "w") as f:
            f.write("from the first install")
        second = install.copy_skill("other", dest=dest)
        self.assertTrue(os.path.isfile(os.path.join(second["backup"], "note.txt")))
        self.assertFalse(os.path.exists(os.path.join(dest, "note.txt")))
        with self.assertRaises(BubsError):
            install.copy_skill("other", dest=dest, replace=False)
        install.restore(dest, second["backup"])
        self.assertTrue(os.path.isfile(os.path.join(dest, "note.txt")))

    def test_wizard_reports_a_foreign_folder_and_copies_nothing(self):
        proj = os.path.join(self.tmp, "proj2")
        dest = os.path.join(proj, ".agents", "skills", "bubs")
        os.makedirs(os.path.dirname(dest))
        shutil.copytree(self.foreign_skill("src"), dest)
        _, out, asked = self.drive(["1", "4"], project_dir=proj)
        self.assertIn("didn't install", out)
        with open(os.path.join(dest, "SKILL.md")) as f:
            self.assertIn("unrelated-user-skill", f.read())

    def test_gemini_cli_gets_the_v2_skill_copy_offer_and_the_unverified_note(self):
        # Was "gets the command, not a copy" (V1 extension). Gemini CLI now reads SKILL.md folders, so the
        # route copies the V2 skill to ~/.gemini/skills/bubs, only on a yes.
        _, out, asked = self.drive(["1", "5", "n"])
        self.assertIn(os.path.join(".gemini", "skills", "bubs"), out)
        self.assertIn("Copy the skill to", asked[-1])
        self.assertIn("Unverified", out)
        self.assertIn("Skipped. Nothing was copied.", out)
        dest = os.path.join(self.tmp, "gem", ".gemini", "skills", "bubs")
        done = install.copy_skill("gemini-cli", dest=dest)
        self.assertTrue(os.path.isfile(os.path.join(done["path"], "SKILL.md")))
        self.assertEqual(install.inspect(dest)[0], "bubs")

    def test_antigravity_route_copies_to_its_own_skills_folder(self):
        # Antigravity's docs list ~/.gemini/config/skills/ and ~/.agents/skills/, not Gemini CLI's ~/.gemini/skills/.
        r = install.RUNTIMES["antigravity"]
        self.assertEqual(r["target"], os.path.join("~", ".gemini", "config", "skills", "bubs"))
        self.assertNotIn("Antigravity", install.RUNTIMES["gemini-cli"]["label"])
        dest = os.path.join(self.tmp, "ag", ".gemini", "config", "skills", "bubs")
        done = install.copy_skill("antigravity", dest=dest)
        self.assertTrue(os.path.isfile(os.path.join(done["path"], "SKILL.md")))
        self.assertEqual(install.inspect(dest)[0], "bubs")

    def test_app_mode_reports_missing_key_without_asking_for_it(self):
        cfg, out, asked = self.drive(["2", "1", "", "", "", "2"])
        self.assertEqual((cfg["provider"], cfg["model"]), ("anthropic", "claude-opus-5-5"))
        self.assertIn("ANTHROPIC_API_KEY", out)
        self.assertIn("never writes keys", out)
        with open(cfgmod.path()) as f:
            self.assertNotIn("key", json.load(f).get("provider", ""))

    def test_local_server_is_checked_and_its_first_model_offered(self):
        from app_helpers import FakeAPI
        api = FakeAPI()
        api.add({"models": [{"name": "qwen3:8b"}, {"name": "llama3.2"}]})
        try:
            with mock.patch.dict(os.environ, {"BUBS_OLLAMA_BASE_URL": api.url}):
                cfg, out, _ = self.drive(["2", pick("ollama"), "", "", "", "2"])
        finally:
            api.close()
        self.assertEqual(api.requests[0]["path"], "/api/tags")            # a model list: no tokens
        self.assertIn("reachable, 2 models", out)
        self.assertEqual(cfg["model"], "llama3.2")
        with mock.patch.dict(os.environ, {"BUBS_OLLAMA_BASE_URL": "http://127.0.0.1:9"}):
            cfg, out, _ = self.drive(["2", pick("ollama"), "my-model", "", "", "2"])  # unreachable: setup still finishes
        self.assertIn("Couldn't reach ollama yet", out)
        self.assertEqual(cfg["model"], "my-model")

    def test_config_refuses_secrets(self):
        with self.assertRaises(BubsError):
            cfgmod.save({**cfgmod.load(), "model": "sk-proj-abcdefghijklmnopqrstuvwx"})


class SettingsPersistTest(Home):
    def test_memory_switches_survive_restart_and_config_cannot_reset_them(self):
        from bubs_core.app import Bubs
        db = os.path.join(self.tmp, "b.db")
        b = Bubs(cfg={**cfgmod.load(), "memory_enabled": True}, db_path=db)   # legacy config says on
        b.store.set_setting("memory_enabled", False)
        b.store.set_setting("auto_extract", True)
        b.store.set_setting("retention_days.summary", 7)
        b.close()
        b = Bubs(cfg={**cfgmod.load(), "memory_enabled": True, "auto_extract": False}, db_path=db)
        self.assertEqual(b.store.setting("memory_enabled"), "false")
        self.assertEqual(b.store.setting("auto_extract"), "true")
        self.assertEqual(b.store.setting("retention_days.summary"), "7")
        b.store.set_setting("memory_enabled", True)
        b.run("Remember that the bakery closes on Mondays.", team="startup", size="solo")   # learning read from the database
        self.assertTrue(b.store.search("bakery closes Mondays"))
        b.close()

    def test_legacy_config_is_imported_once(self):
        from bubs_core.app import Bubs
        db = os.path.join(self.tmp, "c.db")
        b = Bubs(cfg={**cfgmod.load(), "memory_enabled": False}, db_path=db)
        self.assertEqual(b.store.setting("memory_enabled"), "false")
        b.store.set_setting("memory_enabled", True)
        b.close()
        b = Bubs(cfg={**cfgmod.load(), "memory_enabled": False}, db_path=db)
        self.assertEqual(b.store.setting("memory_enabled"), "true")
        b.close()

    def test_wizard_writes_switches_to_the_database_not_config(self):
        self.drive(["2", pick("mock"), "n", "2"])
        from bubs_core.memory import MemoryStore
        s = MemoryStore()
        self.assertEqual(s.setting("memory_enabled"), "false")
        s.db.close()
        with open(cfgmod.path()) as f:
            self.assertNotIn("memory_enabled", json.load(f))


class CliTest(Home):
    def run_cli(self, *argv, answers=()):
        out, it = [], iter(answers)
        code = cli.main(list(argv), ask=lambda q: next(it), say=out.append)
        return code, "\n".join(out)

    def test_ctrl_d_or_ctrl_c_at_a_question_stops_without_a_traceback(self):
        # Regression (beta walk-through): Ctrl-D at the setup wizard printed a Python traceback.
        for exc in (EOFError, KeyboardInterrupt):
            out = []
            def ask(q, exc=exc):
                raise exc()
            code = cli.main(["setup"], ask=ask, say=out.append)
            self.assertEqual(code, 130)
            self.assertIn("bubs: stopped.", "\n".join(out))
            self.assertNotIn("retry", "\n".join(out))      # the hint is only for runs

    def test_offline_run_memory_and_usage(self):
        listed = self.run_cli("roles")[1].split("\n\n")[0]       # then a line on where your own roles go
        self.assertEqual(listed.count("\n"), 30)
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
        code, out = self.run_cli("memory", "wipe", answers=["no"])
        self.assertEqual(code, 1)
        self.assertIn("Nothing was deleted", out)
        self.assertIn("This deletes 1 memories", out)
        self.assertIn("deleted 1", self.run_cli("memory", "wipe", answers=["DELETE"])[1])
        self.run_cli("memory", "add", "Another fact", "--category", "fact")
        self.assertIn("deleted 1", self.run_cli("memory", "wipe", "--yes")[1])

    def test_feedback_and_size(self):
        code, out = self.run_cli("run", "What is TAM?", "--team", "startup")
        self.assertIn("Team size: solo", out)
        self.assertIn("left out of the preset", out)
        code, out = self.run_cli("run", "What is TAM?", "--team", "startup", "--size", "full")
        self.assertNotIn("left out", out)
        rid = out.split()[2].rstrip(":")
        rep = json.loads(self.run_cli("feedback", rid, "Too long, I prefer one page.", "--rating", "3")[1])
        self.assertEqual(len(rep["added"]), 1)

    def test_offline_demo_runs_without_a_team_and_exports(self):
        code, out = self.run_cli("run", "Write a launch plan for a Pune dog-walking app")
        self.assertEqual(code, 0, out)                       # used to fail: "the plan is not JSON"
        self.assertIn("marketer", out)
        self.assertIn("ffline demo", out)
        md = os.path.join(self.tmp, "run.md")
        code, out = self.run_cli("export", "--out", md)
        self.assertEqual(code, 0, out)
        with open(md, encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("# Write a launch plan"))
        for part in ("## Final answer", "## Team", "| t1 | marketer |", "## t1 · marketer"):
            self.assertIn(part, text)
        code, out = self.run_cli("export", "--out", md)       # never over an existing file
        self.assertEqual(code, 1)
        self.assertIn("already exists", out)
        brief = self.run_cli("export", "--brief")[1]
        self.assertIn("## Team", brief)
        self.assertNotIn("## t1 ·", brief)
        code, out = self.run_cli("run", "anything", "--out", md)  # refused before any tokens are spent
        self.assertEqual(code, 1)
        self.assertIn("Nothing was run", out)
        self.assertEqual(self.run_cli("export", "nope")[1], "bubs: no run nope")

    def test_doctor_and_errors(self):
        d = json.loads(self.run_cli("doctor", "--json")[1])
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
        self.app = create_app(token="t0k", person="p-t0k")
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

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

    def test_report_download_and_new_settings(self):
        plan = {"goal": "Price it", "tasks": [{"id": "a", "role": "finance", "task": "price | it"}]}
        rid = self.send("POST", "/runs", {"plan": plan})["id"]
        for _ in range(100):
            if self.get(f"/runs/{rid}")["status"] not in ("running", "starting"):
                break
            time.sleep(0.05)
        r = self.c.get(f"/api/runs/{rid}/report.md", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers["content-type"].startswith("text/markdown"))
        self.assertIn(f'bubs-run-{rid}.md', r.headers["content-disposition"])
        self.assertIn("> price \\| it", r.text)               # table-breaking pipes are escaped
        self.assertEqual(self.c.get(f"/api/runs/{rid}/report.md").status_code, 401)
        self.assertEqual(self.c.get("/api/runs/zzz/report.md", headers=self.h).status_code, 404)
        s = self.send("PUT", "/settings", {"captain_plans_teams": False, "num_ctx": None, "web_search": False})
        self.assertIs(s["captain_plans_teams"], False)
        self.send("PUT", "/settings", {"captain_plans_teams": "no"}, status=400)
        page = self.c.get("/").text
        for hook in ("function md(", "downloadReport", "\"captain_plans_teams\"", "@media (max-width:760px)"):
            self.assertIn(hook, page)

    def test_guard_token_and_host(self):
        self.assertEqual(self.c.get("/api/status").status_code, 401)
        self.assertEqual(self.c.get("/api/status", headers={**self.h, "host": "evil.example"}).status_code, 403)
        page = self.c.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("t0k", page.text)               # the page holds no secret (2.0.0b41)
        self.assertNotIn("__BUBS_TOKEN__", page.text)
        for sid in ("dashboard", "new", "runs", "approvals", "team", "workflows", "memory", "context", "usage",
                    "tools", "providers", "settings"):
            self.assertIn(f'<section id="{sid}"', page.text)

    def test_catalog_status_providers(self):
        c = self.get("/catalog")
        self.assertEqual((len(c["roles"]), len(c["teams"]), len(c["workflows"])), (31, 11, 10))
        self.assertNotIn("text", c["roles"][0])
        self.assertEqual(self.get("/status")["provider"], "mock")
        names = {p["name"] for p in self.get("/providers")}
        self.assertEqual(len(names), 21)          # 6 built-in, 14 hosted OpenAI-compatible services, mock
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

    def test_finished_row_without_its_card_still_reads_as_running(self):
        # Regression (macOS CI, 2.0.0a2): the run row said "ok" before the worker stored the card.
        import threading
        orch, real, hold = self.app.state.bubs.orch, self.app.state.bubs.orch.run, threading.Event()

        def slow_return(*a, **kw):
            out = real(*a, **kw)
            hold.wait(10)
            return out
        orch.run = slow_return
        plan = {"goal": "Check", "tasks": [{"id": "a", "role": "critic", "task": "check"}]}
        rid = self.send("POST", "/runs", {"plan": plan})["id"]
        for _ in range(200):
            row = self.app.state.bubs.db.q("SELECT status FROM runs WHERE id = ?", (rid,))
            if row and row[0]["status"] not in ("running", "starting"):
                break
            time.sleep(0.02)
        r = self.get(f"/runs/{rid}")
        self.assertEqual(r["status"], "running")
        self.assertNotIn("card", r)
        hold.set()
        for _ in range(200):
            r = self.get(f"/runs/{rid}")
            if r["status"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(r["status"], "ok")
        self.assertIn("card", r)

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

    def test_feedback_size_and_purge_endpoints(self):
        p = self.send("POST", "/plan", {"goal": "What is TAM?", "team": "startup"})
        self.assertEqual((p["size"], len(p["tasks"])), ("solo", 1))
        self.assertEqual(len(self.send("POST", "/plan", {"goal": "x", "team": "startup", "size": "full"})["tasks"]), 10)
        r = self.send("POST", "/runs/abc/feedback", {"text": "From now on, keep it to one page.", "rating": 4})
        self.assertEqual(len(r["added"]), 1)
        self.send("POST", "/runs/abc/feedback", {"text": "x", "rating": 9}, status=400)
        self.assertIn("wal_cleared", self.send("POST", "/memory-purge"))
        self.assertTrue(self.send("DELETE", f"/memory/{r['added'][0]}")["checkpoint"]["wal_cleared"])

    def test_ui_memory_settings_survive_an_app_restart(self):
        from bubs_app.server import create_app
        self.send("PUT", "/memory-settings", {"memory_enabled": False, "auto_extract": True})
        self.app.state.bubs.close()
        self.app = create_app(token="t0k", person="p-t0k")
        self.c = TestClient(self.app)
        s = self.get("/memory-settings")["settings"]
        self.assertEqual((s["memory_enabled"], s["auto_extract"]), ("false", "true"))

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


@unittest.skipUnless(app_helpers.IN_REPO, "release build runs from the repository checkout")
class ReleaseZipTest(unittest.TestCase):
    def test_zip_is_self_contained_and_its_own_tests_pass(self):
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
            for must in ("bubs-app/bubs_core/skill/SKILL.md", "bubs-app/bubs_app/static/index.html",
                         "bubs-app/docs/VERIFICATION_REPORT.md", "bubs-app/tests/test_app_memory.py",
                         "bubs-app/tools/verify_release.py", "bubs-app/pyproject.toml",
                         "bubs-app/dist/bubs-v2-skill.zip"):
                self.assertIn(must, names)
            self.assertFalse([n for n in names if "__pycache__" in n or
                              (n.endswith(".db") and not n.startswith("bubs-app/tests/fixtures/db-"))])
            self.assertIn("bubs-app/tests/fixtures/db-2.0.0a1.db", names)
            root = os.path.join(tmp, "bubs-app")
            env = {k: v for k, v in os.environ.items() if k not in ("BUBS_SKILL_DIR", "BUBS_LIVE")}
            env["BUBS_HOME"] = os.path.join(tmp, "home")
            out = subprocess.run([sys.executable, "-m", "bubs_core", "roles"], cwd=root,
                                 env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(len(out.stdout.split("\n\n")[0].strip().splitlines()), 31)
            from bubs_core import skillzip
            self.assertEqual(skillzip.check(os.path.join(root, "dist", "bubs-v2-skill.zip"))["top"], "bubs")
            self.assertTrue(os.path.isfile(os.path.join(tmp, "bubs-v2-skill.zip")))
            # The zip's whole suite runs again here. A Windows runner took 246 s for it in one run and more than
            # 300 s in the next, so the limit leaves room for a slow machine instead of failing it.
            tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=root,
                                   env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=1200)
            # On a failure, say which of the zip's tests failed and how (a long message can push the names
            # out of the last lines, as in PR 156's Windows run).
            heads = [l for l in tests.stderr.splitlines() if l.startswith(("FAIL: ", "ERROR: "))]
            first = tests.stderr.find("\n" + "=" * 70)
            self.assertEqual(tests.returncode, 0, "\n".join(heads) + "\n" + tests.stderr[first:first + 3000]
                             + "\n...\n" + tests.stderr[-1000:])
            self.assertRegex(tests.stderr, r"Ran (\d{2,}) tests")
            self.assertEqual(make_bubs_app.build(tmp), path)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
