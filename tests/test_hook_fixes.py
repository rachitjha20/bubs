"""1.5.6: three problems seen on a real computer. A session start counted as a finished builder run, a turn
that failed at sign-in left the Captain "planning", and a budget from before 1.3 stayed in config.json."""
import json
import os

from helpers import Sandbox


class HookFixes(Sandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("init", "hooks")

    def events(self):
        with open(os.path.join(self.state_dir, "events.jsonl")) as f:
            return [json.loads(ln) for ln in f if ln.strip()]

    def test_session_start_files_no_agent_run(self):
        self.hook({"hook_event_name": "SessionStart", "session_id": "s1", "source": "startup"})
        self.assertFalse([e for e in self.events() if e["type"] == "agent_completed"])
        self.assertEqual(self.state()["agents"]["builder"]["state"], "idle")
        self.assertNotIn("unmeasured_runs", self.state()["agents"]["builder"])

    def test_other_events_without_a_task_tool_file_nothing(self):
        for name in ("SessionEnd", "Interrupt", "Notification"):
            self.hook({"hook_event_name": name, "session_id": "s1"})
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": "b1"})
        self.assertFalse([e for e in self.events() if e["type"] == "agent_completed"])

    def test_failed_sign_in_shows_an_error_not_planning(self):
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "hi"})
        self.assertEqual(self.state()["agents"]["manager"]["state"], "thinking")
        self.hook({"hook_event_name": "StopFailure", "error": "authentication_failed",
                   "last_assistant_message": "API Error: 401"})
        m = self.state()["agents"]["manager"]
        self.assertEqual(m["state"], "error")
        self.assertIn("authentication_failed", m["task"])
        self.assertTrue([e for e in self.events() if e["type"] == "turn_failed"])

    def test_interrupt_session_end_and_new_session_clear_a_stuck_captain(self):
        for name in ("Interrupt", "SessionEnd", "SessionStart"):
            self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "hi"})
            self.hook({"hook_event_name": name, "session_id": "s1"})
            self.assertEqual(self.state()["agents"]["manager"]["state"], "idle", name)

    def test_session_start_keeps_a_finished_captain(self):
        self.hook({"hook_event_name": "Stop"})
        self.hook({"hook_event_name": "SessionStart", "session_id": "s2"})
        self.assertEqual(self.state()["agents"]["manager"]["state"], "done")

    def test_real_task_runs_still_count(self):
        ti = {"subagent_type": "bubs:bubs-researcher", "description": "look up"}
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "u1", "tool_input": ti})
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "u1", "tool_input": ti,
                   "tool_response": {"content": [{"type": "text", "text": "ok"}]}})
        self.assertEqual(len([e for e in self.events() if e["type"] == "agent_completed"]), 1)

    def test_plugin_and_installer_register_the_new_events(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, ".claude-plugin", "plugin.json")) as f:
            hooks = json.load(f)["hooks"]
        with open(os.path.join(root, "install.sh")) as f:
            inst = f.read()
        for name in ("StopFailure", "Interrupt", "SessionEnd"):
            self.assertIn(name, hooks)
            self.assertIn(f'add("{name}")', inst)


class StaleBudget(Sandbox):
    def cfg_path(self):
        return self.env["BUBS_CONFIG"]

    def write_cfg(self, d):
        os.makedirs(os.path.dirname(self.cfg_path()), exist_ok=True)
        with open(self.cfg_path(), "w") as f:
            json.dump(d, f)

    def test_old_saved_default_is_ignored(self):
        self.write_cfg({"budget": 60000, "install_mode": "ask"})
        self.run_bubs("init", "g")
        self.assertEqual(self.state()["budget"], 400000)

    def test_a_budget_the_user_set_is_kept(self):
        self.run_bubs("config", "set", "budget", "60000")
        self.run_bubs("init", "g")
        self.assertEqual(self.state()["budget"], 60000)

    def test_saving_a_setting_no_longer_freezes_defaults(self):
        self.run_bubs("config", "set", "install_mode", "trusted")
        with open(self.cfg_path()) as f:
            saved = json.load(f)
        self.assertEqual(saved.get("install_mode"), "trusted")
        self.assertNotIn("budget", saved)
        self.assertNotIn("max_corrections", saved)

    def test_explicit_init_budget_still_wins(self):
        self.write_cfg({"budget": 60000})
        self.run_bubs("init", "g", "--budget", "123000")
        self.assertEqual(self.state()["budget"], 123000)


class NoLedgerOutsideBubs(Sandbox):
    """No .bubs folder appears where no Bubs job runs (seen in a downloads folder on a real computer)."""
    def exists(self):
        return os.path.exists(os.path.join(self.state_dir, "state.json"))

    def test_plain_session_leaves_no_ledger(self):
        for ev in ({"hook_event_name": "SessionStart", "source": "startup"},
                   {"hook_event_name": "UserPromptSubmit", "prompt": "hi"},
                   {"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "x1",
                    "tool_input": {"subagent_type": "general-purpose", "prompt": "look"}},
                   {"hook_event_name": "SubagentStop", "agent_id": "a1", "agent_type": "Explore"},
                   {"hook_event_name": "Stop"}, {"hook_event_name": "SessionEnd"}):
            self.hook(ev)
        self.assertFalse(self.exists())
        self.assertFalse(os.path.exists(self.state_dir))

    def test_a_bubs_agent_starts_one(self):
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "x1",
                   "tool_input": {"subagent_type": "bubs:bubs-researcher", "description": "look"}})
        self.assertTrue(self.exists())

    def test_an_existing_ledger_still_tracks_the_captain(self):
        self.run_bubs("init", "g")
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "hi"})
        self.assertEqual(self.state()["agents"]["manager"]["state"], "thinking")

    def test_an_empty_ledger_from_older_hooks_shows_no_captain(self):
        os.makedirs(self.state_dir)
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "x1",
                   "tool_input": {"subagent_type": "bubs:bubs-researcher"}})  # creates a ledger with no goal
        before = self.state()["agents"]["manager"]["state"]
        self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "hi"})
        self.hook({"hook_event_name": "Stop"})
        self.assertEqual(self.state()["agents"]["manager"]["state"], before)
