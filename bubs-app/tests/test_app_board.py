"""Workload balancing: the task board, the scheduler and the event-driven dispatcher.

Functional: idle workers get eligible work, busy workers don't get more than their share, roles are respected,
priority and dependencies are honoured, nothing waits for unrelated work, critics approve or send work to
linked correction tasks, and only approved work reaches Done. Concurrency: one claim per task, however many
threads or connections try; crashes and expired leases don't lose tasks. Resources: the concurrency, class,
local-AI and memory-pressure limits hold. Security: ownership, transitions and the read-only board API."""
import os
import re
import shutil
import tempfile
import threading
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core import board as B, recovery, scheduler as S
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import ProviderError, make
from bubs_core.usage import Ledger


def plan(*tasks, goal="Board test"):
    return {"goal": goal, "tasks": [dict(t) for t in tasks]}


def task_of(req):
    m = re.search(r"TASK: (\S+)", req.messages[0]["content"])
    return m.group(1) if m else "?"


def is_critic(req):
    return "ROLE: critic" in req.messages[0]["content"]


class Tracker:
    """A responder that records when each task's call started and ended, and the most calls at once."""

    def __init__(self, delays=None, answer=None, gate=0):
        # gate=n: each call waits (at most 3 s) until n calls are in at once, so a test that needs n at the
        # same time doesn't depend on how fast the machine starts threads.
        self.delays, self.answer, self.gate = delays or {}, answer, gate
        self.cond = threading.Condition()
        self.lock, self.now, self.peak = threading.Lock(), 0, 0
        self.started, self.ended, self.order = {}, {}, []
        self.by_role_now, self.by_role_peak = {}, {}

    def __call__(self, req):
        t = task_of(req)
        role = re.search(r"ROLE: (\S+)", req.messages[0]["content"]).group(1)
        with self.lock:
            self.now += 1
            self.peak = max(self.peak, self.now)
            self.by_role_now[role] = self.by_role_now.get(role, 0) + 1
            self.by_role_peak[role] = max(self.by_role_peak.get(role, 0), self.by_role_now[role])
            self.started.setdefault(t, time.monotonic())
            self.order.append(t)
        try:
            if self.gate:
                with self.cond:
                    self.cond.notify_all()
                    self.cond.wait_for(lambda: self.peak >= self.gate, timeout=3)
            time.sleep(self.delays.get(t, 0.05))
            if self.answer:
                return self.answer(req)
            return "VERDICT: PASS\nall good" if is_critic(req) else f"output of {t}"
        finally:
            with self.lock:
                self.now -= 1
                self.by_role_now[role] -= 1
                self.ended[t] = time.monotonic()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-board-")
        self.path = os.path.join(self.tmp, "b.db")
        self.db = Database(self.path)
        self.ledger = Ledger(self.db)
        self.catalog = Catalog()

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None, sched=None, **kw):
        self.provider = make("mock", responder=responder)
        kw.setdefault("streaming", False)
        o = Orchestrator(self.catalog, self.provider, self.db, None, self.ledger, scheduler_settings=sched or {}, **kw)
        o.telemetry = lambda: {}          # no OS readings unless a test gives them
        return o

    def rows(self, run_id):
        return {t["task_id"]: t for t in self.db.q("SELECT * FROM board_tasks WHERE run_id = ?", (run_id,))}

    def claims(self, run_id):
        return [dict(e) for e in self.db.q("SELECT task_id, worker_id FROM board_events WHERE run_id = ? AND"
                                           " type = 'task.claimed' ORDER BY id", (run_id,))]


def fresh_run(db, run_id="r1"):
    db.x("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES (?,?,?,?,?,?,?)",
         (run_id, "g", "mock", "m", "running", "2026-12-27T00:00:00+00:00", "{}"))
    return run_id


