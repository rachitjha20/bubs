"""One AI for everything, or different AIs for different jobs (app 2.0.0b47): split_ai switches team_ai and
the new role_ai (an AI for one helper, which wins over its kind's AI) on and off without losing them; Qwen is
a named provider; DeepSeek, Qwen and Groq have built-in prices, so a cost limit works when providers are mixed."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, config, keys, prices
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import REGISTRY, make
from bubs_core.usage import Ledger


def plan(*tasks):
    return {"goal": "Test goal", "tasks": [dict(t) for t in tasks]}


class Routing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-role-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def used(self):
        return {r["task_id"]: r["model"] for r in self.db.q("SELECT task_id, model FROM usage WHERE task_id IS NOT NULL")}

    def test_a_helpers_own_ai_wins_over_its_kinds_and_the_size_model(self):
        o = Orchestrator(Catalog(), make("mock"), self.db, self.store, self.ledger,
                         team_providers={"engineering": make("mock", model="eng-1")},
                         role_providers={"security": make("mock", model="sec-1"),
                                         "researcher": make("mock", model="look-1")},
                         model_tiers={"small": "tiny-1"})
        o.run(plan({"id": "a", "role": "developer", "task": "build"},            # engineering's AI
                   {"id": "s", "role": "security", "task": "check"},     # its own, over engineering's
                   {"id": "r", "role": "researcher", "task": "look"},             # its own, over the small model
                   {"id": "m", "role": "marketer", "task": "sell"}))              # main AI
        self.assertEqual(self.used(), {"a": "eng-1", "s": "sec-1", "r": "look-1", "m": "mock-1"})

    def test_cost_limit_names_the_unpriced_helper_and_provider(self):
        o = Orchestrator(Catalog(), make("mock", model="claude-opus-5-5"), self.db, self.store, self.ledger,
                         role_providers={"critic": make("mock", model="no-price-7")}, run_cost_limit=1.0)
        self.assertEqual(o.unpriced_models(), ["no-price-7"])
        with self.assertRaises(BubsError) as e:
            o.check_cost_limit()
        self.assertIn("no-price-7 on mock (for critic)", str(e.exception))

    def test_mixed_providers_with_known_prices_keep_to_the_limit(self):
        o = Orchestrator(Catalog(), make("mock", model="claude-opus-5-5"), self.db, self.store, self.ledger,
                         team_providers={"engineering": make("mock", model="deepseek-flash")},
                         role_providers={"critic": make("mock", model="qwen4-max")}, run_cost_limit=1.0)
        o.check_cost_limit()                       # every model has a price: no refusal
        self.assertEqual(o.unpriced_models(), [])


class Validation(unittest.TestCase):
    def test_role_ai_is_cleaned_and_checked(self):
        self.assertEqual(config.validate({"role_ai": {"critic": {"provider": "qwen", "model": " qwen4-max "}, "developer": None}}),
                         {"role_ai": {"critic": {"provider": "qwen", "model": "qwen4-max"}}})
        self.assertEqual(config.validate({"role_ai": None}), {"role_ai": {}})
        for bad in ({"captain": {"provider": "mock"}}, {"Bad Id": {"provider": "mock"}}, {"critic": {"provider": "nobody"}},
                    {"critic": {"provider": "mock", "key": "x"}}, ["critic"], {f"r{i}": {"provider": "mock"} for i in range(61)}):
            with self.assertRaises(BubsError, msg=str(bad)):
                config.validate({"role_ai": bad})

    def test_split_ai(self):
        self.assertEqual(config.validate({"split_ai": True}), {"split_ai": True})
        self.assertEqual(config.validate({"split_ai": None}), {"split_ai": None})
        with self.assertRaises(BubsError):
            config.validate({"split_ai": "yes"})
        on = {"team_ai": {"growth": {"provider": "mock"}}}
        self.assertTrue(config.split_on(on))                       # saved before b47: keeps working
        self.assertFalse(config.split_on({}))                      # the default is one AI
        self.assertFalse(config.split_on({**on, "split_ai": False}))
        self.assertTrue(config.split_on({"split_ai": True}))


class Qwen(unittest.TestCase):
    def test_qwen_is_a_named_provider(self):
        self.assertIn("qwen", REGISTRY)
        self.assertEqual(keys.ENV_NAMES["qwen"], "DASHSCOPE_API_KEY")
        p = make("qwen", model="qwen4-max", env={"DASHSCOPE_API_KEY": "sk-test-not-real"})
        self.assertEqual(p.base, "https://dashscope-intl.aliyuncs.com/compatible-mode/v1")
        url, body = p.build(__import__("bubs_core.providers.base", fromlist=["Request"]).Request(
            model="qwen4-max", system="s", messages=[{"role": "user", "content": "hi"}], max_tokens=50))
        self.assertTrue(url.endswith("/compatible-mode/v1/chat/completions"))
        self.assertEqual(body["model"], "qwen4-max")
        own = make("qwen", env={"DASHSCOPE_API_KEY": "k", "BUBS_QWEN_BASE_URL": "https://ws1.us-east-1.maas.aliyuncs.com/compatible-mode/v1"})
        self.assertIn("us-east-1", own.base)

    def test_built_in_prices_for_deepseek_qwen_and_groq(self):
        for m in ("deepseek-flash", "deepseek-v4-pro", "qwen4-max", "qwen3.7-plus", "openai/gpt-oss-120b"):
            self.assertIsNotNone(prices.lookup(m)[0], m)
        # DeepSeek is priced at its peak rate at all hours, so a limit is never too generous.
        self.assertEqual(prices.lookup("deepseek-flash")[0]["output"], 1.20)
        # Hosted OpenAI-compatible services count cached tokens inside the input, like OpenAI.
        g = {"kind": "actual", "provider": "deepseek", "model": "deepseek-flash", "input_tokens": 1_000_000,
             "output_tokens": 0, "cache_read_tokens": 1_000_000, "cache_write_tokens": 0, "calls": 1}
        self.assertAlmostEqual(prices.group_cost(g), 0.006)


class MixedLiveCheck(unittest.TestCase):
    """The prepared two-provider test (live-check --mix), tried here on the offline demo model only."""
    def test_the_writer_and_the_judge_go_to_their_own_providers(self):
        from bubs_core import livecheck
        tmp = tempfile.mkdtemp(prefix="bubs-mix-")
        db = Database(os.path.join(tmp, "c.db"))
        try:
            c = livecheck.Check("mock", "writer-1", Ledger(db))
            self.assertEqual(c.stage("mixed", lambda: c.mixed("mock", "judge-9")), "ok", c.results)
            self.assertIn("write on mock · writer-1", c.results[-1]["detail"])
            self.assertIn("check on mock · judge-9", c.results[-1]["detail"])
        finally:
            db.close()
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_judge_asking_for_a_fix_still_passes_the_routing_check_and_says_so(self):
        # 31 Dec live test: Groq's Judge gave a FIX, the run came out partial, and the check said fail
        # although each task had gone to its own provider.
        from bubs_core import livecheck
        from bubs_core.providers.mock import Mock
        real = Mock.default

        def fix(req):
            last = req.messages[-1]["content"] if req.messages else ""
            return "VERDICT: FIX\nSay sourdough." if "ROLE: critic" in last else real(req)
        tmp = tempfile.mkdtemp(prefix="bubs-mix-")
        db = Database(os.path.join(tmp, "c.db"))
        try:
            with mock.patch.object(Mock, "default", staticmethod(fix)):
                c = livecheck.Check("mock", "writer-1", Ledger(db))
                self.assertEqual(c.stage("mixed", lambda: c.mixed("mock", "judge-9")), "ok", c.results)
            self.assertIn("Judge's verdict FIX", c.results[-1]["detail"])
            self.assertIn("mock ", c.results[-1]["detail"])
        finally:
            db.close()
            shutil.rmtree(tmp, ignore_errors=True)


class Settings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-role-app-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_switching_between_one_ai_and_different_ais_keeps_the_picks(self):
        from bubs_core.app import Bubs, ai_by_role
        b = Bubs(cfg={**config.DEFAULTS, "provider": "mock", "workspace": os.path.join(self.tmp, "ws")})
        try:
            b.update_settings({"split_ai": True, "role_ai": {"critic": {"provider": "mock", "model": "judge-2"}},
                               "team_ai": {"engineering": {"provider": "mock", "model": "eng-2"}}})
            self.assertEqual(b.orch.team_provider("critic").model, "judge-2")
            self.assertEqual(b.orch.team_provider("developer").model, "eng-2")
            self.assertEqual(ai_by_role(b)["critic"]["model"], "judge-2")
            b.update_settings({"split_ai": False})                  # one AI for everything
            self.assertIsNone(b.orch.team_provider("critic"))
            self.assertIsNone(b.orch.team_provider("developer"))
            self.assertEqual(config.load()["role_ai"], {"critic": {"provider": "mock", "model": "judge-2"}})
            b.update_settings({"split_ai": True})                   # the picks come back
            self.assertEqual(b.orch.team_provider("critic").model, "judge-2")
            b.reload_keys()
            self.assertEqual(b.orch.team_provider("critic").model, "judge-2")
            with self.assertRaises(BubsError):
                b.update_settings({"role_ai": {"no-such-helper": {"provider": "mock"}}})
        finally:
            b.db.close()

    def test_spend_check_sees_role_ai_only_while_split(self):
        from bubs_core import mcp_server as M
        s = {"provider": "ollama", "role_ai": {"critic": {"provider": "qwen"}}}
        self.assertIn("qwen", M.spend_check(s))
        self.assertIsNone(M.spend_check({**s, "split_ai": False}))


if __name__ == "__main__":
    unittest.main()
