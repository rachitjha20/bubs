"""Planning: roles picked from the goal's words, the Captain planning inside a team preset, one repair
round for an unusable plan, and a fallback so a run never fails only because planning did."""
import json
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401  (import path)
from bubs_core import planning
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import ProviderError, make
from bubs_core.usage import Ledger


def roles_of(plan):
    return [t["role"] for t in plan["tasks"]]


class RankTest(unittest.TestCase):
    def setUp(self):
        self.c = Catalog()
        self.R = self.c.roles()

    def test_goal_words_pick_the_roles_that_do_that_work(self):
        cases = {
            "Check if a dog-walking app could work in Pune": ["idea-analyst"],
            "Hire my first two engineers and plan onboarding": ["people-lead"],
            "Forecast revenue for next year for my bakery": ["forecaster"],
        }
        for goal, want in cases.items():
            self.assertEqual(roles_of(planning.fallback_plan(goal, self.R, "solo")), want, goal)

    def test_plural_and_verb_forms_match(self):
        top = planning.rank_roles("pricing for our competitors", list(self.R), self.R)[:2]
        self.assertEqual({r for r, _ in top}, {"finance", "strategist"})

    def test_preset_picks_on_topic_roles_not_just_the_first_ones(self):
        goal = "Write a launch plan, pricing and a competitor comparison for a Pune dog-walking app"
        p = planning.team_plan(goal, self.c.team("startup")["roles"], self.R, "duo")
        self.assertIn("marketer", roles_of(p))
        self.assertNotIn("architect", roles_of(p))          # the old plan took the preset's first two
        self.assertEqual(roles_of(p)[-1], "critic")
        self.assertIn("architect", p["trimmed"])
        planning.validate(p, self.R)

    def test_no_match_still_gives_a_plan(self):
        p = planning.team_plan("zzz qqq", self.c.team("startup")["roles"], self.R, "solo")
        self.assertEqual(len(p["tasks"]), 1)
        self.assertEqual(roles_of(planning.fallback_plan("zzz qqq", self.R, "solo")), ["researcher"])

    def test_full_preset_keeps_every_role_and_its_order(self):
        preset = self.c.team("startup")["roles"]
        p = planning.team_plan("x", preset, self.R, "full")
        self.assertEqual(roles_of(p)[:-1], [r for r in preset if r != "critic"])

    def test_each_task_names_the_roles_focus(self):
        p = planning.fallback_plan("Forecast revenue", self.R, "solo")
        self.assertIn("your focus:", p["tasks"][0]["task"])


class CaptainPlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-plan-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.ledger = Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, replies, **kw):
        """A provider that answers planning requests from a list and records them."""
        self.seen = []

        def responder(req):
            self.seen.append(req)
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r if isinstance(r, str) else json.dumps(r)
        return Orchestrator(Catalog(), make("mock", responder=responder), self.db, ledger=self.ledger, **kw)

    def test_offline_mock_plans_without_a_model_call(self):
        o = Orchestrator(Catalog(), make("mock"), self.db)
        p = o.plan("Write a launch plan for a Pune dog-walking app")
        self.assertIn("marketer", roles_of(p))
        self.assertEqual(o.provider.calls, [])
        self.assertEqual(o.run(p)["status"], "ok")

    def test_a_good_plan_is_used_as_is(self):
        good = {"goal": "g", "tasks": [{"id": "a", "role": "finance", "task": "price it"}]}
        p = self.orch([good]).plan("price my app", size="solo")
        self.assertEqual(roles_of(p), ["finance"])
        self.assertNotIn("note", p)
        self.assertIn("finance: Pricing math", self.seen[0].system)    # the role menu is sent

    def test_bad_json_gets_one_repair_with_the_reason(self):
        good = {"goal": "g", "tasks": [{"id": "a", "role": "finance", "task": "price it"}]}
        p = self.orch(["Sure! Here is a plan.", good]).plan("price my app", size="solo")
        self.assertEqual(roles_of(p), ["finance"])
        self.assertIn("repaired once", p["note"])
        last = self.seen[1].messages
        self.assertEqual(last[1]["role"], "assistant")
        self.assertIn("not JSON", last[2]["content"])
        kinds = [r[0] for r in self.db.q("SELECT task_id FROM usage ORDER BY id")]
        self.assertEqual(kinds, ["plan", "plan-repair"])

    def test_twice_unusable_falls_back_and_says_why(self):
        bad = {"goal": "g", "tasks": [{"id": "a", "role": "wizard", "task": "magic"}]}
        p = self.orch([bad, bad]).plan("Forecast revenue for my bakery", size="solo")
        self.assertEqual(roles_of(p), ["forecaster"])
        self.assertIn("unknown role", p["note"])

    def test_a_provider_outage_falls_back_but_a_missing_key_stops(self):
        p = self.orch([ProviderError("down", "server")]).plan("Forecast revenue", size="solo")
        self.assertIn("couldn't plan", p["note"])
        with self.assertRaises(ProviderError):
            self.orch([ProviderError("no key", "auth")]).plan("Forecast revenue", size="solo")

    def test_team_planning_is_limited_to_the_preset(self):
        outside = {"goal": "g", "tasks": [{"id": "a", "role": "people-lead", "task": "hire"}]}
        inside = {"goal": "g", "tasks": [{"id": "a", "role": "marketer", "task": "launch it"},
                                         {"id": "b", "role": "critic", "task": "check", "deps": ["a"]}]}
        p = self.orch([outside, inside], captain_plans_teams=True).plan("launch my app", team="startup", size="duo")
        self.assertEqual(roles_of(p), ["marketer", "critic"])
        self.assertIn("unknown role 'people-lead'", self.seen[1].messages[2]["content"])
        self.assertEqual(p["team"], "startup")
        self.assertIn("architect", p["trimmed"])
        self.assertNotIn("people-lead", self.seen[0].system.split("What each role does:")[1])

    def test_team_planning_off_builds_the_preset_plan_without_a_call(self):
        o = self.orch([])
        p = o.plan("Write a launch plan and pricing for my app", team="startup", size="duo")
        self.assertEqual(self.seen, [])
        self.assertIn("marketer", roles_of(p))


if __name__ == "__main__":
    unittest.main()