# ---------------------------------------------------------------------------------------------- functional
class FunctionalTest(Base):
    def test_idle_workers_get_independent_tasks_at_once(self):
        tr = Tracker(gate=3)
        o = self.orch(tr)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "one"}, {"id": "b", "role": "developer", "task": "two"},
                       {"id": "c", "role": "marketer", "task": "three"}))
        self.assertEqual(tr.peak, 3)                                   # all three ran together
        self.assertEqual({t["status"] for t in r["tasks"].values()}, {"done"})
        claims = self.claims(r["id"])
        self.assertEqual(sorted(c["task_id"] for c in claims), ["a", "b", "c"])

    def test_no_wave_barrier_a_ready_task_does_not_wait_for_unrelated_work(self):
        tr = Tracker(delays={"a": 0.05, "slow": 1.5, "b": 0.05})
        o = self.orch(tr)
        o.run(plan({"id": "a", "role": "researcher", "task": "fast"}, {"id": "slow", "role": "marketer", "task": "slow"},
                   {"id": "b", "role": "developer", "task": "after a", "deps": ["a"]}))
        self.assertGreaterEqual(tr.started["b"], tr.ended["a"])              # never before its dependency
        self.assertLess(tr.started["b"], tr.ended["slow"])                   # and not after the unrelated one

    def test_busy_worker_does_not_get_more_than_its_share(self):
        tr = Tracker(delays={k: 0.25 for k in "abcd"})
        o = self.orch(tr, sched={"workers_per_role": 1, "max_active_per_worker": 1})
        r = o.run(plan(*({"id": k, "role": "developer", "task": k} for k in "abcd")))
        self.assertEqual(tr.peak, 1)                                       # one developer worker, one task at a time
        self.assertEqual({c["worker_id"] for c in self.claims(r["id"])}, {"developer-1"})
        self.assertEqual({t["status"] for t in r["tasks"].values()}, {"done"})

    def test_work_is_spread_over_workers_by_load(self):
        tr = Tracker(gate=4)
        o = self.orch(tr, sched={"workers_per_role": 2, "max_active_per_worker": 2})
        r = o.run(plan(*({"id": k, "role": "developer", "task": k} for k in "abcd")))
        per = {}
        for c in self.claims(r["id"]):
            per[c["worker_id"]] = per.get(c["worker_id"], 0) + 1
        self.assertEqual(per, {"developer-1": 2, "developer-2": 2})          # balanced, not 3 + 1
        self.assertEqual(tr.peak, 4)

    def test_workers_only_take_their_roles(self):
        o = self.orch(Tracker())
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "b", "role": "developer", "task": "y"},
                       {"id": "c", "role": "critic", "task": "check", "deps": ["a", "b"]}))
        roles = {w["worker_id"]: w for w in o.board.workers(r["id"])}
        for c in self.claims(r["id"]):
            row = o.board.get(r["id"], c["task_id"])
            self.assertIn(row["role"], roles[c["worker_id"]]["roles"])

    def test_high_priority_goes_first_when_slots_are_short(self):
        tr = Tracker()
        o = self.orch(tr, parallel=1)
        o.run(plan({"id": "low", "role": "researcher", "task": "x", "priority": "low"},
                   {"id": "normal", "role": "researcher", "task": "y"},
                   {"id": "high", "role": "researcher", "task": "z", "priority": "high"}))
        self.assertEqual(tr.order, ["high", "normal", "low"])

    def test_work_that_unblocks_more_goes_first(self):
        tr = Tracker()
        o = self.orch(tr, parallel=1)
        o.run(plan({"id": "leaf", "role": "researcher", "task": "x"}, {"id": "root", "role": "researcher", "task": "y"},
                   {"id": "k1", "role": "developer", "task": "z", "deps": ["root"]},
                   {"id": "k2", "role": "developer", "task": "w", "deps": ["k1"]}))
        self.assertEqual(tr.order[0], "root")

    def test_a_task_whose_dependency_is_unfinished_is_never_claimed(self):
        rid = fresh_run(self.db)
        b = B.Board(self.db)
        b.add_worker(rid, "w1", ["developer"], 2)
        b.add_task(rid, "a", "work", "developer", state="pending")
        b.add_task(rid, "b", "work", "developer", deps=["a"], state="pending")   # forced pending: still refused
        self.assertFalse(b.claim(rid, "b", "w1", 60))
        self.assertTrue(b.claim(rid, "a", "w1", 60))
        self.assertFalse(b.claim(rid, "b", "w1", 60))          # a is in progress, not finished
        b.finish(rid, "a", "w1", "review")
        self.assertTrue(b.claim(rid, "b", "w1", 60))

    def test_a_worker_takes_new_work_when_it_finishes(self):
        tr = Tracker()
        o = self.orch(tr, sched={"max_concurrent": 1, "workers_per_role": 1})
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "b", "role": "researcher", "task": "y"}))
        self.assertEqual([c["worker_id"] for c in self.claims(r["id"])], ["researcher-1", "researcher-1"])
        w = o.board.worker(r["id"], "researcher-1")
        self.assertEqual((w["completed"], w["failed"]), (2, 0))
        avail = self.db.q("SELECT COUNT(*) FROM board_events WHERE run_id = ? AND type = 'worker.available'"
                          " AND worker_id = 'researcher-1'", (r["id"],))[0][0]
        self.assertGreaterEqual(avail, 3)                       # on joining, and after each task

    def test_approved_work_reaches_done_and_unreviewed_work_does_not(self):
        o = self.orch(Tracker())
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "b", "role": "marketer", "task": "y"},
                       {"id": "c", "role": "critic", "task": "check a", "deps": ["a"]}))
        rows = self.rows(r["id"])
        self.assertEqual((rows["a"]["state"], rows["a"]["decision"]), ("done", "approved"))
        self.assertEqual((rows["b"]["state"], rows["b"]["decision"]), ("review", "human_review"))   # no critic checks b
        self.assertEqual(rows["c"]["state"], "done")
        self.assertEqual(r["tasks"]["a"]["status"], "verified")
        self.assertEqual(r["tasks"]["b"]["status"], "done")
        review = self.db.q("SELECT * FROM board_reviews WHERE run_id = ? AND task_id = 'a'", (r["id"],))[0]
        self.assertEqual((review["decision"], review["critic_task"], review["verdict"]), ("approved", "c", "PASS"))
        self.assertNotEqual(review["critic_worker"], review["author_worker"])

    def test_a_rejection_creates_a_linked_correction_that_is_scheduled(self):
        seen = {"critic": 0}

        def answer(req):
            if is_critic(req):
                seen["critic"] += 1
                return "VERDICT: FIX\nFIX a: add the numbers" if seen["critic"] == 1 else "VERDICT: PASS\nfixed"
            return "revised a" if "REVISE" in req.messages[0]["content"] else "first a"
        o = self.orch(Tracker(answer=answer), revise=True)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"},
                       {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        rows = self.rows(r["id"])
        self.assertEqual((rows["a"]["state"], rows["a"]["superseded_by"], rows["a"]["decision"]),
                         ("rework", "a.fix1", "rejected"))         # the original is kept as it was
        fix = rows["a.fix1"]
        self.assertEqual((fix["kind"], fix["parent_id"], fix["plan_task"], fix["retry_count"]), ("correction", "a", "a", 1))
        self.assertIn("add the numbers", fix["reason"])
        self.assertEqual((fix["state"], fix["decision"]), ("done", "approved"))
        self.assertEqual(rows["c.review1"]["kind"], "re-review")
        self.assertEqual(r["tasks"]["a"]["status"], "verified")
        self.assertEqual(r["tasks"]["a"]["output"], "revised a")
        rev = self.db.q("SELECT original_output, revised_output, review_verdict FROM task_revisions WHERE run_id = ?",
                        (r["id"],))[0]
        self.assertEqual(tuple(rev), ("first a", "revised a", "PASS"))
        types = [e["type"] for e in o.board.events(r["id"])]
        for t in ("task.rejected", "task.rework_created", "task.approved"):
            self.assertIn(t, types)

    def test_rework_limit_hands_the_decision_to_a_person(self):
        def answer(req):
            if is_critic(req):
                return "VERDICT: FIX\nstill wrong"
            return "attempt"
        o = self.orch(Tracker(answer=answer), revise=True, sched={"max_rework": 2})
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"},
                       {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        rows = self.rows(r["id"])
        self.assertIn("a.fix1", rows)
        self.assertIn("a.fix2", rows)
        self.assertNotIn("a.fix3", rows)                                # bounded: no endless correction cycle
        self.assertEqual((rows["a.fix2"]["state"], rows["a.fix2"]["decision"]), ("review", "human_review"))
        self.assertEqual(rows["a.fix1"]["state"], "rework")
        self.assertEqual(r["tasks"]["a"]["status"], "done")             # never verified
        self.assertNotIn("done", {rows[k]["state"] for k in ("a", "a.fix1", "a.fix2")})

    def test_a_run_with_rejected_work_is_partial_not_ok(self):
        # Third cafe run (2.0.0b20): the critic said FIX and the run still ended "ok".
        def runs(verdicts, **kw):
            seen = {"n": 0}

            def answer(req):
                if is_critic(req):
                    v = verdicts[min(seen["n"], len(verdicts) - 1)]
                    seen["n"] += 1
                    return f"VERDICT: {v}\nnotes" if v else "looks fine, I think"
                return "work"
            o = self.orch(Tracker(answer=answer), **kw)
            return o.run(plan({"id": "a", "role": "researcher", "task": "x"},
                              {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        self.assertEqual(runs(["PASS"])["status"], "ok")
        self.assertEqual(runs(["FIX", "PASS"], revise=True)["status"], "ok")          # the correction settled it
        r = runs(["FIX", "FIX"], revise=True)
        self.assertEqual(r["status"], "partial")                                      # still rejected after the limit
        self.assertTrue(self.db.q("SELECT 1 FROM trace WHERE run_id = ? AND event = 'not_approved'", (r["id"],)))
        self.assertEqual(runs(["FIX"], revise=False)["status"], "partial")           # rejected, no correction
        self.assertEqual(runs(["FAIL"], revise=True)["status"], "partial")
        self.assertEqual(runs([None])["status"], "partial")                          # a review with no verdict

    def test_a_run_without_a_critic_can_still_be_ok(self):
        r = self.orch(Tracker()).run(plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertEqual(r["status"], "ok")

    def test_workers_keep_working_while_the_critic_reviews(self):
        tr = Tracker(delays={"a": 0.05, "c": 0.3, "other": 4.0})
        o = self.orch(tr)
        o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "other", "role": "marketer", "task": "long"},
                   {"id": "c", "role": "critic", "task": "check a", "deps": ["a"]}))
        self.assertLess(tr.started["c"], tr.ended["other"])            # the review overlapped other work

    def test_corrections_run_while_other_work_continues(self):
        seen = {"n": 0}

        def answer(req):
            if is_critic(req):
                seen["n"] += 1
                return "VERDICT: FIX\nFIX a: more" if seen["n"] == 1 else "VERDICT: PASS"
            return "x"
        tr = Tracker(delays={"other": 5.0}, answer=answer)
        o = self.orch(tr, revise=True)
        o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "other", "role": "marketer", "task": "long"},
                   {"id": "c", "role": "critic", "task": "check a", "deps": ["a"]}))
        self.assertGreater(tr.order.count("a"), 1)                       # a ran again (its correction)
        self.assertLess(tr.ended["c"], tr.ended["other"])                # ... and the re-review ended before 'other'

    def test_an_approval_wait_does_not_hold_up_other_tasks(self):
        gate = threading.Event()
        tr = Tracker(delays={"free": 0.05})

        def approver(t):
            gate.wait(5)
            return True
        o = self.orch(tr, approver=approver)
        result = {}
        th = threading.Thread(target=lambda: result.update(r=o.run(plan(
            {"id": "send", "role": "marketer", "task": "send the mail", "side_effect": True},
            {"id": "free", "role": "researcher", "task": "independent"}))))
        th.start()
        deadline = time.monotonic() + 5
        while "free" not in tr.ended and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertIn("free", tr.ended)                                 # finished while the approval was open
        self.assertNotIn("send", tr.started)
        gate.set()
        th.join(10)
        self.assertEqual(result["r"]["tasks"]["send"]["status"], "done")

    def test_retry_resets_the_board_for_reruns(self):
        broken = {"b": True}

        def answer(req):
            if task_of(req) == "b" and broken["b"]:
                raise ProviderError("down", "auth")
            return "ok"
        o = self.orch(Tracker(answer=answer))
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "b", "role": "developer", "task": "y"}))
        self.assertEqual(self.rows(r["id"])["b"]["state"], "failed")
        broken["b"] = False
        prev = recovery.retry_plan(self.db, r["id"])
        r2 = o.retry(r["id"], prev["token"])
        rows = self.rows(r["id"])
        self.assertEqual(r2["tasks"]["b"]["status"], "done")
        self.assertEqual(rows["b"]["state"], "review")
        self.assertGreaterEqual(rows["b"]["retry_count"], 1)


