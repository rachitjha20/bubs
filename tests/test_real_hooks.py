"""The hook sequence real Claude Code sends (captured from a live run, 1.3.1): subagents start in the
background, so PostToolUse only says "async_launched"; SubagentStart ties the host's agent id to the
session; SubagentStop is the real end of each run, including runs resumed with SendMessage, and carries
the final message and the subagent's transcript. Deterministic and offline."""
import json
import os

from helpers import Sandbox


def transcript(path, *contexts):
    with open(path, "w") as f:
        for ctx in contexts:
            f.write(json.dumps({"type": "assistant", "message": {"usage": {
                "input_tokens": 10, "cache_read_input_tokens": ctx - 110, "output_tokens": 100}}}) + "\n")


class RealHooks(Sandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("init", "real hooks")
        self.tx = os.path.join(self.tmp, "agent-A1.jsonl")

    def launch(self, tid, role, use_id, agent_id):
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": use_id,
                   "tool_input": {"subagent_type": f"bubs:bubs-{role}", "prompt": f"TASK: {tid}",
                                  "run_in_background": True}})
        self.hook({"hook_event_name": "SubagentStart", "agent_id": agent_id, "agent_type": f"bubs:bubs-{role}"})
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": use_id,
                   "tool_input": {"subagent_type": f"bubs:bubs-{role}"},
                   "tool_response": {"isAsync": True, "status": "async_launched", "agentId": agent_id}})

    def stop(self, agent_id, role, message, path):
        return self.hook({"hook_event_name": "SubagentStop", "agent_id": agent_id, "agent_type": f"bubs:bubs-{role}",
                          "agent_transcript_path": path, "last_assistant_message": message,
                          "stop_hook_active": False})

    def task(self, tid):
        return next(t for t in self.state()["tasks"] if t["id"] == tid)

    def test_background_run_is_filed_at_subagent_stop(self):
        self.run_bubs("task", "run", "QA", "--id", "R1", "--agent", "qa-tester", "--review", "--no-brief")
        self.launch("R1", "qa-tester", "u1", "A1")
        t = self.task("R1")
        self.assertEqual(t["cost"].get("unmeasured_runs", 0), 0)      # a launch isn't a finished run
        self.assertEqual(self.state()["agents"]["qa-tester"].get("unmeasured_runs", 0), 0)
        transcript(self.tx, 69000, 81000)
        self.stop("A1", "qa-tester", "3 bugs: overflow at 375 …", self.tx)
        t = self.task("R1")
        self.assertEqual(t["cost"]["tokens_measured"], 81000)
        self.assertEqual(t["reports"][-1]["summary"], "3 bugs: overflow at 375 …")
        self.stop("A1", "qa-tester", "3 bugs: overflow at 375 …", self.tx)   # duplicate delivery
        self.assertEqual(self.task("R1")["cost"]["tokens_measured"], 81000)

    def test_resumed_run_files_its_growth_on_the_correction(self):
        self.run_bubs("task", "run", "build", "--id", "F1", "--agent", "developer", "--accept", "works", "--no-brief")
        self.launch("F1", "developer", "u2", "A2")
        transcript(self.tx, 70000, 90000)
        self.stop("A2", "developer", "built it", self.tx)
        self.run_bubs("task", "done", "F1")
        self.run_bubs("task", "close", "F1", "--by", "qa-tester", "--fail", "--criterion", "works", "--reason", "broken")
        self.run_bubs("task", "run", "--id", "F1.c1", "--no-brief")
        transcript(self.tx, 70000, 90000, 104000)                      # the same agent, resumed by SendMessage
        self.stop("A2", "developer", "fixed it", self.tx)
        self.assertEqual(self.task("F1")["cost"]["tokens_measured"], 90000)
        self.assertEqual(self.task("F1.c1")["cost"]["tokens_measured"], 14000)
        self.assertEqual(self.task("F1.c1")["reports"][-1]["summary"], "fixed it")

    def test_unlinked_or_unknown_runs_never_break_the_hook(self):
        transcript(self.tx, 50000)
        self.assertEqual(self.stop("Z9", "researcher", "done", self.tx).returncode, 0)
        self.assertEqual(self.state()["agents"]["researcher"]["tokens_measured"], 50000)
        for ev in ({"hook_event_name": "SubagentStop"}, {"hook_event_name": "SubagentStart", "agent_id": "x",
                                                         "agent_type": "general-purpose"},
                   {"hook_event_name": "SubagentStop", "agent_id": "Z8", "agent_type": "bubs:bubs-critic",
                    "agent_transcript_path": "/nonexistent", "last_assistant_message": None}):
            self.assertEqual(self.hook(ev).returncode, 0)

    def test_foreground_run_outside_the_ledger_files_on_the_named_task_once(self):
        # real run 2: the Captain built F5 itself and started QA with no task of its own; QA's session last did R4
        self.run_bubs("task", "run", "QA", "--id", "R4", "--agent", "qa-tester", "--review", "--no-brief")
        self.run_bubs("task", "close", "R4", "--by", "qa-tester", "--pass", "--evidence", "ok")
        self.run_bubs("task", "add", "dots", "--id", "F5")
        self.run_bubs("task", "done", "F5")
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "u5",
                   "tool_input": {"subagent_type": "bubs:bubs-qa-tester", "prompt": "independent function check of F5",
                                  "run_in_background": False}})
        self.hook({"hook_event_name": "SubagentStart", "agent_id": "A5", "agent_type": "bubs:bubs-qa-tester"})
        transcript(self.tx, 60000, 72000)
        self.stop("A5", "qa-tester", "F5 passes at 375 and 1440", self.tx)
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "u5",
                   "tool_input": {"subagent_type": "bubs:bubs-qa-tester"},
                   "tool_response": {"content": [{"type": "text", "text": "F5 passes"}], "totalTokens": 72000}})
        self.assertEqual(self.task("F5")["cost"]["tokens_measured"], 72000)
        self.assertEqual(self.task("F5")["reports"][-1]["by"], "qa-tester")
        self.assertEqual(self.task("R4")["cost"].get("tokens_measured", 0), 0)       # not the stale last task
        self.assertEqual(self.state()["agents"]["qa-tester"]["tokens_measured"], 72000)  # counted once

    def test_a_new_agent_on_a_reused_session_is_not_a_resume(self):
        # real run 3: the QA session from an earlier run was reused by a brand-new QA agent
        for tid, use_id, agent_id, ctxs in (("R4", "u7", "OLD", (30000, 34242)), ("R6", "u8", "NEW", (35000, 38830))):
            self.run_bubs("task", "run", "QA", "--id", tid, "--agent", "qa-tester", "--review", "--no-brief")
            self.launch(tid, "qa-tester", use_id, agent_id)
            path = os.path.join(self.tmp, f"agent-{agent_id}.jsonl")
            transcript(path, *ctxs)
            self.stop(agent_id, "qa-tester", f"{tid} checked", path)
            self.run_bubs("task", "close", tid, "--by", "qa-tester", "--pass", "--evidence", "ok")
        self.assertEqual(self.task("R4")["cost"]["tokens_measured"], 34242)
        self.assertEqual(self.task("R6")["cost"]["tokens_measured"], 38830)   # what Claude Code reported

    def test_plugin_and_installer_subscribe_to_subagent_events(self):
        from helpers import REPO
        with open(os.path.join(REPO, ".claude-plugin", "plugin.json")) as f:
            hooks = json.load(f)["hooks"]
        self.assertIn("SubagentStart", hooks)
        self.assertIn("SubagentStop", hooks)
        with open(os.path.join(REPO, "install.sh")) as f:
            self.assertIn('add("SubagentStop")', f.read())
