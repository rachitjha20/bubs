"""App 2.0.0b63: scheduled jobs. Bubs starts a request on its own at set times, inside the job's cost limit.

The rule that matters most: a time that passed while Bubs was closed never starts a run when Bubs opens,
unless the person chose "run it once when Bubs opens", and then only once, and not in Bubs' first minutes."""
import datetime as dt
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

import app_helpers  # noqa: F401

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except ImportError:
    HAVE_WEB = False

from bubs_core import BubsError, jobs as J
from bubs_core.db import Database

UTC = dt.timezone.utc


def at(h, m=0, day=4):
    return dt.datetime(2027, 1, day, h, m, tzinfo=UTC)      # 4 Jan 2027 is a Monday


class ScheduleTest(unittest.TestCase):
    def test_checks_say_what_is_wrong(self):
        for bad, words in [({"kind": "daily", "at": "8am"}, "08:00"), ({"kind": "weekly", "days": [7], "at": "08:00"}, "0 (Monday)"),
                           ({"kind": "hourly", "every": 0}, "1 to 24"), ({"kind": "once", "on": "soon", "at": "09:00"}, "date"),
                           ({"kind": "cron"}, "one of"), ("daily", "one of"), ({"kind": "weekly", "days": [True], "at": "08:00"}, "0 (Monday)")]:
            with self.assertRaises(BubsError) as e:
                J.check_schedule(bad)
            self.assertIn(words, str(e.exception))
        self.assertEqual(J.check_schedule({"kind": "weekly", "days": [3, 0, 3], "at": "07:30", "x": 1}),
                         {"kind": "weekly", "days": [0, 3], "at": "07:30"})

    def test_next_times(self):
        n = lambda s, t, **k: J.next_time(J.check_schedule(s), t, tz=UTC, **k)
        self.assertEqual(n({"kind": "daily", "at": "08:00"}, at(7)), at(8))
        self.assertEqual(n({"kind": "daily", "at": "08:00"}, at(8)), at(8, day=5))      # strictly after
        self.assertEqual(n({"kind": "weekly", "days": [2], "at": "09:15"}, at(10)), at(9, 15, day=6))
        self.assertEqual(n({"kind": "weekly", "days": [0], "at": "09:00"}, at(10)), at(9, day=11))
        self.assertEqual(n({"kind": "hourly", "every": 4}, at(13, 5), anchor=at(9)), at(17))
        self.assertEqual(n({"kind": "hourly", "every": 4}, at(8), anchor=at(9)), at(9))
        self.assertEqual(n({"kind": "once", "on": "2027-01-04", "at": "12:00"}, at(11)), at(12))
        self.assertIsNone(n({"kind": "once", "on": "2027-01-04", "at": "12:00"}, at(13)))

    def test_words(self):
        self.assertEqual(J.describe({"kind": "weekly", "days": [0, 1, 2, 3, 4], "at": "08:00"}), "Weekdays at 08:00")
        self.assertEqual(J.describe({"kind": "weekly", "days": [0, 4], "at": "08:00"}), "Every Monday, Friday at 08:00")
        self.assertEqual(J.describe({"kind": "hourly", "every": 1}), "Every hour")


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class SchedulerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-jobs-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.clock = Clock(at(7, 50))
        self.jobs = J.Jobs(self.db, clock=self.clock)
        self.started, self.busy, self.paused, self.fail, self.costs = [], False, False, None, {}

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, job, due):
        if self.fail:
            raise BubsError(self.fail)
        rid = f"r{len(self.started):011d}"
        self.started.append((job["id"], due))
        self.db.x("INSERT INTO runs(id, goal, status, started_at, plan_json) VALUES (?,?,?,?,?)", (rid, job["goal"], "done", "x", "{}"))
        return rid

    def sched(self, opened=None):
        return J.Scheduler(self.jobs, self.start, lambda: self.busy, lambda ids: sum(self.costs.get(i, 0) for i in ids),
                           lambda: self.paused, opened_at=opened or self.clock.t)

    def daily(self, **kw):
        # The job's clock time is local; next_at is whatever that is in UTC. Tests move the clock to next_at.
        return self.jobs.create({"goal": "Write the morning sales report", "schedule": {"kind": "daily", "at": "08:00"},
                                 "cost_limit": 0.5, **kw})

    def due_of(self, j):
        return J._parse(self.jobs.get(j["id"])["next_at"])

    def test_needs_a_cost_limit_and_sane_months(self):
        with self.assertRaises(BubsError) as e:
            self.jobs.create({"goal": "x", "schedule": {"kind": "daily", "at": "08:00"}})
        self.assertIn("cost limit", str(e.exception))
        for bad in (0, -1, 51, "1", True):
            with self.assertRaises(BubsError):
                self.daily(cost_limit=bad)
        with self.assertRaises(BubsError) as e:
            self.daily(month_limit=0.2)
        self.assertIn("never run", str(e.exception))
        with self.assertRaises(BubsError) as e:
            self.jobs.create({"goal": "x", "schedule": {"kind": "once", "on": "2026-01-01", "at": "08:00"}, "cost_limit": 1})
        self.assertIn("passed", str(e.exception))
        with self.assertRaises(BubsError):
            self.daily(project="aaaaaaaaaaaa")
        with self.assertRaises(BubsError):
            self.daily(surprise=True)

    def test_due_job_starts_once_and_moves_on(self):
        j = self.daily()
        s = self.sched(opened=self.clock.t)
        due = self.due_of(j)
        self.clock.t = due + dt.timedelta(seconds=5)
        self.assertEqual(s.tick(), [(j["id"], "started")])
        self.assertEqual(s.tick(), [])                           # not twice for the same time
        self.assertEqual(self.started, [(j["id"], due)])
        self.assertEqual(self.due_of(j), due + dt.timedelta(days=1))
        self.assertEqual(self.jobs.history(j["id"])[0]["run_status"], "done")

    def test_time_that_passed_while_closed_is_missed_not_run(self):
        """Opening Bubs never starts a job because of the time that went by."""
        j = self.daily()
        due = self.due_of(j)
        self.clock.t = due + dt.timedelta(days=2, hours=3)       # Bubs was closed for two days
        s = self.sched(opened=self.clock.t)
        for k in range(10):
            self.clock.t += dt.timedelta(seconds=J.TICK)
            s.tick()
        self.assertEqual(self.started, [])
        h = self.jobs.history(j["id"])
        self.assertEqual([x["outcome"] for x in h], ["missed"])   # one note, not one per missed day
        self.assertIn("wasn't open", h[0]["detail"])
        self.assertGreater(self.due_of(j), self.clock.t)

    def test_run_once_when_bubs_opens_waits_and_runs_one(self):
        j = self.daily(if_missed="once")
        due = self.due_of(j)
        self.clock.t = due + dt.timedelta(days=3)
        opened = self.clock.t
        s = self.sched(opened=opened)
        self.assertEqual(s.upcoming()[0]["name"], j["name"])
        self.clock.t = opened + dt.timedelta(seconds=J.STARTUP_WAIT - 1)
        self.assertEqual(s.tick(), [])                           # not in Bubs' first minutes
        self.clock.t = opened + dt.timedelta(seconds=J.STARTUP_WAIT)
        self.assertEqual(s.tick(), [(j["id"], "started")])
        self.clock.t += dt.timedelta(minutes=5)
        self.assertEqual(s.tick(), [])
        self.assertEqual(len(self.started), 1)                  # one run for three missed days
        self.assertEqual(s.upcoming(), [])

    def test_busy_waits_then_skips(self):
        j = self.daily()
        s = self.sched()
        due = self.due_of(j)
        self.busy = True
        self.clock.t = due + dt.timedelta(minutes=10)
        self.assertEqual(s.tick(), [])
        self.busy = False
        self.assertEqual(s.tick(), [(j["id"], "started")])      # started late, once the other run ended
        self.busy = True
        self.clock.t = self.due_of(j) + dt.timedelta(seconds=J.BUSY_WAIT + 1)
        self.assertEqual(s.tick(), [(j["id"], "skipped")])
        self.assertIn("another run", self.jobs.history(j["id"])[0]["detail"])

    def test_pause_all_skips(self):
        j = self.daily()
        s = self.sched()
        self.paused = True
        self.clock.t = self.due_of(j)
        self.assertEqual(s.tick(), [(j["id"], "skipped")])
        self.assertEqual(self.started, [])

    def test_month_limit(self):
        j = self.daily(cost_limit=1, month_limit=2.5)
        s = self.sched()
        for day in range(3):
            self.clock.t = self.due_of(j)
            s.tick()
            if self.started and len(self.costs) < len(self.started):
                self.costs[f"r{len(self.started) - 1:011d}"] = 0.9
        self.assertEqual(len(self.started), 2)                  # 1.80 spent + up to 1.00 > 2.50
        self.assertIn("this month's limit", self.jobs.history(j["id"])[0]["detail"])

    def test_pauses_itself_after_failures_in_a_row(self):
        j = self.daily()
        s = self.sched()
        self.fail = "run_cost_limit is set but there's no price for mystery-model"
        for k in range(J.FAIL_PAUSE):
            self.clock.t = self.due_of(j)
            s.tick()
        got = self.jobs.get(j["id"])
        self.assertFalse(got["enabled"])
        self.assertIn("paused it", got["paused_reason"])
        self.assertIn("no price", self.jobs.history(j["id"])[0]["detail"])
        self.jobs.update(j["id"], {"enabled": True})             # turning it back on clears the reason
        self.assertIsNone(self.jobs.get(j["id"])["paused_reason"])

    def test_failed_runs_count_too(self):
        j = self.daily()
        s = self.sched()
        for k in range(J.FAIL_PAUSE):
            self.clock.t = self.due_of(j)
            s.tick()
            self.db.x("UPDATE runs SET status = 'failed'")
        self.clock.t += dt.timedelta(seconds=J.TICK)
        self.assertEqual(s.tick(), [(j["id"], "paused")])

    def test_once_job_ends(self):
        t = self.clock.t + dt.timedelta(hours=2)
        lt = t.astimezone()
        j = self.jobs.create({"goal": "Check the launch page", "cost_limit": 0.2,
                              "schedule": {"kind": "once", "on": lt.date().isoformat(), "at": lt.strftime("%H:%M")}})
        s = self.sched()
        self.clock.t = self.due_of(j)
        self.assertEqual(s.tick(), [(j["id"], "started")])
        self.assertIsNone(self.jobs.get(j["id"])["next_at"])

    def test_run_now(self):
        j = self.daily()
        s = self.sched()
        rid = s.run_now(j["id"])
        self.assertTrue(rid)
        self.busy = True
        with self.assertRaises(BubsError):
            s.run_now(j["id"])