# ---------------------------------------------------------------------------------------------- concurrency
class ConcurrencyTest(Base):
    def test_many_workers_claiming_one_task_get_it_once(self):
        rid = fresh_run(self.db)
        b = B.Board(self.db)
        for k in range(12):
            b.add_worker(rid, f"w{k}", ["developer"], 1)
        b.add_task(rid, "t", "work", "developer", state="pending")
        go, wins = threading.Barrier(12), []

        def claim(k):
            go.wait()
            if b.claim(rid, "t", f"w{k}", 60):
                wins.append(k)
        ths = [threading.Thread(target=claim, args=(k,)) for k in range(12)]
        [t.start() for t in ths]
        [t.join() for t in ths]
        self.assertEqual(len(wins), 1)
        self.assertEqual(self.db.q("SELECT SUM(active) FROM board_workers WHERE run_id = ?", (rid,))[0][0], 1)

    def test_two_connections_cannot_both_claim(self):
        rid = fresh_run(self.db)
        b1 = B.Board(self.db)
        other = Database(self.path)
        try:
            b2 = B.Board(other)
            b1.add_worker(rid, "w1", ["developer"], 1)
            b1.add_worker(rid, "w2", ["developer"], 1)
            b1.add_task(rid, "t", "work", "developer", state="pending")
            go, out = threading.Barrier(2), []
            ths = [threading.Thread(target=lambda bb=bb, w=w: (go.wait(), out.append(bb.claim(rid, "t", w, 60))))
                   for bb, w in ((b1, "w1"), (b2, "w2"))]
            [t.start() for t in ths]
            [t.join() for t in ths]
            self.assertEqual(sorted(out), [False, True])
        finally:
            other.close()

    def test_simultaneous_availability_events_never_double_assign(self):
        tr = Tracker(delays={f"t{k}": 0.05 * (k % 3 + 1) for k in range(10)})
        o = self.orch(tr, parallel=6)
        stop = threading.Event()

        def noise():      # extra wake-ups arriving at the same time as the real ones
            while not stop.is_set():
                rid = o.active_run
                if rid:
                    o.board.notifier.publish({"run_id": rid, "type": "worker.available", "worker_id": None})
                time.sleep(0.001)
        ths = [threading.Thread(target=noise, daemon=True) for _ in range(4)]
        [t.start() for t in ths]
        try:
            r = o.run(plan(*({"id": f"t{k}", "role": "researcher" if k % 2 else "developer", "task": f"job {k}"}
                             for k in range(10))))
        finally:
            stop.set()
        claimed = [c["task_id"] for c in self.claims(r["id"])]
        self.assertEqual(sorted(claimed), sorted(f"t{k}" for k in range(10)))      # each exactly once
        self.assertEqual(sorted(tr.order), sorted(f"t{k}" for k in range(10)))     # each ran exactly once
        self.assertLessEqual(tr.peak, 6)

    def test_a_worker_crash_frees_its_slot_and_loses_nothing(self):
        def answer(req):
            if task_of(req) == "boom":
                raise RuntimeError("worker crashed")
            return "fine"
        o = self.orch(Tracker(answer=answer), sched={"workers_per_role": 1, "max_active_per_worker": 1})
        r = o.run(plan({"id": "boom", "role": "developer", "task": "x"},
                       {"id": "next", "role": "developer", "task": "y"}))
        self.assertEqual(r["tasks"]["boom"]["status"], "failed")
        self.assertIn("RuntimeError", r["tasks"]["boom"]["reason"])
        self.assertEqual(r["tasks"]["next"]["status"], "done")          # the same worker went on
        w = o.board.worker(r["id"], "developer-1")
        self.assertEqual((w["failed"], w["completed"]), (1, 1))
        rows = self.rows(r["id"])
        self.assertEqual(rows["boom"]["state"], "failed")
        self.assertIsNone(rows["boom"]["lease_until"])

    def test_a_hung_worker_is_timed_out_and_its_slot_reused(self):
        # The hung call waits on an event the test sets only after the run returned, so "the run did not
        # wait for it" is checked directly, not by wall-clock time (a slow Windows runner took 15 s once).
        release, hung_done = threading.Event(), threading.Event()

        def answer(req):
            if task_of(req) == "hang":
                release.wait(60)
                hung_done.set()
            return "fine"
        # 2 s, not 0.2 s: on a slow Windows runner the healthy "next" task once took longer than 0.2 s and
        # timed out too. The hung call waits on the event, so a longer limit changes only how long this takes.
        o = self.orch(Tracker(answer=answer), task_timeout=2, task_retries=0,
                      sched={"workers_per_role": 1, "max_active_per_worker": 1})
        o.task_timeout = 2
        self.addCleanup(release.set)
        r = o.run(plan({"id": "hang", "role": "developer", "task": "x"}, {"id": "next", "role": "developer", "task": "y"}))
        self.assertFalse(hung_done.is_set())                            # did not wait for the hung call
        release.set()
        self.assertEqual((r["tasks"]["hang"]["status"], r["tasks"]["hang"]["reason"]), ("failed", "timed out"))
        self.assertEqual(r["tasks"]["next"]["status"], "done")
        ev = self.db.q("SELECT COUNT(*) FROM board_events WHERE run_id = ? AND type = 'worker.failed'", (r["id"],))[0][0]
        self.assertEqual(ev, 1)

    def test_an_expired_lease_is_recovered(self):
        rid = fresh_run(self.db)
        clock = [1000.0]
        b = B.Board(self.db, clock=lambda: clock[0])
        b.add_worker(rid, "w1", ["developer"], 1)
        b.add_task(rid, "t", "work", "developer", state="pending")
        self.assertTrue(b.claim(rid, "t", "w1", 30))
        self.assertEqual(b.expired(rid), [])
        clock[0] += 31
        self.assertEqual([t["task_id"] for t in b.expired(rid)], ["t"])
        self.assertEqual(b.requeue(rid, "t", "lease expired", max_retries=1), "pending")
        row = b.get(rid, "t")
        self.assertEqual((row["state"], row["worker_id"], row["retry_count"]), ("pending", None, 1))
        self.assertEqual(b.worker(rid, "w1")["active"], 0)
        self.assertTrue(b.claim(rid, "t", "w1", 30))                    # someone can take it again
        clock[0] += 31
        self.assertEqual(b.requeue(rid, "t", "lease expired", max_retries=1), "failed")   # bounded

    def test_restart_recovery_releases_the_board(self):
        rid = fresh_run(self.db)
        self.db.x("UPDATE runs SET heartbeat_at = '2026-01-01T00:00:00+00:00', plan_json = ? WHERE id = ?",
                  ('{"goal": "g", "tasks": [{"id": "t", "role": "developer", "task": "x", "deps": []}]}', rid))
        b = B.Board(self.db)
        b.add_worker(rid, "w1", ["developer"], 1)
        b.add_task(rid, "t", "work", "developer", state="pending")
        b.claim(rid, "t", "w1", 3600)
        self.assertEqual(recovery.recover(self.db), [rid])
        row = b.get(rid, "t")
        self.assertEqual((row["state"], row["worker_id"]), ("failed", None))
        self.assertEqual(b.worker(rid, "w1")["state"], "unavailable")


