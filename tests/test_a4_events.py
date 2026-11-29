"""Milestone A4: event registry, Captain lifecycle, wake requests and dispatcher. Deterministic, offline."""
import json
import os
import subprocess
import sys
import unittest

from helpers import BUBS, SCRIPTS, Sandbox

sys.path.insert(0, SCRIPTS)
import bubs_events as EV  # noqa: E402
import bubs_kernel as K  # noqa: E402


class EventSandbox(Sandbox):
    def emit(self, etype, *args, check=True):
        return self.run_bubs("event", "emit", etype, *args, check=check)

    def dispatch(self, *args, env=None, check=True):
        return self.run_bubs("dispatch", *args, env=env, check=check)

    def wakes(self):
        return self.state().get("wake_requests", [])

    def all_batched(self):
        return [e for w in self.wakes() for e in w["events"]]

    def outbox(self):
        d = os.path.join(self.state_dir, "wake-outbox")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []


class Registry(EventSandbox):
    def test_progress_never_wakes(self):
        self.run_bubs("config", "set", "wake_threshold", "low")
        self.emit("AGENT_PROGRESS_UPDATED", "--summary", "50%")
        self.assertIn("nothing to wake", self.dispatch().stdout)
        self.assertEqual(self.wakes(), [])

    def test_threshold_suppresses_but_never_critical(self):
        self.run_bubs("config", "set", "wake_threshold", "critical")
        self.emit("AGENT_TASK_COMPLETED")          # high: suppressed by the threshold
        self.assertIn("nothing to wake", self.dispatch().stdout)
        self.assertEqual(self.wakes(), [])
        self.emit("APPROVAL_REQUIRED", "--summary", "deploy to prod?")  # critical: always wakes
        self.dispatch()
        [w] = self.wakes()
        self.assertEqual((w["priority"], len(w["events"])), ("critical", 1))

    def test_emit_validation(self):
        self.assertEqual(self.emit("MADE_UP", check=False).returncode, 2)
        self.assertEqual(self.emit("task_failed", check=False).returncode, 2)  # kernel types aren't emittable
        self.assertEqual(self.emit("AGENT_TASK_FAILED", "--task", "T404", check=False).returncode, 1)
        self.assertIn("wakes the Captain", self.emit("CUSTOM_DEPLOY_DONE").stdout)

    def test_registry_covers_the_brief(self):
        for t in ("USER_REQUIREMENT_RECEIVED", "AGENT_SPAWN_REQUESTED", "AGENT_INITIALIZED", "AGENT_TASK_STARTED",
                  "AGENT_PROGRESS_UPDATED", "AGENT_TASK_COMPLETED", "AGENT_TASK_FAILED"):
            self.assertIn(t, EV.REGISTRY)
        self.assertFalse(EV.REGISTRY["AGENT_PROGRESS_UPDATED"][1])


class Dispatching(EventSandbox):
    def test_batches_into_one_request_with_max_priority(self):
        self.emit("AGENT_TASK_COMPLETED", "--summary", "API done")
        self.emit("AGENT_SPAWN_REQUESTED")
        self.emit("APPROVAL_REQUIRED", "--summary", "ship?")
        out = self.dispatch().stdout
        self.assertIn("3 event(s), priority critical", out)
        [w] = self.wakes()
        self.assertEqual([s["type"] for s in w["summary"]],
                         ["AGENT_TASK_COMPLETED", "AGENT_SPAWN_REQUESTED", "APPROVAL_REQUIRED"])
        self.assertEqual(w["status"], "queued")  # default waker "none": queued, honestly not "delivered"

    def test_events_join_the_open_request_until_delivered(self):
        self.emit("AGENT_TASK_COMPLETED")
        self.dispatch()                      # waker none: stays queued (open)
        self.emit("AGENT_TASK_FAILED")
        self.dispatch()
        self.assertEqual(len(self.wakes()), 1)
        self.assertEqual(len(self.wakes()[0]["events"]), 2)
        self.dispatch("--waker", "outbox")   # delivered: closed for new events
        self.emit("AGENT_BLOCKED")
        self.dispatch("--waker", "outbox")
        self.assertEqual(len(self.wakes()), 2)

    def test_rerun_reads_nothing_new_and_never_loops(self):
        self.emit("AGENT_TASK_COMPLETED")
        self.dispatch("--waker", "outbox")
        for _ in range(3):
            self.assertIn("nothing to wake", self.dispatch("--waker", "outbox").stdout)
        self.assertEqual(len(self.wakes()), 1)

    def test_kernel_events_wake_the_captain(self):
        self.run_bubs("task", "add", "a", "--id", "T1", "--agent", "builder", "--max-corrections", "0")
        self.run_bubs("task", "done", "T1")
        self.run_bubs("task", "verify", "T1", "--by", "critic", "--fail", "--reason", "wrong")  # escalates
        self.dispatch()
        types = [s["type"] for s in self.wakes()[0]["summary"]]
        self.assertIn("verification_escalated", types)
        self.assertEqual(self.wakes()[0]["priority"], "critical")


