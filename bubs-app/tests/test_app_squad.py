"""The squad view (bubs_core/squad.py, GET /api/squad): real rows only, the plugin widget's shape, token."""
import json
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import squad
from bubs_core.app import Bubs

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


class SquadSnapshot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-squad-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp
        self.b = Bubs()

    def tearDown(self):
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_run(self, rid, status, tasks, usage=(), at="2026-12-24T10:00:00+00:00"):
        plan = {"goal": f"goal {rid}", "tasks": [{"id": t[0], "role": t[1], "task": f"do {t[0]}"} for t in tasks]}
        self.b.db.x("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES (?,?,?,?,?,?,?)",
                    (rid, plan["goal"], "mock", "mock-1", status, at, json.dumps(plan)))
        for tid, role, st in tasks:
            self.b.db.x("INSERT INTO run_tasks(run_id, task_id, role, status) VALUES (?,?,?,?)", (rid, tid, role, st))
        for tid, kind, i, o in usage:
            self.b.db.x("INSERT INTO usage(run_id, task_id, provider, model, kind, input_tokens, output_tokens, at)"
                        " VALUES (?,?,?,?,?,?,?,?)", (rid, tid, "mock", "mock-1", kind, i, o, at))
        self.b.db.x("INSERT INTO trace(run_id, at, event, detail) VALUES (?,?,?,?)",
                    (rid, at, "task_end", json.dumps({"task": tasks[0][0], "status": "done"})))

    def test_no_runs_is_an_empty_squad_not_a_made_up_one(self):
        d = squad.snapshot(self.b)
        self.assertIsNone(d["run"])
        self.assertEqual(d["tasks"], [])
        self.assertEqual(d["metrics"]["tokens_used"], 0)
        self.assertTrue(all(a["state"] == "idle" and a["tokens"] == 0 for a in d["agents"].values()))
        # every role card is on the roster, plus the Captain
        self.assertIn("manager", d["roster"])
        self.assertEqual(set(d["roster"]) - {"manager"}, set(self.b.catalog.roles()))

    def test_states_tokens_and_efficiency_come_from_the_rows(self):
        self.add_run("r1", "ok", [("t1", "researcher", "verified"), ("t2", "critic", "failed")],
                     usage=[("t1", "actual", 1000, 200), ("t2", "estimated", 500, 0), ("synthesis", "actual", 300, 0)])
        d = squad.snapshot(self.b)
        a = d["agents"]
        self.assertEqual((a["researcher"]["state"], a["researcher"]["tokens"], a["researcher"]["tokens_kind"]),
                         ("done", 1200, "actual"))
        self.assertEqual((a["critic"]["state"], a["critic"]["tokens"], a["critic"]["tokens_kind"]),
                         ("error", 500, "estimated"))
        self.assertEqual((a["manager"]["state"], a["manager"]["tokens"]), ("done", 300))
        self.assertEqual(a["researcher"]["task"], "t1: do t1")
        m = d["metrics"]
        self.assertEqual((m["tokens_used"], m["tokens_kind"], m["tasks_done"], m["tasks_total"]), (2000, "mixed", 1, 2))
        self.assertEqual(m["efficiency"], 5.0)        # 1 done / (2000 / 10000), the plugin's formula
        self.assertEqual(d["events"][0]["msg"], "t1: task end · status done")

    def test_the_running_run_wins_and_a_stopped_queue_is_idle(self):
        self.add_run("old", "ok", [("t1", "marketer", "queued")], at="2026-12-24T09:00:00+00:00")
        self.add_run("new", "running", [("t1", "developer", "running"), ("t2", "critic", "queued")],
                     at="2026-12-24T11:00:00+00:00")
        d = squad.snapshot(self.b, running_id="new")
        self.assertEqual(d["run"]["id"], "new")
        self.assertEqual(d["agents"]["developer"]["state"], "working")
        self.assertEqual(d["agents"]["critic"]["state"], "thinking")
        self.assertEqual(d["agents"]["manager"]["state"], "working")
        # once the run has stopped, its queued task never ran: idle, not "thinking"
        self.b.db.x("UPDATE runs SET status = 'cancelled' WHERE id = 'new'")
        d = squad.snapshot(self.b)
        self.assertEqual(d["run"]["id"], "new")
        self.assertEqual(d["agents"]["critic"]["state"], "idle")
        self.assertEqual(d["agents"]["manager"]["task"], "run cancelled")

    def test_a_role_removed_since_the_run_still_shows(self):
        self.add_run("r1", "ok", [("t1", "gone-role", "done")])
        d = squad.snapshot(self.b)
        self.assertEqual(d["agents"]["gone-role"]["state"], "done")
        self.assertEqual(d["roster"]["gone-role"]["team"], "custom")


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class SquadRoute(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-squad-web-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.c = TestClient(self.app)

    def tearDown(self):
        self.app.state.bubs.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_needs_the_token(self):
        self.assertEqual(self.c.get("/api/squad").status_code, 401)
        self.assertEqual(self.c.get("/api/squad", headers={"x-bubs-token": "wrong"}).status_code, 401)

    def test_answers_after_a_real_run(self):
        h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}
        r = self.c.get("/api/squad", headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["source"], "bubs-app")
        self.assertIsNone(r.json()["run"])
        self.app.state.bubs.run("Write a tagline for a chai shop")
        d = self.c.get("/api/squad", headers=h).json()
        self.assertEqual(d["goal"], "Write a tagline for a chai shop")
        self.assertGreater(d["metrics"]["tasks_total"], 0)
        self.assertGreater(d["metrics"]["tokens_used"], 0)
        self.assertEqual(d["attention"]["pending_approvals"], 0)
        for key in ("goal", "metrics", "agents", "tasks", "events", "roster"):   # the widget's status.json keys
            self.assertIn(key, d)


if __name__ == "__main__":
    unittest.main()