# ---------------------------------------------------------------------------------------------- transitions
class TransitionTest(Base):
    def setUp(self):
        super().setUp()
        self.rid = fresh_run(self.db)
        self.b = B.Board(self.db)
        self.b.add_worker(self.rid, "w1", ["developer"], 2)
        self.b.add_worker(self.rid, "w2", ["developer", "critic"], 2)
        self.b.add_task(self.rid, "t", "work", "developer", state="pending")

    def test_transitions_are_validated_and_idempotent(self):
        b, rid = self.b, self.rid
        with self.assertRaises(B.BoardError):
            b.move(rid, "t", "done")                                     # pending -> done is never allowed
        self.assertTrue(b.claim(rid, "t", "w1", 60))
        self.assertFalse(b.claim(rid, "t", "w2", 60))
        self.assertTrue(b.finish(rid, "t", "w1", "review"))
        self.assertFalse(b.finish(rid, "t", "w1", "review"))            # a repeated event changes nothing
        self.assertEqual(b.worker(rid, "w1")["completed"], 1)
        with self.assertRaises(B.BoardError):
            b.move(rid, "t", "done")                                     # work is Done only when approved
        self.assertTrue(b.move(rid, "t", "done", decision="approved"))
        self.assertFalse(b.move(rid, "t", "done", decision="approved"))
        with self.assertRaises(B.BoardError):
            b.move(rid, "t", "pending")                                  # Done is final

    def test_a_worker_cannot_change_another_workers_task(self):
        b, rid = self.b, self.rid
        b.claim(rid, "t", "w1", 60)
        with self.assertRaises(B.BoardError):
            b.finish(rid, "t", "w2", "review")
        with self.assertRaises(B.BoardError):
            b.move(rid, "t", "failed", owner="w2")
        self.assertEqual(b.get(rid, "t")["state"], "in_progress")

    def test_a_critic_cannot_review_its_own_work(self):
        b, rid = self.b, self.rid
        b.claim(rid, "t", "w2", 60)                                      # w2 does the work...
        b.finish(rid, "t", "w2", "review")
        b.add_task(rid, "c", "review", "critic", deps=["t"], state="pending")
        self.assertFalse(b.claim(rid, "c", "w2", 60))                    # ...so w2 can't review it
        self.assertEqual(b.get(rid, "c")["state"], "pending")

    def test_a_worker_never_gets_a_role_it_does_not_list(self):
        b, rid = self.b, self.rid
        b.add_task(rid, "r", "work", "researcher", state="pending")
        self.assertFalse(b.claim(rid, "r", "w1", 60))

    def test_unknown_states_events_and_fields_are_refused(self):
        b, rid = self.b, self.rid
        for bad in (lambda: b.move(rid, "t", "archived"), lambda: b.emit(rid, "task.exploded"),
                    lambda: b.move(rid, "t", "blocked", role="admin"), lambda: b.add_task(rid, "x", "magic", "developer"),
                    lambda: b.record_review(rid, "t", "c", "maybe")):
            with self.assertRaises(B.BoardError):
                bad()

    def test_secrets_in_reasons_are_redacted(self):
        b, rid = self.b, self.rid
        b.move(rid, "t", "blocked", reason="failed with key sk-ant-api03-" + "x" * 40)
        self.assertNotIn("x" * 40, b.get(rid, "t")["reason"])

    def test_notifications_go_only_to_whom_they_concern(self):
        n = B.Notifier()
        dev = n.subscribe("r1", roles=["developer"], worker="w1")
        res = n.subscribe("r1", roles=["researcher"], worker="w9")
        everything = n.subscribe("r1")
        other_run = n.subscribe("r2")
        n.publish({"run_id": "r1", "type": "task.available", "role": "developer", "task_id": "t"})
        n.publish({"run_id": "r1", "type": "task.claimed", "worker_id": "w1", "task_id": "t"})
        n.publish({"run_id": "r1", "type": "task.claimed", "worker_id": "w7", "task_id": "u"})
        self.assertEqual(dev["queue"].qsize(), 2)
        self.assertEqual(res["queue"].qsize(), 0)
        self.assertEqual(everything["queue"].qsize(), 3)
        self.assertEqual(other_run["queue"].qsize(), 0)


