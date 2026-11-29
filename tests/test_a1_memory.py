"""Milestone A1: project identity and project-scoped memory. Deterministic and offline."""
import json
import os
import shutil
import subprocess
import sys
import time
import unittest

from helpers import BUBS, SCRIPTS, Sandbox

sys.path.insert(0, SCRIPTS)
import bubs_kernel as K  # noqa: E402

HAS_GIT = shutil.which("git") is not None


class MemorySandbox(Sandbox):
    def mem(self, *args, check=True, env=None, cwd=None):
        return self.run_bubs("memory", *args, check=check, env=env, cwd=cwd)

    def add(self, text, *args, env=None, cwd=None):
        return self.mem("add", text, *args, env=env, cwd=cwd).stdout.strip()

    def listing(self, *args, env=None, cwd=None):
        return json.loads(self.mem("list", "--json", *args, env=env, cwd=cwd).stdout or "[]")

    def project_id(self, env=None, cwd=None):
        return json.loads(self.run_bubs("project", "--json", env=env, cwd=cwd).stdout)["project_id"]


class Identity(MemorySandbox):
    def test_id_created_once_and_stable(self):
        pid = self.project_id()
        self.assertTrue(pid.startswith("p-"))
        self.assertEqual(self.project_id(), pid)
        self.assertIn("project_created", [e["type"] for e in K.read_journal(self.state_dir)])

    def test_same_folder_name_different_projects(self):
        other = os.path.join(self.tmp, "elsewhere", "proj")
        os.makedirs(other)
        env = {**self.env, "BUBS_DIR": os.path.join(other, ".bubs")}
        self.assertNotEqual(self.project_id(), self.project_id(env=env))

    def test_moved_project_keeps_id_and_memory(self):
        pid = self.project_id()
        rid = self.add("API uses REST", "--kind", "architecture")
        moved = os.path.join(self.tmp, "moved-here")
        shutil.move(self.proj, moved)
        env = {**self.env, "BUBS_DIR": os.path.join(moved, ".bubs")}
        d = json.loads(self.run_bubs("project", "--json", env=env, cwd=moved).stdout)
        self.assertEqual(d["project_id"], pid)
        self.assertIn("relocated", d["notes"])
        self.assertEqual([p["path"] for p in d["paths"]], [self.proj, moved])
        self.assertEqual([r["id"] for r in self.listing(env=env, cwd=moved)], [rid])
        shutil.move(moved, self.proj)  # put it back so tearDown and later helpers work

    def test_copied_project_is_flagged_and_can_fork(self):
        pid = self.project_id()
        rid = self.add("shared history")
        copy = os.path.join(self.tmp, "copy")
        shutil.copytree(self.proj, copy)
        env = {**self.env, "BUBS_DIR": os.path.join(copy, ".bubs")}
        self.assertIn("looks like a copy", self.run_bubs("project", env=env).stdout)
        self.run_bubs("project", "fork", env=env)
        new = self.project_id(env=env)
        self.assertNotEqual(new, pid)
        self.assertEqual([r["id"] for r in self.listing(env=env)], [rid])  # inherited memory still readable
        new_rid = self.add("only in the copy", env=env)
        self.assertNotIn(new_rid, [r["id"] for r in self.listing()])  # and the original never sees it
        self.assertEqual(self.project_id(), pid)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_git_fingerprint_without_credentials(self):
        git = lambda *a: subprocess.run(["git", "-C", self.proj, *a], check=True, capture_output=True)
        git("init", "-q")
        git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "root")
        git("remote", "add", "origin", "https://alice:ghp_abcdefghijklmnopqrstuvwx1234@github.com/acme/app.git")
        root = subprocess.run(["git", "-C", self.proj, "rev-list", "--max-parents=0", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        d = json.loads(self.run_bubs("project", "--json").stdout)
        self.assertEqual(d["git"]["root_commit"], root)
        self.assertEqual(d["git"]["remote"], "https://github.com/acme/app.git")
        with open(os.path.join(self.state_dir, "project.json")) as f:
            self.assertNotIn("ghp_", f.read())


class Records(MemorySandbox):
    def test_add_list_show_and_fields(self):
        rid = self.add("Tests use pytest", "--kind", "convention", "--source", "pyproject.toml",
                       "--tags", "testing,python", "--confidence", "0.9")
        [r] = self.listing()
        for k in ("id", "project_id", "scope", "agent_id", "kind", "content", "status", "by", "source",
                  "confidence", "tags", "ts", "version", "effective_status"):
            self.assertIn(k, r)
        self.assertEqual((r["id"], r["status"], r["by"], r["source"]), (rid, "confirmed", "human", "pyproject.toml"))
        self.assertEqual(r["project_id"], self.project_id())
        self.assertEqual(r["tags"], ["python", "testing"])
        shown = json.loads(self.mem("show", rid).stdout)
        self.assertEqual(shown["record"]["content"], "Tests use pytest")

    def test_default_statuses(self):
        self.add("Ship by Friday", "--kind", "decision")
        self.add("Maybe cache the API", "--kind", "finding", "--by", "researcher")
        by_content = {r["content"]: r for r in self.listing()}
        self.assertEqual(by_content["Ship by Friday"]["status"], "user_decision")
        self.assertEqual(by_content["Maybe cache the API"]["status"], "unverified")  # agent claims start unverified
        self.assertEqual(by_content["Maybe cache the API"]["by"], "researcher")

    def test_only_humans_record_user_decisions(self):
        r = self.mem("add", "we chose X", "--kind", "decision", "--by", "architect", "--status", "user_decision",
                     check=False)
        self.assertEqual(r.returncode, 2)

    def test_agent_cannot_override_user_decision(self):
        rid = self.add("Use SQLite", "--kind", "decision")
        r = self.mem("supersede", rid, "Use Postgres", "--by", "bubs:bubs-architect", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("proposal", r.stderr)
        r = self.mem("stale", rid, "--reason", "outdated", "--by", "architect", check=False)
        self.assertEqual(r.returncode, 2)
        self.add("Postgres would scale better", "--kind", "decision", "--by", "architect", "--status", "proposed")
        statuses = sorted(r["status"] for r in self.listing())
        self.assertEqual(statuses, ["proposed", "user_decision"])

    def test_supersede_chain_preserves_history(self):
        a = self.add("Deploy to Heroku", "--kind", "decision")
        b = self.mem("supersede", a, "Deploy to Fly.io").stdout.strip()
        current = self.listing()
        self.assertEqual([r["id"] for r in current], [b])
        everything = {r["id"]: r for r in self.listing("--all")}
        self.assertEqual(everything[a]["effective_status"], "superseded")
        self.assertEqual(everything[a]["superseded_by"], b)
        self.assertEqual(json.loads(self.mem("show", b).stdout)["replaces"][0]["id"], a)
        self.assertEqual(self.mem("supersede", a, "again", check=False).returncode, 2)  # already replaced

    def test_stale_and_expiry(self):
        a = self.add("Node 18 is the target", "--kind", "dependency", "--by", "devops")
        self.mem("stale", a, "--reason", "moved to Node 22", "--by", "devops")
        self.mem("stale", a, "--reason", "moved to Node 22", "--by", "devops")  # idempotent
        self.assertEqual(self.listing(), [])
        [r] = self.listing("--all")
        self.assertEqual((r["effective_status"], r["stale"]["reason"]), ("stale", "moved to Node 22"))
        self.add("temporary flag", "--expires", "0.000001")  # about 86 ms
        time.sleep(0.5)  # well past expiry, so the check never races the clock
        self.assertEqual(self.listing(), [])
        self.assertEqual(self.listing("--all")[-1]["effective_status"], "expired")

    def test_filters(self):
        self.add("A", "--kind", "issue")
        self.add("B", "--kind", "convention")
        self.assertEqual([r["content"] for r in self.listing("--for-kind", "issue")], ["A"])
        self.assertEqual([r["content"] for r in self.listing("--grep", "b")], ["B"])

    def test_bad_input(self):
        self.assertEqual(self.mem("add", "x", "--scope", "galaxy", check=False).returncode, 2)
        self.assertEqual(self.mem("add", "   ", check=False).returncode, 2)
        self.assertEqual(self.mem("add", "x" * 2001, check=False).returncode, 2)
        self.assertEqual(self.mem("add", "x", "--confidence", "1.5", check=False).returncode, 2)
        self.assertNotEqual(self.mem("add", "x", "--kind", "gossip", check=False).returncode, 0)
        self.assertEqual(self.mem("show", "m-nope", check=False).returncode, 2)


class Scopes(MemorySandbox):
    def test_agent_namespaces_are_isolated_files(self):
        self.add("found the bug in parser.py:88", "--scope", "agent:researcher", "--kind", "finding",
                 "--by", "researcher")
        self.add("plan: T1 then T2", "--scope", "captain", "--kind", "status", "--by", "manager")
        files = sorted(os.listdir(os.path.join(self.state_dir, "memory")))
        self.assertEqual(files, ["agent-researcher.jsonl", "captain.jsonl"])
        self.assertEqual([r["content"] for r in self.listing("--in", "agent:researcher")],
                         ["found the bug in parser.py:88"])
        self.assertEqual(self.listing("--in", "agent:builder"), [])

    def test_path_traversal_in_agent_id_is_neutralised(self):
        self.add("x", "--scope", "agent:../../../etc/evil")
        mem_dir = os.path.join(self.state_dir, "memory")
        self.assertEqual(os.listdir(mem_dir), ["agent-etc-evil.jsonl"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "etc")))

    def test_supersede_stays_in_scope(self):
        rid = self.add("x", "--scope", "agent:researcher", "--by", "researcher")
        self.assertEqual(self.mem("supersede", rid, "y", "--by", "researcher").returncode, 0)
        self.assertEqual(self.listing("--in", "agent:researcher")[0]["content"], "y")


class SafetyAndConcurrency(MemorySandbox):
    def test_secrets_redacted_and_journal_holds_no_content(self):
        self.add("deploy key is token=ghp_abcdefghijklmnopqrstuvwx1234 for prod")
        mem_file = os.path.join(self.state_dir, "memory", "project.jsonl")
        with open(mem_file) as f:
            raw = f.read()
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwx1234", raw)
        self.assertIn("[REDACTED]", raw)
        with open(os.path.join(self.state_dir, "events.jsonl")) as f:
            self.assertNotIn("deploy key", f.read())

    def test_other_projects_memory_is_never_shown(self):
        self.add("secret plan of project A")
        b_proj = os.path.join(self.tmp, "B")
        os.makedirs(b_proj)
        env_b = {**self.env, "BUBS_DIR": os.path.join(b_proj, ".bubs")}
        self.assertEqual(self.listing(env=env_b), [])
        os.makedirs(os.path.join(b_proj, ".bubs", "memory"))  # someone copies A's file into B
        shutil.copy(os.path.join(self.state_dir, "memory", "project.jsonl"),
                    os.path.join(b_proj, ".bubs", "memory", "project.jsonl"))
        r = self.mem("list", env=env_b)
        self.assertNotIn("secret plan", r.stdout)
        self.assertIn("another project", r.stderr)

    def test_torn_line_is_skipped(self):
        self.add("first")
        with open(os.path.join(self.state_dir, "memory", "project.jsonl"), "a") as f:
            f.write('{"op": "add", "id": "m-torn')
        self.add("second")
        self.assertEqual([r["content"] for r in self.listing()], ["first", "second"])

    def test_parallel_writers_lose_nothing(self):
        self.project_id()  # create the identity first, as any normal first command would
        procs = [subprocess.Popen([sys.executable, BUBS, "memory", "add", f"fact {i}", "--by", f"agent{i % 3}"],
                                  cwd=self.proj, env=self.env, stdout=subprocess.DEVNULL) for i in range(20)]
        self.assertEqual([p.wait(60) for p in procs], [0] * 20)
        self.assertEqual(sorted(r["content"] for r in self.listing()), sorted(f"fact {i}" for i in range(20)))

    def test_parallel_first_use_creates_one_identity(self):
        procs = [subprocess.Popen([sys.executable, BUBS, "project", "--json"], cwd=self.proj, env=self.env,
                                  stdout=subprocess.PIPE, text=True) for _ in range(8)]
        ids = {json.loads(p.communicate(timeout=60)[0])["project_id"] for p in procs}
        self.assertEqual(len(ids), 1)

    def test_memory_does_not_touch_task_state(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        before = self.state()
        self.add("note")
        self.assertEqual(self.state(), before)  # one authority for task state: the kernel

    def test_legacy_squad_dir(self):
        env = dict(self.env)
        env.pop("BUBS_DIR")
        os.makedirs(os.path.join(self.proj, ".squad"))
        with open(os.path.join(self.proj, ".squad", "state.json"), "w") as f:
            json.dump({"goal": "", "agents": {}, "tasks": [], "events": []}, f)
        self.add("v1 project memory", env=env)
        self.assertTrue(os.path.exists(os.path.join(self.proj, ".squad", "memory", "project.jsonl")))


if __name__ == "__main__":
    unittest.main()
