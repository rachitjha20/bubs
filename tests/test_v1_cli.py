"""Characterization tests: pin the V1 command-line behaviour that V2 must preserve."""
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.request

from helpers import BUBS, REPO, Sandbox


class TaskLedger(Sandbox):
    def test_task_add_done_report(self):
        self.assertEqual(self.run_bubs("task", "add", "read docs", "--agent", "researcher", "--id", "T1").stdout.strip(), "T1")
        self.run_bubs("task", "add", "build it", "--agent", "builder", "--id", "T2", "--deps", "T1")
        self.assertEqual(self.run_bubs("task", "done", "T1").stdout.strip(), "T1 done")
        out = self.run_bubs("report").stdout
        self.assertIn("🔎T1 ✅", out)
        self.assertIn("🛠️T2 ⏳", out)
        self.assertIn("tasks 1/2", out)
        st = self.state()
        self.assertEqual(st["goal"], "read docs")  # first task add sets the goal
        self.assertEqual([t["status"] for t in st["tasks"]], ["done", "todo"])
        self.assertEqual(st["tasks"][1]["deps"], ["T1"])

    def test_task_fail(self):
        self.run_bubs("task", "add", "x", "--agent", "critic", "--id", "T1")
        self.assertEqual(self.run_bubs("task", "fail", "T1").stdout.strip(), "T1 error")
        self.assertIn("❌", self.run_bubs("report").stdout)

    def test_unknown_task(self):
        r = self.run_bubs("task", "done", "T9", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no task T9", r.stderr)

    def test_auto_ids(self):
        self.assertEqual(self.run_bubs("task", "add", "a").stdout.strip(), "T1")
        self.assertEqual(self.run_bubs("task", "add", "b").stdout.strip(), "T2")

    def test_report_json_keys(self):
        self.run_bubs("task", "add", "a", "--agent", "researcher")
        d = json.loads(self.run_bubs("report", "--json").stdout)
        self.assertEqual(set(d), {"goal", "metrics", "agents", "tasks"})
        self.assertEqual(set(d["metrics"]), {"tokens_used", "budget", "budget_pct", "tasks_done",
                                             "tasks_total", "efficiency", "mode"})

    def test_init_with_budget(self):
        self.assertIn("budget 40.0k", self.run_bubs("init", "ship it", "--budget", "40000").stdout)
        self.assertEqual(self.state()["budget"], 40000)

    def test_budget_modes(self):
        self.run_bubs("init", "g", "--budget", "10000")
        self.run_bubs("set", "builder", "working", "x", "--tokens", "6000")
        self.assertEqual(json.loads(self.run_bubs("report", "--json").stdout)["metrics"]["mode"], "tighten")
        self.run_bubs("set", "builder", "working", "x", "--tokens", "3000")
        self.assertEqual(json.loads(self.run_bubs("report", "--json").stdout)["metrics"]["mode"], "finish-solo")


class AgentsAndHooks(Sandbox):
    def test_set_and_statusline(self):
        self.run_bubs("set", "caller", "working", "scripts")
        line = self.run_bubs("statusline", stdin="{}").stdout
        self.assertIn("🧠○", line)
        self.assertIn("📞●", line)

    def test_set_rejects_bad_state(self):
        self.assertNotEqual(self.run_bubs("set", "critic", "dancing", check=False).returncode, 0)

    def test_hook_namespaced_agent(self):
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent",
                   "tool_input": {"subagent_type": "bubs:bubs-sales", "description": "pitch"}})
        st = self.state()
        self.assertEqual(st["agents"]["sales"]["state"], "working")
        self.assertEqual(st["agents"]["manager"]["state"], "working")
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent",
                   "tool_input": {"subagent_type": "bubs:bubs-sales", "description": "pitch"},
                   "tool_response": {"totalTokens": 1234}})
        st = self.state()
        self.assertEqual(st["agents"]["sales"]["state"], "done")
        self.assertEqual(st["agents"]["sales"]["tokens"], 1234)

    def test_hook_legacy_squad_prefix(self):
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Task",
                   "tool_input": {"subagent_type": "squad-critic", "description": "review"}})
        self.assertEqual(self.state()["agents"]["critic"]["state"], "working")

    def test_hook_prompt_and_stop(self):
        self.run_bubs("init", "g")  # 1.5.6: hooks write only where a Bubs job exists
        self.hook({"hook_event_name": "UserPromptSubmit"})
        self.assertEqual(self.state()["agents"]["manager"]["state"], "thinking")
        self.hook({"hook_event_name": "Stop"})
        self.assertEqual(self.state()["agents"]["manager"]["state"], "done")

    def test_hook_ignores_non_json(self):
        self.assertEqual(self.run_bubs("hook", stdin="not json", check=False).returncode, 0)


