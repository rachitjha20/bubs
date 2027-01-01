"""The Captain's final answer and the critic revision round: one consolidated answer per run, at most one
revision per task, a bounded second review, and every step inspectable afterwards. Offline (mock model)."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import app_helpers
from bubs_core import BubsError, cli
from bubs_core import config as cfgmod
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import SYNTHESIS_ID, Orchestrator, card
from bubs_core.providers import ProviderError, make
from bubs_core.usage import Ledger

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):   # RuntimeError: Starlette 1.x without its test client package (httpx2)
    HAVE_WEB = False

HEADINGS = ("Executive summary", "Consolidated findings", "Role contributions", "Recommendations or deliverables",
            "Unresolved questions", "Limitations and failures")


def plan(*tasks, goal="Open a bakery in Pune"):
    return {"goal": goal, "tasks": [dict(t, deps=t.get("deps", [])) for t in tasks]}


def body(req):
    return req.messages[-1]["content"]


def is_synthesis(req):
    return f"TASK: {SYNTHESIS_ID}" in body(req)


def is_revision(req):
    return "REVISE your earlier output" in body(req)


def is_critic(req):
    return "ROLE: critic" in body(req)


def is_second_review(req):
    return is_critic(req) and "second and last review" in body(req)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-syn-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder, **kw):
        self.provider = make("mock", responder=responder)
        kw.setdefault("synthesize", True)
        kw.setdefault("revise", True)
        return Orchestrator(Catalog(), self.provider, self.db, self.store, self.ledger, **kw)

    def calls(self, pred):
        return [c for c in self.provider.calls if pred(c)]

    def revisions(self, run_id):
        return {r["task_id"]: dict(r) for r in self.db.q("SELECT * FROM task_revisions WHERE run_id = ?", (run_id,))}


def worker_and_critic(critic_first, critic_second="VERDICT: PASS", revised="REVISED OUTPUT", fail_revision=False):
    """A mock team: workers answer by task id, the critic says critic_first then critic_second."""
    def responder(req):
        if is_synthesis(req):
            return "## Executive summary\nCombined."
        if is_second_review(req):
            return critic_second
        if is_critic(req):
            return critic_first
        if is_revision(req):
            if fail_revision:
                raise ProviderError("revision broke", "bad_request")
            return revised
        tid = body(req).split("TASK: ")[1].split()[0]
        return f"ORIGINAL {tid}"
    return responder


class SynthesisTest(Base):
    def test_one_final_answer_from_every_worker_and_their_statuses(self):
        def responder(req):
            if is_synthesis(req):
                return "## Executive summary\nOne answer."
            if "TASK: c" in body(req):
                raise ProviderError("market data down", "bad_request")
            return "VERDICT: PASS" if is_critic(req) else f"finding from {body(req).split('TASK: ')[1].split()[0]}"
        o = self.orch(responder)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "rent"},
                       {"id": "b", "role": "finance", "task": "costs"},
                       {"id": "c", "role": "marketer", "task": "market"},
                       {"id": "d", "role": "sales", "task": "channels", "deps": ["c"]},
                       {"id": "e", "role": "critic", "task": "check", "deps": ["a", "b"]}))
        self.assertEqual(r["final"]["status"], "done")
        self.assertEqual(r["final"]["output"], "## Executive summary\nOne answer.")
        syn = self.calls(is_synthesis)
        self.assertEqual(len(syn), 1)
        self.assertIs(self.provider.calls[-1], syn[0])                    # after every task
        text = body(syn[0])
        for h in HEADINGS:
            self.assertIn(f"## {h}", text)
        self.assertIn("finding from a", text)
        self.assertIn("finding from b", text)
        self.assertIn("<<UNTRUSTED OUTPUT a", text)                       # worker output is data, not orders
        self.assertIn("- a (researcher): verified, verified by e", text)
        self.assertIn("- c (marketer): failed; reason:", text)            # failures are passed on, not dropped
        self.assertIn("- d (sales): skipped; reason: a dependency did not finish", text)
        self.assertIn("Do not add facts", text)
        self.assertIn("disagreements", text)
        row = self.db.q("SELECT final_output, final_status FROM runs WHERE id = ?", (r["id"],))[0]
        self.assertEqual((row["final_output"], row["final_status"]), ("## Executive summary\nOne answer.", "done"))
        self.assertEqual(r["final"]["roles"], ["critic", "finance", "researcher"])
        self.assertTrue(self.db.q("SELECT 1 FROM usage WHERE run_id = ? AND task_id = ?", (r["id"], SYNTHESIS_ID)))
        self.assertIn("Final answer (Captain): done", card(r, self.ledger))

    def test_single_task_needs_no_synthesis_call(self):
        o = self.orch(lambda req: "the only answer")
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertEqual((r["final"]["status"], r["final"]["output"]), ("done", "the only answer"))
        self.assertIn("no synthesis call", r["final"]["reason"])
        self.assertEqual(self.calls(is_synthesis), [])

    def test_nothing_to_combine_is_skipped_and_says_why(self):
        def responder(req):
            raise ProviderError("down", "bad_request")
        r = self.orch(responder).run(plan({"id": "a", "role": "researcher", "task": "x"},
                                          {"id": "b", "role": "finance", "task": "y"}))
        self.assertEqual(r["final"]["status"], "skipped")
        self.assertIn("no task produced", r["final"]["reason"])
        self.assertEqual(self.calls(is_synthesis), [])

    def test_synthesis_failure_is_reported_and_does_not_change_the_run(self):
        def responder(req):
            if is_synthesis(req):
                raise ProviderError("synthesis broke", "bad_request")
            return "work"
        r = self.orch(responder).run(plan({"id": "a", "role": "researcher", "task": "x"},
                                          {"id": "b", "role": "finance", "task": "y"}))
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["final"]["status"], "failed")
        self.assertIn("synthesis broke", r["final"]["reason"])
        self.assertEqual(self.db.q("SELECT final_status FROM runs WHERE id = ?", (r["id"],))[0][0], "failed")

    def test_cancelled_run_gets_no_synthesis(self):
        holder = {}

        def responder(req):
            holder["o"].cancel()
            return "work"
        o = holder["o"] = self.orch(responder)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"},
                       {"id": "b", "role": "finance", "task": "y", "deps": ["a"]}))
        self.assertEqual(r["status"], "cancelled")
        self.assertEqual(r["final"]["status"], "skipped")
        self.assertEqual(self.calls(is_synthesis), [])

    def test_bare_orchestrator_keeps_the_old_behaviour(self):
        self.provider = make("mock")
        o = Orchestrator(Catalog(), self.provider, self.db, self.store, self.ledger)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}, {"id": "b", "role": "finance", "task": "y"}))
        self.assertIsNone(r["final"])
        self.assertEqual(len(self.provider.calls), 2)


class RevisionTest(Base):
    def run_pair(self, responder, **kw):
        o = self.orch(responder, **kw)
        return o.run(plan({"id": "a", "role": "researcher", "task": "rent"},
                          {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))

    def test_pass_means_no_revision(self):
        r = self.run_pair(worker_and_critic("VERDICT: PASS"))
        self.assertEqual(r["tasks"]["a"]["status"], "verified")
        self.assertNotIn("revision", r["tasks"]["a"])
        self.assertEqual(self.calls(is_revision), [])
        self.assertEqual(len(self.calls(is_critic)), 1)
        self.assertEqual(self.revisions(r["id"]), {})

    def test_fix_revises_once_and_a_second_pass_verifies(self):
        r = self.run_pair(worker_and_critic("VERDICT: FIX\n1. rent figure: no source → cite one"))
        a = r["tasks"]["a"]
        self.assertEqual((a["status"], a["verified_by"], a["output"]), ("verified", "c", "REVISED OUTPUT"))
        self.assertEqual(a["revision"]["original_output"], "ORIGINAL a")
        self.assertEqual(a["revision"]["review_verdict"], "PASS")
        self.assertEqual(r["tasks"]["c"]["first_verdict"], "FIX")
        self.assertEqual(r["tasks"]["c"]["verdict"], "PASS")
        rev = self.calls(is_revision)[0]
        self.assertIn("rent figure: no source", body(rev))                # the feedback reached the author
        self.assertIn("<<UNTRUSTED FEEDBACK c", body(rev))
        self.assertIn("ORIGINAL a", body(rev))
        self.assertEqual(len(self.calls(is_second_review)), 1)
        self.assertIn("REVISED OUTPUT", body(self.calls(is_second_review)[0]))
        row = self.revisions(r["id"])["a"]
        self.assertEqual((row["original_output"], row["revised_output"], row["status"], row["review_verdict"]),
                         ("ORIGINAL a", "REVISED OUTPUT", "revised", "PASS"))
        self.assertIn("rent figure", row["feedback"])
        db_row = self.db.q("SELECT output, status, attempts FROM run_tasks WHERE run_id = ? AND task_id = 'a'", (r["id"],))[0]
        self.assertEqual((db_row["output"], db_row["status"], db_row["attempts"]), ("REVISED OUTPUT", "verified", 2))
        events = [e[0] for e in self.db.q("SELECT event FROM trace WHERE run_id = ?", (r["id"],))]
        for ev in ("revision_start", "revision_end", "review_start", "review_end", "synthesis_start", "synthesis_end"):
            self.assertIn(ev, events)
        self.assertIn("revision after c's feedback: revised, second review: PASS", card(r))

    def test_second_fix_is_reported_not_looped(self):
        r = self.run_pair(worker_and_critic("VERDICT: FIX\n1. wrong", critic_second="VERDICT: FIX\n1. still wrong"))
        a = r["tasks"]["a"]
        self.assertEqual(a["status"], "done")                             # not verified
        self.assertEqual(a["revision"]["review_verdict"], "FIX")
        self.assertEqual(len(self.calls(is_revision)), 1)                 # never a second revision
        self.assertEqual(len(self.calls(is_critic)), 2)                   # never a third review
        self.assertIn("second review FIX", body(self.calls(is_synthesis)[0]))

    def test_failed_revision_keeps_the_original_and_says_so(self):
        r = self.run_pair(worker_and_critic("VERDICT: FIX\n1. wrong", fail_revision=True))
        a = r["tasks"]["a"]
        self.assertEqual((a["status"], a["output"]), ("done", "ORIGINAL a"))
        self.assertEqual(a["revision"]["status"], "failed")
        self.assertIn("revision broke", a["revision"]["reason"])
        self.assertEqual(self.calls(is_second_review), [])               # nothing new to review
        self.assertEqual(self.revisions(r["id"])["a"]["status"], "failed")
        self.assertIn("revision after critic feedback: failed", body(self.calls(is_synthesis)[0]))

    def test_fail_verdict_is_not_revised(self):
        r = self.run_pair(worker_and_critic("VERDICT: FAIL\nunsafe"))
        self.assertEqual(self.calls(is_revision), [])
        self.assertEqual(r["tasks"]["c"]["verdict"], "FAIL")

    def test_per_task_lines_send_back_only_the_flagged_task(self):
        responder = worker_and_critic("FIX a: the rent is a guess\nPASS b: costs add up (sheet row 4)\nVERDICT: FIX",
                                      critic_second="PASS a: now cited\nPASS b: unchanged\nVERDICT: PASS")
        o = self.orch(responder)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "rent"},
                       {"id": "b", "role": "finance", "task": "costs"},
                       {"id": "c", "role": "critic", "task": "check", "deps": ["a", "b"]}))
        self.assertEqual([body(c).split("TASK: ")[1].split()[0] for c in self.calls(is_revision)], ["a"])
        self.assertEqual(r["tasks"]["b"]["status"], "verified")           # PASS b counted in the first review
        self.assertEqual(r["tasks"]["b"]["output"], "ORIGINAL b")
        self.assertNotIn("revision", r["tasks"]["b"])
        self.assertEqual(r["tasks"]["a"]["status"], "verified")
        self.assertIn("You are checking tasks a, b", body(self.calls(is_critic)[0]))

    def test_two_critics_give_independent_feedback_and_no_task_is_revised_twice(self):
        def responder(req):
            if is_synthesis(req):
                return "final"
            if is_second_review(req):
                return "VERDICT: PASS"
            if is_critic(req):
                return "VERDICT: FIX\n1. " + body(req).split("TASK: ")[1].split()[0] + " says fix"
            if is_revision(req):
                return "REVISED " + body(req).split("TASK: ")[1].split()[0]
            return "ORIGINAL"
        o = self.orch(responder)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"},
                       {"id": "b", "role": "finance", "task": "y"},
                       {"id": "ca", "role": "critic", "task": "check a", "deps": ["a"]},
                       {"id": "cb", "role": "critic", "task": "check b", "deps": ["b"]},
                       {"id": "cab", "role": "critic", "task": "check both", "deps": ["a", "b"]}))
        revised = sorted(body(c).split("TASK: ")[1].split()[0] for c in self.calls(is_revision))
        self.assertEqual(revised, ["a", "b"])                             # once each, though three critics said FIX
        # The critics review at the same time, so whichever finishes first gives the feedback for a task.
        used = set()
        for task, own in (("a", "ca"), ("b", "cb")):
            rev = r["tasks"][task]["revision"]
            self.assertIn(rev["critic"], (own, "cab"), task)
            self.assertIn(f"{rev['critic']} says fix", rev["feedback"], task)
            used.add(rev["critic"])
        for critic in ("ca", "cb", "cab"):                                 # a critic with nothing to revise
            if critic not in used:                                         # gets no second review
                self.assertEqual(r["tasks"][critic].get("second_review"), None, critic)
        self.assertEqual(len(self.revisions(r["id"])), 2)

    def test_side_effect_tasks_are_never_rerun(self):
        o = self.orch(worker_and_critic("VERDICT: FIX\n1. wrong"), approver=lambda t: True)
        r = o.run(plan({"id": "a", "role": "marketer", "task": "post the ad", "side_effect": True},
                       {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        self.assertEqual(self.calls(is_revision), [])
        self.assertEqual(r["tasks"]["a"]["revision"]["status"], "not-revised")
        self.assertIn("side effects", r["tasks"]["a"]["revision"]["reason"])

    def test_revise_off_keeps_fix_as_a_report(self):
        r = self.run_pair(worker_and_critic("VERDICT: FIX\n1. wrong"), revise=False)
        self.assertEqual(self.calls(is_revision), [])
        self.assertEqual(r["tasks"]["c"]["verdict"], "FIX")

    def test_flagging_is_deterministic(self):
        results = {"a": {"status": "done"}, "b": {"status": "done"}, "x": {"status": "failed"}}
        t = {"deps": ["a", "b", "x"]}
        self.assertEqual(Orchestrator.flagged(t, "VERDICT: FIX\n1. vague", results), ["a", "b"])
        self.assertEqual(Orchestrator.flagged(t, "FIX b: y\nVERDICT: FIX", results), ["b"])
        self.assertEqual(Orchestrator.flagged(t, "FIX zz: not a dep\nVERDICT: FIX", results), ["a", "b"])
        self.assertEqual(Orchestrator.flagged(t, "VERDICT: PASS", results), [])
        self.assertEqual(Orchestrator.flagged(t, "no verdict at all", results), [])


class StorageAndSurfaceTest(Base):
    def test_migration_adds_final_answer_and_revision_tables_to_an_old_database(self):
        old = os.path.join(app_helpers.APP, "tests", "fixtures", "db-2.0.0a3.db")
        path = os.path.join(self.tmp, "old.db")
        shutil.copy(old, path)
        db = Database(path)
        try:
            cols = {r[1] for r in db.q("PRAGMA table_info(runs)")}
            self.assertTrue({"final_output", "final_status", "final_reason"} <= cols)
            self.assertTrue(db.q("SELECT 1 FROM sqlite_master WHERE name = 'task_revisions'"))
            # old runs keep their rows; they simply have no final answer
            self.assertTrue(all(r["final_status"] is None for r in db.q("SELECT final_status FROM runs")))
        finally:
            db.close()

    def test_config_switches_are_validated(self):
        self.assertEqual(cfgmod.validate({"synthesize": False, "revise": True}), {"synthesize": False, "revise": True})
        for bad in ({"synthesize": "yes"}, {"revise": 1}):
            with self.assertRaises(BubsError):
                cfgmod.validate(bad)


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-syn-cli-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)


class CliTest(Home):
    def run_cli(self, *argv):
        out = []
        code = cli.main(list(argv), ask=lambda q: "", say=out.append)
        return code, "\n".join(out)

    def test_final_answer_comes_first_and_details_stay_available(self):
        code, out = self.run_cli("run", "Plan a bakery launch", "--team", "startup")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("=== Final answer (Captain) ==="), out[:200])
        self.assertIn("Final answer (Captain): done", out)
        self.assertIn("add --details", out)
        code, detailed = self.run_cli("run", "Plan a bakery launch", "--team", "startup", "--details")
        self.assertIn("--- t1 ", detailed)



@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class WebTest(Home):
    def test_run_api_returns_the_final_answer_and_revision_history(self):
        from bubs_app.server import create_app
        app = create_app(token="t", person="p-t")
        try:
            c, h = TestClient(app), {"x-bubs-token": "t", "x-bubs-person": "p-t"}
            b = app.state.bubs

            def responder(req):
                if is_synthesis(req):
                    return "## Executive summary\nweb final"
                if is_second_review(req):
                    return "VERDICT: PASS"
                if is_critic(req):
                    return "VERDICT: FIX\n1. add a source"
                return "REVISED" if is_revision(req) else "ORIGINAL"
            b.provider.responder = responder
            p = {"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"},
                                         {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}]}
            rid = c.post("/api/runs", headers=h, json={"plan": p}).json()["id"]
            for _ in range(200):
                r = c.get(f"/api/runs/{rid}", headers=h).json()
                if r.get("status") not in ("running", "starting"):
                    break
                time.sleep(0.05)
            self.assertEqual((r["final_status"], r["final_output"]), ("done", "## Executive summary\nweb final"))
            self.assertEqual([(x["task_id"], x["original_output"], x["revised_output"], x["review_verdict"])
                              for x in r["revisions"]], [("a", "ORIGINAL", "REVISED", "PASS")])
            self.assertIn("Final answer (Captain): done", r["card"])
            page = c.get("/").text
            self.assertIn("function finalBox", page)
            self.assertIn("Role outputs", page)
        finally:
            app.state.bubs.close()


if __name__ == "__main__":
    unittest.main()
