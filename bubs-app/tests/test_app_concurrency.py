"""2.0.0a4: one run at a time, reserved atomically; cancel scoped to its own run; cancel while a tool is
already running lets that call finish but starts nothing after it."""
import os
import shutil
import tempfile
import threading
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError
from bubs_core.providers import Result, Usage
from test_app_races import HAVE_WEB, Base, plan

if HAVE_WEB:
    from fastapi.testclient import TestClient

ONE = plan({"id": "a", "role": "researcher", "task": "x"})


class OrchestratorConcurrencyTest(Base):
    def slow(self, inflight, release):
        def responder(req):
            inflight.set()
            release.wait(5)
            return "done"
        return responder

    def test_second_run_on_the_same_orchestrator_is_refused(self):
        inflight, release = threading.Event(), threading.Event()
        o = self.orch(self.slow(inflight, release))
        th, out = self.run_bg(o, ONE)
        self.assertTrue(inflight.wait(5))
        with self.assertRaises(BubsError):
            o.run(ONE)
        release.set()
        th.join(5)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(len(self.db.q("SELECT id FROM runs")), 1)
        self.assertEqual(o.run(ONE)["status"], "ok")      # the slot is free again afterwards

    def test_cancel_for_another_run_id_does_not_touch_the_active_run(self):
        inflight, release = threading.Event(), threading.Event()
        o = self.orch(self.slow(inflight, release))
        out = {}
        th = threading.Thread(target=lambda: out.update(o.run(ONE, run_id="mine")))
        th.start()
        self.assertTrue(inflight.wait(5))
        o.cancel("someone-else")
        self.assertFalse(o.cancelled.is_set())
        release.set()
        th.join(5)
        self.assertEqual(out["status"], "ok")
        # The stray cancel was parked for "someone-else" only; a different run is not affected by it...
        self.assertEqual(o.run(ONE, run_id="next")["status"], "ok")

    def test_cancel_before_start_is_applied_to_that_run_only(self):
        o = self.orch(lambda req: "done")
        o.cancel("r1")
        r = o.run(ONE, run_id="r1")
        self.assertEqual(r["status"], "cancelled")
        self.assertEqual(self.provider.calls, [])
        self.assertEqual(o.run(ONE, run_id="r2")["status"], "ok")   # a new run starts clean

    def test_new_run_does_not_reset_a_running_runs_cancel(self):
        inflight, release = threading.Event(), threading.Event()
        o = self.orch(self.slow(inflight, release))
        out = {}
        th = threading.Thread(target=lambda: out.update(o.run(ONE, run_id="first")))
        th.start()
        self.assertTrue(inflight.wait(5))
        o.cancel("first")
        with self.assertRaises(BubsError):                 # used to call cancelled.clear()
            o.run(ONE, run_id="second")
        self.assertTrue(o.cancelled.is_set())
        th.join(5)
        release.set()
        self.assertEqual(out["status"], "cancelled")

    def test_cancel_while_a_tool_is_running(self):
        started, finish = threading.Event(), threading.Event()

        def long_tool():
            started.set()
            finish.wait(5)
            self.ran.append("finished")
            return "ok"
        self.reg.tools["touch"].fn = long_tool

        def responder(req):
            if any(m["role"] == "tool" for m in req.messages):
                return Result("", Usage(), tool_calls=[{"id": "2", "name": "touch", "arguments": {}}])
            return Result("", Usage(), tool_calls=[{"id": "1", "name": "touch", "arguments": {}}])
        o = self.orch(responder, task_retries=0)
        th, out = self.run_bg(o, ONE)
        self.assertTrue(started.wait(5))
        o.cancel()
        finish.set()                     # the call already under way completes (it is not rolled back)...
        th.join(5)
        time.sleep(0.3)
        self.assertEqual(self.ran, ["finished"])          # ...but no second tool call starts after it
        self.assertEqual(out["tasks"]["a"]["status"], "cancelled")


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class RunApiConcurrencyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-conc-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp
        from bubs_app.server import create_app
        self.app = create_app(token="t", person="p-t")
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t", "x-bubs-person": "p-t"}

    def tearDown(self):
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wait_done(self, rid):
        for _ in range(200):
            r = self.c.get(f"/api/runs/{rid}", headers=self.h).json()
            if r.get("status") not in ("running", "starting"):
                return r
            time.sleep(0.02)
        return r

    def test_two_simultaneous_starts_exactly_one_wins(self):
        real = self.b.orch.plan
        gate = threading.Barrier(2)

        def slow_plan(*a, **kw):                   # widens the old check-then-set window
            time.sleep(0.3)
            return real(*a, **kw)
        self.b.orch.plan = slow_plan
        codes = []

        def post():
            gate.wait()
            codes.append(self.c.post("/api/runs", headers=self.h, json={"goal": "check this", "team": "core"}
                                     ).status_code)
        ts = [threading.Thread(target=post) for _ in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        self.assertEqual(sorted(codes), [200, 409])
        time.sleep(0.5)
        self.wait_done(self.c.get("/api/status", headers=self.h).json().get("running") or "x")
        self.assertLessEqual(len(self.b.db.q("SELECT id FROM runs")), 1)

    def test_planning_failure_releases_the_slot(self):
        r = self.c.post("/api/runs", headers=self.h, json={"plan": {"goal": "g", "tasks": [
            {"id": "a", "role": "no-such-role", "task": "x"}]}})
        self.assertEqual(r.status_code, 400)
        self.assertIsNone(self.c.get("/api/status", headers=self.h).json()["running"])
        rid = self.c.post("/api/runs", headers=self.h, json={"plan": ONE}).json()["id"]
        self.assertEqual(self.wait_done(rid)["status"], "ok")

    def test_cancel_is_scoped_to_the_active_run(self):
        real = self.b.orch.run
        hold = threading.Event()

        def held(*a, **kw):
            hold.wait(5)
            return real(*a, **kw)
        self.b.orch.run = held
        rid = self.c.post("/api/runs", headers=self.h, json={"plan": ONE}).json()["id"]
        self.assertEqual(self.c.post("/api/runs/other/cancel", headers=self.h).status_code, 409)
        r = self.c.post(f"/api/runs/{rid}/cancel", headers=self.h)        # before the run has started
        self.assertEqual(r.status_code, 200)
        self.assertIn("may still finish", r.json()["note"])
        hold.set()
        self.assertEqual(self.wait_done(rid)["status"], "cancelled")
        self.b.orch.run = real
        rid2 = self.c.post("/api/runs", headers=self.h, json={"plan": ONE}).json()["id"]
        self.assertEqual(self.wait_done(rid2)["status"], "ok")             # the next run starts clean


if __name__ == "__main__":
    unittest.main()