class JobLimitTest(unittest.TestCase):
    def test_job_limit_is_the_lower_one_while_set(self):
        from bubs_core.orchestrator import Orchestrator
        o = Orchestrator.__new__(Orchestrator)
        o.job_cost_limit = 0.0
        o.run_cost_limit = 2
        self.assertEqual(o.run_cost_limit, 2)
        o.job_cost_limit = 0.5
        self.assertEqual(o.run_cost_limit, 0.5)
        o.run_cost_limit = 0
        self.assertEqual(o.run_cost_limit, 0.5)
        o.run_cost_limit = 0.3
        self.assertEqual(o.run_cost_limit, 0.3)
        o.job_cost_limit = 0.0
        self.assertEqual(o.run_cost_limit, 0.3)


@unittest.skipUnless(HAVE_WEB, "fastapi not installed")
class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-jobs-web-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp})
        self.env.start()
        from bubs_app import server
        self.app = server.create_app(token="t0k-" + "x" * 30, person="p3r-" + "y" * 30)
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.tok = {"x-bubs-token": self.app.state.token}
        self.both = {**self.tok, "x-bubs-person": self.app.state.person}

    def tearDown(self):
        deadline = time.time() + 20
        while self.app.state.run_state["running"] and time.time() < deadline:
            time.sleep(0.05)
        self.b.close()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    JOB = {"name": "Morning report", "goal": "Summarise yesterday's notes in three bullet points",
           "schedule": {"kind": "daily", "at": "08:00"}, "cost_limit": 0.25}

    def test_only_the_person_makes_jobs(self):
        self.assertEqual(self.c.post("/api/jobs", headers=self.tok, json=self.JOB).status_code, 403)
        r = self.c.post("/api/jobs", headers=self.both, json=self.JOB)
        self.assertEqual(r.status_code, 200, r.text)
        jid = r.json()["id"]
        self.assertEqual(r.json()["when"], "Every day at 08:00")
        self.assertEqual(self.c.post(f"/api/jobs/{jid}/run", headers=self.tok).status_code, 403)
        self.assertEqual(self.c.put(f"/api/jobs/{jid}", headers=self.tok, json={"enabled": False}).status_code, 403)
        self.assertEqual(self.c.put("/api/jobs-paused", headers=self.tok, json={"paused": True}).status_code, 403)
        listed = self.c.get("/api/jobs", headers=self.tok).json()        # reading is fine with the token
        self.assertEqual([j["id"] for j in listed["jobs"]], [jid])
        self.assertTrue(listed["local_only"])                             # the offline demo model: nothing billed
        self.assertEqual(self.c.post("/api/jobs", headers=self.both, json={**self.JOB, "cost_limit": 0}).status_code, 400)
        self.assertEqual(self.c.delete(f"/api/jobs/{jid}", headers=self.both).status_code, 200)
        self.assertEqual(self.c.get(f"/api/jobs/{jid}", headers=self.tok).status_code, 404)

    def wait(self, rid):
        deadline = time.time() + 30
        while time.time() < deadline:
            r = self.c.get(f"/api/runs/{rid}", headers=self.tok).json()
            if r.get("status") not in ("running", "starting") and not self.app.state.run_state["running"]:
                return r
            time.sleep(0.1)
        self.fail("the run didn't end")

    def test_a_due_job_runs_through_the_normal_start(self):
        jid = self.c.post("/api/jobs", headers=self.both, json=self.JOB).json()["id"]
        clock = self.app.state.jobs_clock
        due = J._parse(self.app.state.jobs.get(jid)["next_at"])
        self.assertEqual(clock.tick(due + dt.timedelta(seconds=1)), [(jid, "started")])
        rid = self.app.state.jobs.history(jid)[0]["run_id"]
        run = self.wait(rid)
        self.assertEqual(run["status"], "ok", run.get("error"))
        listed = {r["id"]: r for r in self.c.get("/api/runs", headers=self.tok).json()}
        self.assertEqual(listed[rid]["job_name"], "Morning report")
        self.assertEqual(self.b.orch.job_cost_limit, 0.0)                 # the job's limit ends with its run

    def test_job_limit_holds_during_the_run_with_a_paid_ai(self):
        """With an AI that bills, the job's own limit is the run's limit (lower than the setting)."""
        jid = self.c.post("/api/jobs", headers=self.both, json=self.JOB).json()["id"]
        seen = []
        real = self.b.orch.run

        def spy(plan, run_id=None):
            seen.append((self.b.orch.run_cost_limit, plan.get("job")))
            return real(plan, run_id=run_id)
        with mock.patch("bubs_core.mcp_server.spend_check", return_value="bills"), \
                mock.patch.object(self.b.orch, "run", spy), mock.patch.object(self.b.orch, "check_cost_limit"):
            self.b.orch.run_cost_limit = 3
            rid = self.c.post(f"/api/jobs/{jid}/run", headers=self.both).json()["id"]
            self.wait(rid)
        self.assertEqual(seen[0][0], 0.25)
        self.assertEqual(seen[0][1]["id"], jid)
        self.assertEqual(self.b.orch.run_cost_limit, 3)

    def test_a_job_run_is_not_a_finish_and_grants_nothing(self):
        """A job never presses Finish (which asks once, with its cost, since b61), and in a job's run a tool
        that needs a yes (a written-out tool call included: it goes through the same approver) waits for the
        person and is refused when nobody answers. Nothing is approved because the job is unattended."""
        jid = self.c.post("/api/jobs", headers=self.both, json=self.JOB).json()["id"]
        rid = self.c.post(f"/api/jobs/{jid}/run", headers=self.both).json()["id"]
        run = self.wait(rid)
        import json as _json
        plan = _json.loads(run["plan_json"])
        self.assertNotIn("finish", plan)
        self.assertEqual(plan["job"]["id"], jid)
        approvals = self.app.state.approvals
        approvals.timeout = 0.4
        self.app.state.run_state["running"] = rid             # as if the job's run were still going
        try:
            write = self.b.tools.tools["write_file"]
            seen = []
            t = __import__("threading").Thread(target=lambda: seen.append(
                self.b.tools.approver(write, {"path": "notes.txt", "content": "x"}, lambda: False)))
            t.start()
            time.sleep(0.15)
            self.assertEqual(len(approvals.list()), 1)        # it asks the person, like any run
            t.join(5)
        finally:
            self.app.state.run_state["running"] = None
        self.assertIsNone(seen[0])                              # nobody answered: not a yes

    def test_a_person_cant_label_a_run_as_a_job(self):
        r = self.c.post("/api/runs", headers=self.both, json={"goal": "Say hi", "job": {"id": "x"}})
        self.assertEqual(r.status_code, 200, r.text)
        run = self.wait(r.json()["id"])
        self.assertNotIn('"job"', run["plan_json"])

    def test_start_failure_is_noted(self):
        jid = self.c.post("/api/jobs", headers=self.both, json=self.JOB).json()["id"]
        self.app.state.run_state["running"] = "someother"
        r = self.c.post(f"/api/jobs/{jid}/run", headers=self.both)
        self.assertEqual(r.status_code, 409)
        self.app.state.run_state["running"] = None


if __name__ == "__main__":
    unittest.main()
