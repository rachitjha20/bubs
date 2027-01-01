"""Crash recovery and task persistence: task rows are written as tasks change state, a real process crash
keeps what finished, the next start marks the rest interrupted, and a retry reruns only what didn't finish.
The crash tests kill a real child process (os._exit) in the middle of a run."""
import datetime as dt
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import app_helpers
from bubs_core import BubsError, cli, recovery
from bubs_core import config as cfgmod
from bubs_core.app import Bubs
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import ProviderError, make
from bubs_core.usage import Ledger

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):   # RuntimeError: Starlette 1.x without its test client package (httpx2)
    HAVE_WEB = False

PLAN = {"goal": "Open a bakery", "tasks": [
    {"id": "a", "role": "researcher", "task": "rent", "deps": []},
    {"id": "b", "role": "finance", "task": "costs", "deps": []},
    {"id": "c", "role": "marketer", "task": "launch plan", "deps": ["a", "b"]}]}

# A child process that runs PLAN with parallel=1 and dies (os._exit, no cleanup, no finally) the moment
# task b starts its model call: a crash after one completed task, while a second task is running.
CRASH = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
import json
plan = json.loads(sys.argv[3])
def responder(req):
    text = req.messages[-1]["content"]
    if "TASK: " + sys.argv[4] in text:
        os._exit(9)
    return "OUTPUT of " + text.split("TASK: ")[1].split()[0]
db = Database(sys.argv[2])
o = Orchestrator(Catalog(), make("mock", responder=responder), db, MemoryStore(db), parallel=1,
                 approver=lambda t: True)
o.run(plan, run_id="crashed1")
"""


def later(seconds):
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=seconds)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-rec-")
        self.path = os.path.join(self.tmp, "bubs.db")
        self.db = Database(self.path)
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None, db=None, **kw):
        db = db or self.db
        self.provider = make("mock", responder=responder)
        return Orchestrator(Catalog(), self.provider, db, MemoryStore(db), self.ledger if db is self.db else None, **kw)

    def crash(self, plan=PLAN, at_task="b"):
        p = subprocess.run([sys.executable, "-c", CRASH, app_helpers.APP, self.path, json.dumps(plan), at_task],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 9, p.stderr[-2000:])
        return "crashed1"

    def rows(self, run_id):
        return {r["task_id"]: dict(r) for r in self.db.q("SELECT * FROM run_tasks WHERE run_id = ?", (run_id,))}

    def status(self, run_id):
        return self.db.q("SELECT status FROM runs WHERE id = ?", (run_id,))[0][0]

    def tasks_called(self):
        return [c.messages[-1]["content"].split("TASK: ")[1].split()[0] for c in self.provider.calls]


class PersistenceTest(Base):
    def test_each_task_is_saved_when_it_ends_not_when_the_run_ends(self):
        seen = {}

        def responder(req):
            tid = req.messages[-1]["content"].split("TASK: ")[1].split()[0]
            if tid == "c":   # by now a and b have finished: their rows must already be in the database
                seen.update({k: (v["status"], v["output"]) for k, v in self.rows(run_id).items()})
            return f"OUTPUT of {tid}"
        run_id = "live1"
        self.orch(responder, parallel=1).run(PLAN, run_id=run_id)
        self.assertEqual(seen["a"], ("done", "OUTPUT of a"))
        self.assertEqual(seen["b"], ("done", "OUTPUT of b"))
        self.assertEqual(seen["c"][0], "running")

    def test_heartbeat_is_written_while_a_run_is_going(self):
        o = self.orch(lambda req: time.sleep(0.4) or "x")
        o.HEARTBEAT = 0.05
        start = {}

        def responder(req):
            start.setdefault("hb", self.db.q("SELECT heartbeat_at FROM runs WHERE id = 'hb1'")[0][0])
            time.sleep(1.2)
            return "x"
        o.provider.responder = responder
        o.run({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"}]}, run_id="hb1")
        self.assertIsNotNone(start["hb"])
        self.assertGreater(self.db.q("SELECT heartbeat_at FROM runs WHERE id = 'hb1'")[0][0], start["hb"])


class FailedStatementTest(Base):
    def test_a_failed_statement_does_not_freeze_this_connections_view(self):
        """On Python 3.12 and older a failed statement kept a read snapshot open: this connection stopped
        seeing other processes' writes and could not write ("database is locked")."""
        with self.assertRaises(sqlite3.Error):
            self.db.x("INSERT INTO memories_fts(memories_fts, rank) VALUES ('no-such-command', 1)")
        other = sqlite3.connect(self.path, isolation_level=None)
        try:
            other.execute("INSERT INTO settings(key, value) VALUES ('seen', '1')")
        finally:
            other.close()
        self.assertEqual(self.db.q("SELECT value FROM settings WHERE key = 'seen'")[0][0], "1")
        self.db.x("UPDATE settings SET value = '2' WHERE key = 'seen'")     # and it can still write


