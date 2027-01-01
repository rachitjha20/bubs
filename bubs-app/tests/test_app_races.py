"""2.0.0a3: a cancel or timeout can never let a late provider response start a tool or an approval;
approval answers must be real booleans; tool rules and settings are validated whole and persist."""
import os
import shutil
import tempfile
import threading
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError
from bubs_core import tools as T
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import Result, Usage, make
from bubs_core.usage import Ledger

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):   # RuntimeError: Starlette 1.x without its test client package (httpx2)
    HAVE_WEB = False


def plan(*tasks):
    return {"goal": "g", "tasks": [dict(t) for t in tasks]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-race-")
        self.db = Database(os.path.join(self.tmp, "b.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)
        self.ran = []
        self.reg = T.Registry(self.db, "full")
        self.reg.register(T.Tool("touch", "test tool", {"type": "object", "properties": {}}, "read",
                                 lambda: self.ran.append("executed") or "ok"))
        self.reg.register(T.Tool("risky", "needs a yes", {"type": "object", "properties": {}}, "external",
                                 lambda: self.ran.append("risky") or "ok"))

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder, **kw):
        self.provider = make("mock", responder=responder)
        return Orchestrator(Catalog(), self.provider, self.db, self.store, self.ledger, self.reg, **kw)

    def run_bg(self, o, p):
        out = {}
        th = threading.Thread(target=lambda: out.update(o.run(p)))
        th.start()
        return th, out


class CancelRaceTest(Base):
    def blocked_tool_reply(self, release, inflight, tool="touch"):
        def responder(req):
            inflight.set()
            release.wait(5)
            return Result("", Usage(), tool_calls=[{"id": "1", "name": tool, "arguments": {}}])
        return responder

    def test_cancel_during_provider_call_blocks_the_returned_tool_call(self):
        release, inflight = threading.Event(), threading.Event()
        o = self.orch(self.blocked_tool_reply(release, inflight))
        th, out = self.run_bg(o, plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertTrue(inflight.wait(5))
        o.cancel()
        th.join(5)                      # the run stops waiting without the provider returning
        self.assertEqual(out["status"], "cancelled")
        release.set()                   # now the late response arrives with a tool call
        time.sleep(0.5)
        self.assertEqual(self.ran, [])
        self.assertTrue(self.db.q("SELECT * FROM trace WHERE event = 'stopped'"))
        self.assertEqual(out["tasks"]["a"]["status"], "cancelled")

    def test_timeout_then_late_tool_call_never_runs(self):
        release, inflight = threading.Event(), threading.Event()
        o = self.orch(self.blocked_tool_reply(release, inflight), task_timeout=0.3, task_retries=0)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertEqual((r["tasks"]["a"]["status"], r["tasks"]["a"]["reason"]), ("failed", "timed out"))
        release.set()
        time.sleep(0.5)
        self.assertEqual(self.ran, [])

    def test_cancel_between_tool_calls(self):
        o = None

        def responder(req):
            if any(m["role"] == "tool" for m in req.messages):
                return "done"
            return Result("", Usage(), tool_calls=[{"id": "1", "name": "touch", "arguments": {}},
                                                   {"id": "2", "name": "touch", "arguments": {}}])
        o = self.orch(responder)
        self.reg.tools["touch"].fn = lambda: (self.ran.append("executed"), o.cancel(), "ok")[2]
        r = o.run(plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertEqual(self.ran, ["executed"])          # the second call was stopped
        self.assertEqual(r["tasks"]["a"]["status"], "cancelled")

    def test_cancel_while_waiting_for_tool_approval(self):
        asked = threading.Event()
        o = None

        def approver(tool, args, should_stop):
            asked.set()
            while not should_stop():                       # a UI that never answers
                time.sleep(0.05)
            return True                                    # even a late "yes" must not run the tool
        self.reg.approver = approver
        o = self.orch(lambda req: "done" if any(m["role"] == "tool" for m in req.messages) else
                      Result("", Usage(), tool_calls=[{"id": "1", "name": "risky", "arguments": {}}]))
        th, out = self.run_bg(o, plan({"id": "a", "role": "researcher", "task": "x"}))
        self.assertTrue(asked.wait(5))
        o.cancel()
        th.join(5)
        time.sleep(0.3)
        self.assertEqual(self.ran, [])

    def test_cancel_while_waiting_for_side_effect_approval(self):
        asked = threading.Event()
        o = None

        def approver(task):
            asked.set()
            o.cancel()
            return True
        o = self.orch(lambda req: "ok", approver=approver)
        r = o.run(plan({"id": "a", "role": "marketer", "task": "post", "side_effect": True}))
        self.assertEqual(r["tasks"]["a"]["status"], "cancelled")
        self.assertEqual(self.provider.calls, [])

    def test_only_a_real_true_approves(self):
        for answer in ("yes", 1, "false", None):
            self.reg.approver = lambda tool, args, a=answer: a
            self.assertIn("error", self.reg.call("risky", {}))
        self.assertEqual(self.ran, [])


class PersistenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-persist-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp

    def tearDown(self):
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_tool_rules_survive_restart_and_bad_requests_change_nothing(self):
        from bubs_core.app import Bubs
        b = Bubs()
        b.set_tool_settings(rules={"write_file": "deny"})
        with self.assertRaises(BubsError):
            b.set_tool_settings(mode="full", rules={"read_file": "deny", "rm_rf": "allow"})
        self.assertNotIn("read_file", b.tools.rules)      # the valid half was not applied either
        self.assertEqual(b.tools.mode, "restricted")
        b.close()
        b = Bubs()
        self.assertEqual(b.tools.rules, {"write_file": "deny"})
        self.assertEqual(b.tools.decision(b.tools.tools["write_file"]), "deny")
        b.set_tool_settings(rules={"write_file": None})
        b.close()
        b = Bubs()
        self.assertEqual(b.tools.rules, {})
        b.close()

    def test_settings_are_validated_whole(self):
        from bubs_core.app import Bubs
        b = Bubs()
        for bad in ({"parallel": 0}, {"parallel": "4"}, {"budget_tokens": 10}, {"task_timeout": True},
                    {"provider": "skynet"}, {"base_url": "ftp://x"}, {"host": "0.0.0.0"},
                    {"budget_tokens": 5000, "parallel": 99}):
            with self.assertRaises(BubsError, msg=bad):
                b.update_settings(bad)
        self.assertEqual(b.orch.budget, 12000)            # nothing from the mixed request was applied
        self.assertEqual(b.update_settings({"parallel": 2})["parallel"], 2)
        self.assertEqual(b.orch.parallel, 2)
        b.close()


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class ApprovalApiTest(unittest.TestCase):
    def test_allow_must_be_a_json_boolean(self):
        from bubs_app.server import Approvals
        a = Approvals(timeout=5)
        got = {}
        th = threading.Thread(target=lambda: got.update(v=a.ask("tool", "x", {})))
        th.start()
        for _ in range(50):
            if a.list():
                break
            time.sleep(0.02)
        aid = a.list()[0]["id"]
        for bad in ("false", "true", 0, 1, None):
            with self.assertRaises(ValueError):
                a.answer(aid, bad)
        self.assertTrue(a.answer(aid, False))
        th.join(2)
        self.assertIs(got["v"], False)

    def test_endpoint_rejects_non_booleans(self):
        tmp = tempfile.mkdtemp(prefix="bubs-api-")
        old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = tmp
        try:
            from bubs_app.server import create_app
            app = create_app(token="t", person="p-t")
            c = TestClient(app)
            h = {"x-bubs-token": "t", "x-bubs-person": "p-t"}
            pend = {}
            th = threading.Thread(target=lambda: pend.update(v=app.state.approvals.ask("tool", "x", {})))
            th.start()
            for _ in range(50):
                if app.state.approvals.list():
                    break
                time.sleep(0.02)
            aid = app.state.approvals.list()[0]["id"]
            for body in ({"allow": "false"}, {"allow": 1}, {"allow": None}, {}):
                self.assertEqual(c.post(f"/api/approvals/{aid}", headers=h, json=body).status_code, 400, body)
            self.assertEqual(c.post(f"/api/approvals/{aid}", headers=h, json={"allow": True}).status_code, 200)
            th.join(2)
            self.assertIs(pend["v"], True)
            r = c.put("/api/tools", headers=h, json={"rules": {"nope": "allow"}})
            self.assertEqual(r.status_code, 400)
            r = c.put("/api/tools", headers=h, json={"rules": {"read_file": "deny"}, "mode": "bogus"})
            self.assertEqual(r.status_code, 400)
            self.assertEqual(c.get("/api/tools", headers=h).json()["rules"], {})
            self.assertEqual(c.put("/api/settings", headers=h, json={"parallel": 0}).status_code, 400)
            app.state.bubs.close()
        finally:
            if old is None:
                os.environ.pop("BUBS_HOME", None)
            else:
                os.environ["BUBS_HOME"] = old
            shutil.rmtree(tmp, ignore_errors=True)
