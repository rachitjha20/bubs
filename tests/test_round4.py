"""Round 4 fixes: what the six quick-start skill runs on 25 Dec turned up (plugin 1.5.4)."""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from helpers import Sandbox  # noqa: E402

SKILLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills")


class CloseChecksFirst(Sandbox):
    def test_close_without_verdict_leaves_task_untouched(self):
        self.run_bubs("init", "t")
        self.run_bubs("task", "add", "x", "--id", "P1", "--agent", "developer")
        r = self.run_bubs("task", "close", "P1", "--by", "critic", "--evidence", "e", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--pass or --fail", r.stderr)
        self.assertNotIn("P1 done", r.stdout)
        t = self.state()["tasks"][0]
        self.assertEqual(t["state"], "PENDING")
        self.assertEqual((t.get("verification") or {}).get("status", "unverified"), "unverified")

    def test_close_without_by_is_refused_before_done(self):
        self.run_bubs("init", "t")
        self.run_bubs("task", "add", "x", "--id", "P1", "--agent", "developer")
        r = self.run_bubs("task", "close", "P1", "--pass", "--evidence", "e", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.state()["tasks"][0]["state"], "PENDING")


class HonestLabels(Sandbox):
    def test_failed_review_is_not_listed_as_verified(self):
        self.run_bubs("init", "t")
        self.run_bubs("task", "add", "qa", "--id", "Q1", "--agent", "qa-tester", "--review")
        self.run_bubs("task", "close", "Q1", "--by", "qa-tester", "--fail", "--evidence", "2 bugs",
                      "--reason", "bugs")
        line = [l for l in self.run_bubs("task", "list").stdout.splitlines() if l.startswith("Q1")][0]
        self.assertIn("reviewed:FAIL", line)
        self.assertNotIn(" verified", line)

    def test_one_agent_route_records_self_checks(self):
        r = self.run_bubs("init", "t", "--one-agent")
        self.assertIn("self-check", r.stdout)
        self.run_bubs("task", "add", "x", "--id", "P1", "--agent", "developer")
        self.run_bubs("task", "close", "P1", "--by", "critic", "--pass", "--evidence", "ran it")
        self.assertTrue(self.state()["tasks"][0]["verification"]["self_checked"])
        line = [l for l in self.run_bubs("task", "list").stdout.splitlines() if l.startswith("P1")][0]
        self.assertIn("self-checked", line)
        self.assertIn("✓self", self.run_bubs("report").stdout)

    def test_team_route_still_verifies(self):
        self.run_bubs("init", "t")
        self.run_bubs("task", "add", "x", "--id", "P1", "--agent", "developer")
        self.run_bubs("task", "close", "P1", "--by", "critic", "--pass", "--evidence", "ran it")
        self.assertFalse(self.state()["tasks"][0]["verification"].get("self_checked"))


class OwnRoles(Sandbox):
    def test_roles_add_writes_only_its_own_agent_and_quotes_yaml(self):
        agents = os.path.join(self.home, ".claude", "agents")
        r = self.run_bubs("roles", "add", "gst", "--team", "operations",
                          "--summary", 'GST: rates "and" filing', "--prompt", "Do GST.")
        self.assertEqual(os.listdir(agents), ["bubs-gst.md"])   # created, and nothing else synced
        self.assertIn("bubs-gst.md", r.stdout)
        card = open(os.path.join(self.home, ".bubs", "roles", "gst.md"), encoding="utf-8").read()
        fm = card.split("---")[1]
        self.assertRegex(fm, r'summary: "GST: rates \\"and\\" filing"')
        listed = self.run_bubs("roles", "list", "--all").stdout
        self.assertIn('GST: rates "and" filing', listed)


class SetupAndChecks(Sandbox):
    def test_broken_settings_json_is_a_plain_error(self):
        os.makedirs(os.path.join(self.home, ".claude"))
        path = os.path.join(self.home, ".claude", "settings.json")
        with open(path, "w") as f:
            f.write("{broken")
        r = self.run_bubs("setup", "--statusline", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("isn't valid JSON", r.stderr)
        self.assertEqual(open(path).read(), "{broken")
        self.assertFalse(os.path.exists(path + ".bubs-backup"))

    def test_check_with_leading_env_assignment(self):
        self.run_bubs("init", "t")
        self.run_bubs("check", "add", "envt", "--cmd", "FOO=bar sh -c 'echo $FOO'")
        r = self.run_bubs("check", "run", "envt")
        self.assertIn("✓ envt", r.stdout)
        self.assertIn("bar", r.stdout)


class BriefingPaths(Sandbox):
    def test_briefing_commands_name_the_script(self):
        self.run_bubs("init", "t")
        self.run_bubs("task", "add", "q", "--id", "Q1", "--agent", "qa-tester", "--review")
        out = self.run_bubs("brief", "Q1").stdout
        self.assertNotRegex(out, r"`bubs\.py ")
        self.assertIn(os.path.join("scripts", "bubs.py") + '" task close Q1', out)


class Frames(Sandbox):
    def test_short_scroll_warns(self):
        d = os.path.join(self.proj, "frames")
        os.makedirs(d)
        for i in range(10):
            with open(os.path.join(d, f"f{i:03}.webp"), "wb") as f:
                f.write(b"RIFF" + b"\0" * 200)
        r = self.run_bubs("frames", "check", d, check=False)
        self.assertIn("under two phone screens", r.stdout)


class Docs(unittest.TestCase):
    def read(self, *p):
        with open(os.path.join(SKILLS, *p), encoding="utf-8") as f:
            return f.read()

    def test_setup_counts_the_real_roster(self):
        n = len([f for f in os.listdir(os.path.join(SKILLS, "bubs", "roles")) if f.endswith(".md")])
        m = re.search(r"the (\d+) Bubs agents", self.read("bubs-setup", "SKILL.md"))
        self.assertTrue(m)
        self.assertIn(int(m.group(1)), (n, n - 1))   # the Captain (manager) isn't an agent file

    def test_reduced_motion_player_draws_once_frames_load(self):
        fs = self.read("bubs", "references", "frame-sequence.md")
        self.assertIn("if (reduced) onScroll();", fs)
        self.assertIn("peakPerSecond", fs)

    def test_one_agent_route_documented(self):
        self.assertIn("--one-agent", self.read("bubs", "references", "team.md"))  # team-only text lives there since 1.5.5

    def test_quick_start_skills_skip_the_skill_suggestion(self):
        self.assertIn("quick-start skills.", self.read("bubs", "SKILL.md").split("## 2. Roster")[0])


if __name__ == "__main__":
    unittest.main()
