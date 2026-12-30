"""The pet food run (Bubs Desktop snap with app 2.0.0b24, Anthropic Opus 5.5, restricted mode, task_timeout
180 s) built no code: the developer's write of src/server.js waited for a person's yes that never came, the
task's time ran out while it waited (one limit for the whole task, about 6 minutes), the two code tasks after
it were skipped, and the audit called the unanswered question "deny-by-user". The architect's revision failed
the same way. In the b23 cafe run a Haiku developer that kept writing files also ran out of that one limit.

So a task's limit now counts from its latest progress (a call, streamed text, a tool), waiting for a person
does not count, a hung call still times out, and only a real no is logged as a denial. Local fakes only."""
import os
import threading
import time
import unittest

from test_app_core_starts import tool_call
from test_app_provider_correctness import RunBase
from bubs_core import tools as T
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock


def audit(db, action="approve"):
    return [r[0] for r in db.q("SELECT decision FROM audit WHERE action = ? ORDER BY id", (action,))]


class ProgressKeepsATaskAlive(RunBase):
    def test_a_task_that_keeps_writing_files_is_not_stopped_by_the_old_whole_task_limit(self):
        # task_timeout 1 s, no retries: the old limit for the whole task was 1 + 1 = 2 s. Eight steps of
        # 0.35 s each take about 2.8 s, every one well inside the 1 s limit for one call. (It was 0.25 s steps
        # against 0.4 s, and a busy Windows runner took longer than that over one step: PR 155.)
        def answer(req):
            time.sleep(0.35)
            if "ROLE: developer" not in req.messages[0]["content"]:
                return "done"
            steps = sum(1 for m in req.messages if m["role"] == "tool")
            return tool_call(f"src/part{steps}.js", f"exports.p{steps} = 1;\n", steps) if steps < 7 else "Built it."
        o = self.orch(Mock(responder=answer), task_timeout=1.0, task_retries=0)
        o.task_timeout = 1.0
        t0 = time.monotonic()
        r = o.run({"goal": "Write seven small files", "tasks": [{"id": "t2", "role": "developer", "task": "core"}]})
        self.assertGreater(time.monotonic() - t0, 2.2)            # longer than the old limit for the whole task
        self.assertEqual(r["tasks"]["t2"]["status"], "done", r["tasks"]["t2"])
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "ws", "src", "part6.js")))

    def test_a_call_that_hangs_with_no_progress_still_times_out(self):
        release = threading.Event()
        self.addCleanup(release.set)

        def answer(req):
            release.wait(30)
            return "late"
        o = self.orch(Mock(responder=answer), task_timeout=0.4, task_retries=0)
        o.task_timeout = 0.4
        t0 = time.monotonic()
        r = o.run({"goal": "g", "tasks": [{"id": "t2", "role": "developer", "task": "core"}]})
        self.assertLess(time.monotonic() - t0, 20)
        self.assertEqual((r["tasks"]["t2"]["status"], r["tasks"]["t2"]["reason"]), ("failed", "timed out"))


class WaitingForAPersonDoesNotCount(RunBase):
    def setUp(self):
        super().setUp()
        self.tools = T.builtin(T.Registry(self.db, "restricted"), os.path.join(self.tmp, "ws"), self.store)

    def dev(self, req):
        if "ROLE: developer" not in req.messages[0]["content"]:
            return "done"
        if not any(m["role"] == "tool" for m in req.messages):
            return tool_call("src/server.js", "require('express');\n")
        return "Wrote the server."

    def test_a_slow_yes_does_not_time_the_task_out(self):
        def approver(tool, args, should_stop):
            end = time.monotonic() + 1.5           # the person takes longer than the task's whole limit
            while time.monotonic() < end:
                if should_stop():
                    return False
                time.sleep(0.05)
            return True
        self.tools.approver = approver
        o = self.orch(Mock(responder=self.dev), task_timeout=0.3, task_retries=0)
        o.task_timeout = 0.3
        r = o.run({"goal": "Write the server", "tasks": [{"id": "t2", "role": "developer", "task": "server"}]})
        self.assertEqual(r["tasks"]["t2"]["status"], "done", r["tasks"]["t2"])
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "ws", "src", "server.js")))
        self.assertEqual(audit(self.db), ["allow"])

    def test_an_unanswered_question_is_not_logged_as_a_no(self):
        self.tools.approver = lambda tool, args, should_stop: None
        r = self.orch(Mock(responder=self.dev)).run(
            {"goal": "Write the server", "tasks": [{"id": "t2", "role": "developer", "task": "server"}]})
        self.assertEqual(audit(self.db), ["no-answer"])
        self.assertNotIn("deny-by-user", audit(self.db, "tool"))
        # It saved nothing, so it is not done (2.0.0b31: the b30 admin-panel task was).
        self.assertEqual(r["tasks"]["t2"]["status"], "unfinished")
        self.assertIn("not allowed or not answered", r["tasks"]["t2"]["reason"])

    def test_a_task_stopped_while_asking_is_logged_as_stopped(self):
        o = self.orch(Mock(responder=self.dev))

        def approver(tool, args, should_stop):
            o.cancelled.set()
            return False
        self.tools.approver = approver
        o.run({"goal": "Write the server", "tasks": [{"id": "t2", "role": "developer", "task": "server"}]})
        self.assertEqual(audit(self.db), ["stopped"])

    def test_a_real_no_is_still_a_no(self):
        self.tools.approver = lambda tool, args, should_stop: False
        self.orch(Mock(responder=self.dev)).run(
            {"goal": "Write the server", "tasks": [{"id": "t2", "role": "developer", "task": "server"}]})
        self.assertEqual(audit(self.db), ["deny-by-user"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "ws", "src", "server.js")))


class RegistryWaitingHook(RunBase):
    def test_waiting_is_called_around_the_question_only(self):
        reg = T.builtin(T.Registry(self.db, "restricted"), os.path.join(self.tmp, "ws"), self.store)
        calls = []
        reg.approver = lambda tool, args: calls.append("asked") or True
        out = reg.call("write_file", {"path": "x.txt", "content": "x"}, waiting=calls.append)
        self.assertIn("result", out)
        self.assertEqual(calls, [True, "asked", False])
        calls.clear()
        reg.call("read_file", {"path": "x.txt"}, waiting=calls.append)
        self.assertEqual(calls, [])                                # nothing to ask, nothing to wait for



try:
    import fastapi  # noqa: F401
    HAVE_WEB = True
except ImportError:
    HAVE_WEB = False


@unittest.skipUnless(HAVE_WEB, "the web app's packages aren't installed")
class UnansweredCards(RunBase):
    def test_a_card_nobody_answers_returns_none_and_a_stopped_task_returns_false(self):
        from bubs_app.server import Approvals
        a = Approvals(timeout=0.3)
        self.assertIsNone(a.ask("tool", "write_file (write)", {}))
        self.assertEqual(a.ask("tool", "write_file (write)", {}, scoped=True), (None, None))
        self.assertIs(a.ask("tool", "write_file (write)", {}, should_stop=lambda: True), False)


if __name__ == "__main__":
    unittest.main()