# ---------------------------------------------------------------------------------------------- resources
class ResourceTest(Base):
    def six(self, role="researcher"):
        return plan(*({"id": f"t{k}", "role": role, "task": f"job {k}"} for k in range(6)))

    def test_max_concurrent_is_enforced(self):
        # gate=2: each call waits (at most 3 s) until two are in at once. Without it a slow Windows runner
        # started each task after the one before had ended (peak 1, in PR 150's release zip run, 29 Dec).
        # A third would still raise the peak past 2, so the limit is still what this checks.
        tr = Tracker(delays={f"t{k}": 0.15 for k in range(6)}, gate=2)
        self.orch(tr, sched={"max_concurrent": 2}).run(self.six())
        self.assertEqual(tr.peak, 2)

    def test_class_limits_hold_while_other_work_runs(self):
        # gate=3: each call waits (at most 3 s) until three are in at once, which with one developer allowed
        # means two researchers alongside it. Without it a slow Windows runner started each researcher after
        # the one before had ended (peak 1, on main and PR runs, 28 Dec).
        tr = Tracker(delays={f"d{k}": 0.2 for k in range(3)} | {f"r{k}": 0.2 for k in range(3)}, gate=3)
        o = self.orch(tr, sched={"class_limits": {"development": 1}})
        o.run(plan(*([{"id": f"d{k}", "role": "developer", "task": f"build {k}"} for k in range(3)]
                     + [{"id": f"r{k}", "role": "researcher", "task": f"look {k}"} for k in range(3)])))
        self.assertEqual(tr.by_role_peak["developer"], 1)
        self.assertGreaterEqual(tr.by_role_peak["researcher"], 2)

    def test_local_inference_runs_one_at_a_time_by_default(self):
        tr = Tracker(delays={f"t{k}": 0.15 for k in range(6)})
        o = self.orch(tr)
        o.provider.base = "http://127.0.0.1:11434"                       # a model on this machine
        o.run(self.six())
        self.assertEqual(tr.peak, 1)

    def test_cloud_inference_is_not_limited_by_the_local_limit(self):
        tr = Tracker(gate=4)
        self.orch(tr).run(self.six())
        self.assertEqual(tr.peak, 4)                                     # the default parallel

    def test_memory_pressure_slows_to_one_task(self):
        tr = Tracker(delays={f"t{k}": 0.1 for k in range(6)})
        o = self.orch(tr, sched={"min_free_memory_mb": 500})
        o.telemetry = lambda: {"mem_available_mb": 120, "load_per_cpu": 0.2}
        r = o.run(self.six())
        self.assertEqual(tr.peak, 1)
        self.assertEqual({t["status"] for t in r["tasks"].values()}, {"done"})     # slower, not stuck

    def test_no_telemetry_means_configured_limits_only(self):
        g = S.Governor(S.settings({"scheduler": {"min_free_memory_mb": 500, "max_load_per_cpu": 1}}), 4,
                       probe=lambda: {"mem_available_mb": None, "load_per_cpu": None})
        row = {"resource_class": "light", "local_ai": False}
        self.assertIsNone(g.allows(row, [row, row]))
        self.assertIsNotNone(g.allows(row, [row] * 4))


