"""Regressions from the extreme-scenario campaign (1.3.1): damaged state is reported, not hidden; a newer
state file and over-long text are refused without a traceback; absurd usage isn't counted; an agent
whose plan went stale is told why. Deterministic and offline."""
import json
import os

from helpers import Sandbox


class Extreme(Sandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("init", "extreme")

    def path(self):
        return os.path.join(self.state_dir, "state.json")

    def test_damaged_state_is_reported_and_lost_tasks_are_named(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "add", "b", "--id", "T2")    # the backup now holds only T1
        with open(self.path()) as f:
            data = f.read()
        with open(self.path(), "w") as f:
            f.write(data[: len(data) // 2])
        r = self.run_bubs("task", "list")
        self.assertIn("damaged; showing the backup", r.stderr)
        w = self.run_bubs("task", "add", "c", "--id", "T3")
        self.assertIn("aren't in the restored state: T2", w.stderr)
        self.assertTrue(any("corrupt" in f for f in os.listdir(self.state_dir)))
        rec = [json.loads(x) for x in open(os.path.join(self.state_dir, "events.jsonl")) if '"state_recovered"' in x]
        self.assertEqual(rec[-1]["data"]["lost_tasks"], ["T2"])

    def test_newer_state_is_refused_cleanly_and_hooks_stay_quiet(self):
        with open(self.path()) as f:
            st = json.load(f)
        st["schema_version"] = 999
        with open(self.path(), "w") as f:
            json.dump(st, f)
        for args in (("task", "list"), ("task", "add", "x")):
            r = self.run_bubs(*args, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("newer than this Bubs", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(self.hook({"hook_event_name": "Stop"}).returncode, 0)
        with open(self.path()) as f:
            self.assertEqual(json.load(f)["schema_version"], 999)   # never overwritten

    def test_overlong_text_is_refused_without_a_traceback(self):
        r = self.run_bubs("task", "add", "x", "--accept", "a" * 5000, check=False)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("longer than", r.stderr)

    def test_absurd_or_negative_usage_counts_as_unmeasured(self):
        for i, usage in enumerate(({"input_tokens": -5, "output_tokens": 10}, {"output_tokens": 10 ** 12})):
            self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": f"u{i}",
                       "tool_input": {"subagent_type": "bubs-qa-tester"}, "tool_response": {"usage": usage}})
        ag = self.state()["agents"]["qa-tester"]
        self.assertEqual((ag.get("tokens_measured", 0), ag.get("unmeasured_runs")), (0, 2))

    def test_stale_plan_is_explained_in_the_briefing(self):
        self.run_bubs("task", "run", "build", "--id", "T1", "--agent", "developer", "--no-brief")
        self.run_bubs("memory", "add", "next: add the CSV export", "--kind", "next_action", "--scope",
                      "agent:developer-1", "--by", "developer", "--task", "T1")
        self.run_bubs("memory", "add", "Export must be JSON, not CSV", "--kind", "requirement", "--by", "human")
        nxt = json.loads(self.run_bubs("brief", "T1", "--session", "developer-1", "--json").stdout)["sections"]["Next action"]
        self.assertTrue(nxt[0].startswith("Re-plan T1: your earlier next action (\"next: add the CSV export\") is out of date"))
        self.assertIn("Export must be JSON", nxt[0])

    def test_task_started_during_a_run_shares_its_cost(self):
        self.run_bubs("task", "run", "api", "--id", "T1", "--agent", "developer", "--no-brief")
        self.run_bubs("task", "add", "page", "--id", "T2", "--agent", "developer", "--deps", "T1")
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "d",
                   "tool_input": {"subagent_type": "bubs-developer", "prompt": "T1, then T2"}})
        self.run_bubs("task", "done", "T1")
        self.run_bubs("task", "run", "--id", "T2", "--no-brief")   # picked up mid-run
        self.run_bubs("task", "done", "T2")
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "d",
                   "tool_input": {"subagent_type": "bubs-developer"},
                   "tool_response": {"content": [{"type": "text", "text": "both"}], "totalTokens": 1000}})
        st = self.state()
        cost = {t["id"]: t["cost"]["tokens_measured"] for t in st["tasks"]}
        self.assertEqual(cost, {"T1": 500, "T2": 500})

    def test_second_gate_failure_joins_the_open_correction(self):
        self.run_bubs("task", "add", "page", "--id", "T2", "--agent", "developer", "--ui", "--accept", "orders appear")
        self.run_bubs("task", "done", "T2")
        self.run_bubs("task", "close", "T2", "--gate", "taste", "--by", "design-critic", "--fail",
                      "--criterion", "taste", "--reason", "reads as an app")
        out = self.run_bubs("task", "close", "T2", "--gate", "function", "--by", "qa-tester", "--fail",
                            "--criterion", "No sideways scroll at 375px", "--reason", "long name: scrollWidth 1070").stdout
        self.assertIn("failure added to the open correction T2.c1", out)
        fixes = [t["id"] for t in self.state()["tasks"] if t.get("correction_of") == "T2"]
        self.assertEqual(fixes, ["T2.c1"])                         # still one correction, now covering both
        crit = json.loads(self.run_bubs("brief", "T2.c1", "--json").stdout)["sections"]["Acceptance criteria"]
        self.assertTrue(any("Also failed (function), by qa-tester: long name" in c for c in crit))
        self.assertTrue(any("reads as an app" in c for c in crit))
        self.assertIn("orders appear", crit)                       # the original's criteria still apply

    def test_reviewer_can_file_findings_after_its_verdict(self):
        self.run_bubs("task", "run", "QA", "--id", "R1", "--agent", "qa-tester", "--review", "--no-brief")
        self.run_bubs("task", "close", "R1", "--by", "qa-tester", "--fail", "--reason", "3 bugs")
        out = self.run_bubs("task", "close", "R1", "--by", "qa-tester", "--fail", "--reason", "3 bugs",
                            "--finding", "Devanagari digits pass phone validation").stdout
        self.assertIn("filing the finding(s) only", out)
        self.assertIn("1 separate finding(s) filed", out)

    def test_recheck_brief_and_repeat_close_are_calm(self):
        self.run_bubs("task", "add", "fix", "--id", "F2", "--agent", "developer", "--accept", "works")
        self.run_bubs("task", "done", "F2")
        self.run_bubs("task", "run", "Re-check", "--id", "R1", "--agent", "qa-tester", "--review", "--from", "F2",
                      "--no-brief")
        mine = json.loads(self.run_bubs("brief", "R1", "--json").stdout)["sections"]["Your task"][0]
        self.assertIn("this is a re-check", mine)
        self.assertNotIn("task close R1", mine)
        self.run_bubs("task", "close", "F2", "--by", "qa-tester", "--pass", "--evidence", "ok")
        again = self.run_bubs("task", "close", "R1", "--by", "qa-tester", "--pass", "--evidence", "ok")
        self.assertIn("already finished", again.stdout)

    def test_list_shows_a_task_verified_through_its_correction(self):
        self.run_bubs("task", "add", "page", "--id", "T2", "--agent", "developer", "--ui", "--accept", "ok")
        self.run_bubs("task", "done", "T2")
        self.run_bubs("task", "close", "T2", "--gate", "taste", "--by", "design-critic", "--fail", "--reason", "app-like")
        self.run_bubs("task", "done", "T2.c1")
        for gate, who in (("function", "qa-tester"), ("taste", "design-critic")):
            self.run_bubs("task", "close", "T2.c1", "--gate", gate, "--by", who, "--pass", "--evidence", "ok")
        line = next(ln for ln in self.run_bubs("task", "list").stdout.splitlines() if ln.startswith("T2 "))
        self.assertIn("verified", line)
        self.assertIn("[via T2.c1]", line)
