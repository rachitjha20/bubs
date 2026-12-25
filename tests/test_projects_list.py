"""Several Bubs projects on one computer: each keeps its own state, the project list that Bubs Desktop
reads names every real job, and a job in a subfolder no longer takes over its parent folder's session."""
import json
import os
import socket
import subprocess
import sys

from helpers import BUBS, Sandbox


class ProjectsList(Sandbox):
    def setUp(self):
        super().setUp()
        self.env.pop("BUBS_DIR")  # these tests are about where state goes without it
        self.list_path = os.path.join(self.home, ".bubs", "projects.json")

    def folder(self, *parts):
        d = os.path.join(self.tmp, *parts)
        os.makedirs(d, exist_ok=True)
        return d

    def listed(self):
        with open(self.list_path) as f:
            return json.load(f)["projects"]

    def test_each_job_is_listed_once_with_its_own_state(self):
        a, b, c = self.folder("work", "bakery"), self.folder("work", "shop"), self.folder("work", "notes")
        self.run_bubs("init", "Bakery launch", cwd=a)
        self.run_bubs("init", "Shop site", cwd=b)
        self.run_bubs("task", "add", "Research", "--agent", "researcher", cwd=b)
        self.run_bubs("report", cwd=c)  # reading creates nothing and lists nothing
        names = sorted(p["name"] for p in self.listed())
        self.assertEqual(names, ["bakery", "shop"])
        for p in self.listed():
            self.assertTrue(p["state_dir"].endswith(os.sep + ".bubs"))
            self.assertEqual(len(p["id"]), 16)
            self.assertTrue(os.path.isfile(os.path.join(p["state_dir"], "roster.json")))
        with open(os.path.join(a, ".bubs", "state.json")) as f:
            self.assertEqual(json.load(f)["goal"], "Bakery launch")
        with open(os.path.join(b, ".bubs", "state.json")) as f:
            st = json.load(f)
        self.assertEqual((st["goal"], len(st["tasks"])), ("Shop site", 1))
        roster = json.load(open(os.path.join(b, ".bubs", "roster.json")))
        self.assertIn("manager", roster)
        self.assertEqual(set(roster["manager"]), {"name", "emoji", "color", "team", "summary"})
        out = json.loads(self.run_bubs("projects", "--json", cwd=c).stdout)
        self.assertEqual(sorted(r["goal"] for r in out), ["Bakery launch", "Shop site"])

    def test_a_folder_without_a_job_is_not_listed(self):
        d = self.folder("plain")
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "what time is it?"}, cwd=d)
        self.assertFalse(os.path.exists(self.list_path) and self.listed())

    def test_hooks_running_in_two_projects_at_once_keep_apart(self):
        a, b = self.folder("p1"), self.folder("p2")
        self.run_bubs("init", "Job one", cwd=a)
        self.run_bubs("init", "Job two", cwd=b)
        procs = []
        for i in range(12):
            d = a if i % 2 else b
            ev = {"hook_event_name": "PreToolUse", "tool_name": "Task", "tool_use_id": f"tu{i}",
                  "tool_input": {"subagent_type": "bubs-researcher", "description": f"look {i}"}}
            procs.append(subprocess.Popen([sys.executable, BUBS, "hook"], cwd=d, env=self.env, text=True,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
            procs[-1].stdin.write(json.dumps(ev))
            procs[-1].stdin.close()
        for p in procs:
            self.assertEqual(p.wait(timeout=60), 0)
        for d, goal in ((a, "Job one"), (b, "Job two")):
            with open(os.path.join(d, ".bubs", "state.json")) as f:
                self.assertEqual(json.load(f)["goal"], goal)
        self.assertEqual(sorted(p["name"] for p in self.listed()), ["p1", "p2"])

    def test_a_new_job_in_a_subfolder_starts_there(self):
        parent = self.folder("Downloads", "BUBS_RELEASE")
        child = self.folder("Downloads", "BUBS_RELEASE", "bakery-launch-job")
        self.run_bubs("init", "Parent job", cwd=parent)
        self.run_bubs("init", "Bakery launch", cwd=child)
        self.run_bubs("task", "add", "Plan", "--agent", "planner", cwd=child)
        with open(os.path.join(parent, ".bubs", "state.json")) as f:
            st = json.load(f)
        self.assertEqual((st["goal"], st["tasks"]), ("Parent job", []))  # the parent's job is untouched
        with open(os.path.join(child, ".bubs", "state.json")) as f:
            self.assertEqual(len(json.load(f)["tasks"]), 1)

    def test_hooks_stay_in_the_folder_the_session_started_in(self):
        parent = self.folder("dl")
        child = self.folder("dl", "job")
        self.run_bubs("init", "Parent job", cwd=parent)
        env = {**self.env, "CLAUDE_PROJECT_DIR": child}
        ev = {"hook_event_name": "PreToolUse", "tool_name": "Task", "tool_use_id": "tu1",
              "tool_input": {"subagent_type": "bubs-researcher", "description": "look"}}
        self.run_bubs("hook", stdin=json.dumps(ev), env=env, cwd=child)
        self.assertTrue(os.path.isfile(os.path.join(child, ".bubs", "state.json")))
        with open(os.path.join(parent, ".bubs", "state.json")) as f:
            self.assertEqual(json.load(f)["agents"]["researcher"]["state"], "idle")
        # from a subfolder of that session's folder, the session's own state is used
        sub = self.folder("dl", "job", "site")
        self.run_bubs("set", "critic", "working", "check", env=env, cwd=sub)
        with open(os.path.join(child, ".bubs", "state.json")) as f:
            self.assertEqual(json.load(f)["agents"]["critic"]["state"], "working")
        self.assertFalse(os.path.exists(os.path.join(sub, ".bubs")))

    def test_a_repository_is_a_project_of_its_own(self):
        outer = self.folder("code")
        repo = self.folder("code", "repo")
        os.makedirs(os.path.join(repo, ".git"))
        self.run_bubs("init", "Outer job", cwd=outer)
        sub = self.folder("code", "repo", "site")
        self.run_bubs("set", "critic", "working", "x", cwd=sub)
        with open(os.path.join(outer, ".bubs", "state.json")) as f:
            self.assertEqual(json.load(f)["agents"]["critic"]["state"], "idle")
        self.assertTrue(os.path.isfile(os.path.join(repo, ".bubs", "state.json")))
        # inside a repository, a subfolder still uses the repository's session (the old behaviour)
        self.run_bubs("init", "Repo job", cwd=repo)
        self.run_bubs("task", "add", "Fix", "--agent", "developer", cwd=sub)
        with open(os.path.join(repo, ".bubs", "state.json")) as f:
            self.assertEqual(len(json.load(f)["tasks"]), 1)

    def test_list_drops_gone_projects_and_forget_works(self):
        a, b = self.folder("x", "a"), self.folder("x", "b")
        self.run_bubs("init", "A", cwd=a)
        self.run_bubs("init", "B", cwd=b)
        import shutil
        shutil.rmtree(a)
        out = json.loads(self.run_bubs("projects", "--json", cwd=b).stdout)
        self.assertEqual([r["name"] for r in out], ["b"])
        r = self.run_bubs("projects", "forget", out[0]["id"], cwd=b)
        self.assertIn("forgot", r.stdout)
        self.assertEqual(self.listed(), [])
        self.assertTrue(os.path.isfile(os.path.join(b, ".bubs", "state.json")))  # files untouched
        self.assertNotEqual(self.run_bubs("projects", "forget", "nope", cwd=b, check=False).returncode, 0)
        self.assertIn("No Bubs jobs", self.run_bubs("projects", cwd=b).stdout)

    def test_a_broken_list_never_breaks_a_job(self):
        os.makedirs(os.path.dirname(self.list_path), exist_ok=True)
        with open(self.list_path, "w") as f:
            f.write("{not json")
        d = self.folder("ok")
        self.run_bubs("init", "Still works", cwd=d)
        self.assertEqual([p["name"] for p in self.listed()], ["ok"])

    def test_the_list_is_kept_short_and_newest_first(self):
        os.makedirs(os.path.dirname(self.list_path), exist_ok=True)
        old = []
        for i in range(60):
            sd = self.folder("many", f"p{i}", ".bubs")
            open(os.path.join(sd, "state.json"), "w").write("{}")
            old.append({"id": f"{i:016x}", "state_dir": os.path.realpath(sd), "last_seen": i})
        with open(self.list_path, "w") as f:
            json.dump({"version": 1, "projects": old}, f)
        d = self.folder("newest")
        self.run_bubs("init", "Newest", cwd=d)
        got = self.listed()
        self.assertEqual(len(got), 50)
        self.assertEqual(got[0]["name"], "newest")

    def test_home_folder_is_never_listed(self):
        self.run_bubs("init", "In home", cwd=self.home)
        self.assertFalse(os.path.exists(self.list_path) and self.listed())

    def test_serve_explains_a_taken_port(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        try:
            r = self.run_bubs("serve", "--port", str(port), check=False, timeout=20)
        finally:
            s.close()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(f"port {port} is taken", r.stderr)
        self.assertIn("Bubs Desktop doesn't need serve", r.stderr)


if __name__ == "__main__":
    import unittest
    unittest.main()
