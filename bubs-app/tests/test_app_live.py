"""OPTIONAL live provider checks. Skipped unless BUBS_LIVE=1. Each provider also needs its key and
BUBS_LIVE_<PROVIDER>_MODEL (e.g. BUBS_LIVE_OPENAI_MODEL). These cost real tokens: one short call each."""
import os
import unittest

import app_helpers  # noqa: F401
from bubs_core import keys
from bubs_core.providers import Request, make

LIVE = os.environ.get("BUBS_LIVE") == "1"


class Live(unittest.TestCase):
    def check(self, name):
        model = os.environ.get(f"BUBS_LIVE_{name.upper().replace('-', '_')}_MODEL")
        if not model or (make(name).needs_key and not keys.get(name)):
            self.skipTest(f"{name}: key or BUBS_LIVE_{name.upper()}_MODEL not set")
        p = make(name, model=model)
        r = p.generate(Request([{"role": "user", "content": "Reply with the single word: ready"}], max_tokens=20))
        self.assertIn("ready", r.text.lower())
        self.assertEqual(r.usage.kind, "actual", f"{name} returned no usage")
        chunks = list(p.stream(Request([{"role": "user", "content": "Say hi"}], max_tokens=20)))
        self.assertTrue(chunks[-1].text)


@unittest.skipUnless(LIVE, "live provider tests are opt-in (BUBS_LIVE=1)")
class LiveProviders(Live):
    def test_openai(self):
        self.check("openai")

    def test_anthropic(self):
        self.check("anthropic")

    def test_gemini(self):
        self.check("gemini")

    def test_ollama(self):
        self.check("ollama")

    def test_lmstudio(self):
        self.check("lmstudio")
