"""Probes for suspected V1 reliability bugs. Each test states the CORRECT behaviour.

At baseline these are expected to fail; each fix in V2 must turn its probe green.
"""
import json
import os
import unittest

from helpers import Sandbox


class KnownBugs(Sandbox):
    def test_init_without_budget_does_not_crash(self):
        self.run_bubs("init", "a goal")

    def test_duplicate_task_add_is_idempotent(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.assertEqual(len(self.state()["tasks"]), 1)

    def test_corrupt_state_is_not_silently_overwritten(self):
        self.run_bubs("task", "add", "precious", "--id", "T1")
        path = os.path.join(self.state_dir, "state.json")
        with open(path, "a") as f:
            f.write("{garbage")  # simulate a torn write
        self.run_bubs("task", "add", "next", "--id", "T2", check=False)
        kept = [f for f in os.listdir(self.state_dir) if "corrupt" in f or f.endswith(".bak")]
        self.assertTrue(kept, "the corrupt state file (and the task it held) was destroyed")

    def test_hook_never_fails_the_host(self):
        # a hook must exit 0 even when state is unreadable/unwritable
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            f.write("[1, 2, 3]")  # valid JSON, wrong shape
        r = self.hook({"hook_event_name": "UserPromptSubmit"}, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_legacy_squad_state_dir_is_used(self):
        env = dict(self.env)
        env.pop("BUBS_DIR")
        legacy = os.path.join(self.proj, ".squad")
        os.makedirs(legacy)
        with open(os.path.join(legacy, "state.json"), "w") as f:
            json.dump({"goal": "v1 goal", "budget": 60000, "started": 0, "agents": {},
                       "tasks": [{"id": "T1", "title": "old", "agent": "researcher", "status": "done",
                                  "deps": [], "tokens": 0, "created": 0}], "events": []}, f)
        out = self.run_bubs("report", env=env).stdout
        self.assertIn("T1", out, "existing V1 .squad session is invisible after the rename")

    def test_legacy_squad_dir_env(self):
        env = dict(self.env)
        env.pop("BUBS_DIR")
        env["SQUAD_DIR"] = os.path.join(self.tmp, "legacy")
        self.run_bubs("task", "add", "x", env=env)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "legacy", "state.json")))

    def test_legacy_squad_py_entrypoint(self):
        path = os.path.join(os.path.dirname(__import__("helpers").BUBS), "squad.py")
        self.assertTrue(os.path.exists(path), "scripts/squad.py (V1 entry point) no longer exists")


if __name__ == "__main__":
    unittest.main()
