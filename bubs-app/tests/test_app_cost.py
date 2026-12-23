"""Spending less: a model per role size (cheap roles on cheap models, checks on the main one) and a token
limit per run (no new task starts once a run has spent it; the rest can be retried)."""
import json
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, config, recovery
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import Result, Usage, make
from bubs_core.usage import Ledger


def plan(*tasks, goal="Test goal"):
    return {"goal": goal, "tasks": [dict(t) for t in tasks]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-cost-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)
        self.catalog = Catalog()

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None, **kw):
        self.provider = make("mock", responder=responder)
        return Orchestrator(self.catalog, self.provider, self.db, self.store, self.ledger, **kw)


class RoleSizesTest(Base):
    def test_every_role_card_has_a_size(self):
        sizes = {r["id"]: r["size"] for r in self.catalog.roles().values()}
        self.assertEqual(set(sizes.values()), {"small", "medium", "large"}, sizes)
        self.assertEqual(sizes["critic"], "large")
        self.assertEqual(sizes["researcher"], "small")
        self.assertEqual(sizes["developer"], "medium")

    def test_each_task_runs_on_its_sizes_model(self):
        o = self.orch(model_tiers={"small": "tiny-1", "medium": "mid-1"})
        o.run(plan({"id": "a", "role": "researcher", "task": "look"},        # small
                   {"id": "b", "role": "developer", "task": "build"},        # medium
                   {"id": "c", "role": "strategist", "task": "plan"}))       # large: no model set
        used = {r["task_id"]: r["model"] for r in self.db.q("SELECT task_id, model FROM usage")}
        self.assertEqual(used, {"a": "tiny-1", "b": "mid-1", "c": "mock-1"})

    def test_critic_always_uses_the_main_model(self):
        o = self.orch(model_tiers={"small": "tiny-1", "medium": "mid-1", "large": "big-1"})
        o.run(plan({"id": "a", "role": "researcher", "task": "look"},
                   {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        used = {r["task_id"]: r["model"] for r in self.db.q("SELECT task_id, model FROM usage")}
        self.assertEqual(used, {"a": "tiny-1", "c": "mock-1"})

    def test_no_tiers_means_one_model(self):
        o = self.orch()
        o.run(plan({"id": "a", "role": "researcher", "task": "look"}))
        self.assertEqual({r["model"] for r in self.db.q("SELECT model FROM usage")}, {"mock-1"})


class TierConfigTest(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(config.validate({"model_tiers": "auto"}), {"model_tiers": "auto"})
        self.assertEqual(config.validate({"model_tiers": {"small": " h ", "large": ""}}), {"model_tiers": {"small": "h"}})
        self.assertEqual(config.validate({"model_tiers": None}), {"model_tiers": {}})
        for bad in ({"tiny": "x"}, ["small"], {"small": 3}, "cheap"):
            with self.assertRaises(BubsError):
                config.validate({"model_tiers": bad})

    def test_auto_takes_the_providers_suggestions(self):
        claude = make("anthropic", model="claude-opus-5-5")
        self.assertEqual(config.tiers_for({"model_tiers": "auto"}, claude),
                         {"small": "claude-haiku-5-5", "medium": "claude-sonnet-5-6"})
        self.assertEqual(config.tiers_for({"model_tiers": "auto"}, make("mock")), {})
        self.assertEqual(config.tiers_for({"model_tiers": {"small": "s"}}, claude), {"small": "s"})
        self.assertEqual(config.tiers_for({}, claude), {})

    def test_secret_looking_model_names_are_refused_on_save(self):
        with self.assertRaises(BubsError):
            config.save({**config.DEFAULTS, "model_tiers": {"small": "sk-ant-api03-" + "a" * 40}})


class TokenLimitTest(Base):
    @staticmethod
    def spender(n):
        return lambda req: Result("out", Usage("actual", n, n), req.model, "end_turn")

    def test_no_task_starts_after_the_limit(self):
        o = self.orch(self.spender(600), run_token_limit=1000, parallel=1)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "one"},
                       {"id": "b", "role": "developer", "task": "two", "deps": ["a"]},
                       {"id": "c", "role": "marketer", "task": "three", "deps": ["b"]}))
        self.assertEqual(r["tasks"]["a"]["status"], "done")              # 1,200 spent after a
        self.assertEqual(r["tasks"]["b"]["status"], "skipped")
        self.assertIn("run token limit reached (1,200 of 1,000 tokens)", r["tasks"]["b"]["reason"])
        self.assertEqual(r["tasks"]["c"]["status"], "skipped")
        self.assertEqual(r["status"], "partial")
        self.assertEqual(len(self.provider.calls), 1)
        traced = [json.loads(x["detail"]) for x in self.db.q("SELECT detail FROM trace WHERE event = 'token_limit'")]
        self.assertEqual(len(traced), 1)

    def test_tasks_in_the_same_wave_start_together(self):
        o = self.orch(self.spender(600), run_token_limit=1000)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "one"},
                       {"id": "b", "role": "developer", "task": "two"}))
        self.assertEqual({r["tasks"][i]["status"] for i in "ab"}, {"done"})   # checked before a wave starts

    def test_no_revision_round_past_the_limit(self):
        def responder(req):
            text = "VERDICT: FIX\n1. a: wrong -> fix" if "ROLE: critic" in req.messages[0]["content"] else "out"
            return Result(text, Usage("actual", 600, 600), req.model, "end_turn")
        o = self.orch(responder, run_token_limit=2000, revise=True)
        o.run(plan({"id": "a", "role": "researcher", "task": "one"},
                   {"id": "c", "role": "critic", "task": "check", "deps": ["a"]}))
        self.assertEqual(len(self.provider.calls), 2)          # no revision, no second review
        self.assertTrue(self.db.q("SELECT 1 FROM trace WHERE event = 'token_limit'"))

    def test_a_retry_gets_a_fresh_allowance(self):
        o = self.orch(self.spender(600), run_token_limit=1000, parallel=1)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "one"},
                       {"id": "b", "role": "developer", "task": "two", "deps": ["a"]}))
        self.assertEqual(r["tasks"]["b"]["status"], "skipped")
        preview = recovery.retry_plan(self.db, r["id"])
        self.assertEqual([t["id"] for t in preview["retry"]], ["b"])
        again = o.retry(r["id"], preview["token"])
        self.assertEqual(again["tasks"]["b"]["status"], "done")
        self.assertEqual(again["tasks"]["a"]["status"], "done")

    def test_no_limit_by_default(self):
        o = self.orch(self.spender(10_000_000), parallel=1)
        r = o.run(plan({"id": "a", "role": "researcher", "task": "one"},
                       {"id": "b", "role": "developer", "task": "two", "deps": ["a"]}))
        self.assertEqual(r["status"], "ok")

    def test_validation(self):
        self.assertEqual(config.validate({"run_token_limit": 0}), {"run_token_limit": 0})
        self.assertEqual(config.validate({"run_token_limit": 200000}), {"run_token_limit": 200000})
        for bad in (5, -1, True, 1.5, "100000"):
            with self.assertRaises(BubsError):
                config.validate({"run_token_limit": bad})


