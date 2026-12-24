"""An empty or garbled model answer is never recorded as a finished task: it is retried, then failed."""
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator, unusable
from bubs_core.providers import make
from bubs_core.usage import Ledger


class UnusableTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-junk-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_with(self, responder):
        o = Orchestrator(Catalog(), make("mock", responder=responder), self.db, MemoryStore(self.db), Ledger(self.db))
        return o.run({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "look"}]})

    def test_empty_answer_fails_the_task(self):
        r = self.run_with(lambda req: "   \n")
        self.assertEqual(r["tasks"]["a"]["status"], "failed")
        self.assertIn("empty answer", r["tasks"]["a"]["reason"])
        self.assertNotEqual(r["status"], "ok")

    def test_garbage_answer_fails_the_task(self):
        r = self.run_with(lambda req: "\x00\x1b[2J" + "\udfff\ue000\x07" * 50)
        self.assertEqual(r["tasks"]["a"]["status"], "failed")
        self.assertNotEqual(r["status"], "ok")

    def test_a_bad_answer_is_retried(self):
        calls = []
        def responder(req):
            calls.append(1)
            return "" if len(calls) == 1 else "A real answer."
        r = self.run_with(responder)
        self.assertEqual(r["tasks"]["a"]["status"], "done")
        self.assertEqual(r["tasks"]["a"]["attempts"], 2)

    def test_ordinary_text_is_usable(self):
        for t in ("ok", "Résumé — naïve café ✓ 🙂", "日本語のテキストです。" * 5, "line\n\tindented\r\n", "x"):
            self.assertIsNone(unusable(t), t)
        self.assertIsNotNone(unusable(""))
        self.assertIsNotNone(unusable("abc\x00def"))


if __name__ == "__main__":
    unittest.main()


class PlanningDeadlineTest(unittest.TestCase):
    setUp, tearDown = UnusableTest.setUp, UnusableTest.tearDown

    def test_a_stalled_planning_call_falls_back_to_bubs_own_plan(self):
        import time
        def responder(req):
            if req.system and "roles" in req.system.lower():
                time.sleep(4)               # a provider that ignores its timeout
                return "{}"
            return "A real answer."
        o = Orchestrator(Catalog(), make("mock", responder=responder), self.db, MemoryStore(self.db), Ledger(self.db),
                         task_timeout=0.5)
        t0 = time.monotonic()
        p = o.plan("Write a short note")
        self.assertLess(time.monotonic() - t0, 3)
        self.assertIn("couldn't plan", p.get("note", ""))


class StorageErrorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-lock-")
        self.path = os.path.join(self.tmp, "bubs.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_long_lock_gives_a_plain_message(self):
        import sqlite3
        from bubs_core import BubsError, db as dbmod
        old = dbmod.BUSY_SECONDS
        dbmod.BUSY_SECONDS = 0.2
        try:
            d = dbmod.Database(self.path)
            other = sqlite3.connect(self.path, isolation_level=None)
            other.execute("BEGIN EXCLUSIVE")
            try:
                with self.assertRaises(BubsError) as cm:
                    d.x("INSERT INTO settings(key, value) VALUES ('k', 'v')")
                self.assertIn("busy", str(cm.exception))
                self.assertIsInstance(cm.exception, sqlite3.OperationalError)   # old handlers still catch it
            finally:
                other.execute("ROLLBACK")
                other.close()
            d.x("INSERT INTO settings(key, value) VALUES ('k', 'v')")             # works once the lock is gone
            d.close()
        finally:
            dbmod.BUSY_SECONDS = old

    def test_other_sqlite_errors_are_unchanged(self):
        import sqlite3
        from bubs_core.db import Database, StorageError
        d = Database(self.path)
        with self.assertRaises(sqlite3.OperationalError) as cm:
            d.q("SELECT * FROM no_such_table")
        self.assertNotIsInstance(cm.exception, StorageError)
        d.close()
