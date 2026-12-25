"""Milestone A2: agent registry and lifecycle manager. Deterministic and offline."""
import json
import os
import subprocess
import sys
import time
import unittest

from helpers import BUBS, SCRIPTS, Sandbox

sys.path.insert(0, SCRIPTS)
import bubs_kernel as K  # noqa: E402


def task(st, tid):
    return next(t for t in st["tasks"] if t["id"] == tid)


class AgentSandbox(Sandbox):
    def agent(self, *args, check=True):
        return self.run_bubs("agent", *args, check=check)

    def sessions(self):
        return {s["id"]: s for s in self.state().get("agent_sessions", [])}

    def running_task(self, tid="T1", agent="developer", *extra):
        self.run_bubs("task", "add", f"work {tid}", "--id", tid, "--agent", agent, *extra)
        self.run_bubs("task", "start", tid)

    def config(self, key, value):
        self.run_bubs("config", "set", key, str(value))

    def events(self, kind):
        return [e for e in K.read_journal(self.state_dir) if e["type"] == kind]


class Spawning(AgentSandbox):
    def test_spawn_creates_logical_session(self):
        self.running_task()
        self.assertEqual(self.agent("spawn", "--role", "bubs:bubs-developer", "--task", "T1").stdout.strip(),
                         "developer-1 created (READY, logical)")
        s = self.sessions()["developer-1"]
        self.assertEqual((s["role"], s["state"], s["task"], s["mode"]), ("developer", "READY", "T1", "logical"))
        self.assertEqual(s["memory_scope"], "agent:developer-1")
        steps = [e["data"]["to"] for e in self.events("agent_state_changed")]
        self.assertEqual(steps, ["SPAWNING", "INITIALIZING", "READY"])
        self.assertTrue(all(e["data"]["mode"] == "logical" for e in self.events("agent_state_changed")))

    def test_no_duplicate_agent_for_one_assignment(self):
        self.running_task()
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.assertIn("existing", self.agent("spawn", "--role", "developer", "--task", "T1").stdout)
        self.assertEqual(list(self.sessions()), ["developer-1"])
        self.assertEqual(len(self.events("agent_spawn_duplicate_ignored")), 1)

    def test_parallel_spawns_for_one_task_make_one_session(self):
        self.running_task()
        procs = [subprocess.Popen([sys.executable, BUBS, "agent", "spawn", "--role", "developer", "--task", "T1"],
                                  cwd=self.proj, env=self.env, stdout=subprocess.DEVNULL) for _ in range(8)]
        self.assertEqual([p.wait(60) for p in procs], [0] * 8)
        self.assertEqual(list(self.sessions()), ["developer-1"])

    def test_bad_spawns(self):
        self.running_task()
        cases = [("--role", "wizard"), ("--role", "manager"), ("--role", "developer", "--task", "T404"),
                 ("--role", "builder", "--task", "T1"), ()]
        for args in cases:
            self.assertEqual(self.agent("spawn", *args, check=False).returncode, 2, args)
        self.run_bubs("task", "done", "T1")
        self.assertEqual(self.agent("spawn", "--role", "developer", "--task", "T1", check=False).returncode, 2)

    def test_reuse_idle_agent(self):
        self.running_task("T1")
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.run_bubs("task", "done", "T1")
        self.agent("idle", "developer-1")
        self.running_task("T2")
        self.assertIn("developer-1 reused", self.agent("spawn", "--role", "developer", "--task", "T2").stdout)
        self.assertEqual(self.sessions()["developer-1"]["task"], "T2")

    def test_restore_dormant_agent_with_its_memory(self):
        self.running_task("T1")
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("checkpoint", "developer-1", "--note", "schema done", "--next", "write the API")
        self.agent("shutdown", "developer-1")
        self.assertEqual(self.sessions()["developer-1"]["state"], "DORMANT")
        self.run_bubs("task", "start", "T1")
        self.assertIn("developer-1 restored", self.agent("spawn", "--role", "developer", "--task", "T1").stdout)
        mem = json.loads(self.run_bubs("memory", "list", "--json", "--in", "agent:developer-1").stdout)
        self.assertIn("write the API", [m["content"] for m in mem])

    def test_actual_mode_is_explicit(self):
        self.running_task()
        self.agent("spawn", "--role", "developer", "--task", "T1", "--actual", "host-session-42")
        s = self.sessions()["developer-1"]
        self.assertEqual((s["mode"], s["host_ref"]), ("actual", "host-session-42"))
        out = self.agent("shutdown", "developer-1").stdout
        self.assertIn("record only", out)  # no --actual on shutdown: we don't claim the host ended it