class CrashSafety(EventSandbox):
    def test_crash_before_delivery_redelivers_same_request(self):
        self.emit("AGENT_TASK_COMPLETED")
        r = self.dispatch("--waker", "outbox", env={**self.env, "BUBS_FAULT": "dispatch_before_deliver"}, check=False)
        self.assertEqual(r.returncode, 9)
        [w] = self.wakes()
        self.assertEqual((w["status"], w["attempts"], self.outbox()), ("queued", 1, []))
        self.dispatch("--waker", "outbox")
        [w2] = self.wakes()
        self.assertEqual((w2["id"], w2["status"], len(w2["events"])), (w["id"], "delivered", 1))
        self.assertEqual(self.outbox(), [f"{w['id']}.json"])

    def test_crash_after_delivery_is_idempotent(self):
        self.emit("AGENT_TASK_COMPLETED")
        r = self.dispatch("--waker", "outbox", env={**self.env, "BUBS_FAULT": "dispatch_after_deliver"}, check=False)
        self.assertEqual(r.returncode, 9)
        self.assertEqual(len(self.outbox()), 1)          # delivered, but not recorded as such
        self.dispatch("--waker", "outbox")               # delivered again: same id, same file
        [w] = self.wakes()
        self.assertEqual((w["status"], w["attempts"], len(w["events"])), ("delivered", 2, 1))
        self.assertEqual(self.outbox(), [f"{w['id']}.json"])

    def test_failed_delivery_is_retried_then_given_up(self):
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "wake-outbox"), "w") as f:
            f.write("not a directory")           # every delivery will fail
        self.emit("AGENT_TASK_COMPLETED")
        for i in range(EV.MAX_DELIVERY_ATTEMPTS):  # retried with no new events (regression found in A4)
            self.assertIn("failed", self.dispatch("--waker", "outbox").stdout)
        w = self.wakes()[0]
        self.assertEqual((w["status"], w["attempts"]), ("failed", EV.MAX_DELIVERY_ATTEMPTS))
        self.assertIn("nothing to wake", self.dispatch("--waker", "outbox").stdout)  # no infinite retries
        self.emit("AGENT_TASK_FAILED")            # new work still gets a new request
        self.dispatch("--waker", "outbox")
        self.assertEqual(len(self.wakes()), 2)

    def test_parallel_dispatchers_batch_each_event_once(self):
        for i in range(5):
            self.emit("AGENT_TASK_COMPLETED", "--summary", f"r{i}")
        procs = [subprocess.Popen([sys.executable, BUBS, "dispatch", "--waker", "outbox"], cwd=self.proj,
                                  env=self.env, stdout=subprocess.DEVNULL) for _ in range(6)]
        self.assertEqual([p.wait(60) for p in procs], [0] * 6)
        batched = self.all_batched()
        self.assertEqual(len(batched), 5)
        self.assertEqual(len(set(batched)), 5)

    def test_truncated_journal_does_not_rebatch(self):
        self.emit("AGENT_TASK_COMPLETED")
        self.dispatch()
        st = self.state()
        st["dispatch"]["offset"] = 10 ** 9      # as if the journal were replaced by a shorter one
        K.atomic_write_json(os.path.join(self.state_dir, "state.json"), st)
        self.dispatch()
        self.assertEqual(len(self.all_batched()), 1)

    def test_torn_line_never_becomes_an_event_or_swallows_the_next(self):
        self.emit("AGENT_TASK_COMPLETED")
        path = os.path.join(self.state_dir, "events.jsonl")
        with open(path, "a") as f:
            f.write('{"event_id": "e-torn", "type": "APPROVAL_REQUIRED", "ts": 1')  # a crash mid-write
        self.dispatch()
        self.assertEqual(len(self.all_batched()), 1)
        self.emit("AGENT_TASK_FAILED")
        self.dispatch()
        batched = self.all_batched()
        self.assertEqual(len(batched), 2)            # the event after the torn line arrived intact
        self.assertNotIn("e-torn", batched)


