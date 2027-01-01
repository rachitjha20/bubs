"""The look fix in a normal small build (2.0.0b56).

The 1 Jan 2027 paid test on beta 10 planned a squad build of a yoga studio site, and none of the look fix ran:
the Captain's plan had a designer and a design critic, the 4-role limit cut both, so no look kit was written;
the site was saved in a subfolder (yoga/shanti-yoga/), so the browser test found nothing to start, and the
look review, which needs the browser test's screenshots, never ran either; nothing in the answer said so;
and the technology question offered plain HTML for a site whose owner must see the bookings.

Covered here, offline (a local mock model; nothing is sent anywhere), with a real browser where there is one:
1. the design critic doesn't count toward a size's role limit, and a build plan within the limit keeps (or
   gets) one designer task before the code;
2. the Captain plans a squad build of the same request: the look kit, the browser test and the look review
   all really run, for a site saved in a subfolder;
3. a plan with no room for a designer still gets the kit, from the chosen look's starting values;
4. when the browser test can't open the build, the run and the answer say why;
5. a booking site whose owner must see the bookings is offered a technology with a server first.
"""
import json
import os
import unittest
from unittest import mock

from test_app_browser_test import STARTS
from test_app_core_starts import tool_call
from test_app_look_kit import DESIGN
from test_app_provider_correctness import RunBase
from test_app_tech_choice import role_of
from bubs_core import browsertest as B, lookkit as L, planning, tech
from bubs_core.catalog import Catalog
from bubs_core.providers.mock import Mock

YOGA = ("Build a website for Shanti Yoga Studio in Pune where customers see the weekly class timetable, book a "
        "spot in a class with their name and phone number, and see a confirmation, while the owner can see the "
        "bookings. The look is calm and warm.")
SITE = ("<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        "<title>Shanti Yoga</title><link rel=stylesheet href='/look/theme.css'><link rel=stylesheet "
        "href='/look/kit.css'></head><body><header class=k-hero><h1>Shanti Yoga Studio</h1>"
        "<p>Calm classes in Pune</p></header><main><h2>This week</h2><ul><li>Mon 7:00 Hatha</li></ul>"
        "</main></body></html>")
# The Captain's first plan in the paid test: six roles where a squad allows four.
TOO_BIG = {"goal": "Shanti Yoga site", "tasks": [
    {"id": "t1", "role": "architect", "task": "plan the pages", "deps": []},
    {"id": "t2", "role": "designer", "task": "the look", "deps": ["t1"]},
    {"id": "t3", "role": "developer", "task": "the site", "deps": ["t2"]},
    {"id": "t4", "role": "qa-tester", "task": "tests", "deps": ["t3"]},
    {"id": "t5", "role": "security", "task": "check", "deps": ["t3"]},
    {"id": "t6", "role": "design-critic", "task": "check the look", "deps": ["t3"]}]}
# What the Captain made of it after the ask: the designer merged away.
MERGED = {"goal": "Shanti Yoga site", "tasks": [
    {"id": "t1", "role": "architect", "task": "plan the pages", "deps": []},
    {"id": "t2", "role": "developer", "task": "the site", "deps": ["t1"]},
    {"id": "t3", "role": "critic", "task": "check", "deps": ["t2"]},
    {"id": "t4", "role": "design-critic", "task": "check the look", "deps": ["t2"]}]}


class Plans(unittest.TestCase):
    def test_the_design_critic_is_a_reviewer_not_a_worker(self):
        self.assertEqual(planning.workers(MERGED), {"architect", "developer"})
        self.assertIn("design critic don't count", planning.PLAN_RULES)
        self.assertIn("keeps one designer task", planning.PLAN_RULES)

    def test_a_build_plan_within_the_limit_gets_a_designer_before_the_code(self):
        plan = json.loads(json.dumps(MERGED))
        note = planning.keep_designer(plan, Catalog().roles(), 4)
        self.assertIn("added a designer task", note)
        order = [t["role"] for t in plan["tasks"]]
        self.assertEqual(order[:3], ["architect", "designer", "developer"])
        d = plan["tasks"][1]
        self.assertEqual(d["deps"], ["t1"])
        self.assertIn(d["id"], plan["tasks"][2]["deps"])
        self.assertIn("LOOK SHEET", d["task"])
        self.assertIsNone(planning.keep_designer(plan, Catalog().roles(), 4))      # once only

    def test_no_designer_is_added_past_the_limit_or_outside_a_build(self):
        duo = {"tasks": [{"id": "a", "role": "architect", "task": "x"}, {"id": "b", "role": "developer", "task": "y"}]}
        self.assertIsNone(planning.keep_designer(duo, Catalog().roles(), 2))
        notes = {"tasks": [{"id": "a", "role": "researcher", "task": "x"}]}
        self.assertIsNone(planning.keep_designer(notes, Catalog().roles(), 4))


class Technology(unittest.TestCase):
    def test_a_booking_site_whose_owner_sees_the_bookings_gets_a_server_first(self):
        self.assertTrue(tech.BY_ID[tech.recommend(YOGA)[0]]["runs"])
        self.assertNotEqual(tech.recommend(YOGA)[0], "static")
        self.assertNotEqual(tech.recommend("A website where the owner can see the messages people send")[0],
                            "static")
        self.assertEqual(tech.recommend("a portfolio website for a photographer")[0], "static")


