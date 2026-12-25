"""Round 3 of user testing (1.3.0): one-call close, minor lane, free-text criteria, auto-approved
corrections, browser leases, rulings, saved checks, real per-task cost, auto-filed replies,
subfolder state discovery, brief-check and the website-audit skill. Deterministic and offline."""
import json
import os
import sys
import unittest

from helpers import REPO, Sandbox


def task(st, tid):
    return next(t for t in st["tasks"] if t["id"] == tid)


def events(state_dir, typ):
    path = os.path.join(state_dir, "events.jsonl")
    with open(path) as f:
        return [e for e in map(json.loads, f) if e["type"] == typ]


class R3(Sandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("init", "round 3")

    def hook(self, payload, **kw):
        return self.run_bubs("hook", stdin=json.dumps(payload), **kw)


class OneCallClose(R3):
    def test_close_finishes_and_verifies_a_pending_task(self):
        self.run_bubs("task", "add", "page", "--id", "T1", "--agent", "developer")
        out = self.run_bubs("task", "close", "T1", "--by", "critic", "--pass", "--evidence", "ok").stdout
        self.assertIn("verified", out)
        t = task(self.state(), "T1")
        self.assertEqual((t["state"], t["verification"]["status"]), ("SUCCEEDED", "verified"))

    def test_close_with_fail_opens_correction(self):
        self.run_bubs("task", "add", "page", "--id", "T1", "--agent", "developer")
        out = self.run_bubs("task", "close", "T1", "--by", "critic", "--fail", "--reason", "broken link").stdout
        self.assertIn("correction T1.c1", out)

    def test_close_still_refuses_self_verification(self):
        self.run_bubs("task", "add", "page", "--id", "T1", "--agent", "developer")
        r = self.run_bubs("task", "close", "T1", "--by", "developer", "--pass", "--evidence", "x", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertNotEqual(task(self.state(), "T1")["verification"]["status"], "verified")


class MinorLane(R3):
    def test_minor_skips_gates_and_allows_a_named_self_check(self):
        self.run_bubs("task", "add", "padding", "--id", "T1", "--agent", "developer", "--minor", "--ui")
        self.assertEqual(task(self.state(), "T1")["gates"], [])  # --minor wins over --ui
        self.run_bubs("task", "close", "T1", "--by", "developer", "--pass", "--self-check", "padding 16px at 375")
        v = task(self.state(), "T1")["verification"]
        self.assertEqual((v["status"], v.get("self_checked"), v["evidence"]), ("verified", True, "padding 16px at 375"))
        self.assertIn("✓self", self.run_bubs("report").stdout)

    def test_minor_self_check_needs_the_measurement(self):
        self.run_bubs("task", "add", "padding", "--id", "T1", "--agent", "developer", "--minor")
        r = self.run_bubs("task", "close", "T1", "--by", "developer", "--pass", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--self-check", r.stderr)

    def test_minor_lane_shows_in_briefing(self):
        self.run_bubs("task", "add", "padding", "--id", "T1", "--agent", "developer", "--minor")
        self.assertIn("minor", self.run_bubs("brief", "T1").stdout.lower())


class Corrections(R3):
    def test_side_effect_correction_is_approved_by_default(self):
        self.run_bubs("task", "add", "send", "--id", "T1", "--agent", "builder", "--side-effects")
        self.run_bubs("task", "close", "T1", "--by", "critic", "--fail", "--reason", "wrong total")
        self.assertEqual(task(self.state(), "T1.c1")["state"], "PENDING")

    def test_no_auto_approve_and_config_still_gate(self):
        self.run_bubs("task", "add", "send", "--id", "T1", "--agent", "builder", "--side-effects")
        self.run_bubs("task", "close", "T1", "--by", "critic", "--fail", "--reason", "a", "--no-auto-approve")
        self.assertEqual(task(self.state(), "T1.c1")["state"], "NEEDS_APPROVAL")
        self.run_bubs("config", "set", "auto_approve_corrections", "false")
        self.assertIs(json.loads(self.run_bubs("config", "show").stdout)["auto_approve_corrections"], False)

    def test_builtin_criteria_need_no_listing(self):
        self.run_bubs("task", "add", "page", "--id", "T1", "--agent", "developer")
        out = self.run_bubs("task", "close", "T1", "--by", "critic", "--fail", "--criterion", "taste").stdout
        self.assertNotIn("free text", out)
        self.assertIn("T1.c1", out)

    def test_existing_correction_starts_with_task_run(self):
        self.run_bubs("task", "add", "page", "--id", "T1", "--agent", "developer")
        self.run_bubs("task", "close", "T1", "--by", "critic", "--fail", "--reason", "x")
        out = self.run_bubs("task", "run", "--id", "T1.c1", "--no-brief").stdout
        self.assertIn("T1.c1 running", out)
        self.assertEqual(len([t for t in self.state()["tasks"] if t["id"].startswith("T1.c1")]), 1)


class Browsers(R3):
    def test_claim_conflict_release(self):
        self.assertIn("browser-1 → qa-1", self.run_bubs("browser", "claim", "--agent", "qa-1").stdout)
        r = self.run_bubs("browser", "claim", "browser-1", "--agent", "qa-2", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("browser-2", self.run_bubs("browser", "claim", "--agent", "qa-2").stdout)
        r = self.run_bubs("browser", "claim", "--agent", "qa-3", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("all browsers are in use", r.stderr)
        self.run_bubs("browser", "release", "--agent", "qa-1")
        self.assertIn("browser-1    free", self.run_bubs("browser", "list").stdout)

    def test_same_agent_reclaim_is_idempotent(self):
        self.run_bubs("browser", "claim", "--agent", "qa-1")
        self.assertIn("browser-1", self.run_bubs("browser", "claim", "--agent", "qa-1").stdout)
        self.assertIn("browser-2    free", self.run_bubs("browser", "list").stdout)

    def test_expired_lease_is_freed_by_recover(self):
        self.run_bubs("config", "set", "browser_lease_ttl", "0")
        self.run_bubs("browser", "claim", "--agent", "qa-1")
        self.run_bubs("recover")
        self.assertIn("browser-1    free", self.run_bubs("browser", "list").stdout)

    def test_two_testers_get_different_browsers_named_in_briefs(self):
        b1 = self.run_bubs("task", "run", "QA desktop", "--id", "T1", "--agent", "qa-tester").stdout
        b2 = self.run_bubs("task", "run", "QA mobile", "--id", "T2", "--agent", "qa-tester").stdout
        self.assertIn("your browser is browser-1", b1)
        self.assertIn("your browser is browser-2", b2)

    def test_shutdown_releases_the_browser(self):
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--no-brief")
        sess = next(s for s in self.state()["agent_sessions"] if s["role"] == "qa-tester")
        self.run_bubs("agent", "shutdown", sess["id"])
        self.assertIn("browser-1    free", self.run_bubs("browser", "list").stdout)


class Rulings(R3):
    def test_ruling_reaches_reviewer_briefings(self):
        self.run_bubs("finding", "rule", "inline link target under 24px", "--disposition", "not-a-bug",
                      "--reason", "WCAG 2.5.8 inline exception")
        self.run_bubs("task", "add", "QA", "--id", "T1", "--agent", "qa-tester")
        crit = json.loads(self.run_bubs("brief", "T1", "--json").stdout)["sections"]["Acceptance criteria"]
        self.assertTrue(any("don't re-report" in c and "inline link" in c for c in crit))

    def test_ruling_needs_a_reason_and_valid_disposition(self):
        self.assertNotEqual(self.run_bubs("finding", "rule", "x", "--disposition", "not-a-bug", check=False).returncode, 0)
        self.assertNotEqual(self.run_bubs("finding", "rule", "x", "--disposition", "meh", "--reason", "r",
                                          check=False).returncode, 0)


class SavedChecks(R3):
    def test_add_run_pass_and_fail(self):
        py = sys.executable
        self.run_bubs("check", "add", "ok", "--cmd", f'{py} -c "print(1)"')
        self.run_bubs("check", "add", "bad", "--cmd", f'{py} -c "import sys; sys.exit(4)"')
        self.assertEqual(self.run_bubs("check", "run", "ok").returncode, 0)
        r = self.run_bubs("check", "run", "--all", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("✗ bad", r.stdout)
        self.assertIn("exit 4", r.stdout)
        self.assertEqual(self.state()["checks"]["bad"]["last"]["result"], "fail")
        self.assertEqual(events(self.state_dir, "checks_run")[-1]["data"]["failed"], ["bad"])

    def test_no_shell_injection(self):
        marker = os.path.join(self.proj, "pwned")
        self.run_bubs("check", "add", "echo", "--cmd", f"echo hi; touch {marker}")
        self.run_bubs("check", "run", "echo")
        self.assertFalse(os.path.exists(marker))

    def test_missing_command_and_unknown_check(self):
        self.run_bubs("check", "add", "gone", "--cmd", "definitely-not-a-command-xyz")
        r = self.run_bubs("check", "run", "gone", check=False)
        self.assertIn("command not found", r.stdout)
        self.assertNotEqual(self.run_bubs("check", "run", "nope", check=False).returncode, 0)

    def test_checks_named_in_builder_brief(self):
        self.run_bubs("check", "add", "zoom200", "--cmd", "true", "--desc", "200% zoom has no overflow")
        self.run_bubs("task", "add", "fix", "--id", "T1", "--agent", "developer")
        self.assertIn("check run zoom200", self.run_bubs("brief", "T1").stdout)


class RealCost(R3):
    def start_qa(self):
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--no-brief")
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "u1",
                   "tool_input": {"subagent_type": "bubs-qa-tester", "prompt": "Briefing ... T1: QA"}})

    def test_nested_usage_is_measured_and_filed_on_the_task(self):
        self.start_qa()
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "u1",
                   "tool_input": {"subagent_type": "bubs-qa-tester"},
                   "tool_response": {"content": [{"type": "text", "text": "3 bugs found"}],
                                     "usage": {"input_tokens": 1000, "output_tokens": 200,
                                               "cache_read_input_tokens": 300}}})
        t = task(self.state(), "T1")
        self.assertEqual(t["cost"]["tokens_measured"], 1500)
        self.assertEqual(t["reports"][-1]["summary"], "3 bugs found")   # the reply is logged automatically
        self.assertTrue(t["reports"][-1]["auto"])
        self.assertEqual(len(events(self.state_dir, "agent_linked")), 1)
        out = json.loads(self.run_bubs("cost", "--json").stdout)
        self.assertEqual(out["tasks"][0]["measured"], 1500)

    def test_no_usage_is_unmeasured_not_estimated(self):
        self.start_qa()
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "u1",
                   "tool_input": {"subagent_type": "bubs-qa-tester"}, "tool_response": "x" * 4000})
        t = task(self.state(), "T1")
        self.assertEqual((t["cost"]["tokens_measured"], t["cost"]["unmeasured_runs"]), (0, 1))
        self.assertIn("unmeasured", self.run_bubs("cost").stdout)

    def test_secret_in_reply_is_redacted(self):
        self.start_qa()
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "u1",
                   "tool_input": {"subagent_type": "bubs-qa-tester"},
                   "tool_response": {"content": [{"type": "text", "text": "key sk-ant-api03-abcdefghijklmnopqrstuvwx"}],
                                     "totalTokens": 10}})
        self.assertNotIn("abcdefghijklmnop", json.dumps(task(self.state(), "T1")["reports"]))