class CrashRecoveryTest(Base):
    def test_crash_keeps_the_finished_task_and_the_next_start_marks_the_rest_interrupted(self):
        rid = self.crash()
        rows = self.rows(rid)
        self.assertEqual((rows["a"]["status"], rows["a"]["output"]), ("done", "OUTPUT of a"))
        self.assertEqual(rows["b"]["status"], "running")             # it was mid-call when the process died
        self.assertEqual(rows["c"]["status"], "queued")
        self.assertEqual(self.status(rid), "running")
        # A fresh heartbeat means "another process may still own this": not touched yet.
        self.assertEqual(recovery.recover(self.db), [])
        # Once the heartbeat is stale, the next start recovers it.
        self.assertEqual(recovery.recover(self.db, at=later(recovery.STALE_AFTER + 5)), [rid])
        rows = self.rows(rid)
        self.assertEqual(self.status(rid), "interrupted")
        self.assertEqual((rows["a"]["status"], rows["a"]["output"]), ("done", "OUTPUT of a"))
        self.assertEqual([rows[t]["status"] for t in "bc"], ["interrupted", "interrupted"])
        self.assertIn("may have partly run", rows["b"]["reason"])
        self.assertTrue(self.db.q("SELECT 1 FROM trace WHERE run_id = ? AND event = 'recovered'", (rid,)))
        self.assertEqual(recovery.recover(self.db, at=later(999)), [])   # once only

    def test_restart_recovers_and_retry_reuses_the_finished_output(self):
        rid = self.crash()
        self.db.x("UPDATE runs SET heartbeat_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (rid,))
        cfg = dict(cfgmod.DEFAULTS, provider="mock", workspace=os.path.join(self.tmp, "ws"))
        b = Bubs(cfg=cfg, db_path=self.path)
        try:
            self.assertEqual(b.recovered, [rid])
            preview = recovery.retry_plan(b.db, rid)
            self.assertEqual(([t["id"] for t in preview["retry"]], preview["reuse"]), (["b", "c"], ["a"]))
            calls = []

            def responder(req):
                text = req.messages[-1]["content"]
                calls.append((text.split("TASK: ")[1].split()[0], text))
                return "RETRIED " + calls[-1][0]
            b.provider.responder = responder
            b.orch.synthesize = False
            res = b.orch.retry(rid, preview["token"])
        finally:
            b.close()
        self.assertEqual([c[0] for c in calls], ["b", "c"])            # a was not run again
        self.assertIn("OUTPUT of a", calls[1][1])                       # c got a's saved output
        self.assertEqual(res["status"], "ok")
        rows = self.rows(rid)
        self.assertEqual({t: rows[t]["output"] for t in "abc"},
                         {"a": "OUTPUT of a", "b": "RETRIED b", "c": "RETRIED c"})
        hist = self.db.q("SELECT task_id, round, status FROM task_attempts WHERE run_id = ? ORDER BY task_id", (rid,))
        self.assertEqual([tuple(h) for h in hist], [("b", 0, "interrupted"), ("c", 0, "interrupted")])
        self.assertEqual(self.db.q("SELECT retries, status FROM runs WHERE id = ?", (rid,))[0][:], (1, "ok"))
        self.assertTrue(self.db.q("SELECT 1 FROM trace WHERE run_id = ? AND event = 'retry_start'", (rid,)))

    def test_crash_right_after_the_first_task_started(self):
        rid = self.crash(at_task="a")
        recovery.recover(self.db, at=later(999))
        rows = self.rows(rid)
        self.assertEqual({t: rows[t]["status"] for t in "abc"}, {t: "interrupted" for t in "abc"})
        self.assertEqual([t["id"] for t in recovery.retry_plan(self.db, rid)["retry"]], ["a", "b", "c"])


class RetryTest(Base):
    def partial_run(self):
        def responder(req):
            tid = req.messages[-1]["content"].split("TASK: ")[1].split()[0]
            if tid == "a":
                raise ProviderError("provider down", "bad_request")
            return f"OUTPUT of {tid}"
        r = self.orch(responder).run(PLAN, run_id="part1")
        self.assertEqual(r["status"], "partial")
        return r["id"]

    def test_retry_reruns_only_failed_and_skipped_tasks(self):
        rid = self.partial_run()
        p = recovery.retry_plan(self.db, rid)
        self.assertEqual(([t["id"] for t in p["retry"]], p["reuse"]), (["a", "c"], ["b"]))
        self.assertEqual({t["id"]: t["status"] for t in p["retry"]}, {"a": "failed", "c": "skipped"})
        o = self.orch(lambda req: "FIXED " + req.messages[-1]["content"].split("TASK: ")[1].split()[0])
        res = o.retry(rid, p["token"])
        self.assertEqual(self.tasks_called(), ["a", "c"])
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["tasks"]["b"]["reused"])

    def test_the_same_preview_can_start_only_one_retry(self):
        rid = self.partial_run()
        token = recovery.retry_plan(self.db, rid)["token"]
        self.orch(lambda req: "ok").retry(rid, token)
        with self.assertRaises(BubsError):
            self.orch(lambda req: "ok").retry(rid, token)

    def test_two_processes_confirming_at_once_start_one_retry(self):
        rid = self.partial_run()
        token = recovery.retry_plan(self.db, rid)["token"]
        gate, outcomes = threading.Barrier(2), []

        def go():
            db = Database(self.path)     # its own connection, as another process would have
            try:
                o = self.orch(lambda req: time.sleep(0.2) or "ok", db=db)
                gate.wait()
                o.retry(rid, token)
                outcomes.append("ran")
            except BubsError as e:
                outcomes.append(str(e))
            finally:
                db.close()
        threads = [threading.Thread(target=go) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(outcomes.count("ran"), 1, outcomes)
        self.assertEqual(self.db.q("SELECT retries FROM runs WHERE id = ?", (rid,))[0][0], 1)

    def test_a_side_effect_task_asks_again_and_the_preview_warns(self):
        plan = {"goal": "g", "tasks": [{"id": "a", "role": "marketer", "task": "post the ad", "deps": [],
                                        "side_effect": True}]}
        rid = self.crash(plan=plan, at_task="a")
        recovery.recover(self.db, at=later(999))
        p = recovery.retry_plan(self.db, rid)
        self.assertIn("approval again", p["retry"][0]["note"])
        self.assertIn("may already have happened", p["retry"][0]["note"])
        asked = []
        o = self.orch(lambda req: "posted", approver=lambda t: asked.append(t["id"]) or False)
        res = o.retry(rid, p["token"])
        self.assertEqual(asked, ["a"])
        self.assertEqual(res["tasks"]["a"]["status"], "needs-approval")
        self.assertEqual(self.provider.calls, [])

    def test_runs_that_cannot_be_retried_say_why(self):
        r = self.orch().run(PLAN)
        with self.assertRaises(BubsError) as cm:
            recovery.retry_plan(self.db, r["id"])
        self.assertIn("only interrupted, partial or cancelled", str(cm.exception))
        with self.assertRaises(BubsError):
            recovery.retry_plan(self.db, "nope")


class DamagedRecordTest(Base):
    def insert_running(self, plan_json, rid="dmg1"):
        self.db.x("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES (?,?,?,?,?,?,?)",
                  (rid, "g", "mock", "m", "running", "2026-01-01T00:00:00+00:00", plan_json))
        return rid

    def test_task_with_no_saved_row_is_recovered_and_retried_from_the_start(self):
        rid = self.insert_running(json.dumps(PLAN))
        self.db.x("INSERT INTO run_tasks(run_id, task_id, role, status, attempts, output) VALUES (?,?,?,?,?,?)",
                  (rid, "a", "researcher", "done", 1, "OUTPUT of a"))
        self.assertEqual(recovery.recover(self.db), [rid])      # no heartbeat at all counts as stopped
        rows = self.rows(rid)
        self.assertEqual({t: rows[t]["status"] for t in "abc"}, {"a": "done", "b": "interrupted", "c": "interrupted"})
        p = recovery.retry_plan(self.db, rid)
        self.assertEqual(p["reuse"], ["a"])

    def test_damaged_plan_is_still_marked_interrupted_but_not_retried(self):
        rid = self.insert_running("{not json")
        self.assertEqual(recovery.recover(self.db), [rid])
        self.assertEqual(self.status(rid), "interrupted")
        with self.assertRaises(BubsError) as cm:
            recovery.retry_plan(self.db, rid)
        self.assertIn("damaged", str(cm.exception))
        for bad in ('{"tasks": []}', '{"tasks": [{"id": "a"}]}', '{"tasks": [{"id": "a", "role": "r", "task": "t", "deps": ["zz"]}]}'):
            self.db.x("UPDATE runs SET plan_json = ? WHERE id = ?", (bad, rid))
            with self.assertRaises(BubsError):
                recovery.retry_plan(self.db, rid)

    def test_saved_rows_for_unknown_tasks_are_ignored_and_reported(self):
        rid = self.insert_running(json.dumps(PLAN))
        self.db.x("INSERT INTO run_tasks(run_id, task_id, role, status, attempts) VALUES (?,?,?,?,?)",
                  (rid, "ghost", "researcher", "done", 1))
        recovery.recover(self.db)
        self.assertEqual(recovery.retry_plan(self.db, rid)["ignored_records"], ["ghost"])

    def test_run_left_running_by_an_older_release_is_recovered_after_the_migration(self):
        old = os.path.join(app_helpers.APP, "tests", "fixtures", "db-2.0.0a3.db")
        path = os.path.join(self.tmp, "old.db")
        shutil.copy(old, path)
        c = sqlite3.connect(path)
        c.execute("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES (?,?,?,?,?,?,?)",
                  ("old1", "g", "mock", "m", "running", "2026-01-01T00:00:00+00:00", json.dumps(PLAN)))
        c.commit()
        c.close()
        db = Database(path)          # migrates to the new schema first
        try:
            self.assertEqual(recovery.recover(db), ["old1"])
            self.assertEqual(db.q("SELECT status, retries FROM runs WHERE id = 'old1'")[0][:], ("interrupted", 0))
        finally:
            db.close()


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-rec-cli-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        os.makedirs(os.environ["BUBS_HOME"])
        self.path = os.path.join(os.environ["BUBS_HOME"], "bubs.db")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def interrupted_run(self, side_effect=False):
        db = Database(self.path)
        plan = json.loads(json.dumps(PLAN))
        plan["tasks"][1]["side_effect"] = side_effect
        db.x("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES (?,?,?,?,?,?,?)",
             ("int1", "g", "mock", "m", "running", "2026-01-01T00:00:00+00:00", json.dumps(plan)))
        db.x("INSERT INTO run_tasks(run_id, task_id, role, status, attempts, output) VALUES (?,?,?,?,?,?)",
             ("int1", "a", "researcher", "done", 1, "OUTPUT of a"))
        db.close()
        return "int1"


class CliTest(Home):
    def run_cli(self, *argv, answers=()):
        out, it = [], iter(answers)
        code = cli.main(list(argv), ask=lambda q: next(it), say=out.append)
        return code, "\n".join(out)

    def test_runs_lists_recovered_runs_and_retry_previews_then_asks(self):
        rid = self.interrupted_run()
        code, out = self.run_cli("runs")
        self.assertIn("int1  interrupted", out)
        self.assertIn("Marked interrupted at this start: int1", out)
        code, out = self.run_cli("retry", rid, "--preview")
        self.assertEqual(code, 0)
        self.assertIn("Reused as saved: a", out)
        self.assertIn("b finance: was interrupted", out)
        code, out = self.run_cli("retry", rid, answers=["no"])
        self.assertEqual(code, 1)
        self.assertIn("Nothing was run", out)
        code, out = self.run_cli("retry", rid, answers=["RETRY"])
        self.assertEqual(code, 0, out)
        self.assertIn("Status: ok", out)

    def test_retry_yes_skips_the_typed_confirmation_but_never_an_approval(self):
        rid = self.interrupted_run(side_effect=True)
        code, out = self.run_cli("retry", rid, "--yes", answers=["n"])   # "n" answers the side-effect prompt
        self.assertEqual(code, 0, out)
        self.assertIn("needs approval", out)


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class WebTest(Home):
    def test_preview_then_confirm_once(self):
        rid = self.interrupted_run()
        from bubs_app.server import create_app
        app = create_app(token="t", person="p-t")
        try:
            c, h = TestClient(app), {"x-bubs-token": "t", "x-bubs-person": "p-t"}
            p = c.get(f"/api/runs/{rid}/retry", headers=h)
            self.assertEqual(p.status_code, 200, p.text)
            p = p.json()
            self.assertEqual(([t["id"] for t in p["retry"]], p["reuse"]), (["b", "c"], ["a"]))
            self.assertEqual(c.post(f"/api/runs/{rid}/retry", headers=h, json={"token": "wrong"}).status_code, 409)
            self.assertEqual(c.post(f"/api/runs/{rid}/retry", headers=h, json={}).status_code, 400)
            self.assertEqual(c.post(f"/api/runs/{rid}/retry", headers=h, json={"token": p["token"]}).status_code, 200)
            again = c.post(f"/api/runs/{rid}/retry", headers=h, json={"token": p["token"]})
            self.assertEqual(again.status_code, 409)                   # a double click starts nothing more
            for _ in range(200):
                r = c.get(f"/api/runs/{rid}", headers=h).json()
                if r["status"] not in ("running", "starting"):
                    break
                time.sleep(0.05)
            self.assertEqual(r["status"], "ok")
            self.assertEqual(r["retries"], 1)
            self.assertEqual(sorted(x["task_id"] for x in r["attempt_history"]), ["b", "c"])
            self.assertIn("previewRetry", c.get("/").text)
            ok = c.get(f"/api/runs/{rid}/retry", headers=h)
            self.assertEqual(ok.status_code, 409)                      # finished now: nothing to retry
        finally:
            app.state.bubs.close()


if __name__ == "__main__":
    unittest.main()
