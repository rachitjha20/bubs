"""An AI per kind of task (team_ai, app 2.0.0b19): each kind (engineering, checking, ...) may use its own
provider and model; the main AI is the default for the rest, the Captain and custom roles."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, config
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
from bubs_core.usage import Ledger


def plan(*tasks):
    return {"goal": "Test goal", "tasks": [dict(t) for t in tasks]}


class Routing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-team-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, **kw):
        return Orchestrator(Catalog(), make("mock"), self.db, self.store, self.ledger, **kw)

    def used(self):
        return {r["task_id"]: r["model"] for r in self.db.q("SELECT task_id, model FROM usage WHERE task_id IS NOT NULL")}

    def test_each_kind_of_task_runs_on_its_own_ai(self):
        o = self.orch(team_providers={"engineering": make("mock", model="eng-1"), "checking": make("mock", model="judge-1")},
                      model_tiers={"small": "tiny-1"})
        o.run(plan({"id": "a", "role": "developer", "task": "build"},          # engineering
                   {"id": "b", "role": "marketer", "task": "sell"},            # growth: main AI
                   {"id": "r", "role": "researcher", "task": "look"},          # core, small: the size's model
                   {"id": "c", "role": "critic", "task": "check", "deps": ["a", "b", "r"]}))
        self.assertEqual(self.used(), {"a": "eng-1", "b": "mock-1", "r": "tiny-1", "c": "judge-1"})

    def test_the_kinds_own_ai_wins_over_the_size_model(self):
        o = self.orch(team_providers={"core": make("mock", model="core-1")}, model_tiers={"small": "tiny-1"})
        o.run(plan({"id": "r", "role": "researcher", "task": "look"}))
        self.assertEqual(self.used(), {"r": "core-1"})

    def test_without_team_ai_everything_is_as_before(self):
        o = self.orch()
        o.run(plan({"id": "a", "role": "developer", "task": "build"}, {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        self.assertEqual(set(self.used().values()), {"mock-1"})
        self.assertIsNone(o.team_provider("developer"))
        self.assertIsNone(o.team_provider("no-such-role"))

    def test_cost_limit_knows_the_kinds_models(self):
        o = self.orch(team_providers={"growth": make("mock", model="unpriced-model-9")}, run_cost_limit=1.0)
        self.assertIn("unpriced-model-9", o.unpriced_models())


class Validation(unittest.TestCase):
    def test_good_values_are_cleaned(self):
        self.assertEqual(config.validate({"team_ai": {"engineering": {"provider": "mock", "model": " m1 "}, "growth": None}}),
                         {"team_ai": {"engineering": {"provider": "mock", "model": "m1"}}})
        self.assertEqual(config.validate({"team_ai": {"checking": {"provider": "mock", "model": ""}}}),
                         {"team_ai": {"checking": {"provider": "mock"}}})
        self.assertEqual(config.validate({"team_ai": None}), {"team_ai": {}})

    def test_bad_values_are_refused(self):
        for bad in ({"captain": {"provider": "mock"}}, {"engineering": {"provider": "nobody"}}, {"engineering": "mock"},
                    {"engineering": {"provider": "mock", "key": "sk-x"}}, ["engineering"], {"growth": {"model": "x"}}):
            with self.assertRaises(BubsError, msg=str(bad)):
                config.validate({"team_ai": bad})

    def test_groups_of_roles(self):
        roles = Catalog().roles()
        groups = {rid: config.group_of({"id": rid, **r}) for rid, r in roles.items()}
        self.assertEqual(groups["critic"], "checking")
        self.assertEqual(groups["developer"], "engineering")
        self.assertEqual(groups["marketer"], "growth")
        self.assertEqual(config.group_of({"id": "x", "team": "custom"}), "")
        self.assertTrue(set(groups.values()) <= set(config.TEAM_GROUPS))


class Settings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-team-app-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_saving_team_ai_takes_effect_and_is_kept(self):
        from bubs_core.app import Bubs, ai_by_kind
        b = Bubs(cfg={**config.DEFAULTS, "provider": "mock", "workspace": os.path.join(self.tmp, "ws")})
        try:
            b.update_settings({"team_ai": {"engineering": {"provider": "mock", "model": "eng-1"}}})
            self.assertEqual(b.orch.team_provider("developer").model, "eng-1")
            self.assertIsNone(b.orch.team_provider("marketer"))
            self.assertEqual(config.load()["team_ai"], {"engineering": {"provider": "mock", "model": "eng-1"}})
            k = ai_by_kind(b)
            self.assertEqual(k["engineering"]["model"], "eng-1")
            self.assertTrue(k["growth"]["main"])
            b.reload_keys()                                     # a saved key rebuilds the kinds' AIs too
            self.assertEqual(b.orch.team_provider("developer").model, "eng-1")
            b.update_settings({"team_ai": {}})
            self.assertEqual(b.orch.team_providers, {})
        finally:
            b.db.close()


if __name__ == "__main__":
    unittest.main()
