"""Fixes from reviewing the features added on 2026-12-23 together: a plan sent back by a client is checked
before it runs, the Captain's planning calls count toward the run (its cost and its limits), roles can't be
reloaded under a running run, and the report names the workflow."""
import json
import os
import shutil
import tempfile
import threading
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, report
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import Result, Usage, make
from bubs_core.usage import Ledger


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-rev-")
        self.db = Database(os.path.join(self.tmp, "b.db"))
        self.ledger = Ledger(self.db, {"mock-1": {"input": 10, "output": 10}})
        self.catalog = Catalog()

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None, **kw):
        self.provider = make("mock", responder=responder)
        return Orchestrator(self.catalog, self.provider, self.db, None, self.ledger, **kw)


def one(**extra):
    return {"goal": "g", "tasks": [{"id": "a", "role": "finance", "task": "x"}], **extra}


class ClientPlanTest(Base):
    def test_bad_extras_are_refused_before_the_run(self):
        o = self.orch()
        for extra in ({"workflow": "nope"}, {"workflow": 3}, {"after": {"run": "x"}}, {"after": "text"},
                      {"documents": "zzz"}, {"documents": [{"name": "a.md"}]}):
            with self.assertRaises(BubsError, msg=extra):
                o.run(one(**extra))
        self.assertEqual(self.db.q("SELECT COUNT(*) AS n FROM runs")[0]["n"], 0)

    def test_a_long_follow_up_is_cut(self):
        o = self.orch()
        p = one(after={"run": "r0", "goal": "earlier", "answer": "y" * 50000})
        o.run(p)
        sent = self.provider.calls[-1].messages[0]["content"]
        self.assertLess(sent.count("y"), o.FOLLOW_CHARS + 200)

    def test_good_extras_pass(self):
        o = self.orch()
        wid = next(iter(self.catalog.workflows()))
        r = o.run(one(workflow=wid, after={"run": "r0", "goal": "g0", "answer": "ok"},
                      documents=[{"name": "n.md", "text": "hello"}]))
        self.assertEqual(r["status"], "ok")


class PlanningCostTest(Base):
    @staticmethod
    def responder(req):
        if "JSON" in (req.system or ""):
            return Result(json.dumps({"goal": "g", "tasks": [{"id": "t1", "role": "finance", "task": "price it"},
                                                             {"id": "t2", "role": "marketer", "task": "tag it",
                                                              "deps": ["t1"]}]}),
                          Usage("actual", 600, 600), req.model, "end_turn")
        return Result("done", Usage("actual", 100, 100), req.model, "end_turn")

    def test_the_captains_calls_belong_to_the_run(self):
        o = self.orch(self.responder)
        r = o.run(o.plan("Price my bakery"))
        rows = self.db.q("SELECT task_id, run_id FROM usage ORDER BY id")
        self.assertEqual(rows[0]["task_id"], "plan")
        self.assertEqual(rows[0]["run_id"], r["id"])
        self.assertNotIn("usage_ids", json.loads(self.db.q("SELECT plan_json FROM runs")[0]["plan_json"]))

    def test_planning_counts_toward_the_limits(self):
        o = self.orch(self.responder, run_token_limit=1000, parallel=1)   # the plan alone spent 1,200
        r = o.run(o.plan("Price my bakery", size="duo"))   # two roles fit a duo: one planning call
        self.assertEqual(r["tasks"]["t1"]["status"], "skipped")
        self.assertIn("1,200 of 1,000", r["tasks"]["t1"]["reason"])

    def test_a_plan_never_run_stays_unattributed(self):
        o = self.orch(self.responder)
        o.plan("Price my bakery")
        self.assertIsNone(self.db.q("SELECT run_id FROM usage")[0]["run_id"])

    def test_a_retry_gets_a_fresh_allowance(self):
        o = self.orch(self.responder, run_token_limit=1000, parallel=1)
        r = o.run(o.plan("Price my bakery"))
        from bubs_core import recovery
        o.retry(r["id"], recovery.retry_plan(self.db, r["id"])["token"])
        st = {t["task_id"]: t["status"] for t in self.db.q("SELECT task_id, status FROM run_tasks")}
        self.assertEqual(st["t1"], "done")


class ReloadTest(Base):
    def test_no_reload_during_a_run(self):
        started, release = threading.Event(), threading.Event()

        def slow(req):
            started.set()
            release.wait(5)
            return "ok"
        o = self.orch(slow)
        t = threading.Thread(target=lambda: o.run(one()))
        t.start()
        try:
            self.assertTrue(started.wait(5))
            with self.assertRaises(BubsError):
                o.reload_catalog()
        finally:
            release.set()
            t.join(10)
        o.reload_catalog()


class ReportTest(Base):
    def test_report_names_the_workflow(self):
        o = self.orch()
        wid = next(iter(self.catalog.workflows()))
        r = o.run(one(workflow=wid))
        self.assertIn(f"Workflow: `{wid}`", report.run_markdown(self.db, r["id"], True))



class WebTest(unittest.TestCase):
    def test_bad_client_plan_is_a_400(self):
        try:
            from fastapi.testclient import TestClient
            from bubs_app.server import create_app
        except ImportError:
            self.skipTest("FastAPI not installed")
        tmp = tempfile.mkdtemp(prefix="bubs-revweb-")
        try:
            from unittest import mock
            with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}):
                from bubs_core.app import Bubs
                b = Bubs()
                c = TestClient(create_app(b, token="t", person="p-t"))
                r = c.post("/api/runs", json={"plan": one(workflow="nope")}, headers={"x-bubs-token": "t", "x-bubs-person": "p-t"})
                self.assertEqual(r.status_code, 400, r.text)
                self.assertIn("unknown workflow", r.text)
                b.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
