"""The b31 cafe run (Bubs Desktop 0.12.0, Haiku 5.5, 29 Dec 2026) had a $0.25 cost limit and ended at $0.30:
the limit was checked only before a task started, so the last developer task (dozens of calls) went past it
and the final summary added more. With a dearer model one task could go over by dollars. And when the limit
was reached, the security review and the critic were what got dropped.

So the limit now holds before every model call inside a task (expecting the next call to cost what the last
one did), before the wrap-up and before the final summary, and work that isn't a review leaves 20% of the
limit for the reviews until they have run. Offline: a mock model with set prices."""
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import tools as T
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import TEST_DATA, Orchestrator
from bubs_core.providers import Result, Usage, make
from bubs_core.usage import Ledger

PRICE = {"mock-1": {"input": 10, "output": 10}}      # $10 per million tokens: 1,000 tokens = $0.01


def role_of(req):
    import re
    m = re.search(r"ROLE: (\S+)  TASK: (\S+)", req.messages[0]["content"])
    return (m.group(1), m.group(2)) if m else ("", "")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-limit-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)
        self.ledger.prices = PRICE
        self.tools = T.builtin(T.Registry(self.db, "full"), os.path.join(self.tmp, "ws"), self.store)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder, **kw):
        kw.setdefault("parallel", 1)
        return Orchestrator(Catalog(), make("mock", responder=responder), self.db, self.store, self.ledger,
                            tools=self.tools, **kw)

    def spent(self, run_id):
        return self.ledger.summary(run_id)["cost"]["actual_usd"]


def writer(steps=100):
    """A developer that writes one file per call for `steps` calls (each call 1,000 tokens = $0.01)."""
    def answer(req):
        role, tid = role_of(req)
        u = Usage("actual", 500, 500)
        if role != "developer":
            return Result("VERDICT: PASS" if role == "critic" else "Looks fine.", u, req.model, "end_turn")
        n = sum(1 for m in req.messages if m["role"] == "tool")
        if n >= steps:
            return Result("Wrote it all.", u, req.model, "end_turn")
        return Result("", u, req.model, "tool_use",
                      [{"id": f"w{n}", "name": "write_file", "arguments": {"path": f"{tid}/f{n}.js", "content": "x\n"}}])
    return answer


class TheLimitHoldsInsideATask(Base):
    def test_a_long_task_stops_before_the_call_that_would_cross_the_limit(self):
        r = self.orch(writer(), run_cost_limit=0.05).run(
            {"goal": "Build it", "tasks": [{"id": "t1", "role": "developer", "task": "core"}]})
        t = r["tasks"]["t1"]
        self.assertLessEqual(self.spent(r["id"]), 0.05 + 1e-9)        # never past the limit
        self.assertEqual(t["status"], "unfinished")
        self.assertIn("cost limit", t["reason"])
        self.assertIn("stopped before its next step", t["output"])
        self.assertTrue(t["files"])                                    # what it wrote is listed
        self.assertEqual(r["status"], "partial")

    def test_the_token_limit_holds_the_same_way(self):
        r = self.orch(writer(), run_token_limit=4500).run(
            {"goal": "Build it", "tasks": [{"id": "t1", "role": "developer", "task": "core"}]})
        used = sum(r_["input_tokens"] + r_["output_tokens"] for r_ in self.db.q("SELECT * FROM usage"))
        self.assertLessEqual(used, 4500)
        self.assertEqual(r["tasks"]["t1"]["status"], "unfinished")

    def test_no_limit_means_no_stop(self):
        r = self.orch(writer(steps=6)).run(
            {"goal": "Build it", "tasks": [{"id": "t1", "role": "developer", "task": "core"}]})
        self.assertEqual(r["tasks"]["t1"]["status"], "done")

    def test_the_final_summary_keeps_to_the_limit(self):
        captain = []

        def answer(req):
            if "TASK: synthesis" in req.messages[0]["content"] or "ROLE: captain" in req.messages[0]["content"]:
                captain.append(1)
            return Result("Done.", Usage("actual", 500, 500), req.model, "end_turn")
        r = self.orch(answer, run_cost_limit=0.025, synthesize=True).run({"goal": "Plan it", "tasks": [
            {"id": "a", "role": "researcher", "task": "one"},
            {"id": "b", "role": "marketer", "task": "two"}]})
        self.assertEqual(captain, [])                                  # no call past the limit
        self.assertLessEqual(self.spent(r["id"]), 0.025 + 1e-9)
        self.assertIn("Bubs stopped at the run cost limit", r["final"]["output"])
        self.assertIn("- a (researcher): done", r["final"]["output"])


class TheReviewsKeepTheirShare(Base):
    def test_work_leaves_room_for_the_security_review_and_the_critic(self):
        r = self.orch(writer(), run_cost_limit=0.10).run({"goal": "Build it", "tasks": [
            {"id": "t1", "role": "developer", "task": "core"},
            {"id": "t2", "role": "security", "task": "review", "deps": ["t1"]},
            {"id": "t3", "role": "critic", "task": "check", "deps": ["t1", "t2"]}]})
        dev_cost = sum(x["input_tokens"] + x["output_tokens"] for x in
                       self.db.q("SELECT * FROM usage WHERE task_id = 't1'")) * 10 / 1e6
        self.assertLessEqual(dev_cost, 0.08 + 1e-9)                    # 20% kept back
        self.assertIn("kept for the reviews", self.db.q(
            "SELECT detail FROM trace WHERE event = 'token_limit' ORDER BY rowid")[0]["detail"])
        self.assertEqual(r["tasks"]["t1"]["status"], "unfinished")
        self.assertIn(r["tasks"]["t2"]["status"], ("done", "verified"))   # the review still ran
        self.assertEqual(r["tasks"]["t3"]["status"], "done")
        self.assertLessEqual(self.spent(r["id"]), 0.10 + 1e-9)

    def test_without_reviews_the_whole_limit_is_for_the_work(self):
        r = self.orch(writer(), run_cost_limit=0.10).run(
            {"goal": "Build it", "tasks": [{"id": "t1", "role": "developer", "task": "core"}]})
        self.assertGreater(self.spent(r["id"]), 0.08)


class TestDataStaysOut(Base):
    def test_code_roles_that_can_run_the_build_are_told_to_keep_test_data_separate(self):
        o = self.orch(writer(), run_check=True)
        o.run_ask_now = "never"
        plan = {"goal": "g", "tasks": [{"id": "t1", "role": "developer", "task": "core", "deps": []}]}
        text = "".join(s.text for s in o.sections(plan["tasks"][0], plan, {"t1": {"status": "queued"}}))
        self.assertIn(TEST_DATA, text)
        o.run_ask_now = None
        text = "".join(s.text for s in o.sections(plan["tasks"][0], plan, {"t1": {"status": "queued"}}))
        self.assertNotIn(TEST_DATA, text)


if __name__ == "__main__":
    unittest.main()
