"""Upgrade, backup and restore. The fixtures in tests/fixtures/ were written by the real code of earlier
releases (tools/make_upgrade_fixtures.py runs each release from git), so these tests open genuine old
files: two memories (one in Hindi), memory switches, one finished run, and from 2.0.0a3 a tool rule."""
import hashlib
import os
import shutil
import sqlite3
import tempfile
import unittest
import unittest.mock as mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, backup
from bubs_core.db import Database
from bubs_core.memory import MemoryStore

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
RELEASES = ("2.0.0a1", "2.0.0a2", "2.0.0a3", "2.0.0a7")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-upg-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fixture(self, version):
        dest = os.path.join(self.tmp, f"{version}.db")
        shutil.copyfile(os.path.join(FIXTURES, f"db-{version}.db"), dest)
        return dest


class UpgradeTest(Home):
    def check_upgraded(self, path, version):
        from bubs_core.app import Bubs
        b = Bubs(db_path=path, approver=lambda t: True)
        try:
            self.assertEqual(b.db.version(), backup.latest_schema(), version)
            rows = b.db.q("SELECT version FROM schema_version ORDER BY version")
            self.assertEqual([r[0] for r in rows], list(range(1, backup.latest_schema() + 1)))
            texts = sorted(m["content"] for m in b.store.list())
            self.assertEqual(len(texts), 2, version)
            self.assertIn("हिंदी में उत्तर दें", texts[0] + texts[1])
            self.assertTrue(b.store.search("Razorpay"), version)          # the search index came along
            self.assertEqual(len(b.db.q("SELECT id FROM runs")), 1)
            self.assertTrue(b.db.q("SELECT * FROM run_tasks"))
            self.assertEqual(b.store.setting("learning"), "false", version)  # a switch the user turned off stays off
            if version >= "2.0.0a3":
                self.assertEqual(b.tools.rules, {"write_file": "deny"})
            self.assertTrue(b.store.integrity()["ok"])
            mid = b.store.list()[0]["id"]
            b.store.delete(mid)                                              # triggers still work on old rows
            self.assertEqual(len(b.store.list()), 1)
            self.assertEqual(b.run("Check it again", team="core", size="solo")["status"], "ok")
        finally:
            b.close()

    def test_every_earlier_release_upgrades_and_keeps_its_data(self):
        for v in RELEASES:
            with self.subTest(version=v):
                self.check_upgraded(self.fixture(v), v)

    def test_fixtures_are_what_they_claim(self):
        expected = {"2.0.0a1": 2, "2.0.0a2": 3, "2.0.0a3": 3, "2.0.0a7": 3}
        for v in RELEASES:
            c = sqlite3.connect(os.path.join(FIXTURES, f"db-{v}.db"))
            try:
                self.assertEqual(c.execute("SELECT MAX(version) FROM schema_version").fetchone()[0], expected[v])
            finally:
                c.close()

    def test_reopening_is_idempotent(self):
        p = self.fixture("2.0.0a1")
        Database(p).close()
        db = Database(p)
        self.assertEqual(len(db.q("SELECT * FROM schema_version")), backup.latest_schema())
        db.close()

    def test_failed_migration_rolls_back_and_leaves_the_file_usable(self):
        p = self.fixture("2.0.0a1")
        broken = os.path.join(self.tmp, "migrations")
        shutil.copytree(os.path.join(app_helpers.APP, "bubs_core", "migrations"), broken)
        with open(os.path.join(broken, "003_settings.sql"), "a", encoding="utf-8") as f:
            f.write("\nCREATE TABLE memories (x);\n")                      # fails: table exists
        with mock.patch("bubs_core.db.MIGRATIONS", broken):
            with self.assertRaises(BubsError):
                Database(p)
        c = sqlite3.connect(p)
        self.assertEqual(c.execute("SELECT MAX(version) FROM schema_version").fetchone()[0], 2)
        self.assertNotIn("summarize_runs", {r[0] for r in c.execute("SELECT key FROM settings")})
        c.close()
        self.check_upgraded(p, "2.0.0a1")                                  # the real migrations still apply

    def test_a_newer_database_is_refused_not_damaged(self):
        p = self.fixture("2.0.0a3")
        c = sqlite3.connect(p)
        c.execute("INSERT INTO schema_version VALUES (99, '099_future.sql', datetime('now'))")
        c.commit()
        c.close()
        before = sha(p)
        with self.assertRaises(BubsError) as e:
            Database(p)
        self.assertIn("newer Bubs", str(e.exception))
        self.assertEqual(sha(p), before)


