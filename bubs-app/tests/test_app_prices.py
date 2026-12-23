"""Cost in money: built-in Claude list prices, your own prices (which win), the provider-specific cache
rules, estimates labelled as estimates, unknown calls counted but not priced, and the setting checked."""
import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, cli, config, prices
from bubs_core.db import Database
from bubs_core.orchestrator import card
from bubs_core.providers.base import Result, Usage
from bubs_core.usage import Ledger


def result(provider, model, usage):
    return Result(text="x", provider=provider, model=model, usage=usage, latency_ms=5)


class PriceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-price-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_claude_list_price(self):
        led = Ledger(self.db)
        led.record(result("anthropic", "claude-opus-5-6", Usage("actual", 1_000_000, 100_000)))
        c = led.summary()["cost"]
        self.assertAlmostEqual(c["actual_usd"], 4.0 + 2.0)
        self.assertEqual(c["estimated_usd"], 0)

    def test_anthropic_cache_counts_apart_openai_inside(self):
        led = Ledger(self.db, {"gpt-x": {"input": 2, "output": 8, "cache_read": 0.5}})
        led.record(result("anthropic", "claude-sonnet-5-6", Usage("actual", 1_000_000, 0, 1_000_000, 1_000_000)),
                   run_id="a")
        led.record(result("openai", "gpt-x", Usage("actual", 1_000_000, 0, 400_000)), run_id="b")
        self.assertAlmostEqual(led.summary("a")["cost"]["actual_usd"], 2.0 + 0.10 + 2.5)
        self.assertAlmostEqual(led.summary("b")["cost"]["actual_usd"], 0.6 * 2 + 0.4 * 0.5)

    def test_yours_win_and_missing_are_named(self):
        led = Ledger(self.db, {"claude-opus-5-6": {"input": 1, "output": 1}})
        led.record(result("anthropic", "claude-opus-5-6", Usage("actual", 1_000_000, 1_000_000)))
        led.record(result("ollama", "llama9", Usage("actual", 500, 500)))
        s = led.summary()
        self.assertAlmostEqual(s["cost"]["actual_usd"], 2.0)
        self.assertEqual(s["cost"]["unpriced_models"], ["llama9"])
        src = {g["model"]: g["price_source"] for g in s["groups"]}
        self.assertEqual(src["claude-opus-5-6"], "yours")
        self.assertIsNone(src["llama9"])

    def test_estimates_and_unknown(self):
        led = Ledger(self.db)
        led.record(result("anthropic", "claude-haiku-5-5", Usage("estimated", 1_000_000, 1_000_000)))
        led.record_unknown("anthropic", "claude-haiku-5-5")
        c = led.summary()["cost"]
        self.assertAlmostEqual(c["estimated_usd"], 0.6)
        self.assertEqual(c["actual_usd"], 0)
        self.assertEqual(c["unpriced_calls"], 1)
        self.assertEqual(c["unpriced_models"], [])
        self.assertEqual(prices.line(c), "Cost at list prices: ~$0.6000 (estimated tokens)")

    def test_card_line(self):
        led = Ledger(self.db)
        led.record(result("anthropic", "claude-opus-5-6", Usage("actual", 10_000, 1_000)), run_id="r1")
        text = card({"id": "r1", "goal": "g", "status": "ok", "tasks": {}, "size": "solo"}, led)
        self.assertIn("Cost at list prices: $0.0600 (provider-reported tokens)", text)
        led2 = Ledger(self.db)
        led2.record(result("mock", "mock-1", Usage("estimated", 10, 10)), run_id="r2")
        self.assertNotIn("Cost", card({"id": "r2", "goal": "g", "status": "ok", "tasks": {}, "size": "solo"}, led2))

    def test_validate(self):
        self.assertEqual(config.validate({"prices": {}})["prices"], {})
        self.assertEqual(config.validate({"prices": {"m": {"input": 1, "output": 2}}})["prices"],
                         {"m": {"input": 1.0, "output": 2.0}})
        for bad in ([1], {"m": {"input": 1}}, {"m": {"input": -1, "output": 1}}, {"m": {"input": True, "output": 1}},
                    {"m": {"input": 1, "output": 1, "tip": 3}}, {"": {"input": 1, "output": 1}}):
            with self.assertRaises(BubsError):
                config.validate({"prices": bad})

    def test_money(self):
        self.assertEqual(prices.money(0.01234), "$0.0123")
        self.assertEqual(prices.money(1234.5), "$1,234.50")


class CliTest(unittest.TestCase):
    def test_prices_command(self):
        tmp = tempfile.mkdtemp(prefix="bubs-pricecli-")
        try:
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}), redirect_stdout(out):
                self.assertEqual(cli.main(["prices"]), 0)
                self.assertEqual(cli.main(["usage"]), 0)
            self.assertIn("claude-opus-5-6: in 4, out 20, cache read 0.2", out.getvalue())
            self.assertIn('"cost"', out.getvalue())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