class Limits(AgentSandbox):
    def test_max_concurrent_agents(self):
        self.config("max_concurrent_agents", 2)
        for i, role in enumerate(["developer", "designer", "legal"], 1):
            self.run_bubs("task", "add", f"t{i}", "--id", f"T{i}", "--agent", role)
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("spawn", "--role", "designer", "--task", "T2")
        r = self.agent("spawn", "--role", "legal", "--task", "T3", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("max_concurrent_agents", r.stderr)
        self.assertNotIn("legal-1", self.sessions())

    def test_max_agents_per_capability(self):
        self.config("max_agents_per_capability", 1)
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "developer")
        self.run_bubs("task", "add", "b", "--id", "T2", "--agent", "builder")  # also has 'coding'
        self.agent("spawn", "--role", "developer", "--task", "T1")
        r = self.agent("spawn", "--role", "builder", "--task", "T2", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("'coding'", r.stderr)

    def test_max_agents_per_project_reuses_dormant(self):
        self.config("max_agents_per_project", 1)
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "developer")
        self.run_bubs("task", "add", "b", "--id", "T2", "--agent", "designer")
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("shutdown", "developer-1")
        self.assertEqual(self.agent("spawn", "--role", "designer", "--task", "T2", check=False).returncode, 3)
        self.assertIn("restored", self.agent("spawn", "--role", "developer", "--task", "T1").stdout)

    def test_bounded_respawn_after_failure(self):
        self.config("max_spawn_retries", 1)
        self.running_task()
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("fail", "developer-1", "--reason", "crashed on init")
        self.run_bubs("task", "start", "T1")
        self.assertIn("developer-1 respawned", self.agent("spawn", "--role", "developer", "--task", "T1").stdout)
        self.agent("fail", "developer-1", "--reason", "crashed again")
        self.run_bubs("task", "start", "T1")
        out = self.agent("spawn", "--role", "developer", "--task", "T1").stdout
        self.assertIn("developer-2 created", out)  # retries for developer-1 exhausted
        self.assertEqual(self.sessions()["developer-1"]["state"], "FAILED")


class Lifecycle(AgentSandbox):
    def test_invalid_transitions_rejected(self):
        self.running_task()
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("shutdown", "developer-1")
        r = self.agent("block", "developer-1", check=False)  # DORMANT → BLOCKED is not a legal move
        self.assertEqual(r.returncode, 2)
        self.assertIn("not allowed", r.stderr)
        self.assertEqual(len(self.events("agent_transition_rejected")), 1)
        self.assertEqual(self.sessions()["developer-1"]["state"], "DORMANT")
        self.assertEqual(self.agent("run", "nobody-1", check=False).returncode, 1)

    def test_run_needs_an_assignment(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "developer")
        self.agent("spawn", "--role", "developer")
        self.assertEqual(self.agent("run", "developer-1", check=False).returncode, 2)

    def test_idle_refuses_while_task_running_then_releases(self):
        self.running_task()
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("run", "developer-1")
        self.assertEqual(self.agent("idle", "developer-1", check=False).returncode, 3)
        self.run_bubs("task", "done", "T1")
        self.agent("idle", "developer-1")
        s = self.sessions()["developer-1"]
        self.assertEqual((s["state"], s["task"], s["last_task"]), ("IDLE", None, "T1"))

    def test_shutdown_never_drops_the_assignment(self):
        self.running_task("T1")
        self.running_task("T2", "designer", "--side-effects")
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("spawn", "--role", "designer", "--task", "T2")
        self.agent("run", "developer-1")
        out = self.agent("shutdown", "developer-1").stdout
        self.assertIn("T1 RETRY_WAIT", out)
        self.assertIn("NEEDS_APPROVAL", self.agent("shutdown", "designer-1").stdout)
        st = self.state()
        self.assertEqual((task(st, "T1")["state"], task(st, "T2")["state"]), ("RETRY_WAIT", "NEEDS_APPROVAL"))
        mem = json.loads(self.run_bubs("memory", "list", "--json", "--in", "agent:developer-1").stdout)
        self.assertIn("task T1 was unfinished", mem[-1]["content"])

    def test_block_and_checkpoint_return_to_state(self):
        self.running_task()
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("run", "developer-1")
        self.agent("block", "developer-1", "--reason", "waiting for API key")
        self.agent("checkpoint", "developer-1", "--note", "blocked on key")
        s = self.sessions()["developer-1"]
        self.assertEqual(s["state"], "BLOCKED")
        self.assertEqual(len(s["last_checkpoint"]["records"]), 1)
        self.assertEqual(self.agent("checkpoint", "developer-1", check=False).returncode, 2)  # needs --note/--next