class SubfolderDiscovery(R3):
    def test_state_found_from_a_subfolder(self):
        env = {k: v for k, v in self.env.items() if k != "BUBS_DIR"}
        self.run_bubs("task", "add", "x", "--id", "T1", env=env)
        sub = os.path.join(self.proj, "src", "deep")
        os.makedirs(sub)
        self.assertIn("T1", self.run_bubs("task", "list", env=env, cwd=sub).stdout)
        self.assertFalse(os.path.exists(os.path.join(sub, ".bubs")))

    def test_v1_squad_folder_found_from_a_subfolder(self):
        env = {k: v for k, v in self.env.items() if k != "BUBS_DIR"}
        old = os.path.join(self.tmp, "old")
        os.makedirs(os.path.join(old, "src"))
        self.run_bubs("init", "legacy", env={**env, "SQUAD_DIR": os.path.join(old, ".squad")}, cwd=old)
        self.run_bubs("task", "add", "y", "--id", "T9", env={**env, "SQUAD_DIR": os.path.join(old, ".squad")}, cwd=old)
        self.assertIn("T9", self.run_bubs("task", "list", env=env, cwd=os.path.join(old, "src")).stdout)


class BriefCheck(R3):
    BRIEF = ("# Discovery brief: Cafe\n\n| Liked | https://a.example | 2026-11-30 | x |\n"
             "| Comp | https://b.example | 2026-11-30 | y |\n| Trend | https://c.example | 2026-11-29 | z |\n"
             "- ![liked](shots/a.png): warm\n- ![comp](shots/b.png): busy\n")

    def write(self, text, shots=("a.png", "b.png")):
        os.makedirs(os.path.join(self.proj, "shots"), exist_ok=True)
        for s in shots:
            with open(os.path.join(self.proj, "shots", s), "wb") as f:
                f.write(b"\x89PNG")
        path = os.path.join(self.proj, "brief.md")
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_good_brief_passes(self):
        self.assertIn("ready", self.run_bubs("brief-check", self.write(self.BRIEF)).stdout)

    def test_missing_screenshot_fails(self):
        r = self.run_bubs("brief-check", self.write(self.BRIEF, shots=("a.png",)), check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("shots/b.png", r.stdout)

    def test_undated_sources_and_placeholders_fail(self):
        text = self.BRIEF.replace("2026-11-30", "today") + "\n# Discovery brief: <project>\n"
        r = self.run_bubs("brief-check", self.write(text), check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("dated", r.stdout)
        self.assertIn("placeholders", r.stdout)


class EvalFixes(R3):
    """Regressions from the live website-audit evaluation of 1.3.0 (each one broke the loop in round two)."""

    def sessions(self):
        return {x["id"]: x for x in self.state()["agent_sessions"]}

    def test_finishing_a_task_frees_its_agent_and_browser(self):
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--no-brief")
        self.assertIn("in use by qa-tester-1", self.run_bubs("browser", "list").stdout)
        self.run_bubs("task", "done", "T1")
        sess = self.sessions()["qa-tester-1"]
        self.assertEqual((sess["state"], sess["task"], sess["last_task"]), ("IDLE", None, "T1"))
        self.assertNotIn("in use", self.run_bubs("browser", "list").stdout)
        self.run_bubs("agent", "idle", "qa-tester-1")  # idempotent now

    def test_idle_agents_make_room_for_the_next_round(self):
        self.run_bubs("config", "set", "max_concurrent_agents", "2")
        for tid, role in (("T1", "qa-tester"), ("T2", "design-critic")):
            self.run_bubs("task", "run", "review", "--id", tid, "--agent", role, "--no-brief")
            self.run_bubs("task", "done", tid)
        out = self.run_bubs("task", "run", "fix", "--id", "F1", "--agent", "developer", "--no-brief").stdout
        self.assertIn("agent developer-1", out)
        self.assertNotIn("no agent session", out)
        self.assertEqual(len(events(self.state_dir, "agent_retired")), 1)
        self.assertEqual(self.sessions()["qa-tester-1"]["state"], "DORMANT")   # the longest idle went first

    def test_agents_with_work_are_never_retired(self):
        self.run_bubs("config", "set", "max_concurrent_agents", "1")
        self.run_bubs("task", "run", "a", "--id", "T1", "--agent", "qa-tester", "--no-brief")
        out = self.run_bubs("task", "run", "b", "--id", "T2", "--agent", "developer", "--no-brief").stdout
        self.assertIn("no agent session", out)
        self.assertEqual(self.sessions()["qa-tester-1"]["state"], "RUNNING")

    def test_review_task_records_its_own_verdict(self):
        self.run_bubs("task", "run", "Design review", "--id", "T2", "--agent", "design-critic", "--review", "--no-brief")
        self.assertIn("this is a review", self.run_bubs("brief", "T2").stdout)
        out = self.run_bubs("task", "close", "T2", "--by", "design-critic", "--gate", "taste", "--fail",
                            "--criterion", "taste", "--reason", "gradient hero").stdout
        self.assertIn("T2 finished · review recorded: FAIL", out)
        self.assertNotIn("T2 done", out)
        v = task(self.state(), "T2")["verification"]
        self.assertEqual((v["status"], v["review_verdict"]), ("verified", "fail"))
        self.assertNotIn("T2.c1", [t["id"] for t in self.state()["tasks"]])   # fixes are new tasks, not corrections
        self.assertIn("◎", self.run_bubs("report").stdout)

    def test_reviewer_on_a_normal_task_still_needs_independence_and_gets_a_hint(self):
        self.run_bubs("task", "add", "review", "--id", "T1", "--agent", "qa-tester")
        r = self.run_bubs("task", "close", "T1", "--by", "qa-tester", "--pass", "--evidence", "x", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--review", r.stderr)

    def test_fix_task_briefing_carries_reviewer_findings(self):
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--review", "--no-brief")
        self.run_bubs("agent", "report", "qa-tester-1", "--task", "T1", "--status", "done",
                      "--summary", "overflow at 375: scrollWidth 724 from .menu width 700px", "--evidence", "qa/375.png")
        self.run_bubs("task", "add", "Fix overflow", "--id", "F1", "--agent", "developer", "--from", "T1")
        mine = json.loads(self.run_bubs("brief", "F1", "--json").stdout)["sections"]["Your task"]
        self.assertTrue(any("input from T1 (qa-tester): overflow at 375" in x and "qa/375.png" in x for x in mine))
        r = self.run_bubs("task", "add", "x", "--id", "F2", "--from", "T9", check=False)
        self.assertEqual(r.returncode, 2)

    def test_one_host_run_for_two_tasks_files_on_both_without_a_phantom_agent(self):
        for tid in ("F1", "F2"):
            self.run_bubs("task", "run", "fix", "--id", tid, "--agent", "developer", "--no-brief")
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "u9",
                   "tool_input": {"subagent_type": "bubs-developer", "prompt": "Do F1 then F2 (not F1.c1)"}})
        self.run_bubs("task", "done", "F1")   # the agent finishes F1 mid-run: its reply must still be filed
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "u9",
                   "tool_input": {"subagent_type": "bubs-developer"},
                   "tool_response": {"content": [{"type": "text", "text": "both done"}], "totalTokens": 1001}})
        st = self.state()
        self.assertEqual([task(st, x)["cost"]["tokens_measured"] for x in ("F1", "F2")], [501, 500])
        self.assertEqual([task(st, x)["reports"][-1]["summary"] for x in ("F1", "F2")], ["both done"] * 2)
        self.assertEqual(sorted(self.sessions()), ["developer-1", "developer-2"])

    def test_start_reported_after_the_task_finished_still_links(self):
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--review", "--no-brief")
        self.run_bubs("task", "close", "T1", "--by", "qa-tester", "--fail", "--reason", "4 bugs")
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "late",
                   "tool_input": {"subagent_type": "bubs-qa-tester", "prompt": "Briefing … T1: QA"}})
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "late",
                   "tool_input": {"subagent_type": "bubs-qa-tester"},
                   "tool_response": {"content": [{"type": "text", "text": "BUG 1 overflow"}], "totalTokens": 900}})
        t = task(self.state(), "T1")
        self.assertEqual((t["cost"]["tokens_measured"], t["reports"][-1]["summary"]), (900, "BUG 1 overflow"))
        self.assertEqual(sorted(self.sessions()), ["qa-tester-1"])   # no phantom agent
        self.assertEqual(self.sessions()["qa-tester-1"]["state"], "IDLE")

    def test_late_reply_reaches_a_task_whose_agent_was_retired(self):
        self.run_bubs("config", "set", "max_concurrent_agents", "1")
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--review", "--no-brief")
        self.run_bubs("task", "close", "T1", "--by", "qa-tester", "--fail", "--reason", "bugs")
        self.run_bubs("task", "run", "fix", "--id", "F1", "--agent", "developer", "--no-brief")  # retires qa-tester-1
        self.assertEqual(self.sessions()["qa-tester-1"]["state"], "DORMANT")
        for name, extra in (("PreToolUse", {"prompt": "T1 review"}), ("PostToolUse", {})):
            self.hook({"hook_event_name": name, "tool_name": "Agent", "tool_use_id": "r1",
                       "tool_input": {"subagent_type": "bubs-qa-tester", **extra},
                       "tool_response": {"content": [{"type": "text", "text": "4 bugs"}], "totalTokens": 50}})
        self.assertEqual(task(self.state(), "T1")["reports"][-1]["summary"], "4 bugs")
        self.assertEqual(self.sessions()["qa-tester-1"]["state"], "DORMANT")

    def test_unlinked_run_leaves_no_stale_ref_blocking_the_next_link(self):
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--review", "--no-brief")
        self.run_bubs("task", "close", "T1", "--by", "qa-tester", "--fail", "--reason", "bugs")
        for uid, prompt in (("a", "no task id here"), ("b", "T1 review")):
            for name in ("PreToolUse", "PostToolUse"):
                self.hook({"hook_event_name": name, "tool_name": "Agent", "tool_use_id": uid,
                           "tool_input": {"subagent_type": "bubs-qa-tester", "prompt": prompt},
                           "tool_response": {"content": [{"type": "text", "text": f"reply {uid}"}]}})
        self.assertIsNone(self.sessions()["qa-tester-1"]["host_ref"])
        self.assertEqual([r["summary"] for r in task(self.state(), "T1")["reports"]], ["reply b"])

    def test_recheck_briefing_lists_each_verdict_to_record_once(self):
        self.run_bubs("task", "add", "form", "--id", "F2", "--agent", "developer")
        self.run_bubs("task", "add", "look", "--id", "F3", "--agent", "developer", "--ui")
        for tid in ("F2", "F3"):
            self.run_bubs("task", "run", "--id", tid, "--no-brief")
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "v",
                   "tool_input": {"subagent_type": "bubs-developer", "prompt": "F2 then F3"}})
        for tid in ("F2", "F3"):
            self.run_bubs("task", "done", tid)
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "v",
                   "tool_input": {"subagent_type": "bubs-developer"},
                   "tool_response": {"content": [{"type": "text", "text": "both fixed"}], "totalTokens": 10}})
        self.run_bubs("task", "add", "re-check", "--id", "R1", "--agent", "qa-tester", "--review", "--from", "F2,F3")
        self.run_bubs("task", "add", "taste", "--id", "R2", "--agent", "design-critic", "--review", "--from", "F3")
        qa = json.loads(self.run_bubs("brief", "R1", "--json").stdout)["sections"]["Your task"]
        dc = json.loads(self.run_bubs("brief", "R2", "--json").stdout)["sections"]["Your task"]
        self.assertEqual(sum("both fixed" in x for x in qa), 1)              # one shared reply, shown once
        self.assertTrue(any(x.startswith("input from F2, F3 (developer)") for x in qa))
        self.assertTrue(any("task close F2 --by qa-tester" in x for x in qa))
        self.assertTrue(any("task close F3 --gate function --by qa-tester" in x for x in qa))
        self.assertTrue(any("task close F3 --gate taste --by design-critic" in x for x in dc))
        self.assertFalse(any("--gate function" in x for x in dc))

    def test_recheck_review_finishes_when_every_verdict_is_in(self):
        for tid in ("F2", "F3"):
            self.run_bubs("task", "add", "fix", "--id", tid, "--agent", "developer", "--accept", "works")
            self.run_bubs("task", "done", tid)
        self.run_bubs("task", "run", "re-check", "--id", "R1", "--agent", "qa-tester", "--review", "--from", "F2,F3",
                      "--no-brief")
        self.run_bubs("task", "close", "F2", "--by", "qa-tester", "--pass", "--evidence", "ok")
        self.assertEqual(task(self.state(), "R1")["state"], "RUNNING")
        out = self.run_bubs("task", "close", "F3", "--by", "qa-tester", "--fail", "--criterion", "works",
                            "--reason", "4.41:1").stdout
        self.assertIn("R1 finished · review recorded: FAIL (F2 pass, F3 fail)", out)
        self.assertNotIn("in use", self.run_bubs("browser", "list").stdout)

    def test_task_without_criteria_gets_a_note(self):
        r = self.run_bubs("task", "add", "look", "--agent", "developer")
        self.assertIn("no --accept criteria", r.stderr)
        self.assertEqual(r.stdout.strip(), "T1")   # stdout stays the bare id for scripts
        self.assertNotIn("note:", self.run_bubs("task", "add", "x", "--agent", "developer", "--accept", "y").stderr)

    def test_task_action_help_shows_only_that_action(self):
        out = self.run_bubs("task", "close", "--help").stdout
        self.assertIn("task close T1 --by WHO --pass --evidence", out)
        self.assertNotIn("--deadline", out)
        self.assertLess(len(out.splitlines()), 12)
        self.assertIn("--accept", self.run_bubs("task", "add", "-h").stdout)
        self.assertIn("--max-attempts", self.run_bubs("task", "--help").stdout)   # the full list still exists

    def test_missing_evidence_files_are_flagged_not_refused(self):
        os.makedirs(os.path.join(self.proj, "qa"))
        with open(os.path.join(self.proj, "qa", "real.png"), "wb") as f:
            f.write(b"x")
        self.run_bubs("task", "add", "page", "--id", "T1", "--agent", "developer")
        out = self.run_bubs("task", "close", "T1", "--by", "qa-tester", "--pass", "--evidence",
                            "qa/real.png qa/ghost.png https://example.com/shot.png pytest: 9 passed").stdout
        self.assertIn("evidence file(s) not found from the project root: qa/ghost.png", out)
        self.assertNotIn("real.png", out.split("not found")[1].split("\n")[0])
        self.assertEqual(task(self.state(), "T1")["verification"]["status"], "verified")
        self.assertEqual(len(events(self.state_dir, "verification_evidence_missing")), 1)

    def test_cost_shows_runs_not_linked_to_a_task(self):
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "z",
                   "tool_input": {"subagent_type": "bubs-researcher"}, "tool_response": {"totalTokens": 7000}})
        self.assertIn("(no task)", self.run_bubs("cost").stdout)
        self.assertEqual(json.loads(self.run_bubs("cost", "--json").stdout)["unlinked"], 7000)

    def test_default_budget_fits_real_subagent_runs(self):
        self.assertIn("budget 400.0k", self.run_bubs("init", "again").stdout)

    def test_reworded_standing_criterion_is_matched(self):
        self.run_bubs("memory", "add", "Body text contrast meets WCAG AA", "--kind", "acceptance")
        self.run_bubs("task", "add", "form", "--id", "F2", "--agent", "developer")
        out = self.run_bubs("task", "close", "F2", "--by", "qa-tester", "--fail",
                            "--criterion", "body text contrast AA").stdout
        self.assertIn("recorded as 'Body text contrast meets WCAG AA'", out)
        self.assertNotIn("free text", out)
        self.assertEqual(task(self.state(), "F2.c1")["acceptance"], ["Body text contrast meets WCAG AA"])

    def test_finding_for_another_task_doesnt_fail_this_one(self):
        self.run_bubs("task", "add", "form", "--id", "F2", "--agent", "developer")
        self.run_bubs("task", "add", "look", "--id", "F3", "--agent", "developer", "--ui")
        out = self.run_bubs("task", "close", "F2", "--by", "qa-tester", "--pass", "--evidence", "form ok",
                            "--finding", "hero subtitle contrast 2.1:1", "--finding-for", "F3").stdout
        self.assertIn("filed on F3", out)
        self.assertEqual(task(self.state(), "F2")["verification"]["status"], "verified")
        mine = json.loads(self.run_bubs("brief", "F3", "--json").stdout)["sections"]["Your task"]
        self.assertTrue(any("finding to fix" in x and "hero subtitle contrast" in x for x in mine))
        self.run_bubs("task", "add", "other", "--id", "F4", "--agent", "developer")
        self.run_bubs("task", "close", "F4", "--by", "qa-tester", "--pass", "--evidence", "ok", "--finding", "favicon 404")
        mem = json.loads(self.run_bubs("memory", "list", "--json", "--for-kind", "finding").stdout)
        self.assertIn("favicon 404", [m["content"] for m in mem])
        # the hint printed after filing must actually work: list --kind filters too
        listed = self.run_bubs("memory", "list", "--kind", "finding").stdout
        self.assertIn("favicon 404", listed)
        self.assertNotIn("acceptance", listed)

    def test_briefings_only_carry_what_the_role_can_use(self):
        self.run_bubs("finding", "rule", "inline link under 24px", "--disposition", "not-a-bug", "--reason", "2.5.8")
        self.run_bubs("check", "add", "overflow", "--cmd", "true")
        self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--no-brief")
        self.run_bubs("task", "add", "fix", "--id", "F1", "--agent", "developer")
        qa, dev = self.run_bubs("brief", "T1").stdout, self.run_bubs("brief", "F1").stdout
        self.assertIn("don't re-report", qa)
        self.assertNotIn("don't re-report", dev)
        self.assertRegex(qa, r'bubs\.py"? check run overflow` and quote its output')
        self.assertIn("if it fails for a reason outside this task, say so", dev)
        for text in (qa, dev):
            self.assertNotIn(": none", text)
            self.assertNotIn("Context versions", text)
        prof = task(self.state(), "T1") and self.state()["browsers"]["browser-1"]["profile"]
        self.assertTrue(os.path.isabs(prof) and os.path.isdir(prof))
        self.assertIn(f"launchPersistentContext({prof!r}, {{viewport, hasTouch, isMobile}})", qa)

    def test_passing_check_shows_what_it_measured(self):
        self.run_bubs("check", "add", "w", "--cmd", f'{sys.executable} -c "print(\'375px: scrollWidth 375\')"')
        self.assertIn("375px: scrollWidth 375", self.run_bubs("check", "run", "w").stdout)