class BackupRestoreTest(Home):
    def setUp(self):
        super().setUp()
        self.live = os.path.join(self.tmp, "home", "bubs.db")
        os.makedirs(os.path.dirname(self.live), exist_ok=True)
        self.store = MemoryStore(self.live)
        self.store.add("Ship on Fridays only after QA", "decision", "global", "user")

    def tearDown(self):
        try:
            self.store.db.close()
        except Exception:
            pass
        super().tearDown()

    def test_backup_is_a_new_checked_file_with_a_manifest(self):
        m = backup.backup(self.store.db)
        self.assertTrue(m["path"].startswith(backup.backups_dir()))
        self.assertEqual((m["counts"]["memories"], m["schema"], m["encrypted"]), (1, backup.latest_schema(), False))
        self.assertEqual(m["sha256"], sha(m["path"]))
        self.assertFalse(os.path.exists(m["path"] + "-wal"))
        if os.name == "posix":
            self.assertEqual(os.stat(m["path"]).st_mode & 0o777, 0o600)
        with self.assertRaises(BubsError):
            backup.backup(self.store.db, m["path"])                      # never over an existing file
        self.assertEqual(backup.verify(m["path"])["counts"]["memories"], 1)
        self.assertEqual([b["path"] for b in backup.list_backups()], [m["path"]])

    def test_backup_while_writing_is_consistent(self):
        import threading
        stop = threading.Event()

        def writer():
            i = 0
            while not stop.is_set():
                self.store.add(f"Note number {i} about the launch plan", "fact", "global", "user")
                i += 1
        th = threading.Thread(target=writer)
        th.start()
        try:
            paths = [backup.backup(self.store.db)["path"] for _ in range(3)]
        finally:
            stop.set()
            th.join(5)
        for p in paths:
            self.assertEqual(backup.verify(p)["integrity"], "ok")

    def test_restore_replaces_and_keeps_the_previous_database(self):
        m = backup.backup(self.store.db)
        self.store.add("Added after the backup", "fact", "global", "user")
        gone = self.store.list(category="decision")[0]["id"]
        self.store.delete(gone)
        self.store.db.close()
        done = backup.restore(m["path"], self.live)
        restored = MemoryStore(self.live)
        try:
            texts = [x["content"] for x in restored.list()]
            self.assertEqual(texts, ["Ship on Fridays only after QA"])   # deleted text comes back, as documented
            self.assertTrue(restored.search("Fridays"))
        finally:
            restored.db.close()
        prev = MemoryStore(done["previous"])
        try:
            self.assertEqual([x["content"] for x in prev.list()], ["Added after the backup"])
        finally:
            prev.db.close()

    def test_restore_of_an_old_release_upgrades_the_copy(self):
        self.store.db.close()
        old = os.path.join(self.tmp, "old.db")
        shutil.copyfile(os.path.join(FIXTURES, "db-2.0.0a1.db"), old)
        before = sha(old)
        done = backup.restore(old, self.live)
        self.assertEqual((done["schema_before"], done["schema"]), (2, backup.latest_schema()))
        self.assertEqual(sha(old), before)                               # the backup itself is never modified
        db = Database(self.live)
        try:
            self.assertEqual(db.version(), backup.latest_schema())
        finally:
            db.close()

    def assert_refused_and_untouched(self, bad, needle):
        self.store.db.close()
        before = sha(self.live)
        with self.assertRaises(BubsError) as e:
            backup.restore(bad, self.live)
        self.assertIn(needle, str(e.exception))
        self.assertEqual(sha(self.live), before)
        self.assertFalse([n for n in os.listdir(os.path.dirname(self.live)) if ".restore-" in n])

    def test_refuses_garbage(self):
        bad = os.path.join(self.tmp, "junk.db")
        with open(bad, "wb") as f:
            f.write(b"this is not sqlite" * 100)
        self.assert_refused_and_untouched(bad, "not a Bubs database")

    def test_refuses_a_truncated_file(self):
        m = backup.backup(self.store.db)
        bad = os.path.join(self.tmp, "cut.db")
        with open(m["path"], "rb") as f, open(bad, "wb") as g:
            g.write(f.read()[:5000])
        with self.assertRaises(BubsError):
            backup.verify(bad)
        self.assert_refused_and_untouched(bad, "")

    def test_refuses_a_foreign_sqlite_file(self):
        bad = os.path.join(self.tmp, "other.db")
        c = sqlite3.connect(bad)
        c.execute("CREATE TABLE notes (x)")
        c.close()
        self.assert_refused_and_untouched(bad, "not a Bubs database")

    def test_refuses_a_backup_from_a_newer_bubs(self):
        m = backup.backup(self.store.db, os.path.join(self.tmp, "future.db"))
        c = sqlite3.connect(m["path"])
        c.execute("INSERT INTO schema_version VALUES (99, '099_future.sql', datetime('now'))")
        c.commit()
        c.close()
        os.remove(m["path"] + ".json")
        self.assert_refused_and_untouched(m["path"], "newer Bubs")

    def test_refuses_a_backup_that_changed_after_its_manifest(self):
        m = backup.backup(self.store.db, os.path.join(self.tmp, "b.db"))
        c = sqlite3.connect(m["path"])
        c.execute("UPDATE memories SET content = 'tampered'")
        c.commit()
        c.close()
        self.assert_refused_and_untouched(m["path"], "checksum")

    def test_refuses_restoring_the_live_file_onto_itself(self):
        self.assert_refused_and_untouched(self.live, "live database")

    def test_old_memorystore_api_still_works(self):
        p = self.store.backup(os.path.join(self.tmp, "api.db"))
        target = os.path.join(self.tmp, "api-restored.db")
        MemoryStore.restore(p, target)
        r = MemoryStore(target)
        try:
            self.assertEqual(r.list()[0]["content"], "Ship on Fridays only after QA")
        finally:
            r.db.close()


class CliBackupTest(Home):
    def test_backup_list_and_restore_with_confirmation(self):
        from bubs_core.cli import main
        out = []
        self.assertEqual(main(["memory", "add", "Prices are in rupees"], say=out.append), 0)
        self.assertEqual(main(["backup"], say=out.append), 0)
        self.assertIn("not encrypted", out[-1])
        made = backup.list_backups()[0]["path"]
        self.assertEqual(main(["memory", "add", "Second note after backup"], say=out.append), 0)
        out.clear()
        self.assertEqual(main(["restore", made], ask=lambda q="": "yes", say=out.append), 1)
        self.assertIn("Nothing was changed", out[-1])
        self.assertEqual(main(["restore", made], ask=lambda q="": "RESTORE", say=out.append), 0)
        self.assertIn("Previous database kept", out[-1])
        out.clear()
        main(["memory", "list"], say=out.append)
        joined = "\n".join(out)
        self.assertIn("Prices are in rupees", joined)
        self.assertNotIn("Second note after backup", joined)
        out.clear()
        self.assertEqual(main(["restore", os.path.join(self.tmp, "nope.db"), "--yes"], say=out.append), 1)
        self.assertIn("no backup", out[-1])


if __name__ == "__main__":
    unittest.main()
