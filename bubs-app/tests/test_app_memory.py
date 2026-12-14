"""Application Mode memory engine: migrations, FTS search, extraction pipeline, lifecycle, consent,
retention, portability, backup, integrity, and that secrets and deleted text never sit in the DB file."""
import datetime as dt
import json
import os
import shutil
import sqlite3
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError
from bubs_core.db import Database, migrations
from bubs_core.memory import CATEGORIES, MemoryStore, extract, similarity


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-mem-")
        self.path = os.path.join(self.tmp, "bubs.db")
        self.m = MemoryStore(self.path)

    def tearDown(self):
        self.m.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def raw(self):
        data = b""   # main file + WAL + shm, read as they are (no checkpoint by the test)
        for f in os.listdir(self.tmp):
            with open(os.path.join(self.tmp, f), "rb") as fh:
                data += fh.read()
        return data

    # schema
    def test_migrations_apply_once_in_order(self):
        versions = [r[0] for r in self.m.db.q("SELECT version FROM schema_version ORDER BY version")]
        self.assertEqual(versions, [v for v, _ in migrations()])
        Database(self.path).close()  # reopening re-applies nothing
        self.assertEqual(len(self.m.db.q("SELECT * FROM schema_version")), len(versions))
        self.assertEqual(len(CATEGORIES), 6)

    def test_location_is_configurable(self):
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        try:
            from bubs_core.db import default_path
            self.assertTrue(default_path().startswith(os.path.join(self.tmp, "home")))
        finally:
            del os.environ["BUBS_HOME"]

    # create / search
    def test_add_and_search_ranks_relevant_and_pinned(self):
        a = self.m.add("We chose Postgres as the main database", "decision")
        self.m.add("The founder likes dark mode in every app", "preference")
        p = self.m.add("Company name is Crumb & Co", "fact", pinned=True)
        hits = self.m.search("which database did we choose")
        self.assertEqual(hits[0]["id"], p)          # pinned always first
        self.assertIn(a, [h["id"] for h in hits])
        self.assertEqual(self.m.get(a)["use_count"], 1)

    def test_bad_input_is_refused(self):
        with self.assertRaises(BubsError):
            self.m.add("x", "gossip")
        with self.assertRaises(BubsError):
            self.m.add("   ", "fact")
        with self.assertRaises(BubsError):
            self.m.add("my key is sk-proj-abcdefghijklmnopqrstuvwxyz", "fact")

    def test_scope_isolation(self):
        self.m.add("Bakery margin target is 25 percent", "project", scope="project:bakery")
        self.m.add("Steel plant margin target is 8 percent", "project", scope="project:steel")
        hits = self.m.search("margin target", scope="project:bakery")
        self.assertEqual([h["scope"] for h in hits], ["project:bakery"])

    # extraction pipeline
    def test_extraction_classifies_and_filters(self):
        cands, rejected = extract(
            "I prefer short answers. We decided to price at $5. Just this time, I prefer bullets. "
            "Remember that the launch is in March. Email me at a.person@example.com about it. "
            "token = abc123secretvalue")
        cats = {c["category"] for c in cands}
        self.assertEqual(cats, {"preference", "decision", "fact"})
        whys = " ".join(r["why"] for r in rejected)
        self.assertIn("one-time", whys)
        self.assertIn("sensitive: email", whys)
        self.assertIn("secret", whys)
        self.assertNotIn("abc123secretvalue", json.dumps(rejected))

    def test_inferred_preference_is_candidate_until_seen_again(self):
        r1 = self.m.ingest("I like tables more than charts in reports.")
        mid = r1["added"][0]
        self.assertEqual(self.m.get(mid)["status"], "candidate")
        self.assertEqual(self.m.search("tables charts reports"), [])   # candidates are never retrieved
        r2 = self.m.ingest("I like tables more than charts in reports!")
        self.assertEqual(r2["merged"], [mid])
        self.assertEqual(r2["promoted"], [mid])
        self.assertEqual(self.m.get(mid)["status"], "active")

    def test_explicit_preference_is_active_and_near_duplicates_merge(self):
        mid = self.m.ingest("From now on, always use metric units in every report.")["added"][0]
        self.assertEqual(self.m.get(mid)["status"], "active")
        r = self.m.ingest("From now on, always use metric units in every single report.")
        self.assertEqual(r["merged"], [mid])
        self.assertGreaterEqual(similarity("always use metric units in every report",
                                           "always use metric units in every single report"), 0.8)

    def test_consent_switches(self):
        self.m.add("We decided on weekly releases", "decision")
        self.m.set_setting("memory_enabled", False)
        self.assertEqual(self.m.search("weekly releases"), [])
        self.assertIn("off", self.m.ingest("We decided to ship daily.")["rejected"][0]["why"])
        self.m.set_setting("memory_enabled", True)
        self.assertEqual(len(self.m.search("weekly releases")), 1)

    # lifecycle
    def test_correct_keeps_history(self):
        old = self.m.add("Launch is in March", "fact")
        new = self.m.correct(old, "Launch moved to April")
        self.assertEqual(self.m.get(old)["status"], "superseded")
        self.assertEqual(self.m.get(new)["supersedes"], old)
        self.assertEqual([h["content"] for h in self.m.search("launch")], ["Launch moved to April"])
        self.assertIn("superseded", [e["action"] for e in self.m.history(old)])

    def test_update_confirm_pin(self):
        mid = self.m.add("Prefers Hindi summaries", "preference", status="candidate")
        self.m.confirm(mid)
        self.assertEqual(self.m.get(mid)["status"], "active")
        self.m.pin(mid)
        self.assertEqual(self.m.get(mid)["pinned"], 1)
        with self.assertRaises(BubsError):
            self.m.update(mid, content="sneaky")

    def test_delete_removes_text_from_table_index_and_file(self):
        mid = self.m.add("Secret codename Quillfeather for the launch", "fact")
        self.assertTrue(b"Quillfeather" in self.raw(), b"Quillfeather")
        self.m.delete(mid)
        self.assertEqual(self.m.search("Quillfeather"), [])
        self.assertFalse(b"Quillfeather" in self.raw(), b"Quillfeather")
        self.assertFalse(b"quillfeath" in self.raw(), b"quillfeath")  # stemmed token gone from the FTS index too
        self.assertEqual(self.m.history(mid)[-1]["action"], "delete")
        self.assertEqual(os.path.getsize(self.path + "-wal"), 0)

    def test_delete_all_and_purge_clear_the_wal(self):
        for i in range(30):
            self.m.add(f"Zanzibarite note number {i} about the launch", "fact")
        self.assertTrue(b"Zanzibarite" in self.raw(), b"Zanzibarite")
        self.m.delete_all()
        self.assertFalse(b"Zanzibarite" in self.raw(), b"Zanzibarite")
        r = self.m.purge()
        self.assertTrue(r["wal_cleared"] and r["vacuumed"])
        self.assertTrue(self.m.integrity()["ok"])

    def test_busy_reader_is_reported_not_hidden(self):
        mid = self.m.add("Kestrelwing is a secret", "fact")
        other = sqlite3.connect(self.path)
        other.execute("BEGIN")
        other.execute("SELECT * FROM memories").fetchall()     # holds a read snapshot
        r = self.m.delete(mid)
        other.rollback()
        other.close()
        self.assertFalse(r["wal_cleared"])
        self.assertTrue(self.m.purge()["wal_cleared"])
        self.assertFalse(b"Kestrelwing" in self.raw(), b"Kestrelwing")

    def test_delete_all_by_scope(self):
        self.m.add("A fact about project x", "fact", scope="project:x")
        self.m.add("A global fact", "fact")
        self.assertEqual(self.m.delete_all("project:x"), 1)
        self.assertEqual(len(self.m.list()), 1)

    def test_retention_expires_but_not_pinned(self):
        self.m.set_setting("retention_days.summary", 1)
        a = self.m.add("Summary of Monday's run", "summary")
        b = self.m.add("Pinned summary", "summary", pinned=True)
        self.assertIsNotNone(self.m.get(a)["expires_at"])
        later = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2)).isoformat()
        self.assertEqual(self.m.expire(later), 1)
        self.assertEqual(self.m.get(a)["status"], "expired")
        self.assertEqual(self.m.get(b)["status"], "active")

    # portability
    def test_export_import_roundtrip_skips_duplicates_and_secrets(self):
        self.m.add("We decided to hire a baker", "decision", scope="project:bakery")
        data = self.m.export()
        data["memories"].append({"category": "fact", "content": "password: hunter2hunter2", "scope": "global"})
        other = MemoryStore(":memory:")
        self.assertEqual(other.import_(data), {"added": 1, "skipped": 1})
        self.assertEqual(other.import_(data), {"added": 0, "skipped": 2})
        self.assertEqual(other.list()[0]["source"], "import")
        with self.assertRaises(BubsError):
            other.import_({"format": "something-else"})

    def test_import_validates_everything_before_writing(self):
        good = {"category": "fact", "content": "A valid fact", "scope": "global"}
        bad_files = [
            {"format": "bubs-memory", "version": 1, "memories": "nope"},
            {"format": "bubs-memory", "version": 9, "memories": []},
            {"format": "bubs-memory", "version": 1, "memories": [good, "a string"]},
            {"format": "bubs-memory", "version": 1, "memories": [good, {"category": "fact", "content": 5}]},
            {"format": "bubs-memory", "version": 1, "memories": [good, {**good, "content": "x", "status": "deleted"}]},
            {"format": "bubs-memory", "version": 1, "memories": [good, {**good, "content": "y", "importance": "high"}]},
            {"format": "bubs-memory", "version": 1, "memories": [good, {**good, "content": "z", "importance": 7}]},
            {"format": "bubs-memory", "version": 1, "memories": [good, {**good, "content": "w", "scope": "../etc"}]},
            {"format": "bubs-memory", "version": 1, "memories": [good, {**good, "content": "v", "expires_at": "soon"}]},
            {"format": "bubs-memory", "version": 1, "memories": [good, {**good, "content": "u" * 5000}]},
        ]
        for data in bad_files:
            with self.assertRaises(BubsError, msg=data):
                self.m.import_(data)
            self.assertEqual(self.m.count(), 0, data)       # nothing written, not even the good entry
        self.assertEqual(self.m.import_({"format": "bubs-memory", "version": 1, "memories": [good]})["added"], 1)

    def test_backup_restore_and_integrity(self):
        self.m.add("Backup me", "fact")
        b = self.m.backup(os.path.join(self.tmp, "backup.db"))
        target = os.path.join(self.tmp, "restored.db")
        MemoryStore.restore(b, target)
        restored = MemoryStore(target)
        self.assertEqual(restored.list()[0]["content"], "Backup me")
        self.assertTrue(restored.integrity()["ok"])
        restored.db.close()
        bad = os.path.join(self.tmp, "bad.db")
        with open(bad, "wb") as f:
            f.write(b"SQLite format 3\x00" + b"\x00" * 200)
        with self.assertRaises((BubsError, sqlite3.DatabaseError)):
            MemoryStore.restore(bad, os.path.join(self.tmp, "x.db"))

    def test_file_permissions_are_private(self):
        if os.name == "posix":
            self.assertEqual(os.stat(self.path).st_mode & 0o077, 0)