# ---------------------------------------------------------------------------------------------- scoring
class ScoringTest(unittest.TestCase):
    def setUp(self):
        self.s = S.settings({})

    def test_the_examples_from_the_brief(self):
        a = {"id": "A", "roles": ["developer"], "max_active": 4}
        b = {"id": "B", "roles": ["developer"], "max_active": 4}
        c = {"id": "C", "roles": ["researcher"], "max_active": 4}
        load = {w["id"]: S.load(self.s, w, [1.0] * n) for w, n in ((a, 3), (b, 1), (c, 0))}

        def best(role):
            cands = [(w, load[w["id"]], n) for w, n in ((a, 3), (b, 1), (c, 0)) if role in w["roles"]]
            return S.choose(self.s, {"role": role}, cands)["id"]
        self.assertEqual(best("developer"), "B")          # API development, bug investigation: not A
        self.assertEqual(best("researcher"), "C")         # research documentation

    def test_one_complex_task_weighs_more_than_one_simple_one(self):
        cat = Catalog().roles()
        dev = S.complexity(self.s, {"task": "Build the whole ordering backend with payments " * 10}, cat["developer"])
        doc = S.complexity(self.s, {"task": "Fix a typo"}, {"size": "small"})
        self.assertGreater(dev, doc * 1.8)
        w = {"id": "w", "roles": ["developer"], "max_active": 4}
        self.assertGreater(S.load(self.s, w, [dev]), S.load(self.s, w, [doc]))   # not counted as "one task" each

    def test_history_and_weights_are_configurable(self):
        w = {"id": "w", "roles": ["developer"], "max_active": 2}
        flaky = S.load(self.s, w, [], history={"completed": 1, "failed": 5, "busy_seconds": 60}, role_avg=10)
        steady = S.load(self.s, w, [], history={"completed": 6, "failed": 0, "busy_seconds": 60}, role_avg=10)
        self.assertGreater(flaky, steady)
        s2 = S.settings({"scheduler": {"weights": {"failure": 0, "slow": 0}}})
        self.assertEqual(S.load(s2, w, [], history={"completed": 1, "failed": 5, "busy_seconds": 600}, role_avg=10), 0)

    def test_capability_match_prefers_a_main_role(self):
        main = {"id": "m", "roles": ["developer"], "max_active": 2}
        side = {"id": "s", "roles": ["designer", "developer"], "max_active": 2}
        self.assertEqual(S.choose(self.s, {"role": "developer"}, [(side, 0, 0), (main, 0, 0)])["id"], "m")
        self.assertEqual(S.match(side, "researcher"), 0)

    def test_priority_words_numbers_and_deadlines(self):
        self.assertGreater(S.priority(self.s, {"priority": "high"}, 0), S.priority(self.s, {}, 0))
        self.assertGreater(S.priority(self.s, {"priority": 7}, 0), S.priority(self.s, {"priority": "high"}, 0))
        soon = {"deadline": "2026-12-27T10:30:00Z"}
        import datetime as dt
        at = dt.datetime(2026, 12, 27, 10, 0, tzinfo=dt.timezone.utc)
        self.assertGreater(S.priority(self.s, soon, 0, now=at), S.priority(self.s, {}, 0, now=at))
        self.assertEqual(S.deadline_urgency({"deadline": "not a date"}), 0)

    def test_default_workers_cover_the_old_parallelism(self):
        ws = S.build_workers(self.s, ["developer"], 4)
        self.assertEqual(sum(w["max_active"] for w in ws), 4)
        ws = S.build_workers(S.settings({"scheduler": {"workers": [{"id": "pair", "roles": ["developer", "designer"],
                                                                        "max_active": 3}]}}), ["developer", "critic"], 4)
        self.assertEqual([w["id"] for w in ws][:1], ["pair"])
        self.assertNotIn("developer-1", [w["id"] for w in ws])
        self.assertIn("critic-1", [w["id"] for w in ws])

    def test_config_is_validated(self):
        from bubs_core import BubsError, config
        self.assertEqual(config.validate({"scheduler": {"max_rework": 2}})["scheduler"], {"max_rework": 2})
        for bad in ({"max_rework": 99}, {"weights": {"magic": 1}}, {"workers": [{"id": "x"}]}, {"nope": 1},
                    {"max_concurrent": 1.5}, {"class_limits": {"light": -1}}, "fast"):
            with self.assertRaises(BubsError, msg=bad):
                config.validate({"scheduler": bad})

    def test_local_detection(self):
        class P:
            name, base = "openai-compatible", "http://localhost:1234/v1"
        self.assertTrue(S.is_local(P()))
        P.base = "https://api.example.com/v1"
        self.assertFalse(S.is_local(P()))
        P.name = "ollama"
        self.assertTrue(S.is_local(P()))


