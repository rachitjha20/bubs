"""A provider key typed into a model box is refused, never repeated, and never used (31 Dec: a Groq key pasted
into Bubs Desktop's model box for Product and design was saved, because nothing knew the gsk_ shape)."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, config, security

# Made-up keys in each provider's shape, built from repeats. None of these is real.
KEYS = {
    "openai": "sk-proj-" + "Ab12" * 10,
    "anthropic": "sk-ant-api03-" + "Cd34" * 10,
    "gemini": "AIza" + "Ef56" * 9,
    "deepseek": "sk-" + "0a1b" * 8,
    "qwen": "sk-" + "9f8e" * 8,
    "openrouter": "sk-or-v1-" + "7d6c" * 16,
    "groq": "gsk_" + "Gh78" * 13,
    "xai": "xai-" + "Ij90" * 20,
    "mistral": "Kl12" * 8,                # built, not written out, so secret scanners see no key
    "together": "a1b2c3d4" * 8,
    "together_new": "tgp_v1_" + "Zz99" * 10,
    "huggingface": "hf_" + "Qq11" * 9,
    "replicate": "r8_" + "Rr22" * 9,
    "perplexity": "pplx-" + "Pp33" * 12,
    "fireworks": "fw_" + "Ff44" * 6,
    "cerebras": "csk-" + "Cc55" * 12,
}
MODELS = ["openai/gpt-oss-20b", "claude-haiku-5-5", "qwen3.8-max", "llama-3.3-70b-versatile", "deepseek-v4-pro",
          "mistral-large-latest", "meta-llama/Llama-3.3-70B-Instruct-Turbo", "gemini-3.5-flash", "llama3:8b",
          "grok-4", "gpt-5.5-mini", "qwen/qwen3.8-27b"]


def places(key):
    return [{"model": key}, {"team_ai": {"product": {"provider": "groq", "model": key}}},
            {"role_ai": {"critic": {"provider": "groq", "model": key}}}, {"model_tiers": {"small": key}},
            {"fallbacks": [{"provider": "groq", "model": key}]}, {"prices": {key: {"input": 1, "output": 2}}}]


class Shapes(unittest.TestCase):
    def test_every_providers_key_shape_is_known(self):
        for who, key in KEYS.items():
            self.assertTrue(security.looks_like_key(key), who)

    def test_model_names_are_not_keys(self):
        for m in MODELS:
            self.assertFalse(security.looks_like_key(m), m)

    def test_prefixed_keys_are_masked_in_text(self):
        for who in ("groq", "xai", "huggingface", "replicate", "perplexity", "fireworks", "cerebras", "together_new"):
            text = f"model {KEYS[who]} not found"
            self.assertNotIn(KEYS[who], security.redact(text), who)


class Refused(unittest.TestCase):
    def test_validate_refuses_a_key_anywhere_a_model_goes_and_never_repeats_it(self):
        for who, key in KEYS.items():
            for change in places(key):
                with self.assertRaises(BubsError) as e:
                    config.validate(change)
                msg = str(e.exception)
                self.assertIn("Key for", msg)
                self.assertNotIn(key[:10], msg, (who, change))


class AlreadySaved(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-keyset-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_saved_key_is_not_used_and_goes_at_the_next_save(self):
        key = KEYS["groq"]
        with open(config.path(), "w", encoding="utf-8") as f:     # as Aditya's config.json was, with a fake key
            json.dump({"provider": "mock", "split_ai": True,
                       "team_ai": {"product": {"provider": "mock", "model": key},
                                   "engineering": {"provider": "mock", "model": "eng-1"}}}, f)
        cfg = config.load()
        self.assertEqual(cfg["team_ai"], {"product": {"provider": "mock"}, "engineering": {"provider": "mock", "model": "eng-1"}})
        self.assertEqual(cfg["_keys_in_settings"], ["team_ai"])
        from bubs_core.app import Bubs, doctor, doctor_text
        b = Bubs(cfg={**cfg, "workspace": os.path.join(self.tmp, "ws")})
        try:
            self.assertNotEqual(b.orch.team_provider("product-manager") and b.orch.team_provider("product-manager").model, key)
            d = doctor(b)
            self.assertEqual(d["keys_in_settings"], ["team_ai"])
            self.assertNotIn(key, json.dumps(d) + doctor_text(d))
            self.assertIn("Key for", doctor_text(d))
            b.update_settings({"max_tokens": 4096})
            with open(config.path(), encoding="utf-8") as f:
                self.assertNotIn(key, f.read())
            self.assertEqual(doctor(b)["keys_in_settings"], [])
        finally:
            b.db.close()

    def test_save_refuses_a_key_without_repeating_it(self):
        key = KEYS["xai"]
        with self.assertRaises(BubsError) as e:
            config.save({**config.DEFAULTS, "model": key})
        self.assertNotIn(key[:10], str(e.exception))
        self.assertFalse(os.path.exists(config.path()))


if __name__ == "__main__":
    unittest.main()