class SubfolderSites(unittest.TestCase):
    def setUp(self):
        import tempfile
        import shutil
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def put(self, name, text="<h1>hi</h1>"):
        p = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def test_a_site_in_a_subfolder_is_found_and_two_are_not_guessed_between(self):
        self.put("package.json", json.dumps({"scripts": {"test": "node t.js"}}))
        self.put("node_modules/x/index.html")
        self.put("look/index.html")
        self.assertFalse(B.can_test(self.tmp))
        self.put("yoga/shanti-yoga/index.html")
        self.assertEqual(B.app_root(self.tmp), os.path.join(self.tmp, "yoga", "shanti-yoga"))
        self.assertTrue(B.can_test(self.tmp))
        self.put("yoga/other/index.html")
        self.assertIsNone(B.app_root(self.tmp))
        self.assertIn("no start script", B.not_testable_why(self.tmp))
        self.put("index.html")
        self.assertEqual(B.app_root(self.tmp), self.tmp)            # the top folder comes first


class SmallBuild(RunBase):
    """A Captain-planned squad build, as a person would start it, with running code on."""

    def setUp(self):
        super().setUp()
        for p in (mock.patch("bubs_core.fence.available", return_value=True),
                  mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})):
            p.start()
            self.addCleanup(p.stop)
        self.ws = os.path.join(self.tmp, "ws")
        B.register(self.tools, self.ws)
        self.seen, self.captain = {}, []

    def answer(self, req):
        first = req.full_system() + req.messages[0]["content"]
        if "## Captain" in req.full_system():
            self.captain.append(req)
            return json.dumps(TOO_BIG if len(req.messages) == 1 else MERGED)
        if req.messages[0].get("images"):
            self.seen["review"] = req
            return json.dumps({"verdict": "good", "score": 8, "strengths": "calm", "fixes": []})
        if "You test a web app the way its real users would" in first:
            self.seen["journeys"] = first
            return json.dumps({"journeys": []})
        role, tid = role_of(req)
        self.seen.setdefault(role, tid)
        if len(req.messages) == 1 and role == "designer":
            return tool_call("design.md", DESIGN)
        if len(req.messages) == 1 and role == "developer":
            return tool_call(self.site_path, SITE)
        if "critic" in role:
            return "VERDICT: PASS\nok"
        return "done"

    def build(self, site_path="yoga/shanti-yoga/index.html", size="squad"):
        self.site_path = site_path
        o = self.orch(Mock(responder=self.answer), run_check=True, synthesize=True)
        plan = o.plan(YOGA, size=size)
        return plan, o.run(plan)

    @unittest.skipUnless(STARTS, "no browser on this computer that starts headless")
    def test_the_look_kit_browser_test_and_look_review_all_run_for_a_site_in_a_subfolder(self):
        plan, out = self.build()
        # the plan: the Captain was asked to keep the designer, and the plan has one before the code
        self.assertIn("keep the designer's task", json.dumps(self.captain[1].messages))
        roles = [t["role"] for t in plan["tasks"]]
        self.assertIn("designer", roles)
        self.assertLess(roles.index("designer"), roles.index("developer"))
        self.assertLessEqual(len(planning.workers(plan)), planning.SIZES["squad"])
        self.assertNotIn("warning", plan)
        # the look kit
        self.assertEqual(out["look_kit"]["from"], "design")
        self.assertEqual(L.load(self.ws)["display"], "cormorant-garamond")
        # the browser test opened the subfolder's site, with the project's look kit
        bt = out["browser_test"]
        self.assertTrue(bt["ran"], bt)
        rep = B.load(out["id"])
        self.assertEqual(rep["root"], "yoga/shanti-yoga")
        self.assertTrue(rep["pages"][0].get("desktop_shot"), rep["pages"])
        self.assertIn("Shanti Yoga Studio", self.seen["journeys"])
        # the look review saw the screenshots
        self.assertIn("review", self.seen)
        self.assertTrue(out["look_review"]["ran"], out["look_review"])

    def test_a_plan_with_no_room_for_a_designer_still_gets_the_kit(self):
        self.site_path = "index.html"
        r = self.orch(Mock(responder=self.answer)).run({"goal": YOGA, "tasks": [
            {"id": "t1", "role": "developer", "task": "the site", "deps": []}]})
        self.assertEqual(r["look_kit"]["from"], "defaults")
        self.assertIn("no designer", r["look_kit"]["notes"][0])
        self.assertTrue(os.path.isfile(os.path.join(self.ws, "look", "theme.css")))

    def test_when_the_browser_test_cant_open_the_build_the_answer_says_why(self):
        self.site_path = "notes/readme.md"
        syn = []
        orig = self.answer

        def answer(req):
            if "TASK: synthesis" in req.full_system() + req.messages[0]["content"]:
                syn.append(req.full_system() + json.dumps(req.messages))
                return "Here it is."
            return orig(req)
        o = self.orch(Mock(responder=answer), run_check=True, synthesize=True)
        out = o.run({"goal": YOGA, "tasks": [{"id": "t1", "role": "developer", "task": "the site", "deps": []},
                                             {"id": "t2", "role": "critic", "task": "check", "deps": ["t1"]}]})
        self.assertFalse(out["browser_test"]["ran"])
        self.assertIn("no start script", out["browser_test"]["detail"])
        self.assertIn("didn't run", out["look_review"]["detail"])
        self.assertTrue(syn and "no start script" in syn[0], syn)
        # a one-task build has no summary call: Bubs adds the line to the answer itself
        one = self.orch(Mock(responder=self.answer), run_check=True, synthesize=True).run(
            {"goal": YOGA, "tasks": [{"id": "t1", "role": "developer", "task": "the site", "deps": []}]})
        self.assertIn("Bubs didn't test this in a browser: there is no start script", one["final"]["output"])
        rows = self.db.q("SELECT detail FROM trace WHERE run_id = ? AND event = 'browser_test_skipped'", (out["id"],))
        self.assertIn("no start script", rows[0]["detail"])

if __name__ == "__main__":
    unittest.main()
