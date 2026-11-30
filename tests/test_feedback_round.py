"""User-testing feedback round: taste gate, browser-capable roles, standing criteria, `task run`,
honest token labels, website preset, taste memory. Deterministic and offline."""
import json
import os
import sys
import unittest

from helpers import REPO, Sandbox


def task(st, tid):
    return next(t for t in st["tasks"] if t["id"] == tid)


class FeedbackSandbox(Sandbox):
    def verify(self, tid, *args, check=True):
        return self.run_bubs("task", "verify", tid, *args, check=check)

    def ui_task(self, tid="T1", agent="developer", *extra):
        self.run_bubs("task", "add", "landing page", "--id", tid, "--agent", agent, "--ui", *extra)
        self.run_bubs("task", "done", tid)


class TasteGate(FeedbackSandbox):
    def test_ui_task_needs_function_and_taste(self):
        self.ui_task()
        self.assertEqual(task(self.state(), "T1")["gates"], ["function", "taste"])
        out = self.verify("T1", "--gate", "function", "--by", "qa-tester", "--pass", "--evidence", "flows ok").stdout
        self.assertIn("still needs: taste", out)
        t = task(self.state(), "T1")
        self.assertEqual(t["verification"]["status"], "unverified")        # not verified on function alone
        self.assertIn("function:✓ taste:·", self.run_bubs("task", "list").stdout)
        self.assertNotIn("✓", self.run_bubs("report").stdout.split("T1")[1][:4])
        self.verify("T1", "--gate", "taste", "--by", "design-critic", "--pass", "--evidence", "shots/375.png shots/1440.png")
        t = task(self.state(), "T1")
        self.assertEqual(t["verification"]["status"], "verified")
        self.assertEqual(t["verification"]["gates"]["taste"]["by"], "design-critic")
        self.assertIn("✅✓", self.run_bubs("report").stdout)

    def test_each_gate_must_be_independent(self):
        self.ui_task(agent="designer")
        r = self.verify("T1", "--gate", "taste", "--by", "designer", "--pass", "--evidence", "x", check=False)
        self.assertEqual(r.returncode, 2)   # nobody grades their own look either

    def test_taste_failure_opens_correction_needing_all_gates_and_is_remembered(self):
        self.ui_task()
        self.verify("T1", "--gate", "function", "--by", "qa-tester", "--pass", "--evidence", "ok")
        out = self.verify("T1", "--gate", "taste", "--by", "design-critic", "--fail",
                          "--reason", "too generic: gradient hero and three icon cards").stdout
        self.assertIn("correction T1.c1", out)
        st = self.state()
        fix = task(st, "T1.c1")
        self.assertEqual(fix["gates"], ["function", "taste"])   # the fix must re-pass every gate
        mem = json.loads(self.run_bubs("memory", "list", "--json", "--for-kind", "failed_approach").stdout)
        self.assertIn("Rejected look on T1: too generic", mem[0]["content"])
        brief = json.loads(self.run_bubs("brief", "T1.c1", "--json").stdout)["sections"]
        self.assertTrue(any("Rejected look on T1" in x for x in brief["Failures and failed approaches"]))
        self.run_bubs("task", "done", "T1.c1")
        self.verify("T1.c1", "--gate", "taste", "--by", "design-critic", "--pass", "--evidence", "new shots")
        self.assertEqual(task(self.state(), "T1")["verification"]["status"], "correction_pending")  # function not re-checked yet
        out = self.verify("T1.c1", "--gate", "function", "--by", "qa-tester", "--pass", "--evidence", "regression ok").stdout
        self.assertIn("T1 verified (via correction T1.c1)", out)

    def test_gate_validation(self):
        self.run_bubs("task", "add", "api", "--id", "T1", "--agent", "developer")
        self.run_bubs("task", "done", "T1")
        self.assertEqual(self.verify("T1", "--gate", "taste", "--by", "design-critic", "--pass", "--evidence", "x",
                                     check=False).returncode, 2)   # no taste gate on non-UI work
        self.ui_task("T2")
        self.assertEqual(self.verify("T2", "--gate", "vibes", "--by", "critic", "--pass", "--evidence", "x",
                                     check=False).returncode, 2)

    def test_custom_gates_and_config(self):
        self.run_bubs("task", "add", "form", "--id", "T1", "--agent", "developer", "--require", "function",
                      "--require", "accessibility")
        self.assertEqual(task(self.state(), "T1")["gates"], ["function", "accessibility"])
        self.run_bubs("config", "set", "ui_gates", "taste")  # a bare string is fine for one gate
        cfg = json.loads(self.run_bubs("config").stdout)
        self.assertIn("taste", cfg["ui_gates"])

    def test_plain_tasks_are_unchanged(self):
        self.run_bubs("task", "add", "api", "--id", "T1", "--agent", "developer")
        self.run_bubs("task", "done", "T1")
        self.assertIn("verified by critic", self.verify("T1", "--by", "critic", "--pass", "--evidence", "ok").stdout)


