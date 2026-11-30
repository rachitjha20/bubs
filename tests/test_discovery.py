"""1.2: discovery-first workflow: user gate, verified dependencies, team head counts, global taste,
skill hints. Deterministic and offline."""
import json
import os
import unittest

from helpers import REPO, Sandbox


def task(st, tid):
    return next(t for t in st["tasks"] if t["id"] == tid)


class DiscoverySandbox(Sandbox):
    def brief_task(self):
        self.run_bubs("task", "add", "Discovery brief", "--id", "B0", "--agent", "discovery-researcher",
                      "--require", "user")
        self.run_bubs("task", "done", "B0")

    def verify(self, tid, *args, check=True):
        return self.run_bubs("task", "verify", tid, *args, check=check)


class UserGate(DiscoverySandbox):
    def test_only_a_human_can_pass_or_fail_the_user_gate(self):
        self.brief_task()
        for args in (("--pass", "--evidence", "brief.md"), ("--fail", "--reason", "nope")):
            r = self.verify("B0", "--gate", "user", "--by", "bubs:bubs-manager", *args, check=False)
            self.assertEqual(r.returncode, 2)
            self.assertIn("only the user", r.stderr)
        self.verify("B0", "--gate", "user", "--by", "human", "--pass", "--evidence", "docs/brief.md")
        self.assertEqual(task(self.state(), "B0")["verification"]["status"], "verified")

    def test_user_requested_changes_open_a_revision_needing_approval_again(self):
        self.brief_task()
        self.verify("B0", "--gate", "user", "--by", "human", "--fail", "--reason", "warmer, less corporate")
        fix = task(self.state(), "B0.c1")
        self.assertEqual((fix["agent"], fix["gates"]), ("discovery-researcher", ["user"]))


class VerifiedDependencies(DiscoverySandbox):
    def test_build_waits_for_an_approved_brief_not_a_finished_one(self):
        self.brief_task()  # done, but not approved
        r = self.run_bubs("task", "run", "Build home page", "--id", "T1", "--agent", "developer", "--deps", "B0",
                          "--deps-verified", "--no-brief", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("waiting on B0", r.stderr)
        self.verify("B0", "--gate", "user", "--by", "human", "--pass", "--evidence", "brief.md")
        self.assertIn("running", self.run_bubs("task", "start", "T1").stdout)

    def test_plain_dependencies_still_only_need_done(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "researcher")
        self.run_bubs("task", "done", "T1")
        self.run_bubs("task", "add", "b", "--id", "T2", "--agent", "developer", "--deps", "T1")
        self.assertIn("running", self.run_bubs("task", "start", "T2").stdout)


class HeadCounts(DiscoverySandbox):
    def test_web_studio_allows_three_developers_but_not_four(self):
        self.run_bubs("team", "use", "web-studio")
        self.assertIn("developer  ×1–3", self.run_bubs("team", "show").stdout)
        for i in range(1, 5):
            self.run_bubs("task", "add", f"page {i}", "--id", f"T{i}", "--agent", "developer")
        for i in range(1, 4):  # the default per-capability cap is 2; the team's count allows 3
            self.run_bubs("agent", "spawn", "--role", "developer", "--task", f"T{i}")
        r = self.run_bubs("agent", "spawn", "--role", "developer", "--task", "T4", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("at most 3 developer", r.stderr)

    def test_team_limits_apply_but_user_config_wins(self):
        self.run_bubs("team", "use", "web-studio")
        for i in range(1, 7):
            role = ["developer", "designer", "qa-tester", "security", "marketer", "sales"][i - 1]
            self.run_bubs("task", "add", f"t{i}", "--id", f"T{i}", "--agent", role)
            self.run_bubs("agent", "spawn", "--role", role, "--task", f"T{i}")  # 6 > default 4: team allows 8
        self.run_bubs("config", "set", "max_concurrent_agents", "6")
        self.run_bubs("task", "add", "t7", "--id", "T7", "--agent", "architect")
        r = self.run_bubs("agent", "spawn", "--role", "architect", "--task", "T7", check=False)
        self.assertEqual(r.returncode, 3)  # the user's own setting (6) beats the team's 8

    def test_default_caps_unchanged_without_a_team(self):
        for i in range(1, 4):
            self.run_bubs("task", "add", f"p{i}", "--id", f"T{i}", "--agent", "developer")
        self.run_bubs("agent", "spawn", "--role", "developer", "--task", "T1")
        self.run_bubs("agent", "spawn", "--role", "developer", "--task", "T2")
        self.assertEqual(self.run_bubs("agent", "spawn", "--role", "developer", "--task", "T3",
                                       check=False).returncode, 3)


class GlobalTaste(DiscoverySandbox):
    def test_opt_in_taste_reaches_other_projects_only(self):
        self.run_bubs("memory", "add", "Calm, lots of white space", "--kind", "taste", "--everywhere")
        self.run_bubs("memory", "add", "This client loves orange", "--kind", "taste")  # this project only
        other = os.path.join(self.tmp, "other-project")
        os.makedirs(other)
        env = {**self.env, "BUBS_DIR": os.path.join(other, ".bubs")}
        self.run_bubs("task", "add", "hero", "--id", "T1", "--agent", "designer", env=env)
        ins = json.loads(self.run_bubs("brief", "T1", "--json", env=env).stdout)["sections"]["User instructions"]
        self.assertIn("Calm, lots of white space [your taste · from an earlier project]", ins)
        self.assertFalse(any("orange" in x for x in ins))
        self.run_bubs("task", "add", "hero", "--id", "T1", "--agent", "designer")
        here = json.loads(self.run_bubs("brief", "T1", "--json").stdout)["sections"]["User instructions"]
        self.assertFalse(any("from an earlier project" in x for x in here))  # not echoed back to its own project

    def test_everywhere_is_only_for_human_taste(self):
        for args in (("--kind", "decision"), ("--kind", "taste", "--by", "designer")):
            r = self.run_bubs("memory", "add", "x", *args, "--everywhere", check=False)
            self.assertEqual(r.returncode, 2, args)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".bubs", "memory", "global-taste.jsonl")))


class RolesAndSkill(DiscoverySandbox):
    def test_skill_hints_reach_agents_as_optional(self):
        with open(os.path.join(REPO, "claude-agents", "bubs-designer.md")) as f:
            body = f.read()
        self.assertIn("frontend-design", body)
        self.assertIn("They're optional", body)

    def test_discovery_role_and_skill_ship_in_both_editions(self):
        for base in (REPO, os.path.join(REPO, "directory-edition")):
            self.assertTrue(os.path.exists(os.path.join(base, "skills", "bubs-discovery", "SKILL.md")), base)
            self.assertTrue(os.path.exists(os.path.join(base, "skills", "bubs", "roles", "discovery-researcher.md")))
            self.assertTrue(os.path.exists(os.path.join(base, "skills", "bubs", "references", "discovery-brief.md")))

    def test_discovery_skill_caps_researchers_and_requires_approval(self):
        with open(os.path.join(REPO, "skills", "bubs-discovery", "SKILL.md")) as f:
            text = f.read()
        flat = " ".join(text.split())  # wrapped lines read as one
        self.assertIn("never more than 3", flat)
        self.assertIn("--require user", text)
        self.assertIn("--deps-verified", text)


if __name__ == "__main__":
    unittest.main()
