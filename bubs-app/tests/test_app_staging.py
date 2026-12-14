"""2.0.0a6: staging files are created exclusively under unique names, so nothing that already sits at a
predictable name (<file>.part, <file>.json, an existing output) is ever opened or overwritten."""
import glob
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
import unittest.mock as mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, backup, skillzip
from bubs_core.memory import MemoryStore


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def foreign_db(path):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE private_notes (x TEXT)")
    c.execute("INSERT INTO private_notes VALUES ('do not lose me')")
    c.commit()
    c.close()
    return sha(path)


class StagingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-stage-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        self.env.start()
        os.makedirs(os.path.join(self.tmp, "home"))
        self.store = MemoryStore(os.path.join(self.tmp, "home", "bubs.db"))
        self.store.add("We decided on Razorpay for payments", "decision", "global", "user")

    def tearDown(self):
        self.store.db.close()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def leftovers(self):
        """Staging files Bubs made (hidden, ending .part) that are still on disk."""
        return [os.path.join(d, n) for d, _, ns in os.walk(self.tmp) for n in ns
                if n.endswith(".part") and n.startswith(".")]

    def test_existing_part_database_is_untouched(self):
        # The audit's reproduction: an unrelated SQLite file at <destination>.part.
        dest = os.path.join(self.tmp, "collision.db")
        before = foreign_db(dest + ".part")
        m = backup.backup(self.store.db, dest)
        self.assertEqual(sha(dest + ".part"), before)
        c = sqlite3.connect(dest + ".part")
        self.assertEqual(c.execute("SELECT x FROM private_notes").fetchall(), [("do not lose me",)])
        c.close()
        self.assertEqual(backup.verify(m["path"])["counts"]["memories"], 1)
        self.assertEqual(self.leftovers(), [])

    def test_existing_manifest_sidecar_is_refused_and_untouched(self):
        dest = os.path.join(self.tmp, "b.db")
        with open(dest + ".json", "w", encoding="utf-8") as f:
            f.write('{"mine": true}')
        before = sha(dest + ".json")
        with self.assertRaises(BubsError) as e:
            backup.backup(self.store.db, dest)
        self.assertIn("already exists", str(e.exception))
        self.assertEqual(sha(dest + ".json"), before)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(self.leftovers(), [])

    def test_existing_destination_is_refused_and_untouched(self):
        dest = os.path.join(self.tmp, "taken.db")
        before = foreign_db(dest)
        with self.assertRaises(BubsError):
            backup.backup(self.store.db, dest)
        self.assertEqual(sha(dest), before)
        self.assertEqual(self.leftovers(), [])

    def test_manifest_appearing_mid_backup_is_not_overwritten(self):
        dest = os.path.join(self.tmp, "race.db")
        real = backup._publish

        def publish_then_someone_writes(staged, path):
            real(staged, path)
            with open(path + ".json", "w", encoding="utf-8") as f:
                f.write("theirs")
        with mock.patch.object(backup, "_publish", publish_then_someone_writes):
            with self.assertRaises(BubsError):
                backup.backup(self.store.db, dest)
        with open(dest + ".json", encoding="utf-8") as f:
            self.assertEqual(f.read(), "theirs")
        self.assertFalse(os.path.exists(dest))            # our half-published backup was withdrawn

    def test_destination_appearing_mid_backup_is_not_overwritten(self):
        dest = os.path.join(self.tmp, "late.db")
        real = backup.verify

        def verify_then_someone_creates(path):
            out = real(path)
            if path.endswith(".part"):
                foreign_db(dest)
            return out
        with mock.patch.object(backup, "verify", verify_then_someone_creates):
            with self.assertRaises(BubsError):
                backup.backup(self.store.db, dest)
        c = sqlite3.connect(dest)
        self.assertEqual(c.execute("SELECT x FROM private_notes").fetchall(), [("do not lose me",)])
        c.close()
        self.assertEqual(self.leftovers(), [])

    def test_failed_copy_cleans_up_its_staging_file(self):
        dest = os.path.join(self.tmp, "fail.db")
        with mock.patch.object(backup, "_copy", side_effect=sqlite3.OperationalError("disk I/O error")):
            with self.assertRaises(sqlite3.OperationalError):
                backup.backup(self.store.db, dest)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(self.leftovers(), [])

    def test_restore_ignores_files_at_old_predictable_names(self):
        m = backup.backup(self.store.db, os.path.join(self.tmp, "good.db"))
        live = self.store.db.path
        self.store.db.close()
        bystanders = [live + ".restore-x", live + ".part", os.path.join(backup.backups_dir(), "pre-restore-x.db")]
        sums = [foreign_db(p) for p in bystanders]
        done = backup.restore(m["path"], live)
        self.assertEqual([sha(p) for p in bystanders], sums)
        self.assertTrue(os.path.basename(done["previous"]).startswith("pre-restore-"))
        self.assertNotIn(done["previous"], bystanders)
        self.store = MemoryStore(live)
        self.assertEqual(len(self.store.list()), 1)

    def test_failed_restore_cleans_up_and_leaves_the_live_file(self):
        m = backup.backup(self.store.db, os.path.join(self.tmp, "good.db"))
        live = self.store.db.path
        self.store.db.close()
        before = sha(live)
        with mock.patch("bubs_core.backup.Database", side_effect=BubsError("migration failed")):
            with self.assertRaises(BubsError):
                backup.restore(m["path"], live)
        self.assertEqual(sha(live), before)
        self.assertEqual(self.leftovers(), [])
        self.store = MemoryStore(live)

    def test_skill_zip_staging_and_no_overwrite_from_the_cli(self):
        out = os.path.join(self.tmp, "z", skillzip.NAME)
        os.makedirs(os.path.dirname(out))
        before = foreign_db(out + ".part")
        skillzip.build(out)
        self.assertEqual(sha(out + ".part"), before)
        from bubs_core.cli import main
        zbefore = sha(out)
        lines = []
        self.assertEqual(main(["skill-zip", "--out", out], say=lines.append), 1)
        self.assertIn("already exists", lines[-1])
        self.assertEqual(sha(out), zbefore)
        if os.name == "posix":
            self.assertEqual(os.stat(out).st_mode & 0o777, 0o644)

    def test_memory_export_never_overwrites(self):
        from bubs_core.cli import main
        target = os.path.join(self.tmp, "export.json")
        with open(target, "w", encoding="utf-8") as f:
            f.write("keep")
        lines = []
        self.assertEqual(main(["memory", "export", target], say=lines.append), 1)
        with open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), "keep")
        fresh = os.path.join(self.tmp, "fresh.json")
        self.assertEqual(main(["memory", "export", fresh], say=lines.append), 0)
        with open(fresh, encoding="utf-8") as f:
            self.assertTrue(json.load(f))


if __name__ == "__main__":
    unittest.main()