class StandingCriteria(FeedbackSandbox):
    def test_standing_criteria_reach_every_briefing_and_verdict(self):
        self.run_bubs("memory", "add", "No horizontal scroll at 375px", "--kind", "acceptance")
        self.run_bubs("task", "add", "hero", "--id", "T1", "--agent", "developer", "--accept", "loads under 2s")
        self.run_bubs("task", "add", "footer", "--id", "T2", "--agent", "developer")
        for tid in ("T1", "T2"):
            crit = json.loads(self.run_bubs("brief", tid, "--json").stdout)["sections"]["Acceptance criteria"]
            self.assertIn("(standing) No horizontal scroll at 375px", crit)
        self.run_bubs("task", "done", "T1")
        out = self.verify("T1", "--by", "qa-tester", "--fail", "--criterion", "No horizontal scroll at 375px").stdout
        self.assertIn("correction T1.c1", out)   # a standing criterion is a valid failure reason
        self.run_bubs("task", "done", "T2")
        r = self.verify("T2", "--by", "qa-tester", "--fail", "--criterion", "made up")
        self.assertIn("recorded as free text", r.stdout)  # 1.3: free text is kept, with a warning

    def test_taste_notes_are_user_instructions(self):
        self.run_bubs("memory", "add", "Warm and handmade, not corporate", "--kind", "taste")
        self.run_bubs("task", "add", "hero", "--id", "T1", "--agent", "designer")
        ins = json.loads(self.run_bubs("brief", "T1", "--json").stdout)["sections"]["User instructions"]
        self.assertIn("Warm and handmade, not corporate [user decision]", ins)  # agents can't override taste notes
        sup = self.run_bubs("memory", "list", "--json", "--for-kind", "taste").stdout
        rid = json.loads(sup)[0]["id"]
        self.assertEqual(self.run_bubs("memory", "supersede", rid, "corporate is fine", "--by", "designer",
                                       check=False).returncode, 2)


class TaskRun(FeedbackSandbox):
    def test_one_call_registers_starts_assigns_and_briefs(self):
        r = self.run_bubs("task", "run", "build the hero", "--id", "T1", "--agent", "developer", "--ui")
        self.assertIn("T1 running · agent developer-1 (created)", r.stdout)
        self.assertIn("# Briefing for developer-1 (developer): T1", r.stdout)
        self.assertIn("function (it works and meets the criteria below), taste (", r.stdout)
        st = self.state()
        self.assertEqual(task(st, "T1")["state"], "RUNNING")
        sess = st["agent_sessions"][0]
        self.assertEqual((sess["state"], sess["task"]), ("RUNNING", "T1"))

    def test_rerun_is_idempotent(self):
        self.run_bubs("task", "run", "x", "--id", "T1", "--agent", "developer", "--no-brief")
        self.run_bubs("task", "run", "x", "--id", "T1", "--agent", "developer", "--no-brief")
        st = self.state()
        self.assertEqual((len(st["tasks"]), len(st["agent_sessions"])), (1, 1))

    def test_waits_for_dependencies(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "researcher")
        r = self.run_bubs("task", "run", "b", "--id", "T2", "--agent", "developer", "--deps", "T1", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(task(self.state(), "T2")["state"], "BLOCKED")

    def test_agent_limit_does_not_block_the_task(self):
        self.run_bubs("config", "set", "max_concurrent_agents", "0")
        r = self.run_bubs("task", "run", "x", "--id", "T1", "--agent", "developer", "--no-brief")
        self.assertIn("no agent session", r.stdout)
        self.assertEqual(task(self.state(), "T1")["state"], "RUNNING")


class HonestTokens(FeedbackSandbox):
    def test_measured_vs_estimated_label(self):
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "m",
                   "tool_input": {"subagent_type": "bubs-qa-tester"}, "tool_response": {"totalTokens": 4700}})
        self.assertIn("subagent tokens 4.7k", self.run_bubs("task", "add", "x").stdout and self.run_bubs("report").stdout)
        self.assertNotIn("~", self.run_bubs("statusline", stdin="{}").stdout)
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "e",
                   "tool_input": {"subagent_type": "bubs-qa-tester"}, "tool_response": "x" * 400})
        # 1.3: no guessing from reply length; the run is counted as unmeasured instead
        self.assertIn("4.7k+1?", self.run_bubs("statusline", stdin="{}").stdout)
        self.assertNotIn("4.8k", self.run_bubs("report").stdout)


class RolesAndPresets(FeedbackSandbox):
    def test_browser_roles_have_short_tool_lists(self):
        # 1.3: inheriting every tool cost ~40k tokens of tool definitions per run; Playwright runs via Bash
        for rid in ("qa-tester", "design-critic", "discovery-researcher"):
            with open(os.path.join(REPO, "claude-agents", f"bubs-{rid}.md")) as f:
                head = f.read().split("\n---\n", 1)[0]
            self.assertIn("\ntools: Read, Write", head, rid)
            self.assertIn("Bash", head, rid)
            self.assertNotIn("@browser", head, rid)
        with open(os.path.join(REPO, "claude-agents", "bubs-developer.md")) as f:
            self.assertIn("\ntools:", f.read().split("\n---\n", 1)[0])

    def test_browser_fallback_is_honest(self):
        for rid in ("qa-tester", "design-critic"):
            with open(os.path.join(REPO, "skills", "bubs", "roles", f"{rid}.md")) as f:
                self.assertIn("BROWSER: unavailable", f.read())

    def test_website_preset(self):
        self.run_bubs("team", "use", "website")
        listed = self.run_bubs("roles", "list").stdout
        for rid in ("developer", "designer", "design-critic", "qa-tester"):
            self.assertIn(rid, listed)
        self.assertNotIn("caller", listed)

    def test_design_critic_selected_for_taste(self):
        out = self.run_bubs("agent", "select", "--capability", "coding,taste,browser-testing").stdout
        self.assertEqual([l.split()[1] for l in out.splitlines()], ["developer", "design-critic", "qa-tester"])


if __name__ == "__main__":
    unittest.main()
