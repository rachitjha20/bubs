"""Follow-up runs: a new run that builds on an earlier one. Every task and the Captain see the earlier goal
and answer (as untrusted data, at history priority), the link is kept for a retry and named in the report,
and a run that's still going, missing or empty can't be followed up."""
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, cli, recovery, report
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import ProviderError, make
from bubs_core.usage import Ledger


def plan(*tasks, goal="g"):
    return {"goal": goal, "tasks": [dict(t) for t in tasks]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-fu-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.catalog = Catalog()

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None, **kw):
        self.provider = make("mock", responder=responder)
        return Orchestrator(self.catalog, self.provider, self.db, MemoryStore(self.db), Ledger(self.db), **kw)

    def first(self, o, text="Price sourdough at 180 rupees; croissants at 90."):
        return o.run(plan({"id": "a", "role": "finance", "task": "price the bread"}, goal="Price my bakery"))


class FollowUpTest(Base):
    def test_tasks_see_the_earlier_answer(self):
        o = self.orch(lambda req: "Sourdough 180 rupees." if "price the bread" in req.messages[0]["content"] else "ok")
        r1 = self.first(o)
        p = o.plan("Now make it cheaper for students", after=r1["id"])
        self.assertEqual(p["after"]["run"], r1["id"])
        o.run(p)
        sent = self.provider.calls[-1].messages[0]["content"]
        self.assertIn("EARLIER RUN", sent)                 # untrusted data
        self.assertIn("Sourdough 180 rupees.", sent)
        self.assertIn("GOAL: Price my bakery", sent)

    def test_the_final_answer_is_preferred(self):
        o = self.orch(lambda req: "role output", synthesize=True)
        r1 = o.run(plan({"id": "a", "role": "finance", "task": "x"}, {"id": "b", "role": "marketer", "task": "y"}))
        self.db.x("UPDATE runs SET final_output = 'THE FINAL', final_status = 'done' WHERE id = ?", (r1["id"],))
        self.assertEqual(o.earlier(r1["id"])["answer"], "THE FINAL")

    def test_long_answers_are_cut(self):
        o = self.orch(lambda req: "x" * 20000)
        r1 = self.first(o)
        self.assertLess(len(o.earlier(r1["id"])["answer"]), o.FOLLOW_CHARS + 100)

    def test_the_captain_sees_it(self):
        seen = []

        def responder(req):
            if "JSON" in (req.system or ""):
                seen.append(req.messages[0]["content"])
                return json.dumps({"goal": "g", "tasks": [{"id": "t1", "role": "finance", "task": "cheaper prices"}]})
            return "Sourdough 180 rupees."
        o = self.orch(responder)
        r1 = self.first(o)
        o.plan("Now make it cheaper", after=r1["id"])
        self.assertIn("follows up on an earlier run", seen[-1])
        self.assertIn("Sourdough 180 rupees.", seen[-1])

    def test_refusals(self):
        o = self.orch()
        with self.assertRaises(BubsError):
            o.plan("x", after="nope")
        self.db.x("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES"
                  " ('busy', 'g', 'mock', 'm', 'running', 'now', '{}')")
        with self.assertRaises(BubsError):
            o.plan("x", after="busy")
        o2 = self.orch(lambda req: (_ for _ in ()).throw(ProviderError("no", "bad_request")))
        r = o2.run(plan({"id": "a", "role": "finance", "task": "x"}))
        with self.assertRaises(BubsError):                 # nothing finished: nothing to build on
            o2.plan("x", after=r["id"])

    def test_retry_and_report_keep_the_link(self):
        calls = []

        def responder(req):
            if "JSON" in (req.system or ""):
                return json.dumps({"goal": "g", "tasks": [{"id": "t1", "role": "finance", "task": "cheaper"}]})
            calls.append(1)
            if len(calls) == 2:          # the follow-up's task fails once
                raise ProviderError("no", "bad_request")
            return "Sourdough 180 rupees."
        o = self.orch(responder)
        r1 = self.first(o)
        r2 = o.run(o.plan("Now make it cheaper", after=r1["id"]))
        self.assertEqual(r2["status"], "partial")
        preview = recovery.retry_plan(self.db, r2["id"])
        o.retry(r2["id"], preview["token"])
        self.assertIn("Sourdough 180 rupees.", self.provider.calls[-1].messages[0]["content"])
        self.assertIn(f"Follows up on run `{r1['id']}`", report.run_markdown(self.db, r2["id"], True))


class TogetherTest(Base):
    def test_documents_workflow_and_follow_up_in_one_plan(self):
        o = self.orch(lambda req: "Sourdough 180 rupees.")
        r1 = self.first(o)
        wid = next(iter(self.catalog.workflows()))
        p = o.plan("Review it again", docs=[{"name": "notes.md", "text": "# Bread\nSourdough sells best on Sundays."}],
                   workflow=wid, after=r1["id"])
        self.assertEqual((p["workflow"], p["after"]["run"], p["documents"][0]["name"]), (wid, r1["id"], "notes.md"))
        o.run(p)
        sent = self.provider.calls[-1].messages[0]["content"]
        self.assertIn("EARLIER RUN", sent)
        self.assertIn("Workflow:", self.provider.calls[-1].cache_prefix or "")   # stable: in the cached prefix


class CliTest(unittest.TestCase):
    def test_after_last(self):
        tmp = tempfile.mkdtemp(prefix="bubs-fucli-")
        try:
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}), redirect_stdout(out):
                self.assertEqual(cli.main(["run", "Price my bakery", "--size", "solo"]), 0)
                self.assertEqual(cli.main(["run", "Now cheaper", "--after", "last", "--size", "solo"]), 0)
                self.assertEqual(cli.main(["export", "--brief"]), 0)
            self.assertIn("Follows up on run", out.getvalue())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_after_with_no_runs(self):
        tmp = tempfile.mkdtemp(prefix="bubs-fucli-")
        try:
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}), redirect_stdout(out):
                self.assertNotEqual(cli.main(["run", "x", "--after", "last"]), 0)
            self.assertIn("no runs yet", out.getvalue())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