class Captain(EventSandbox):
    def cap(self, *args, check=True):
        return self.run_bubs("captain", *args, check=check)

    def test_full_cycle_with_ack(self):
        self.emit("AGENT_TASK_COMPLETED", "--summary", "API done")
        self.dispatch()
        w = self.wakes()[0]["id"]
        out = self.cap("wake").stdout
        self.assertIn(f"REVIEWING {w}", out)
        self.assertIn("AGENT_TASK_COMPLETED", out)
        self.cap("decide")
        self.cap("dispatch")
        self.assertIn(f"{w} acked", self.cap("sleep", "--ack", "--note", "sent T1 to the critic").stdout)
        st = self.state()
        self.assertEqual((st["captain"]["state"], st["wake_requests"][0]["status"]), ("SLEEPING", "acked"))
        mem = json.loads(self.run_bubs("memory", "list", "--json", "--in", "captain").stdout)
        self.assertEqual(mem[0]["content"], "sent T1 to the critic")
        steps = [e["data"]["to"] for e in K.read_journal(self.state_dir) if e["type"] == "captain_state_changed"]
        self.assertEqual(steps, ["WAKING", "INITIALIZING", "REVIEWING", "DECIDING", "DISPATCHING",
                                 "CHECKPOINTING", "SLEEPING"])

    def test_wakes_for_most_urgent_request(self):
        self.emit("AGENT_TASK_COMPLETED")
        self.dispatch("--waker", "outbox")
        self.emit("APPROVAL_REQUIRED")
        self.dispatch("--waker", "outbox")
        critical = next(w["id"] for w in self.wakes() if w["priority"] == "critical")
        self.assertIn(critical, self.cap("wake").stdout)

    def test_invalid_transitions_and_failure(self):
        self.assertEqual(self.cap("sleep", check=False).returncode, 2)   # DORMANT can't checkpoint
        self.emit("AGENT_TASK_FAILED")
        self.dispatch()
        self.cap("wake")
        self.assertEqual(self.cap("wake", check=False).returncode, 2)    # already awake
        self.cap("fail", "--reason", "context limit")
        self.assertEqual(self.wakes()[0]["status"], "queued")          # not acked: offered again
        self.assertIn(self.wakes()[0]["id"], self.cap("wake").stdout)
        self.assertTrue(any(e["type"] == "captain_transition_rejected" for e in K.read_journal(self.state_dir)))

    def test_ack_is_idempotent(self):
        self.emit("AGENT_TASK_COMPLETED")
        self.dispatch()
        w = self.wakes()[0]["id"]
        self.run_bubs("wake", "ack", w)
        self.assertIn("already acked", self.run_bubs("wake", "ack", w).stdout)
        self.assertEqual(self.run_bubs("wake", "ack", "W-nope", check=False).returncode, 1)


class Reports(EventSandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("task", "add", "build api", "--id", "T1", "--agent", "developer")
        self.run_bubs("agent", "spawn", "--role", "developer", "--task", "T1")
        self.run_bubs("task", "start", "T1")
        self.run_bubs("agent", "run", "developer-1")

    def report(self, *args, check=True):
        return self.run_bubs("agent", "report", "developer-1", "--task", "T1", *args, check=check)

    def test_done_report_completes_unverified_and_wakes(self):
        out = self.report("--status", "done", "--summary", "API done", "--evidence", "pytest: 12 passed",
                          "--files", "api.py,tests/test_api.py", "--tests", "12 passed").stdout
        self.assertIn("verification: unverified", out)
        st = self.state()
        t = st["tasks"][0]
        self.assertEqual((t["state"], t["verification"]["status"]), ("SUCCEEDED", "unverified"))
        self.assertEqual(t["reports"][0]["files"], ["api.py", "tests/test_api.py"])
        sess = st["agent_sessions"][0]
        self.assertEqual((sess["state"], sess["task"]), ("IDLE", None))
        mem = json.loads(self.run_bubs("memory", "list", "--json", "--in", "agent:developer-1").stdout)
        self.assertEqual(sorted(m["kind"] for m in mem), ["file", "file", "test_result"])
        self.dispatch()
        self.assertEqual([s["type"] for s in self.wakes()[0]["summary"]], ["AGENT_TASK_COMPLETED"])

    def test_failed_report_retries_and_wakes(self):
        self.report("--status", "failed", "--summary", "DB unreachable", "--retry")
        self.assertEqual(self.state()["tasks"][0]["state"], "RETRY_WAIT")
        self.dispatch()
        self.assertIn("AGENT_TASK_FAILED", [s["type"] for s in self.wakes()[0]["summary"]])

    def test_report_validation(self):
        self.assertEqual(self.report("--status", "done", check=False).returncode, 2)       # no summary
        self.assertEqual(self.run_bubs("agent", "report", "--task", "T9", "--status", "done", "--summary", "x",
                                       check=False).returncode, 1)
        self.assertNotEqual(self.report("--summary", "x", check=False).returncode, 0)     # no status


class Compatibility(EventSandbox):
    def test_old_state_gains_keys_and_report_is_unchanged(self):
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            json.dump({"goal": "", "agents": {}, "tasks": [], "events": []}, f)
        self.assertIn("captain DORMANT", self.run_bubs("captain", "status").stdout)
        self.assertIn("no wake requests", self.run_bubs("wake", "list").stdout)
        self.emit("AGENT_TASK_COMPLETED")
        self.dispatch()
        d = json.loads(self.run_bubs("report", "--json").stdout)
        self.assertEqual(set(d), {"goal", "metrics", "agents", "tasks"})


if __name__ == "__main__":
    unittest.main()