if __name__ == "__main__":
    unittest.main()


class CostLimitTest(Base):
    """run_cost_limit: dollars, at the built-in or your own prices; refused up front when a model has no price."""
    spender = staticmethod(TokenLimitTest.spender)

    def three(self):
        return plan({"id": "a", "role": "researcher", "task": "one"},
                    {"id": "b", "role": "developer", "task": "two", "deps": ["a"]},
                    {"id": "c", "role": "marketer", "task": "three", "deps": ["b"]})

    def test_no_task_starts_after_the_limit(self):
        self.ledger.prices = {"mock-1": {"input": 10, "output": 10}}       # 1,200 tokens = $0.012 a call
        o = self.orch(self.spender(600), run_cost_limit=0.01, parallel=1)
        r = o.run(self.three())
        self.assertEqual(r["tasks"]["a"]["status"], "done")
        self.assertEqual(r["tasks"]["b"]["status"], "skipped")
        self.assertIn("run cost limit reached ($0.0120 of $0.0100)", r["tasks"]["b"]["reason"])
        self.assertEqual(r["status"], "partial")

    def test_a_retry_gets_a_fresh_allowance(self):
        self.ledger.prices = {"mock-1": {"input": 10, "output": 10}}
        o = self.orch(self.spender(600), run_cost_limit=0.01, parallel=1)
        r = o.run(self.three())
        o.retry(r["id"], recovery.retry_plan(self.db, r["id"])["token"])
        statuses = {t["task_id"]: t["status"] for t in self.db.q("SELECT task_id, status FROM run_tasks WHERE run_id = ?", (r["id"],))}
        self.assertEqual(statuses["b"], "done")
        self.assertEqual(statuses["c"], "skipped")

    def test_refused_without_a_price(self):
        o = self.orch(self.spender(600), run_cost_limit=1)
        with self.assertRaises(BubsError) as e:
            o.run(self.three())
        self.assertIn("no price for mock-1", str(e.exception))
        with self.assertRaises(BubsError):
            o.plan("anything")
        self.assertEqual(self.db.q("SELECT COUNT(*) AS n FROM usage")[0]["n"], 0)    # nothing was spent

    def test_tier_models_need_prices_too(self):
        self.ledger.prices = {"mock-1": {"input": 1, "output": 1}}
        o = self.orch(self.spender(10), run_cost_limit=1, model_tiers={"small": "tiny-model"})
        self.assertEqual(o.unpriced_models(), ["tiny-model"])
        with self.assertRaises(BubsError):
            o.run(self.three())

    def test_off_by_default_and_validated(self):
        o = self.orch(self.spender(600))
        self.assertEqual(o.run(self.three())["status"], "ok")
        self.assertEqual(config.validate({"run_cost_limit": 2.5}), {"run_cost_limit": 2.5})
        self.assertEqual(config.validate({"run_cost_limit": 0}), {"run_cost_limit": 0.0})
        for bad in (-1, True, "5", 0.001, 10**6):
            with self.assertRaises(BubsError):
                config.validate({"run_cost_limit": bad})