# ---------------------------------------------------------------------------------------------- retry backoff
class BackoffTest(Base):
    def test_a_task_retry_waits_and_a_cancel_ends_the_wait(self):
        times = []

        def answer(req):
            times.append(time.monotonic())
            raise ProviderError("busy", "rate_limit")
        o = self.orch(answer, task_retries=1, sched={"retry_backoff_seconds": 0.3})
        o.provider.retries = 0
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertEqual(len(times), 2)
        self.assertGreaterEqual(times[1] - times[0], 0.28)
        self.assertEqual(r["tasks"]["a"]["status"], "failed")

        o2 = self.orch(None, task_retries=1, sched={"retry_backoff_seconds": 20})
        o2.provider.retries = 0

        def answer2(req):
            threading.Timer(0.2, o2.cancel).start()
            raise ProviderError("busy", "rate_limit")
        o2.provider.responder = answer2
        t0 = time.monotonic()
        r2 = o2.run(plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual(r2["tasks"]["a"]["status"], "cancelled")


# ---------------------------------------------------------------------------------------------- web API
try:
    from fastapi.testclient import TestClient
    from bubs_app.server import create_app
    HAVE_WEB = True
except Exception:  # noqa: BLE001 - the web app is optional
    HAVE_WEB = False


@unittest.skipUnless(HAVE_WEB, "FastAPI is not installed")
class BoardApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-board-api-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp
        from bubs_core.app import Bubs
        self.b = Bubs(cfg={"provider": "mock", "workspace": self.tmp}, db_path=os.path.join(self.tmp, "b.db"))
        self.c = TestClient(create_app(self.b, token="t0k", person="p-t0k"))

    def tearDown(self):
        self.b.db.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_board_is_served_read_only_and_needs_the_token(self):
        r = self.b.orch.run(plan({"id": "a", "role": "researcher", "task": "x"},
                                 {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        self.assertEqual(self.c.get(f"/api/runs/{r['id']}/board").status_code, 401)
        h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}
        got = self.c.get(f"/api/runs/{r['id']}/board", headers=h).json()
        self.assertEqual(got["counts"]["done"], 2)
        self.assertEqual({t["task_id"] for t in got["tasks"]}, {"a", "c"})
        self.assertTrue(any(e["type"] == "task.approved" for e in got["events"]))
        self.assertEqual(self.c.post(f"/api/runs/{r['id']}/board", headers=h, json={}).status_code, 405)
        run = self.c.get(f"/api/runs/{r['id']}", headers=h).json()
        self.assertEqual(run["board"]["counts"]["total"], 2)
        overview = self.c.get("/api/board", headers=h).json()
        self.assertEqual(overview["counts"]["done"], 2)
        self.assertEqual(self.c.get("/api/runs/nope/board", headers=h).status_code, 404)


if __name__ == "__main__":
    unittest.main()