FAKE_PROBE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_probe.py")


class Probe(R3):
    def setUp(self):
        super().setUp()
        self.env["BUBS_PROBE_CMD"] = f"{sys.executable} {FAKE_PROBE}"

    def test_probe_summarises_and_reaches_reviewer_and_fix_briefings(self):
        out = self.run_bubs("probe", "http://localhost:9/").stdout
        self.assertIn("OVERFLOW scrollWidth 724 (widest #menu > table.menu to 724px)", out)
        self.assertIn("#visit > p.faint 1.92:1 (needs 4.5)", out)
        self.assertIn("1 tap target(s) under 24px", out)
        self.assertIn("1440px: status 200; no overflow; contrast AA ok", out)
        self.run_bubs("task", "add", "QA", "--id", "T1", "--agent", "qa-tester", "--review")
        self.run_bubs("task", "add", "fix", "--id", "F1", "--agent", "developer", "--ui")
        self.run_bubs("task", "add", "copy", "--id", "W1", "--agent", "copywriter")
        qa, dev, cw = (json.loads(self.run_bubs("brief", t, "--json").stdout)["sections"]["Test results"]
                       for t in ("T1", "F1", "W1"))
        self.assertTrue(any("page probe of http://localhost:9/" in x and "don't re-measure" in x for x in qa))
        self.assertTrue(any("re-run `bubs.py probe http://localhost:9/` after your change" in x for x in dev))
        self.assertEqual(cw, [])   # no page work: no probe in the briefing
        self.assertEqual(len([e for e in events(self.state_dir, "page_probed")]), 1)

    def test_taste_reviewer_gets_probe_shots_not_a_browser_or_check_chores(self):
        self.run_bubs("check", "add", "overflow", "--cmd", "true")
        self.run_bubs("probe", "http://localhost:9/")
        out = self.run_bubs("task", "run", "Design review", "--id", "T2", "--agent", "design-critic", "--review").stdout
        self.assertIn("no browser leased", out)
        self.assertNotIn("saved check", out)
        self.assertIn("probe-375.png", out)
        qa = self.run_bubs("task", "run", "QA", "--id", "T1", "--agent", "qa-tester", "--review").stdout
        self.assertIn("browser browser-1 leased", qa)
        self.assertIn("(saved check) overflow", qa)

    def test_serve_starts_the_server_probes_and_stops_it(self):
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        site = os.path.join(self.proj, "site")
        os.makedirs(site)
        with open(os.path.join(site, "index.html"), "w") as f:
            f.write("ok")
        url = f"http://127.0.0.1:{port}/"
        out = self.run_bubs("probe", url, "--serve", f"{sys.executable} -m http.server {port} --bind 127.0.0.1 "
                            f"--directory {site}", "--wait", "20", timeout=60).stdout
        self.assertIn(f"probe {url}", out)
        sys.path.insert(0, os.path.join(REPO, "skills", "bubs", "scripts"))
        import bubs
        self.assertFalse(bubs._url_up(url))   # stopped afterwards
        r = self.run_bubs("probe", "http://127.0.0.1:9/", "--serve", f"{sys.executable} -c pass", check=False)
        self.assertIn("exited", r.stderr)

    def test_probe_errors_are_reported_not_stored(self):
        env = {**self.env, "BUBS_PROBE_CMD": f"{sys.executable} {FAKE_PROBE} --missing"}
        r = self.run_bubs("probe", "http://localhost:9/", env=env, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Playwright", r.stderr)
        self.assertNotIn("probes", self.state())
        self.assertNotEqual(self.run_bubs("probe", "file:///etc/passwd", check=False).returncode, 0)

    @unittest.skipUnless(os.environ.get("BUBS_REAL_BROWSER") == "1", "needs Node + Playwright (BUBS_REAL_BROWSER=1)")
    def test_real_probe_on_a_local_page(self):
        import http.server, threading
        site = os.path.join(self.tmp, "site")
        os.makedirs(site)
        with open(os.path.join(site, "index.html"), "w") as f:
            f.write('<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0">'
                    '<p style="color:#bbb">faint text here</p><div style="width:700px">wide</div>'
                    '<input placeholder=x></body>')
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=site, **k)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            env = {k: v for k, v in self.env.items() if k != "BUBS_PROBE_CMD"}
            out = self.run_bubs("probe", f"http://127.0.0.1:{srv.server_address[1]}/", env=env, timeout=120).stdout
        finally:
            srv.shutdown()
        self.assertIn("OVERFLOW scrollWidth 700", out)
        self.assertIn("p 1.92:1", out)
        self.assertIn("1 unlabelled field(s)", out)


class ToolLists(unittest.TestCase):
    def test_browser_placeholder_expands_from_config(self):
        sys.path.insert(0, os.path.join(REPO, "skills", "bubs", "scripts"))
        import bubs
        base = "Read, Write, Edit, Bash, Glob, Grep, @browser"
        self.assertEqual(bubs._tools_line(base), "tools: Read, Write, Edit, Bash, Glob, Grep\n")
        self.assertEqual(bubs._tools_line(base, ["mcp__playwright__browser_navigate", "Bash"]),
                         "tools: Read, Write, Edit, Bash, Glob, Grep, mcp__playwright__browser_navigate\n")
        self.assertEqual(bubs._tools_line(base, "inherit"), "")
        self.assertEqual(bubs._tools_line("inherit"), "")


class WebsiteAuditSkill(unittest.TestCase):
    def test_skill_exists_and_uses_the_new_commands(self):
        with open(os.path.join(REPO, "skills", "bubs-website-audit", "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("---\nname: bubs-website-audit\n"))
        for needle in ("qa-tester", "design-critic", "finding rule", "check run", "task close", "browser",
                       "--review", "--from", "--finding-for", "probe"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
