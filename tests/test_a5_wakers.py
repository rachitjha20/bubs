"""Milestone A5: real wakers (claude-hook, claude-headless). Offline: `claude` is a fake executable.

A live test against the real Claude Code CLI runs only with BUBS_LIVE=1 (it spends tokens).
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

from helpers import BUBS, REPO, Sandbox

FAKE = os.path.join(REPO, "tests", "fake_claude.py")


class WakerSandbox(Sandbox):
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "claude-calls.jsonl")
        self.env.update(BUBS_CLAUDE_BIN=FAKE, FAKE_CLAUDE_LOG=self.log, FAKE_BUBS=BUBS)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def pending(self, etype="AGENT_TASK_COMPLETED", summary="API done"):
        self.run_bubs("event", "emit", etype, "--summary", summary)

    def wakes(self):
        return self.state().get("wake_requests", [])

    def hook_json(self, payload, env=None):
        r = self.hook(payload, env=env, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None


class ClaudeHook(WakerSandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("setup", "--waker", "claude-hook")

    def test_session_start_injects_pending_request_once(self):
        self.pending()
        out = self.hook_json({"hook_event_name": "SessionStart", "session_id": "s1"})
        ctx = out["hookSpecificOutput"]
        self.assertEqual(ctx["hookEventName"], "SessionStart")
        w = self.wakes()[0]
        self.assertIn(w["id"], ctx["additionalContext"])
        self.assertIn("AGENT_TASK_COMPLETED: API done", ctx["additionalContext"])
        self.assertIn("captain sleep --ack", ctx["additionalContext"])
        self.assertEqual((w["status"], w["waker"]), ("delivered", "claude-hook"))
        self.assertIsNone(self.hook_json({"hook_event_name": "UserPromptSubmit"}))  # not repeated

    def test_prompt_and_subagent_return_also_deliver(self):
        self.pending()
        out = self.hook_json({"hook_event_name": "UserPromptSubmit"})
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.pending("AGENT_TASK_FAILED", "DB down")
        out = self.hook_json({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "u1",
                              "tool_input": {"subagent_type": "bubs-developer"}, "tool_response": {}})
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("DB down", out["hookSpecificOutput"]["additionalContext"])

    def test_unacknowledged_request_is_offered_again_then_capped(self):
        self.run_bubs("config", "set", "wake_redeliver_after", "0")
        self.pending()
        for _ in range(5):
            self.assertIsNotNone(self.hook_json({"hook_event_name": "UserPromptSubmit"}))
        self.assertIsNone(self.hook_json({"hook_event_name": "UserPromptSubmit"}))  # 5 attempts max
        self.assertEqual(self.wakes()[0]["attempts"], 5)

    def test_acknowledged_request_is_never_offered(self):
        self.run_bubs("config", "set", "wake_redeliver_after", "0")
        self.pending()
        self.hook_json({"hook_event_name": "UserPromptSubmit"})
        self.run_bubs("wake", "ack", self.wakes()[0]["id"])
        self.assertIsNone(self.hook_json({"hook_event_name": "UserPromptSubmit"}))

    def test_stop_continuation_is_opt_in_urgent_only_and_loop_safe(self):
        self.pending("AGENT_TASK_COMPLETED")  # high
        self.assertIsNone(self.hook_json({"hook_event_name": "Stop"}))       # wake_on_stop is off
        self.run_bubs("config", "set", "wake_on_stop", "true")
        self.assertIsNone(self.hook_json({"hook_event_name": "Stop", "stop_hook_active": True}))  # no loops
        out = self.hook_json({"hook_event_name": "Stop", "stop_hook_active": False})
        self.assertEqual(out["decision"], "block")
        self.assertIn("Bubs wake request", out["reason"])
        self.pending("CUSTOM_NOTE", "fyi")  # normal priority: not worth keeping a session alive
        self.assertIsNone(self.hook_json({"hook_event_name": "Stop", "stop_hook_active": False}))

    def test_other_wakers_print_nothing(self):
        self.run_bubs("setup", "--waker", "none")
        self.pending()
        self.assertIsNone(self.hook_json({"hook_event_name": "SessionStart"}))
        self.assertEqual(self.calls(), [])

    def test_dispatch_with_hook_waker_queues_honestly(self):
        self.pending()
        self.assertIn("waiting for the next Claude Code hook", self.run_bubs("dispatch").stdout)
        self.assertEqual(self.wakes()[0]["status"], "queued")


class ClaudeHeadless(WakerSandbox):
    def setUp(self):
        super().setUp()
        out = self.run_bubs("setup", "--waker", "claude-headless").stdout
        self.assertIn("costs tokens", out)

    def test_first_wake_starts_a_session_then_resumes_it(self):
        self.pending()
        self.assertIn("delivered", self.run_bubs("dispatch").stdout)
        [call] = self.calls()
        argv = call["argv"]
        self.assertEqual(argv[0], "-p")
        self.assertIn("Bubs wake request", argv[1])
        for flag in ("--output-format", "--max-budget-usd", "--allowedTools", "--permission-prompts"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--permission-prompts") + 1], "none")
        self.assertEqual(argv[argv.index("--max-budget-usd") + 1], "0.5")
        tools = argv[argv.index("--allowedTools") + 1].split(",")
        self.assertIn(BUBS, ",".join(tools))
        # An unattended Captain may update the ledger, nothing else of bubs.py.
        self.assertIn(f"Bash(python3 {BUBS} captain *)", tools)
        self.assertIn(f"Bash(python3 {BUBS} task *)", tools)
        self.assertNotIn(f"Bash(python3 {BUBS} *)", tools)
        for sub in ("check", "skills", "setup", "config", "memory", "serve", "browser", "hook"):
            self.assertFalse([t for t in tools if f"{BUBS} {sub} " in t], sub)
        self.assertNotIn("--resume", argv)
        self.assertNotIn("--max-turns", argv)    # off by default: not in every CLI version
        self.assertEqual(call["bubs_dir"], self.state_dir)
        self.assertEqual(call["cwd"], self.proj)
        st = self.state()
        self.assertEqual(st["captain"]["host_session"], "fake-session-123")
        evs = [json.loads(l) for l in open(os.path.join(self.state_dir, "events.jsonl")) if '"wake_delivered"' in l]
        self.assertEqual((evs[-1]["data"]["tokens"], evs[-1]["data"]["tokens_source"]), (200, "provider"))
        self.pending("AGENT_TASK_FAILED", "again")
        self.run_bubs("dispatch")
        argv2 = self.calls()[1]["argv"]
        self.assertEqual(argv2[argv2.index("--resume") + 1], "fake-session-123")

    def test_captain_ack_during_run_is_kept(self):
        self.env["FAKE_CLAUDE_MODE"] = "ack"
        self.pending()
        self.run_bubs("dispatch")
        w = self.wakes()[0]
        self.assertEqual(w["status"], "acked")  # the headless Captain did the work and acknowledged it
        mem = json.loads(self.run_bubs("memory", "list", "--json", "--in", "captain").stdout)
        self.assertEqual(mem[0]["content"], "handled by fake captain")

    def test_failures_are_recorded_and_retried(self):
        for mode, expect in (("error", "reported an error"), ("crash", "exited 1"), ("garbage", "no JSON")):
            self.env["FAKE_CLAUDE_MODE"] = mode
            self.pending(summary=mode)
            out = self.run_bubs("dispatch").stdout
            self.assertIn("failed", out, mode)
            self.assertIn(expect, out, mode)
            self.run_bubs("wake", "ack", self.wakes()[-1]["id"])  # clear it before the next mode

    def test_timeout_is_enforced(self):
        self.env["FAKE_CLAUDE_MODE"] = "slow"
        self.run_bubs("config", "set", "headless_timeout", "1")
        self.pending()
        self.assertIn("timeout after", self.run_bubs("dispatch", timeout=60).stdout)
        self.assertEqual(self.wakes()[0]["status"], "failed")

    def test_missing_cli_is_a_clear_failure(self):
        self.env["BUBS_CLAUDE_BIN"] = os.path.join(self.tmp, "no-such-claude")
        self.pending()
        self.assertIn("Claude Code CLI not found", self.run_bubs("dispatch").stdout)

    def test_hourly_rate_limit(self):
        self.run_bubs("config", "set", "headless_max_wakes_per_hour", "1")
        self.pending()
        self.run_bubs("dispatch")
        self.pending("AGENT_TASK_FAILED", "second")
        self.assertIn("headless wake limit reached", self.run_bubs("dispatch").stdout)
        self.assertEqual(len(self.calls()), 1)  # the second wake was not run
        self.assertEqual(self.wakes()[-1]["status"], "queued")

    def test_optional_caps(self):
        self.run_bubs("config", "set", "headless_max_turns", "6")
        self.run_bubs("config", "set", "headless_max_budget_usd", "0.2")
        self.pending()
        self.run_bubs("dispatch")
        argv = self.calls()[0]["argv"]
        self.assertEqual(argv[argv.index("--max-turns") + 1], "6")
        self.assertEqual(argv[argv.index("--max-budget-usd") + 1], "0.2")

    def test_nothing_pending_runs_nothing(self):
        self.run_bubs("event", "emit", "AGENT_PROGRESS_UPDATED")
        self.run_bubs("dispatch")
        self.assertEqual(self.calls(), [])

    def test_prompt_carries_no_secrets(self):
        self.pending(summary="deploy with token=ghp_abcdefghijklmnopqrstuvwx1234")
        self.run_bubs("dispatch")
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwx1234", json.dumps(self.calls()))


class Watch(WakerSandbox):
    def test_watch_runs_repeatedly_and_stops(self):
        out = self.run_bubs("dispatch", "--watch", "0", "--max-runs", "2", timeout=60).stdout
        self.assertEqual(out.count("nothing to wake"), 2)


class Packaging(WakerSandbox):
    def test_plugin_registers_session_start_with_timeouts(self):
        with open(os.path.join(REPO, ".claude-plugin", "plugin.json")) as f:
            hooks = json.load(f)["hooks"]
        self.assertIn("SessionStart", hooks)
        for entries in hooks.values():
            for e in entries:
                for h in e["hooks"]:
                    self.assertLessEqual(h["timeout"], 30)


@unittest.skipUnless(os.environ.get("BUBS_LIVE") == "1" and shutil.which("claude"),
                     "live test: set BUBS_LIVE=1 (spends real tokens)")
class Live(WakerSandbox):
    def test_real_headless_wake(self):
        self.env.pop("BUBS_CLAUDE_BIN")
        self.run_bubs("config", "set", "headless_max_budget_usd", "0.05")
        self.pending()
        out = self.run_bubs("dispatch", timeout=900).stdout
        self.assertRegex(out, r"(delivered|failed)")  # either way it must be reported, never faked


if __name__ == "__main__":
    unittest.main()