class Recovery(AgentSandbox):
    def test_idle_timeout_shuts_down_with_checkpoint(self):
        self.config("agent_idle_timeout", 0)
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "developer")
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("idle", "developer-1")
        time.sleep(0.05)
        self.assertIn("developer-1 DORMANT (idle", self.run_bubs("recover").stdout)
        self.assertEqual(self.sessions()["developer-1"]["state"], "DORMANT")
        self.assertEqual(task(self.state(), "T1")["state"], "PENDING")  # untouched, still there

    def test_max_runtime_fails_agent_and_hands_task_back(self):
        self.config("agent_max_runtime", 0)
        self.running_task()
        self.agent("spawn", "--role", "developer", "--task", "T1")
        self.agent("run", "developer-1")
        time.sleep(0.05)
        out = self.run_bubs("recover").stdout
        self.assertIn("developer-1 FAILED", out)
        self.assertEqual(task(self.state(), "T1")["state"], "RETRY_WAIT")

    def test_defaults_are_conservative(self):
        cfg = json.loads(self.run_bubs("config").stdout)
        self.assertEqual((cfg["max_concurrent_agents"], cfg["max_agents_per_capability"]), (4, 2))
        self.assertLessEqual(cfg["agent_idle_timeout"], 1800)


class HostHooks(AgentSandbox):
    def pre(self, use_id, agent="bubs:bubs-qa-tester"):
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": use_id,
                   "tool_input": {"subagent_type": agent, "description": "test it"}})

    def post(self, use_id, agent="bubs:bubs-qa-tester"):
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": use_id,
                   "tool_input": {"subagent_type": agent}, "tool_response": {"totalTokens": 50}})

    def test_claude_subagent_lifecycle_is_actual(self):
        self.pre("tu-1")
        s = self.sessions()["qa-tester-1"]
        self.assertEqual((s["state"], s["mode"], s["host_ref"]), ("RUNNING", "actual", "tu-1"))
        self.post("tu-1")
        self.assertEqual(self.sessions()["qa-tester-1"]["state"], "DORMANT")
        modes = {e["data"]["mode"] for e in self.events("agent_state_changed")}
        self.assertEqual(modes, {"actual"})
        self.pre("tu-2")  # the next call restores the same session instead of creating another
        self.assertEqual(list(self.sessions()), ["qa-tester-1"])

    def test_hook_records_even_over_limit_and_exits_zero(self):
        self.config("max_concurrent_agents", 0)
        r = self.hook({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": "x",
                       "tool_input": {"subagent_type": "bubs-security"}}, check=False)
        self.assertEqual(r.returncode, 0)
        self.assertIn("security-1", self.sessions())  # the host already started it: record, don't refuse
        self.assertEqual(len(self.events("agent_over_limit")), 1)

    def test_unknown_subagent_types_are_ignored(self):
        self.run_bubs("init", "g")  # 1.5.6: hooks write only where a Bubs job exists
        self.pre("u", agent="some-other-plugin:helper")
        self.assertEqual(self.sessions(), {})


class SelectionAndCompatibility(AgentSandbox):
    def select(self, caps):
        return [line.split()[1] for line in self.agent("select", "--capability", caps).stdout.splitlines()
                if line.strip() and not line.startswith("no capabilities")]

    def test_minimal_teams(self):
        self.assertEqual(self.select(""), [])                                   # a calculation: no team
        self.assertEqual(self.select("coding"), ["developer"])                  # one file: one developer
        self.assertEqual(self.select("architecture,coding,review"), ["architect", "developer", "critic"])
        self.assertEqual(self.select("security-review,coding"), ["developer", "security"])
        r = self.agent("select", "--capability", "telepathy")
        self.assertIn("no role offers: telepathy", r.stderr)

    def test_every_builtin_role_declares_capabilities(self):
        sys.path.insert(0, SCRIPTS)
        import bubs  # noqa: E402
        import bubs_agents as AG  # noqa: E402
        os.environ["HOME"] = self.home  # only built-in roles
        missing = [rid for rid, card in bubs.roster().items() if rid != "manager" and not AG.capabilities(card)]
        self.assertEqual(missing, [])

    def test_custom_role_without_capabilities_still_works(self):
        self.run_bubs("roles", "add", "poet", "--prompt", "Write poems.")
        self.run_bubs("task", "add", "ode", "--id", "T1", "--agent", "poet")
        self.agent("spawn", "--role", "poet", "--task", "T1")
        self.assertIn("poet-1", self.sessions())

    def test_state_without_sessions_migrates_and_report_is_unchanged(self):
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            json.dump({"goal": "", "agents": {}, "tasks": [], "events": []}, f)
        self.assertIn("no agent sessions", self.agent("list").stdout)
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "developer")
        self.agent("spawn", "--role", "developer", "--task", "T1")
        d = json.loads(self.run_bubs("report", "--json").stdout)
        self.assertEqual(set(d), {"goal", "metrics", "agents", "tasks"})
        self.assertIn("developer-1", self.agent("list").stdout)
        self.assertIn("SPAWNING", [e["data"].get("to") for e in json.loads(self.agent("show", "developer-1").stdout)["events"]])


if __name__ == "__main__":
    unittest.main()
