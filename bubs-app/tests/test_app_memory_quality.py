"""Memory that helps instead of padding: a brief gets only memories that match its task, and memories that
may disagree are listed for the user, who decides which stays (the newer one is sent until then)."""
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import cli
from bubs_core.memory import MemoryStore, may_disagree, terms

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except Exception:
    HAVE_WEB = False

SEED = [("I prefer British spelling in all the copy.", "preference"),
        ("We decided to use Postgres for the database.", "decision"),
        ("Our customers are small bakeries in Pune.", "project"),
        ("To deploy, run make release then tag the commit.", "procedure"),
        ("The logo colour is teal and the font is Inter.", "fact"),
        ("Never use emojis in the marketing emails.", "preference"),
        ("I prefer short emails with one link.", "preference")]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-memq-")
        self.m = MemoryStore(os.path.join(self.tmp, "bubs.db"))
        self.ids = [self.m.add(t, c) for t, c in SEED]

    def tearDown(self):
        self.m.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def found(self, q):
        return [r["content"] for r in self.m.search(q, touch=False)]


class RelevanceTest(Base):
    def test_common_words_match_nothing(self):
        self.assertEqual(terms("Fix the flaky test for the app and the repo"), ["fix", "flaky", "test", "app", "repo"])
        self.assertEqual(self.found("Fix the flaky login test in the repo"), [])
        self.assertEqual(self.found("Translate the poem"), [])

    def test_matching_memories_still_come(self):
        self.assertEqual(self.found("Write the pricing page for the bakery app"), [SEED[2][0]])
        got = self.found("write the marketing emails and check the spelling")
        self.assertIn(SEED[5][0], got)
        self.assertIn(SEED[0][0], got)
        self.assertNotIn(SEED[1][0], got)

    def test_pinned_memories_always_come(self):
        self.m.pin(self.ids[4])
        self.assertEqual(self.found("Translate the poem"), [SEED[4][0]])


class ConflictTest(Base):
    def test_which_pairs_may_disagree(self):
        self.assertTrue(may_disagree("I prefer British spelling", "Always use American spelling"))
        self.assertTrue(may_disagree("Use Postgres for the database", "We decided to go with SQLite for the database"))
        self.assertFalse(may_disagree("Never use emojis in the marketing emails", "I prefer short emails with one link"))
        self.assertFalse(may_disagree("Call me Adi", "call me adi!"))

    def test_ingest_reports_and_newer_one_is_sent(self):
        r = self.m.ingest("From now on always use American spelling.")
        new = r["added"][0]
        self.assertEqual(r["conflicts"], [{"new": new, "old": self.ids[0]}])
        got = self.found("check the spelling of the copy")
        self.assertIn("From now on always use American spelling.", got)
        self.assertNotIn(SEED[0][0], got)
        pairs = self.m.conflicts()
        self.assertEqual([(p["new"]["id"], p["old"]["id"]) for p in pairs], [(new, self.ids[0])])
        self.assertEqual(self.m.health()["conflicts"], 1)

    def test_keep_older_supersedes_the_newer(self):
        new = self.m.add("Always use American spelling.", "preference")
        self.m.keep(self.ids[0], over=new)
        self.assertEqual(self.m.get(new)["status"], "superseded")
        self.assertEqual(self.m.conflicts(), [])
        self.assertIn(SEED[0][0], self.found("spelling"))
        self.assertIn("superseded", [h["action"] for h in self.m.history(new)])

    def test_both_are_right_stops_listing_and_sends_both(self):
        new = self.m.add("Use American spelling in the copy for US readers.", "preference")
        self.assertEqual(len(self.m.conflicts()), 1)
        self.m.both(new, self.ids[0])
        self.assertEqual(self.m.conflicts(), [])
        got = self.found("spelling")
        self.assertEqual(len(got), 2)

    def test_command_line(self):
        new = self.m.add("Always use American spelling.", "preference")
        self.m.db.close()
        home = self.tmp
        old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = home
        try:
            out = []
            self.assertEqual(cli.main(["memory", "conflicts"], say=out.append), 0)
            self.assertIn(f"memory keep {new} --over {self.ids[0]}", out[0])
            out = []
            cli.main(["memory", "health"], say=out.append)
            self.assertIn("1 pair(s) that may disagree", out[0])
            self.assertEqual(cli.main(["memory", "keep", str(new), "--over", str(self.ids[0])], say=out.append), 0)
            out = []
            cli.main(["memory", "conflicts"], say=out.append)
            self.assertEqual(out, ["No memories disagree."])
        finally:
            if old is None:
                os.environ.pop("BUBS_HOME", None)
            else:
                os.environ["BUBS_HOME"] = old
        self.m = MemoryStore(os.path.join(self.tmp, "bubs.db"))


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class WebTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-memq-web-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp
        from bubs_app.server import create_app
        self.app = create_app(token="t", person="p-t")
        self.c = TestClient(self.app, headers={"x-bubs-token": "t", "x-bubs-person": "p-t"})

    def tearDown(self):
        self.app.state.bubs.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_list_and_settle(self):
        a = self.c.post("/api/memory", json={"content": "I prefer British spelling.", "category": "preference"}).json()["id"]
        b = self.c.post("/api/memory", json={"content": "Always use American spelling.", "category": "preference"}).json()["id"]
        r = self.c.get("/api/memory-conflicts").json()
        self.assertEqual([(p["new"]["id"], p["old"]["id"]) for p in r["conflicts"]], [(b, a)])
        self.assertEqual(self.c.post("/api/memory-conflicts", json={"keep": "x"}).status_code, 400)
        r = self.c.post("/api/memory-conflicts", json={"keep": a, "over": b}).json()
        self.assertEqual(r["conflicts"], [])
        self.assertEqual(self.c.get("/api/memory", params={"status": "superseded"}).json()[0]["id"], b)


if __name__ == "__main__":
    unittest.main()
