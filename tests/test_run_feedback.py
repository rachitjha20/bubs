"""Regressions from the first real Bubs job (redesigning the website, 2026-12-24)."""
import json
import os
import unittest

from helpers import Sandbox


class CaptainNotesAreNotUserDecisions(Sandbox):
    def test_captain_taste_and_decision_are_labelled_as_the_captains(self):
        self.run_bubs("init", "redesign the site")
        self.run_bubs("memory", "add", "Warm and handmade", "--kind", "taste")  # the user's words
        self.run_bubs("memory", "add", "Look comes from the corner widget", "--kind", "taste", "--by", "manager")
        self.run_bubs("memory", "add", "Skipped the interview", "--kind", "decision", "--by", "manager")
        self.run_bubs("task", "add", "Design it", "--id", "T1", "--agent", "designer")
        out = self.run_bubs("task", "run", "--id", "T1").stdout
        user = out.split("User instructions:")[1].split("Your role:")[0]
        self.assertIn("Warm and handmade [user decision]", user)
        self.assertNotIn("corner widget", user)
        self.assertNotIn("Skipped the interview", user)
        self.assertIn("Look comes from the corner widget [Captain's decision]", out)
        self.assertIn("Skipped the interview [Captain's decision]", out)

    def test_agents_still_cannot_write_user_decisions(self):
        self.run_bubs("init", "x")
        r = self.run_bubs("memory", "add", "y", "--kind", "decision", "--by", "developer",
                          "--status", "user_decision", check=False)
        self.assertNotEqual(r.returncode, 0)


class MergedGateFailureShowsInList(Sandbox):
    def test_second_gate_failure_is_marked_failed(self):
        self.run_bubs("init", "x")
        self.run_bubs("task", "add", "Build page", "--id", "T1", "--agent", "developer", "--ui")
        self.run_bubs("task", "run", "--id", "T1", "--no-brief")
        self.run_bubs("task", "done", "T1")
        self.run_bubs("task", "verify", "T1", "--gate", "function", "--by", "qa-tester", "--fail",
                      "--criterion", "function", "--reason", "broken link", "--evidence", "qa/x.js")
        out = self.run_bubs("task", "verify", "T1", "--gate", "taste", "--by", "design-critic", "--fail",
                            "--criterion", "taste", "--reason", "no gutter", "--evidence", "s.png").stdout
        self.assertIn("added to the open correction", out)
        line = next(l for l in self.run_bubs("task", "list").stdout.splitlines() if l.startswith("T1 "))
        self.assertIn("function:✗", line)
        self.assertIn("taste:✗", line)


class HeartbeatTokens(Sandbox):
    def status(self):
        with open(os.path.join(self.state_dir, "state.json")) as f:
            return json.load(f)

    def test_heartbeat_tokens_count_while_working(self):
        self.run_bubs("init", "x")
        self.run_bubs("task", "run", "build", "--id", "T1", "--agent", "developer", "--no-brief")
        out = self.run_bubs("task", "heartbeat", "T1", "--tokens", "3600").stdout
        self.assertIn("+3600 tokens", out)
        st = self.status()
        dev = st["agents"]["developer"]
        self.assertEqual(dev["state"], "working")
        self.assertEqual(dev["tokens"], 3600)
        task = next(t for t in st["tasks"] if t["id"] == "T1")
        self.assertEqual(task["tokens"], 3600)
        self.run_bubs("task", "done", "T1", "--tokens", "400")  # a delta: the total is 4000
        self.assertEqual(self.status()["agents"]["developer"]["tokens"], 4000)

    def test_heartbeat_without_tokens_unchanged(self):
        self.run_bubs("init", "x")
        self.run_bubs("task", "run", "build", "--id", "T1", "--agent", "developer", "--no-brief")
        out = self.run_bubs("task", "heartbeat", "T1").stdout
        self.assertNotIn("tokens", out)
        self.assertEqual(self.status()["agents"]["developer"]["tokens"], 0)


if __name__ == "__main__":
    unittest.main()
