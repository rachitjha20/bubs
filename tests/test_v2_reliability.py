"""Reliability kernel tests (Milestones 1-3). Deterministic: no network, no LLM, no API keys."""
import json
import os
import signal
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from helpers import BUBS, SCRIPTS, Sandbox

sys.path.insert(0, SCRIPTS)
import bubs_kernel as K  # noqa: E402

V1_STATE = {"goal": "v1 goal", "budget": 60000, "started": 1700000000, "custom_field": {"keep": True},
            "agents": {"researcher": {"state": "done", "task": "T1: old", "tokens": 900, "updated": 1700000001}},
            "tasks": [{"id": "T1", "title": "old research", "agent": "researcher", "status": "done",
                       "deps": [], "tokens": 900, "created": 1700000000, "my_note": "keep me"},
                      {"id": "T2", "title": "old build", "agent": "builder", "status": "todo",
                       "deps": ["T1"], "tokens": 0, "created": 1700000002}],
            "events": [{"t": 1700000000, "msg": "squad started"}]}


def task(st, tid):
    return next(t for t in st["tasks"] if t["id"] == tid)


def journal_types(state_dir):
    return [e["type"] for e in K.read_journal(state_dir)]


class Registration(Sandbox):
    def test_new_task_has_lifecycle_fields(self):
        self.run_bubs("task", "add", "research", "--agent", "researcher", "--id", "T1")
        st = self.state()
        self.assertEqual(st["schema_version"], K.SCHEMA_VERSION)
        self.assertTrue(st["session_id"])
        t = task(st, "T1")
        for field in ("state", "session_id", "parent", "priority", "created", "started_at", "updated_at",
                      "completed_at", "attempts", "max_attempts", "deadline", "idempotency_key", "deps",
                      "input_ref", "output_ref", "verification", "failure", "cost"):
            self.assertIn(field, t)
        self.assertEqual((t["state"], t["status"]), ("PENDING", "todo"))
        self.assertIn("task_created", journal_types(self.state_dir))

    def test_duplicate_by_key_is_noop(self):
        self.run_bubs("task", "add", "a", "--key", "k1")
        self.assertEqual(self.run_bubs("task", "add", "a", "--key", "k1").stdout.strip(), "T1")
        self.assertEqual(len(self.state()["tasks"]), 1)
        self.assertIn("task_duplicate_ignored", journal_types(self.state_dir))

    def test_same_id_different_task_is_rejected_not_overwritten(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        r = self.run_bubs("task", "add", "something else", "--id", "T1", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(task(self.state(), "T1")["title"], "a")

    def test_repeated_done_is_idempotent(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "done", "T1", "--tokens", "100")
        self.run_bubs("task", "done", "T1", "--tokens", "100")
        self.assertEqual(task(self.state(), "T1")["tokens"], 100)


class Lifecycle(Sandbox):
    def test_valid_path(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "builder")
        self.assertIn("running (attempt 1/3)", self.run_bubs("task", "start", "T1").stdout)
        self.assertEqual(self.state()["agents"]["builder"]["state"], "working")
        self.run_bubs("task", "done", "T1")
        t = task(self.state(), "T1")
        self.assertEqual((t["state"], t["status"], t["attempts"]), ("SUCCEEDED", "done", 1))
        self.assertEqual(t["verification"]["status"], "unverified")  # self-reported is not verified
        types = journal_types(self.state_dir)
        for ev in ("task_created", "task_ready", "task_started", "task_succeeded"):
            self.assertIn(ev, types)

    def test_invalid_transition_rejected_and_logged(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "done", "T1")
        r = self.run_bubs("task", "start", "T1", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(task(self.state(), "T1")["state"], "SUCCEEDED")
        r = self.run_bubs("task", "cancel", "T1", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("transition_rejected", journal_types(self.state_dir))

    def test_kernel_transition_table(self):
        t = K.upgrade_task({"id": "X", "status": "todo"}, "s", 0)
        with self.assertRaises(K.InvalidTransition):
            K.transition(t, "SUCCEEDED")  # PENDING cannot jump to SUCCEEDED
        with self.assertRaises(K.InvalidTransition):
            K.transition(t, "BOGUS")
        for state in K.TERMINAL:
            self.assertEqual(K.TRANSITIONS[state], set())

    def test_cancel(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.assertEqual(self.run_bubs("task", "cancel", "T1", "--reason", "not needed").stdout.strip(), "T1 cancelled")
        self.assertIn("⊘", self.run_bubs("report").stdout)


class RetriesAndFailures(Sandbox):
    def test_retry_then_exhaustion(self):
        self.run_bubs("task", "add", "flaky", "--id", "T1", "--max-attempts", "2")
        self.run_bubs("task", "start", "T1")
        self.assertIn("retry_wait (attempt 1/2)",
                      self.run_bubs("task", "fail", "T1", "--retry", "--category", "provider_unavailable").stdout)
        self.assertIn("↻", self.run_bubs("report").stdout)
        self.run_bubs("task", "start", "T1")
        self.run_bubs("task", "fail", "T1", "--retry", "--category", "timeout")
        t = task(self.state(), "T1")
        self.assertEqual((t["state"], t["attempts"]), ("FAILED", 2))
        self.assertEqual(t["failure"]["category"], "retry_exhausted")
        self.assertEqual(t["failure"]["last"], "timeout")

    def test_v1_fail_still_reports_error(self):
        self.run_bubs("task", "add", "x", "--id", "T1")
        self.assertEqual(self.run_bubs("task", "fail", "T1", "--category", "budget_exhausted").stdout.strip(), "T1 error")
        self.assertEqual(task(self.state(), "T1")["failure"]["category"], "budget_exhausted")

    def test_dependency_failure_blocks_then_recovers(self):
        self.run_bubs("task", "add", "research", "--id", "T1")
        self.run_bubs("task", "add", "build", "--id", "T2", "--deps", "T1")
        r = self.run_bubs("task", "start", "T2", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertIn("waiting on T1", r.stderr)
        self.assertEqual(task(self.state(), "T2")["state"], "BLOCKED")
        self.run_bubs("task", "start", "T1")
        self.run_bubs("task", "fail", "T1", "--retry")
        r = self.run_bubs("task", "start", "T2", check=False)
        self.assertEqual(r.returncode, 3)  # still waiting: T1 is retrying, not failed for good
        self.run_bubs("task", "start", "T1")
        self.run_bubs("task", "done", "T1")
        self.assertIn("running", self.run_bubs("task", "start", "T2").stdout)  # dependency recovery

    def test_dependency_hard_failure(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "add", "b", "--id", "T2", "--deps", "T1")
        self.run_bubs("task", "fail", "T1")
        r = self.run_bubs("task", "start", "T2", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(task(self.state(), "T2")["failure"]["category"], "dependency_failed")

    def test_unknown_dependency(self):
        self.run_bubs("task", "add", "b", "--id", "T2", "--deps", "T404")
        self.assertEqual(self.run_bubs("task", "start", "T2", check=False).returncode, 2)

    def test_done_respects_dependencies_unless_forced(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "add", "b", "--id", "T2", "--deps", "T1")
        self.assertEqual(self.run_bubs("task", "done", "T2", check=False).returncode, 3)
        self.run_bubs("task", "done", "T2", "--force")
        self.assertEqual(task(self.state(), "T2")["state"], "SUCCEEDED")


class Recovery(Sandbox):
    def test_expired_lease_goes_to_retry(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "researcher")
        self.run_bubs("task", "start", "T1", "--lease", "0")
        time.sleep(0.05)
        self.assertIn("T1 RETRY_WAIT", self.run_bubs("recover").stdout)
        t = task(self.state(), "T1")
        self.assertEqual((t["state"], t["failure"]["category"]), ("RETRY_WAIT", "timeout"))
        self.assertIn("recovery_performed", journal_types(self.state_dir))

    def test_side_effects_require_human_reconciliation(self):
        self.run_bubs("task", "add", "send invoices", "--id", "T1", "--side-effects")
        self.run_bubs("task", "start", "T1", "--lease", "0")
        time.sleep(0.05)
        out = self.run_bubs("recover").stdout
        self.assertIn("NEEDS_APPROVAL", out)
        self.assertIn("needs you", out)
        # repeated destructive operation prevention: it can't simply be started again
        r = self.run_bubs("task", "start", "T1", check=False)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.run_bubs("task", "done", "T1", check=False).returncode, 3)
        self.run_bubs("task", "reconcile", "T1", "--outcome", "done", "--reason", "invoices were in the outbox")
        t = task(self.state(), "T1")
        # M5: "it happened" is a human reconciliation, not an independent quality check
        self.assertEqual((t["state"], t["verification"]["status"]), ("SUCCEEDED", "unverified"))
        self.assertTrue(t["verification"]["reconciled"])
        self.assertEqual(t["verification"]["history"][-1]["result"], "reconciled")

    def test_reconcile_not_done_allows_retry_and_denied_fails(self):
        for tid in ("T1", "T2"):
            self.run_bubs("task", "add", tid, "--id", tid, "--side-effects")
            self.run_bubs("task", "start", tid, "--lease", "0")
        time.sleep(0.05)
        self.run_bubs("recover")
        self.run_bubs("task", "reconcile", "T1", "--outcome", "not-done")
        self.assertIn("attempt 2/3", self.run_bubs("task", "start", "T1").stdout)
        self.run_bubs("task", "reconcile", "T2", "--outcome", "failed")
        self.assertEqual(task(self.state(), "T2")["state"], "FAILED")

    def test_last_attempt_lease_expiry_fails(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--max-attempts", "1")
        self.run_bubs("task", "start", "T1", "--lease", "0")
        time.sleep(0.05)
        self.run_bubs("recover")
        self.assertEqual(task(self.state(), "T1")["failure"]["category"], "retry_exhausted")

    def test_deadline(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--deadline", "1")
        time.sleep(1.1)
        self.assertIn("deadline", self.run_bubs("recover").stdout)
        self.assertEqual(task(self.state(), "T1")["state"], "FAILED")

    def test_heartbeat_extends_lease(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "start", "T1", "--lease", "0")
        self.run_bubs("task", "heartbeat", "T1", "--lease", "600")
        self.assertIn("nothing to recover", self.run_bubs("recover").stdout)

    def test_init_archives_previous_session(self):
        self.run_bubs("task", "add", "old", "--id", "T1")
        old_session = self.state()["session_id"]
        self.run_bubs("init", "new goal")
        archived = os.path.join(self.state_dir, "sessions", f"{old_session}.json")
        with open(archived) as f:
            self.assertEqual(json.load(f)["tasks"][0]["title"], "old")
        self.assertEqual(self.state()["tasks"], [])


class Persistence(Sandbox):
    def write_raw(self, text):
        os.makedirs(self.state_dir, exist_ok=True)
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            f.write(text)

    def test_corrupt_state_recovers_from_backup(self):
        self.run_bubs("task", "add", "first", "--id", "T1")
        self.run_bubs("task", "add", "second", "--id", "T2")  # .bak now holds the T1-only state
        self.write_raw('{"goal": "torn')
        self.run_bubs("task", "add", "third", "--id", "T3")
        ids = [t["id"] for t in self.state()["tasks"]]
        self.assertEqual(ids, ["T1", "T3"])  # recovered from .bak, then T3 added
        quarantined = [f for f in os.listdir(self.state_dir) if ".corrupt-" in f]
        self.assertEqual(len(quarantined), 1)
        with open(os.path.join(self.state_dir, quarantined[0])) as f:
            self.assertEqual(f.read(), '{"goal": "torn')  # evidence kept byte for byte
        self.assertIn("state_recovered", journal_types(self.state_dir))

    def test_wrong_shape_is_quarantined(self):
        self.write_raw("[1, 2, 3]")
        self.run_bubs("task", "add", "a")
        self.assertTrue(any(".corrupt-" in f for f in os.listdir(self.state_dir)))

    def test_newer_schema_is_never_overwritten(self):
        self.write_raw(json.dumps({"schema_version": 99, "tasks": [], "agents": {}, "events": []}))
        r = self.run_bubs("task", "add", "a", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.state()["schema_version"], 99)

    def test_readers_fall_back_to_backup_without_writing(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "add", "b", "--id", "T2")
        self.write_raw("{broken")
        self.assertIn("T1", self.run_bubs("report").stdout)
        self.assertFalse(any(".corrupt-" in f for f in os.listdir(self.state_dir)))  # readers don't move files

    def test_interrupted_write_leaves_old_state(self):
        path = os.path.join(self.tmp, "s.json")
        K.atomic_write_json(path, {"v": 1})
        with mock.patch("os.replace", side_effect=OSError("disk vanished")):
            with self.assertRaises(OSError):
                K.atomic_write_json(path, {"v": 2})
        with open(path) as f:
            self.assertEqual(json.load(f), {"v": 1})
        self.assertEqual([f for f in os.listdir(self.tmp) if f.endswith(".tmp")], [])  # temp file cleaned

    def test_process_killed_mid_command_keeps_state_valid(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        for i in range(5):
            p = subprocess.Popen([sys.executable, BUBS, "task", "add", f"t{i}", "--id", f"K{i}"],
                                 cwd=self.proj, env=self.env)
            time.sleep(0.02 * i)
            p.send_signal(signal.SIGKILL)
            p.wait()
        st = self.state()  # whatever got through, the file is complete and valid
        self.assertEqual(K.validate_state(st), [])
        self.assertIn("T1", [t["id"] for t in st["tasks"]])


class Migration(Sandbox):
    def test_v1_state_migrates_additively(self):
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            json.dump(V1_STATE, f)
        self.assertIn("🔎T1 ✅", self.run_bubs("report").stdout)  # readable before any write
        self.run_bubs("task", "start", "T2")
        st = self.state()
        self.assertEqual(st["schema_version"], 2)
        self.assertEqual(st["custom_field"], {"keep": True})  # unknown top-level key kept
        t1 = task(st, "T1")
        self.assertEqual((t1["state"], t1["status"], t1["my_note"]), ("SUCCEEDED", "done", "keep me"))
        self.assertEqual(task(st, "T2")["state"], "RUNNING")  # its dependency T1 was already done
        self.assertEqual(st["events"][0]["msg"], "squad started")

    def test_migration_is_repeatable(self):
        once = K.migrate(json.loads(json.dumps(V1_STATE)))
        twice = K.migrate(json.loads(json.dumps(once)))
        self.assertEqual(once, twice)

    def test_v1_squad_dir_and_entry_point(self):
        env = dict(self.env)
        env.pop("BUBS_DIR")
        legacy = os.path.join(self.proj, ".squad")
        os.makedirs(legacy)
        with open(os.path.join(legacy, "state.json"), "w") as f:
            json.dump(V1_STATE, f)
        squad = os.path.join(SCRIPTS, "squad.py")
        self.run_bubs("task", "start", "T2", env=env, script=squad)
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".bubs")))  # used in place, not moved
        with open(os.path.join(legacy, "state.json")) as f:
            self.assertEqual(task(json.load(f), "T2")["state"], "RUNNING")

    def test_v1_config_location_is_read(self):
        env = dict(self.env)
        env.pop("BUBS_CONFIG")
        os.makedirs(os.path.join(self.home, ".agent-squad"))
        with open(os.path.join(self.home, ".agent-squad", "config.json"), "w") as f:
            json.dump({"install_mode": "ask"}, f)
        self.assertEqual(json.loads(self.run_bubs("config", env=env).stdout)["install_mode"], "ask")
        self.run_bubs("config", "set", "budget", "5000", env=env)  # writes go to the new place
        with open(os.path.join(self.home, ".bubs", "config.json")) as f:
            saved = json.load(f)  # 1.5.6: only what differs from the defaults is saved
        self.assertEqual(saved, {"budget": 5000, "budget_set": True})
        merged = json.loads(self.run_bubs("config", env=env).stdout)
        self.assertEqual(merged, {**K_DEFAULTS(), "install_mode": "ask", "budget": 5000, "budget_set": True})


def K_DEFAULTS():
    sys.path.insert(0, SCRIPTS)
    import bubs  # noqa: E402
    return dict(bubs.DEFAULT_CONFIG)


class Concurrency(Sandbox):
    def test_parallel_writers_lose_nothing(self):
        procs = [subprocess.Popen([sys.executable, BUBS, "task", "add", f"t{i}", "--id", f"P{i}"],
                                  cwd=self.proj, env=self.env, stdout=subprocess.DEVNULL)
                 for i in range(20)]
        self.assertEqual([p.wait(60) for p in procs], [0] * 20)
        self.assertEqual(sorted(t["id"] for t in self.state()["tasks"]), sorted(f"P{i}" for i in range(20)))

    def test_parallel_hooks_count_every_token(self):
        payload = lambda i: json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Agent",
                                        "tool_use_id": f"u{i}", "tool_input": {"subagent_type": "bubs-researcher"},
                                        "tool_response": {"totalTokens": 10}})
        procs = [subprocess.Popen([sys.executable, BUBS, "hook"], stdin=subprocess.PIPE, cwd=self.proj,
                                  env=self.env, text=True) for _ in range(15)]
        for i, p in enumerate(procs):
            p.communicate(payload(i), timeout=60)
        self.assertEqual(self.state()["agents"]["researcher"]["tokens"], 150)

    def test_duplicate_hook_delivery_counted_once(self):
        ev = {"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "same",
              "tool_input": {"subagent_type": "bubs-critic"}, "tool_response": {"totalTokens": 500}}
        self.hook(ev)
        self.hook(ev)
        ag = self.state()["agents"]["critic"]
        self.assertEqual((ag["tokens"], ag["tokens_measured"]), (500, 500))

    def test_unmeasured_runs_are_counted_not_guessed(self):
        self.hook({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_use_id": "e",
                   "tool_input": {"subagent_type": "bubs-critic"}, "tool_response": "x" * 400})
        ag = self.state()["agents"]["critic"]
        self.assertEqual((ag.get("tokens_estimated"), ag.get("tokens_measured", 0), ag.get("unmeasured_runs")),
                         (None, 0, 1))
        ev = [e for e in K.read_journal(self.state_dir) if e["type"] == "agent_completed"][0]
        self.assertEqual(ev["data"]["tokens_source"], "unmeasured")

    def test_lock_timeout_cli_and_hook(self):
        self.run_bubs("init", "g")  # 1.5.6: hooks write only where a Bubs job exists
        env = {**self.env, "BUBS_LOCK_TIMEOUT": "0.5"}
        with K.FileLock(self.state_dir):
            # another process holds the lock (we do, in this process; the CLI is a separate process)
            r = self.run_bubs("task", "add", "a", env=env, check=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("locked", r.stderr)
            t0 = time.monotonic()
            r = self.hook({"hook_event_name": "UserPromptSubmit"}, env=env, check=False)
            self.assertEqual(r.returncode, 0)  # the host is never broken
            self.assertLess(time.monotonic() - t0, 10)
        with open(os.path.join(self.state_dir, "hook-errors.log")) as f:
            self.assertIn("LockTimeout", f.read())

    def test_lock_released_when_holder_is_killed(self):
        os.makedirs(self.state_dir)
        holder = subprocess.Popen([sys.executable, "-c",
                                   "import sys,time; sys.path.insert(0, sys.argv[1]); import bubs_kernel as K\n"
                                   "l = K.FileLock(sys.argv[2]); l.__enter__(); print('held', flush=True); time.sleep(60)",
                                   SCRIPTS, self.state_dir], stdout=subprocess.PIPE, text=True)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        holder.send_signal(signal.SIGKILL)
        holder.wait()
        holder.stdout.close()
        env = {**self.env, "BUBS_LOCK_TIMEOUT": "2"}
        self.run_bubs("task", "add", "after crash", env=env)  # no stale lock left behind

    def test_widget_reads_during_writes(self):
        store = K.Store(self.state_dir, lambda: {"tasks": [], "agents": {}, "events": [], "goal": ""})
        stop, errors = threading.Event(), []

        def writer():
            i = 0
            while not stop.is_set():
                with store.mutate():
                    pass
                st = store.read()
                st["tasks"].append({"id": f"W{i}", "status": "todo"})
                K.atomic_write_json(store.path, st)
                i += 1

        th = threading.Thread(target=writer)
        th.start()
        try:
            for _ in range(300):
                try:
                    st = store.read()
                    if K.validate_state(st):
                        errors.append(K.validate_state(st))
                except Exception as e:  # noqa: BLE001
                    errors.append(repr(e))
        finally:
            stop.set()
            th.join()
        self.assertEqual(errors, [])


class JournalSafety(Sandbox):
    def test_secrets_redacted_and_long_text_truncated(self):
        self.run_bubs("task", "add", "deploy with token=ghp_abcdefghijklmnopqrstuvwx1234 now", "--id", "T1")
        self.run_bubs("task", "add", "x" * 2000, "--id", "T2")
        with open(os.path.join(self.state_dir, "events.jsonl")) as f:
            raw = f.read()
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwx1234", raw)
        self.assertIn("[REDACTED]", raw)
        self.assertNotIn("x" * 600, raw)

    def test_torn_journal_line_is_skipped(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        with open(os.path.join(self.state_dir, "events.jsonl"), "a") as f:
            f.write('{"type": "half')
        self.run_bubs("task", "add", "b", "--id", "T2")
        self.assertIn("task_created", self.run_bubs("events").stdout)
        # regression (found in A1): the event written right after a torn line must survive
        created = [e["task_id"] for e in K.read_journal(self.state_dir) if e["type"] == "task_created"]
        self.assertEqual(created, ["T1", "T2"])

    def test_events_command_and_task_show(self):
        self.run_bubs("task", "add", "a", "--id", "T1")
        self.run_bubs("task", "done", "T1")
        shown = json.loads(self.run_bubs("task", "show", "T1").stdout)
        self.assertEqual(shown["task"]["state"], "SUCCEEDED")
        self.assertGreaterEqual(len(shown["events"]), 3)
        self.assertIn("T1", self.run_bubs("task", "list").stdout)


if __name__ == "__main__":
    unittest.main()
