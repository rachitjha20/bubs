"""2.0.0b59: two AIs race on one request. Each racer works in its own copy of the folder (so neither can
overwrite the other, nor the person's files), a checker picks the better result from Bubs' own checks first
and one blind AI comparison second, and only the pick is copied into the person's folder, as a change set
that Undo puts back. Off by default, because a race costs about twice as much. Local only: mock models."""
import json
import os
import random
import shutil
import tempfile
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, changes, config as cfgmod, race
from bubs_core.db import Database
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock
from bubs_core.usage import Ledger

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


def put(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def get(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


def facts(status="ok", answered=True, bt=None, sec=0, code=0, tech=None, cost=0.0):
    f = {"status": status, "answered": answered, "browser_test": bt, "security_fixes_open": sec,
         "code_problems": code, "tech_ok": tech, "files": {}, "cost_usd": cost}
    f["score"] = race.score(f)
    return f


class DecideTest(unittest.TestCase):
    def test_only_a_racer_that_finished_can_win(self):
        d = race.decide({"a": facts("failed", False), "b": facts("partial")})
        self.assertEqual((d["winner"], d["by"]), ("b", "facts"))
        d = race.decide({"a": facts("failed", False), "b": facts("cancelled", False)})
        self.assertIsNone(d["winner"])

    def test_clear_facts_decide_without_the_ai(self):
        d = race.decide({"a": facts(bt={"ok": False, "problems": 3}), "b": facts(bt={"ok": True, "problems": 0})},
                        ai={"better": "a", "why": "nicer words"})
        self.assertEqual((d["winner"], d["by"]), ("b", "facts"))

    def test_close_facts_go_to_the_checker(self):
        d = race.decide({"a": facts(), "b": facts()}, ai={"better": "b", "why": "b handles the empty cart"})
        self.assertEqual((d["winner"], d["by"], d["why"]), ("b", "checker", "b handles the empty cart"))

    def test_a_tie_everywhere_picks_the_cheaper(self):
        d = race.decide({"a": facts(cost=0.30), "b": facts(cost=0.10)}, ai={"better": None})
        self.assertEqual((d["winner"], d["by"]), ("b", "cost"))
        d = race.decide({"a": facts(code=1), "b": facts()}, ai=None, ai_error="timeout")
        self.assertEqual((d["winner"], d["by"]), ("b", "facts"))


class JudgeTest(unittest.TestCase):
    def test_the_checker_is_blind_and_its_numbers_map_back(self):
        seen = {}

        def responder(req):
            seen["text"] = req.messages[0]["content"]
            seen["system"] = req.system
            return json.dumps({"better": 1, "why": "Result 1 does the whole job.", "score_1": 9, "score_2": 4,
                               "missing_2": ["no checkout page"]})
        entries = {"a": (facts(), "ANSWER FROM A", "diff a"), "b": (facts(), "ANSWER FROM B", "diff b")}
        rng = random.Random(1)
        order = ["a", "b"]
        random.Random(1).shuffle(order)
        out = race.judge(Mock(responder=responder), None, "r1", "build a shop", entries, rng=rng)
        self.assertEqual(out["order"], order)
        self.assertEqual(out["better"], order[0])
        self.assertEqual(out["scores"], {order[0]: 9.0, order[1]: 4.0})
        self.assertEqual(out["missing"], {order[1]: ["no checkout page"]})
        self.assertEqual(out["why"], f"Racer {order[0].upper()} does the whole job.")
        first = "ANSWER FROM " + order[0].upper()
        self.assertLess(seen["text"].index(first), seen["text"].index("ANSWER FROM " + order[1].upper()))
        self.assertNotIn("racer", seen["text"].lower())      # nothing says which AI made which
        self.assertIn("You don't know which AI made which", seen["system"])

    def test_an_unreadable_reply_raises_so_the_facts_decide(self):
        entries = {"a": (facts(), "x", "y"), "b": (facts(), "x", "y")}
        with self.assertRaises(BubsError):
            race.judge(Mock(responder=lambda r: "I like both."), None, "r1", "g", entries)


class FolderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-race-")
        os.environ["BUBS_HOME_OLD"] = os.environ.get("BUBS_HOME", "")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.ws = os.path.realpath(os.path.join(self.tmp, "proj"))
        put(self.ws, "index.html", "<h1>old</h1>\n")
        put(self.ws, "notes.txt", "the person's notes\n")
        put(self.ws, "node_modules/x/big.js", "never copied\n")

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, auto=False):
        rid = race.create(self.db, "g", self.ws, None, {"provider": "mock"}, {"provider": "mock2"}, auto)
        return rid, race.folder(self.db, rid, "a"), race.folder(self.db, rid, "b")

    def finish(self, rid, winner="a"):
        base = race.row(self.db, rid)["manifest"]
        fs = {s: {**facts(), "files": race.delta(base, race.folder(self.db, rid, s))} for s in race.SIDES}
        race.set_fields(self.db, rid, status="picked", winner=winner, verdict={"facts": fs})

    def test_each_racer_gets_its_own_copy_and_the_person_s_folder_is_untouched(self):
        rid, a, b = self.make()
        self.assertTrue(a.startswith(os.path.join(self.tmp, "races", rid)))
        self.assertEqual(get(a, "index.html"), "<h1>old</h1>\n")
        self.assertFalse(os.path.exists(os.path.join(a, "node_modules")))
        put(a, "index.html", "<h1>A</h1>\n")
        put(b, "index.html", "<h1>B</h1>\n")
        put(b, "shop.html", "cart\n")
        os.remove(os.path.join(b, "notes.txt"))
        self.assertEqual(get(self.ws, "index.html"), "<h1>old</h1>\n")       # nobody wrote in the real folder
        base = race.row(self.db, rid)["manifest"]
        self.assertEqual(race.delta(base, a), {"index.html": "changed"})
        self.assertEqual(race.delta(base, b), {"index.html": "changed", "notes.txt": "deleted", "shop.html": "added"})

    def test_the_pick_is_copied_in_undone_and_swapped(self):
        rid, a, b = self.make()
        put(a, "index.html", "<h1>A</h1>\n")
        put(b, "index.html", "<h1>B</h1>\n")
        put(b, "shop.html", "cart\n")
        self.finish(rid)
        out = race.apply(self.db, rid, "a")
        self.assertEqual(out["copied"], [{"path": "index.html", "change": "changed"}])
        self.assertEqual(get(self.ws, "index.html"), "<h1>A</h1>\n")
        s = changes.summary(self.db, out["set"])           # the change view works on it
        self.assertEqual(s["counts"], {"added": 0, "changed": 1, "deleted": 0})
        self.assertEqual(s["files"][0]["by"], "race:a")
        out = race.apply(self.db, rid, "b")                 # "use the other one": A is undone first
        self.assertEqual(get(self.ws, "index.html"), "<h1>B</h1>\n")
        self.assertEqual(get(self.ws, "shop.html"), "cart\n")
        r = race.row(self.db, rid)
        self.assertEqual((r["applied"], r["status"]), ("b", "applied"))
        changes.undo(self.db, out["set"])                   # Undo puts the folder back as it was
        self.assertEqual(get(self.ws, "index.html"), "<h1>old</h1>\n")
        self.assertFalse(os.path.exists(os.path.join(self.ws, "shop.html")))

    def test_after_undo_the_race_shows_nothing_in_the_folder_and_can_pick_again(self):
        rid, a, _ = self.make()
        put(a, "index.html", "<h1>A</h1>\n")
        self.finish(rid)
        out = race.apply(self.db, rid, "a")
        changes.undo(self.db, out["set"])
        v = race.view(self.db, None, rid)
        self.assertIsNone(v["applied"])
        race.apply(self.db, rid, "a")
        self.assertEqual(get(self.ws, "index.html"), "<h1>A</h1>\n")

    def test_a_file_the_person_changed_during_the_race_is_left_alone(self):
        rid, a, _ = self.make()
        put(a, "index.html", "<h1>A</h1>\n")
        put(a, "notes.txt", "racer's notes\n")
        put(self.ws, "notes.txt", "edited by the person while it raced\n")
        self.finish(rid)
        out = race.apply(self.db, rid, "a")
        self.assertEqual([x["path"] for x in out["skipped"]], ["notes.txt"])
        self.assertEqual(get(self.ws, "notes.txt"), "edited by the person while it raced\n")
        self.assertEqual(get(self.ws, "index.html"), "<h1>A</h1>\n")

    def test_a_racer_that_did_not_finish_cannot_be_used(self):
        rid, a, _ = self.make()
        race.set_fields(self.db, rid, status="picked", winner="b",
                        verdict={"facts": {"a": facts("failed", False), "b": facts()}})
        with self.assertRaises(BubsError):
            race.apply(self.db, rid, "a")

    def test_a_running_race_cannot_be_applied_and_a_stopped_one_is_interrupted(self):
        rid, _, _ = self.make()
        with self.assertRaises(BubsError):
            race.apply(self.db, rid, "a")
        race.recover(self.db)
        self.assertEqual(race.row(self.db, rid)["status"], "interrupted")

    def test_deleting_the_copies(self):
        rid, a, _ = self.make()
        self.finish(rid)
        race.delete_copies(self.db, rid)
        self.assertFalse(os.path.exists(a))
        with self.assertRaises(BubsError):
            race.apply(self.db, rid, "a")

    def test_a_folder_too_big_to_race_is_refused(self):
        old = race.COPY_FILES
        race.COPY_FILES = 1
        try:
            with self.assertRaises(BubsError):
                self.make()
        finally:
            race.COPY_FILES = old

    def test_a_bad_racer_id_never_leaves_bubs_folder(self):
        for bad in ("../x", "a/b", ""):
            with self.assertRaises(BubsError):
                race.folder(self.db, bad, "a")
        with self.assertRaises(BubsError):
            race.folder(self.db, "abc", "c")


class SettingsTest(unittest.TestCase):
    def test_off_by_default_and_checked(self):
        self.assertIs(cfgmod.DEFAULTS["race"], False)
        self.assertEqual(cfgmod.validate({"race": True, "race_ai": {"provider": "anthropic", "model": "claude-haiku-5-5"}}),
                         {"race": True, "race_ai": {"provider": "anthropic", "model": "claude-haiku-5-5"}})
        self.assertEqual(cfgmod.validate({"race_ai": {}}), {"race_ai": {}})
        for bad in ({"race": "yes"}, {"race_ai": {"provider": "nobody"}}, {"race_ai": "groq"}):
            with self.assertRaises(BubsError):
                cfgmod.validate(bad)


def writer(content, judge_reply=None):
    """A developer that saves index.html with content, then says it's done; the checker's call gets judge_reply."""
    def responder(req):
        if req.system == race.JUDGE_SYSTEM:
            return judge_reply or "no idea"
        if req.messages and req.messages[-1].get("role") == "user" and "Tool result" not in str(req.messages[-1]):
            if not any(m.get("role") in ("assistant", "tool") for m in req.messages):
                return Result("", Usage(), tool_calls=[{"id": "1", "name": "write_file",
                                                        "arguments": {"path": "index.html", "content": content}}])
        return "Done."
    return Mock(responder=responder)


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class WebRaceTest(unittest.TestCase):
    PLAN = {"goal": "make the page", "tasks": [{"id": "t1", "role": "developer", "task": "write index.html", "deps": []}]}

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-raceweb-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}
        self.ws = os.path.realpath(os.path.join(self.tmp, "proj"))
        put(self.ws, "index.html", "<h1>old</h1>\n")
        self.b.tools.mode = "full"
        o = self.b.orch
        o.synthesize = o.revise = False
        self.main = writer("<h1>by A</h1>\n", judge_reply='{"better": 0, "why": "same"}')
        self.second = writer("<h1>by B, with more</h1>\n")
        o.provider = self.b.provider = self.main
        self.b.race_provider = lambda: self.second

    def tearDown(self):
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wait(self, race_id):
        for _ in range(400):
            v = self.c.get(f"/api/races/{race_id}", headers=self.h).json()
            if v["done"] and not v["running"]:
                return v
            time.sleep(0.05)
        self.fail("the race never ended")

    def test_refused_while_the_setting_is_off(self):
        r = self.c.post("/api/runs", json={"plan": self.PLAN, "workspace": self.ws, "race": True}, headers=self.h)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Two AIs race", r.text)

    def test_only_the_person_can_start_a_race(self):
        self.b.cfg["race"] = True
        r = self.c.post("/api/runs", json={"goal": "make the page", "race": True}, headers={"x-bubs-token": "t0k"})
        self.assertEqual(r.status_code, 403)

    def test_a_race_without_save_files_waits_for_the_person_s_pick(self):
        self.b.cfg["race"] = True
        r = self.c.post("/api/runs", json={"plan": self.PLAN, "workspace": self.ws, "race": True}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        v = self.wait(r.json()["race"])
        self.assertEqual(v["status"], "picked", v)
        self.assertEqual({s: v["racers"][s]["status"] for s in "ab"}, {"a": "ok", "b": "ok"})
        self.assertEqual(v["racers"]["a"]["ai"]["provider"], "mock")
        self.assertEqual(get(self.ws, "index.html"), "<h1>old</h1>\n")       # nothing copied in yet
        a, b = (race.folder(self.b.db, v["id"], s) for s in "ab")
        self.assertEqual(get(a, "index.html"), "<h1>by A</h1>\n")
        self.assertEqual(get(b, "index.html"), "<h1>by B, with more</h1>\n")
        self.assertIn(v["winner"], ("a", "b"))
        r = self.c.post(f"/api/races/{v['id']}/pick", json={"side": "b"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(get(self.ws, "index.html"), "<h1>by B, with more</h1>\n")
        s = r.json()["race"]["applied_set"]
        ch = self.c.get(f"/api/runs/{s}/changes", headers=self.h).json()
        self.assertEqual(ch["counts"]["changed"], 1)
        self.assertEqual(self.c.post(f"/api/runs/{s}/undo", json={}, headers=self.h).status_code, 200)
        self.assertEqual(get(self.ws, "index.html"), "<h1>old</h1>\n")
        # The runs list names the race and the real folder (not the racer's copy), for the chat's next request.
        rows = {x["id"]: x for x in self.c.get("/api/runs", headers=self.h).json()}
        ra, rb = v["racers"]["a"]["run"], v["racers"]["b"]["run"]
        self.assertEqual((rows[ra]["race"], rows[ra]["race_side"], rows[rb]["race_side"]), (v["id"], "a", "b"))
        self.assertEqual(rows[rb]["workspace"], self.ws)
        self.b.db.x("UPDATE races SET applied = 'b' WHERE id = ?", (v["id"],))
        self.assertEqual(race.follow_up_of(self.b.db, ra), rb)        # a follow-up continues the pick
        self.assertEqual(race.follow_up_of(self.b.db, "nothing"), "nothing")

    def test_a_project_that_saves_without_asking_gets_the_pick_by_itself(self):
        self.b.cfg["race"] = True
        self.main.responder = writer("<h1>by A</h1>\n", judge_reply='{"better": 2, "why": "two is better"}').responder
        self.b.orch.run_check = False
        r = self.c.post("/api/runs", json={"plan": self.PLAN, "workspace": self.ws, "race": True, "save_files": True},
                        headers=self.h)
        v = self.wait(r.json()["race"])
        self.assertEqual(v["status"], "applied", v)
        self.assertEqual(v["applied"], v["winner"])
        self.assertEqual(v["by"], "checker")
        want = {"a": "<h1>by A</h1>\n", "b": "<h1>by B, with more</h1>\n"}[v["winner"]]
        self.assertEqual(get(self.ws, "index.html"), want)
        self.assertIs(self.b.orch.provider, self.main)        # the usual AI is back after racer B

    def test_a_reply_or_finish_cannot_race(self):
        self.b.cfg["race"] = True
        r = self.c.post("/api/runs", json={"goal": "x", "race": True, "finish": True}, headers=self.h)
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
