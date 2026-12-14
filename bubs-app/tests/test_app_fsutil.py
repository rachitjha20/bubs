"""2.0.0a7: publishing a new file never replaces one that appears at the same name, also when the file
system has no hard links (the a6 audit reproduced a check-then-rename overwrite in that fallback)."""
import errno
import hashlib
import os
import shutil
import sqlite3
import tempfile
import unittest
import unittest.mock as mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, backup, fsutil, skillzip
from bubs_core.memory import MemoryStore

REAL_LINK = os.link


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def competitor(path):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE private_notes (x TEXT)")
    c.execute("INSERT INTO private_notes VALUES ('do not lose me')")
    c.commit()
    c.close()
    return sha(path)


def no_links(*a, **kw):
    raise OSError(errno.EPERM, "Operation not permitted")       # what Linux returns on FAT/exFAT


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-pub-")
        self.staged = os.path.join(self.tmp, ".x.part")
        with open(self.staged, "wb") as f:
            f.write(b"new backup bytes" * 1000)
        self.dest = os.path.join(self.tmp, "dest.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_link_path(self):
        self.assertEqual(fsutil.publish_new(self.staged, self.dest), "link")
        self.assertFalse(os.path.exists(self.staged))

    def test_fallback_without_hard_links(self):
        want = sha(self.staged)
        with mock.patch("bubs_core.fsutil.os.link", no_links):
            self.assertEqual(fsutil.publish_new(self.staged, self.dest, 0o600), "exclusive-copy")
        self.assertEqual(sha(self.dest), want)
        self.assertFalse(os.path.exists(self.staged))
        if os.name == "posix":
            self.assertEqual(os.stat(self.dest).st_mode & 0o777, 0o600)

    def test_fallback_race_keeps_the_file_that_appeared(self):
        # The audit's reproduction: links fail, then another process creates the destination just before
        # the fallback publishes. It must survive byte for byte, with its table and row.
        holder = {}

        def link_fails_and_someone_creates(src, dst):
            holder["sum"] = competitor(dst)
            raise OSError(errno.EPERM, "Operation not permitted")
        with mock.patch("bubs_core.fsutil.os.link", link_fails_and_someone_creates):
            with self.assertRaises(BubsError):
                fsutil.publish_new(self.staged, self.dest)
        self.assertEqual(sha(self.dest), holder["sum"])
        c = sqlite3.connect(self.dest)
        self.assertEqual(c.execute("SELECT x FROM private_notes").fetchall(), [("do not lose me",)])
        c.close()
        self.assertTrue(os.path.exists(self.staged))                 # left for the caller to discard

    def test_other_errors_fail_closed(self):
        for code in (errno.EACCES, errno.EIO, errno.ENOSPC, errno.EROFS):
            with self.subTest(code=code):
                def boom(*a, **kw):
                    raise OSError(code, os.strerror(code))
                with mock.patch("bubs_core.fsutil.os.link", boom):
                    with self.assertRaises(OSError) as e:
                        fsutil.publish_new(self.staged, self.dest)
                self.assertNotIsInstance(e.exception, BubsError)
                self.assertFalse(os.path.exists(self.dest))           # no fallback was tried
                self.assertTrue(os.path.exists(self.staged))

    def test_failed_copy_removes_only_its_own_partial_file(self):
        with mock.patch("bubs_core.fsutil.os.link", no_links), \
                mock.patch("bubs_core.fsutil.shutil.copyfileobj", side_effect=OSError(errno.ENOSPC, "full")):
            with self.assertRaises(OSError):
                fsutil.publish_new(self.staged, self.dest)
        self.assertFalse(os.path.exists(self.dest))
        self.assertTrue(os.path.exists(self.staged))

    def test_classification(self):
        self.assertTrue(fsutil.links_unsupported(OSError(errno.EPERM, "x")))
        self.assertTrue(fsutil.links_unsupported(OSError(errno.EXDEV, "x")))
        self.assertFalse(fsutil.links_unsupported(OSError(errno.EACCES, "x")))
        self.assertFalse(fsutil.links_unsupported(FileExistsError(errno.EEXIST, "x")))

    def test_no_check_then_rename_left_in_the_publish_paths(self):
        for mod in (fsutil, backup, skillzip):
            with open(mod.__file__, encoding="utf-8") as f:
                self.assertNotIn("os.rename(", f.read(), mod.__name__)


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-pub-")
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
        return [n for _, _, ns in os.walk(self.tmp) for n in ns if n.startswith(".") and n.endswith(".part")]

    def test_backup_without_hard_links_works(self):
        with mock.patch("bubs_core.fsutil.os.link", no_links):
            m = backup.backup(self.store.db, os.path.join(self.tmp, "b.db"))
        self.assertEqual(m["sha256"], sha(m["path"]))
        self.assertEqual(backup.verify(m["path"])["counts"]["memories"], 1)
        self.assertEqual(self.leftovers(), [])

    def test_backup_race_without_hard_links_keeps_the_competitor(self):
        dest = os.path.join(self.tmp, "race.db")
        holder = {}

        def link_fails_and_someone_creates(src, dst):
            holder["sum"] = competitor(dst)
            raise OSError(errno.EPERM, "Operation not permitted")
        with mock.patch("bubs_core.fsutil.os.link", link_fails_and_someone_creates):
            with self.assertRaises(BubsError):
                backup.backup(self.store.db, dest)
        self.assertEqual(sha(dest), holder["sum"])
        self.assertFalse(os.path.exists(dest + ".json"))
        self.assertEqual(self.leftovers(), [])

    def test_skill_zip_race_without_hard_links_keeps_the_competitor(self):
        out = os.path.join(self.tmp, skillzip.NAME)
        holder = {}

        def link_fails_and_someone_creates(src, dst):
            holder["sum"] = competitor(dst)
            raise OSError(errno.EPERM, "Operation not permitted")
        with mock.patch("bubs_core.fsutil.os.link", link_fails_and_someone_creates):
            with self.assertRaises(BubsError):
                skillzip.build(out, overwrite=False)
        self.assertEqual(sha(out), holder["sum"])
        self.assertEqual(self.leftovers(), [])

    def test_skill_zip_without_hard_links_works(self):
        out = os.path.join(self.tmp, "w", skillzip.NAME)
        with mock.patch("bubs_core.fsutil.os.link", no_links):
            skillzip.build(out, overwrite=False)
        self.assertEqual(skillzip.check(out)["top"], "bubs")
        if os.name == "posix":
            self.assertEqual(os.stat(out).st_mode & 0o777, 0o644)


if __name__ == "__main__":
    unittest.main()
