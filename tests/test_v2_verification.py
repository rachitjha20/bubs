"""Milestone 5: independent verification and bounded self-correction. Deterministic and offline."""
import json
import os
import subprocess
import sys
import unittest

from helpers import BUBS, SCRIPTS, Sandbox

sys.path.insert(0, SCRIPTS)
import bubs_kernel as K  # noqa: E402


def task(st, tid):
    return next(t for t in st["tasks"] if t["id"] == tid)


def events(state_dir, kind=None):
    evs = K.read_journal(state_dir)
    return [e for e in evs if kind is None or e["type"] == kind]


class VerifySandbox(Sandbox):
    def finished(self, tid="T1", agent="builder", *extra):
        self.run_bubs("task", "add", f"work {tid}", "--id", tid, "--agent", agent, *extra)
        self.run_bubs("task", "done", tid)

    def verify(self, tid, *args, check=True):
        return self.run_bubs("task", "verify", tid, *args, check=check)


class IndependentVerification(VerifySandbox):
    def test_successful_independent_verification(self):
        self.finished()
        out = self.verify("T1", "--by", "bubs-critic", "--pass", "--evidence", "pytest: 12 passed").stdout
        self.assertIn("T1 verified by critic", out)
        v = task(self.state(), "T1")["verification"]
        self.assertEqual((v["status"], v["by"], v["evidence"]), ("verified", "critic", "pytest: 12 passed"))
        self.assertIsInstance(v["at"], float)
        self.assertEqual(len(v["history"]), 1)
        self.assertIn("✅✓", self.run_bubs("report").stdout)
        self.assertEqual(len(events(self.state_dir, "verification_passed")), 1)

    def test_self_verification_rejected(self):
        self.finished(agent="critic")
        r = self.verify("T1", "--by", "bubs:bubs-critic", "--pass", "--evidence", "I checked myself", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("independent", r.stderr)
        self.assertEqual(task(self.state(), "T1")["verification"]["status"], "unverified")
        self.assertEqual(events(self.state_dir, "verification_refused")[0]["data"]["reason"], "self_verification")

    def test_pass_needs_evidence(self):
        self.finished()
        for ev in ([], ["--evidence", "   "], ["--evidence", "\x01\x02\x7f"]):
            r = self.verify("T1", "--by", "critic", "--pass", *ev, check=False)
            self.assertEqual(r.returncode, 2, ev)
            self.assertIn("--evidence", r.stderr)
        self.assertEqual(task(self.state(), "T1")["verification"]["status"], "unverified")

    def test_exactly_one_verdict(self):
        self.finished()
        self.assertEqual(self.verify("T1", "--by", "critic", "--evidence", "x", check=False).returncode, 2)
        self.assertEqual(self.verify("T1", "--by", "critic", "--pass", "--fail", "--evidence", "x",
                                     "--reason", "y", check=False).returncode, 2)
        self.assertEqual(self.verify("T1", "--pass", "--evidence", "x", check=False).returncode, 2)  # no --by

    def test_invalid_task_ids_and_states(self):
        self.assertEqual(self.verify("T404", "--by", "critic", "--pass", "--evidence", "x", check=False).returncode, 1)
        self.run_bubs("task", "add", "not done yet", "--id", "T2", "--agent", "builder")
        r = self.verify("T2", "--by", "critic", "--pass", "--evidence", "x", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("only finished", r.stderr)

    def test_verified_is_final_and_duplicate_is_noop(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--pass", "--evidence", "log.txt")
        self.assertIn("already recorded", self.verify("T1", "--by", "critic", "--pass", "--evidence", "log.txt").stdout)
        r = self.verify("T1", "--by", "qa-tester", "--fail", "--reason", "late objection", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(len(task(self.state(), "T1")["verification"]["history"]), 1)
        self.assertEqual(len(events(self.state_dir, "verification_duplicate_ignored")), 1)

    def test_done_alone_is_never_verified(self):
        self.finished()
        self.assertEqual(task(self.state(), "T1")["verification"]["status"], "unverified")
        self.assertNotIn("✓", self.run_bubs("report").stdout)

    def test_evidence_is_untrusted_text(self):
        self.finished()
        marker = os.path.join(self.tmp, "pwned")
        evil = f"$(touch {marker}); `touch {marker}` token=ghp_abcdefghijklmnopqrstuvwx1234"
        self.verify("T1", "--by", "critic", "--pass", "--evidence", evil)
        self.assertFalse(os.path.exists(marker))  # never executed
        stored = task(self.state(), "T1")["verification"]["evidence"]
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwx1234", stored)
        with open(os.path.join(self.state_dir, "events.jsonl")) as f:
            self.assertNotIn("ghp_abcdefghijklmnopqrstuvwx1234", f.read())
        self.finished("T2")
        r = self.verify("T2", "--by", "critic", "--pass", "--evidence", "x" * 501, check=False)
        self.assertEqual(r.returncode, 2)

    def test_human_may_verify_own_kind_of_work(self):
        self.finished(agent="critic")
        self.verify("T1", "--by", "human", "--pass", "--evidence", "read it myself")
        self.assertEqual(task(self.state(), "T1")["verification"]["by"], "human")


class Corrections(VerifySandbox):
    def test_failed_verification_creates_linked_correction(self):
        self.finished("T1", "builder", "--accept", "totals match the CSV", "--accept", "tests pass")
        out = self.verify("T1", "--by", "qa-tester", "--fail", "--criterion", "totals match the CSV",
                          "--reason", "East is off by 4.50", "--evidence", "qa/run-1.log").stdout
        self.assertIn("T1 rejected → correction T1.c1 for builder (1/2)", out)
        st = self.state()
        root, fix = task(st, "T1"), task(st, "T1.c1")
        self.assertEqual(root["state"], "SUCCEEDED")  # the original and its history are kept
        self.assertEqual(root["verification"]["status"], "correction_pending")
        self.assertEqual(root["verification"]["corrections"], ["T1.c1"])
        self.assertEqual(root["verification"]["history"][0]["criteria"], ["totals match the CSV"])
        self.assertEqual((fix["agent"], fix["correction_of"], fix["corrects"], fix["parent"]),
                         ("builder", "T1", "T1", "T1"))
        self.assertEqual(fix["acceptance"], ["totals match the CSV", "tests pass"])  # 1.3.1: the rest still apply
        self.assertEqual(fix["correction_brief"]["reason"], "East is off by 4.50")
        self.assertEqual(fix["state"], "PENDING")
        self.assertEqual(len(events(self.state_dir, "correction_created")), 1)

    def test_unknown_failed_criterion_is_free_text_with_warning(self):
        self.finished("T1", "builder", "--accept", "tests pass")
        r = self.verify("T1", "--by", "critic", "--fail", "--criterion", "made up")
        self.assertIn("recorded as free text", r.stdout)
        self.assertIn("T1.c1", [t["id"] for t in self.state()["tasks"]])
        self.assertEqual(len(events(self.state_dir, "verification_free_text_criteria")), 1)

    def test_correction_pass_verifies_original(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--fail", "--reason", "missing error handling")
        r = self.verify("T1", "--by", "critic", "--pass", "--evidence", "x", check=False)
        self.assertEqual(r.returncode, 2)  # must verify the correction, not the original
        self.assertIn("T1.c1", r.stderr)
        self.run_bubs("task", "start", "T1.c1")
        self.run_bubs("task", "done", "T1.c1")
        out = self.verify("T1.c1", "--by", "critic", "--pass", "--evidence", "tests/test_errors.py passed").stdout
        self.assertIn("T1 verified (via correction T1.c1)", out)
        v = task(self.state(), "T1")["verification"]
        self.assertEqual(v["status"], "verified")
        self.assertEqual(v["history"][-1]["via"], "T1.c1")
        self.assertEqual([h["result"] for h in v["history"]], ["fail", "pass"])

    def test_duplicate_correction_prevented(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--fail", "--reason", "wrong totals")
        again = self.verify("T1", "--by", "critic", "--fail", "--reason", "wrong totals").stdout
        self.assertIn("already recorded", again)
        other = self.verify("T1", "--by", "qa-tester", "--fail", "--reason", "also slow", check=False)
        self.assertEqual(other.returncode, 2)  # correction pending: verify T1.c1 instead
        ids = [t["id"] for t in self.state()["tasks"]]
        self.assertEqual(ids, ["T1", "T1.c1"])

    def test_open_correction_blocks_second_one_from_chain(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--fail", "--reason", "r1")
        self.run_bubs("task", "done", "T1.c1")
        self.verify("T1.c1", "--by", "critic", "--fail", "--reason", "r2")  # opens T1.c2
        # T1.c2 exists and is open; rejecting T1.c1 again (different verifier) must not open T1.c3
        r = self.verify("T1.c1", "--by", "qa-tester", "--fail", "--reason", "r3", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("T1.c3", [t["id"] for t in self.state()["tasks"]])

    def test_max_corrections_escalates(self):
        self.finished("T1", "builder", "--max-corrections", "1")
        self.verify("T1", "--by", "critic", "--fail", "--reason", "r1")
        self.run_bubs("task", "done", "T1.c1")
        out = self.verify("T1.c1", "--by", "critic", "--fail", "--reason", "still wrong").stdout
        self.assertIn("⚠ T1 escalated", out)
        st = self.state()
        root = task(st, "T1")
        self.assertTrue(root["escalated"])
        self.assertEqual(root["verification"]["status"], "rejected")
        self.assertNotIn("T1.c2", [t["id"] for t in st["tasks"]])
        self.assertEqual(len(events(self.state_dir, "verification_escalated")), 1)
        self.assertIn("✅✗", self.run_bubs("report").stdout)
        # no infinite loop: a further agent verdict cannot reopen it; a human can close it
        self.assertEqual(self.verify("T1", "--by", "critic", "--pass", "--evidence", "x", check=False).returncode, 2)
        self.verify("T1", "--by", "human", "--pass", "--evidence", "fixed by hand in commit abc123")
        self.assertEqual(task(self.state(), "T1")["verification"]["status"], "verified")

    def test_config_max_corrections_default(self):
        self.run_bubs("config", "set", "max_corrections", "0")
        self.finished()
        self.assertIn("escalated", self.verify("T1", "--by", "critic", "--fail", "--reason", "no").stdout)

    def test_correction_assign_override(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--fail", "--reason", "needs a DBA", "--assign", "db-engineer")
        self.assertEqual(task(self.state(), "T1.c1")["agent"], "db-engineer")

    def test_side_effect_correction_needs_approval(self):
        self.finished("T1", "builder", "--side-effects")
        out = self.verify("T1", "--by", "critic", "--fail", "--reason", "emails had the wrong total",
                          "--no-auto-approve").stdout
        self.assertIn("needs approval first", out)
        fix = task(self.state(), "T1.c1")
        self.assertEqual(fix["state"], "NEEDS_APPROVAL")
        self.assertEqual(self.run_bubs("task", "start", "T1.c1", check=False).returncode, 3)
        self.run_bubs("task", "approve", "T1.c1")
        self.assertIn("running", self.run_bubs("task", "start", "T1.c1").stdout)

    def test_deny_correction(self):
        self.run_bubs("config", "set", "auto_approve_corrections", "false")
        self.finished("T1", "builder", "--side-effects")
        self.verify("T1", "--by", "critic", "--fail", "--reason", "x")
        self.run_bubs("task", "deny", "T1.c1", "--reason", "not worth resending")
        fix = task(self.state(), "T1.c1")
        self.assertEqual((fix["state"], fix["failure"]["category"]), ("FAILED", "approval_denied"))

    def test_approve_refuses_unknown_outcome_tasks(self):
        self.run_bubs("task", "add", "pay", "--id", "T1", "--side-effects")
        self.run_bubs("task", "start", "T1", "--lease", "0")
        self.run_bubs("recover")
        r = self.run_bubs("task", "approve", "T1", check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("reconcile", r.stderr)


class PersistenceAndConcurrency(VerifySandbox):
    def test_verification_events_persist_and_show(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--fail", "--reason", "r")
        shown = json.loads(self.run_bubs("task", "show", "T1").stdout)
        types = [e["type"] for e in shown["events"]]
        self.assertIn("verification_failed", types)
        self.assertIn("correction_created", [e["type"] for e in events(self.state_dir)])
        self.assertIn("correction_pending", self.run_bubs("task", "list").stdout)

    def test_concurrent_identical_failures_make_one_correction(self):
        self.finished()
        procs = [subprocess.Popen([sys.executable, BUBS, "task", "verify", "T1", "--by", "critic", "--fail",
                                   "--reason", "same finding"], cwd=self.proj, env=self.env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(10)]
        self.assertEqual([p.wait(60) for p in procs], [0] * 10)
        st = self.state()
        self.assertEqual([t["id"] for t in st["tasks"]], ["T1", "T1.c1"])
        self.assertEqual(len(task(st, "T1")["verification"]["history"]), 1)

    def test_concurrent_conflicting_verdicts_one_wins(self):
        self.finished()
        procs = []
        for i in range(6):
            args = (["--pass", "--evidence", f"e{i}"] if i % 2 else ["--fail", "--reason", f"r{i}"])
            procs.append(subprocess.Popen([sys.executable, BUBS, "task", "verify", "T1", "--by", "critic", *args],
                                          cwd=self.proj, env=self.env, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL))
        codes = [p.wait(60) for p in procs]
        self.assertEqual(codes.count(0), 1)  # the first verdict sticks; the rest are refused
        st = self.state()
        self.assertEqual(len(task(st, "T1")["verification"]["history"]), 1)
        self.assertLessEqual(len(st["tasks"]), 2)

    def test_corrupt_state_recovery_keeps_verification(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--pass", "--evidence", "ok")
        self.run_bubs("task", "add", "next", "--id", "T2")  # .bak now holds the verified T1
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            f.write("{torn")
        self.run_bubs("task", "add", "after", "--id", "T3")
        self.assertEqual(task(self.state(), "T1")["verification"]["status"], "verified")


class Compatibility(VerifySandbox):
    def test_v1_and_m3_tasks_upgrade(self):
        os.makedirs(self.state_dir)
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            json.dump({"goal": "g", "budget": 1, "started": 0, "agents": {}, "events": [],
                       "tasks": [{"id": "T1", "title": "v1", "agent": "builder", "status": "done", "deps": [],
                                  "tokens": 0, "created": 0},
                                 {"id": "T2", "title": "m3", "agent": "builder", "status": "done", "deps": [],
                                  "tokens": 0, "created": 0, "state": "SUCCEEDED",
                                  "verification": {"status": "reconciled", "by": "human", "evidence": "x"}}]}, f)
        self.verify("T1", "--by", "critic", "--pass", "--evidence", "reviewed")
        st = self.state()
        self.assertEqual(task(st, "T1")["verification"]["status"], "verified")
        v2 = task(st, "T2")["verification"]
        self.assertEqual((v2["status"], v2["reconciled"]), ("unverified", True))
        self.assertEqual(K.migrate(json.loads(json.dumps(st))), st)  # migration stays repeatable

    def test_report_json_and_widget_shape_unchanged(self):
        self.finished()
        self.verify("T1", "--by", "critic", "--fail", "--reason", "r")
        d = json.loads(self.run_bubs("report", "--json").stdout)
        self.assertEqual(set(d), {"goal", "metrics", "agents", "tasks"})
        self.assertEqual(d["metrics"]["tasks_done"], 1)
        self.assertEqual([t["status"] for t in d["tasks"]], ["done", "todo"])  # V1 field the widget reads
        line = self.run_bubs("statusline", stdin="{}").stdout
        self.assertIn("✓1/2", line)


if __name__ == "__main__":
    unittest.main()