class RolesTeamsConfig(Sandbox):
    def test_roles_inventory(self):
        out = self.run_bubs("roles", "list", "--all").stdout
        for rid in ("researcher", "critic", "skill-scout", "builder", "monitor", "token-economist",
                    "idea-analyst", "architect", "developer", "db-engineer", "marketer", "sales", "caller",
                    "product-manager", "designer", "qa-tester", "devops", "security", "data-analyst",
                    "content-writer", "support", "finance", "legal"):
            self.assertIn(rid, out)

    def test_custom_role_add_remove(self):
        agents = os.path.join(self.home, ".claude", "agents")
        os.makedirs(agents)
        self.run_bubs("roles", "add", "lawyer2", "--team", "operations", "--summary", "s", "--prompt", "p")
        self.assertTrue(os.path.exists(os.path.join(self.home, ".bubs", "roles", "lawyer2.md")))
        self.assertTrue(os.path.exists(os.path.join(agents, "bubs-lawyer2.md")))
        self.run_bubs("roles", "remove", "lawyer2")
        self.assertFalse(os.path.exists(os.path.join(agents, "bubs-lawyer2.md")))
        self.assertNotEqual(self.run_bubs("roles", "remove", "critic", check=False).returncode, 0)

    def test_project_role(self):
        self.run_bubs("roles", "add", "pr", "--scope", "project", "--prompt", "p")
        self.assertTrue(os.path.exists(os.path.join(self.state_dir, "roles", "pr.md")))

    def test_roles_sync_count(self):
        out = os.path.join(self.tmp, "agents")
        self.run_bubs("roles", "sync", "--builtin-only", "--out", out)
        self.assertEqual(len(os.listdir(out)), 31)  # 23 + design-critic (1.1) + discovery-researcher (1.2) + 6 company roles (1.4)

    def test_teams(self):
        self.assertIn("dev-team", self.run_bubs("team", "list").stdout)
        self.run_bubs("team", "use", "research-lab")
        listed = self.run_bubs("roles", "list").stdout
        self.assertIn("data-analyst", listed)
        self.assertNotIn("caller", listed)
        self.assertNotEqual(self.run_bubs("team", "use", "nope", check=False).returncode, 0)

    def test_config_install_mode(self):
        self.assertEqual(json.loads(self.run_bubs("config").stdout)["install_mode"], "ask")  # 1.3.6: was trusted
        self.run_bubs("config", "set", "install_mode", "trusted")
        self.assertEqual(json.loads(self.run_bubs("config").stdout)["install_mode"], "trusted")
        self.assertNotEqual(self.run_bubs("config", "set", "install_mode", "yolo", check=False).returncode, 0)
        self.run_bubs("setup", "--install-mode", "direct")
        self.assertEqual(json.loads(self.run_bubs("config").stdout)["install_mode"], "direct")

    def _seed_skill_cache(self, repo, path):
        """A local clone where `skills install` expects its cache, so no network is needed."""
        cache = os.path.join(self.state_dir, "skill-cache", repo.replace("/", "__"))
        os.makedirs(os.path.join(cache, path))
        with open(os.path.join(cache, path, "SKILL.md"), "w") as f:
            f.write('---\nname: xlsx\ndescription: "spreadsheets"\n---\nhi\n')
        git = lambda *a: subprocess.run(["git", "-C", cache, *a], check=True, capture_output=True)
        git("init", "-q"); git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
        git("sparse-checkout", "init", "--no-cone")

    def test_default_mode_asks_even_for_trusted_owner(self):
        # 1.3.6: the default used to be 'trusted', which installed a reviewed skill from anthropics without asking
        self._seed_skill_cache("anthropics/skills", "skills/xlsx")
        dest = os.path.join(self.home, "skills-out")
        out = self.run_bubs("skills", "install", "anthropics/skills", "skills/xlsx", "--reviewed", "--dest", dest).stdout
        self.assertIn("Not installed: mode is 'ask'", out)
        self.assertFalse(os.path.exists(os.path.join(dest, "xlsx")))
        self.run_bubs("skills", "install", "anthropics/skills", "skills/xlsx", "--yes", "--dest", dest)
        self.assertTrue(os.path.isfile(os.path.join(dest, "xlsx", "SKILL.md")))

    def test_trusted_mode_still_works_when_the_user_chose_it(self):
        self._seed_skill_cache("anthropics/skills", "skills/xlsx")
        self.run_bubs("setup", "--install-mode", "trusted")
        dest = os.path.join(self.home, "skills-out")
        self.run_bubs("skills", "install", "anthropics/skills", "skills/xlsx", "--reviewed", "--dest", dest)
        self.assertTrue(os.path.isfile(os.path.join(dest, "xlsx", "SKILL.md")))

    def test_setup_statusline_preserves_existing(self):
        settings = os.path.join(self.home, ".claude", "settings.json")
        os.makedirs(os.path.dirname(settings))
        with open(settings, "w") as f:
            json.dump({"statusLine": {"type": "command", "command": "mine"}}, f)
        self.assertIn("not changed", self.run_bubs("setup", "--statusline").stdout)
        with open(settings) as f:
            self.assertEqual(json.load(f)["statusLine"]["command"], "mine")


class WidgetServer(Sandbox):
    def test_status_json_and_widget(self):
        self.run_bubs("task", "add", "a", "--agent", "researcher")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, BUBS, "serve", "--port", str(port)], cwd=self.proj,
                             env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                try:
                    body = urllib.request.urlopen(f"http://127.0.0.1:{port}/status.json", timeout=1).read()
                    break
                except OSError:
                    time.sleep(0.1)
            d = json.loads(body)
            for k in ("goal", "metrics", "agents", "tasks", "events", "roster"):
                self.assertIn(k, d)
            js = urllib.request.urlopen(f"http://127.0.0.1:{port}/bubs-widget.js", timeout=2)
            self.assertEqual(js.status, 200)
            page = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read().decode()
            self.assertIn("bubs-widget.js", page)
        finally:
            p.terminate()
            p.wait(5)


if __name__ == "__main__":
    unittest.main()
