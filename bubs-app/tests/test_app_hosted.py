"""The hosted OpenAI-compatible services (Mistral, DeepSeek, xAI, Groq, OpenRouter, Together): their own
address and key name, the Chat Completions request against a local stand-in server, and the current default
and size models for OpenAI and Gemini, with their list prices."""
import unittest
from unittest import mock

import app_helpers  # noqa: F401
from app_helpers import FakeAPI
from bubs_core import config, keys, prices
from bubs_core.providers import DEFAULT_MODELS, REGISTRY, ProviderError, Request, make
from bubs_core.providers.compat import HOSTED

ENV = {"mistral": "MISTRAL_API_KEY", "deepseek": "DEEPSEEK_API_KEY", "xai": "XAI_API_KEY", "groq": "GROQ_API_KEY", "qwen": "DASHSCOPE_API_KEY",
       "openrouter": "OPENROUTER_API_KEY", "together": "TOGETHER_API_KEY",
       "fireworks": "FIREWORKS_API_KEY", "cerebras": "CEREBRAS_API_KEY", "moonshot": "MOONSHOT_API_KEY", "zai": "ZAI_API_KEY", "nvidia": "NVIDIA_API_KEY", "huggingface": "HF_TOKEN", "deepinfra": "DEEPINFRA_API_KEY"}


class HostedTest(unittest.TestCase):
    def test_each_has_an_https_address_and_a_key_name(self):
        self.assertEqual({c.name for c in HOSTED}, set(ENV))
        for c in HOSTED:
            self.assertTrue(c.default_base.startswith("https://"), c.name)
            self.assertEqual(keys.ENV_NAMES[c.name], ENV[c.name])
            self.assertIn(c.name, REGISTRY)
            self.assertEqual(config.validate({"provider": c.name}), {"provider": c.name})

    def test_key_from_its_own_variable_and_needed(self):
        p = make("groq", model="m", env={"GROQ_API_KEY": "gk-test"})
        self.assertEqual(p.headers(), {"authorization": "Bearer gk-test"})
        with self.assertRaises(ProviderError) as e:
            make("groq", model="m", env={}).generate(Request([{"role": "user", "content": "hi"}]))
        self.assertEqual(e.exception.kind, "config")

    def test_needs_a_model(self):
        with self.assertRaises(ProviderError) as e:
            make("mistral", env={"MISTRAL_API_KEY": "k"}).generate(Request([{"role": "user", "content": "hi"}]))
        self.assertIn("no model", str(e.exception))

    def test_chat_completions_with_tools_and_usage(self):
        api = FakeAPI()
        try:
            api.add({"model": "grok-x", "choices": [{"message": {"content": "", "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "add_numbers", "arguments": '{"a": 1, "b": 2}'}}]},
                "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 20, "completion_tokens": 5}})
            p = make("xai", model="grok-x", base_url=api.url, env={"XAI_API_KEY": "xk"})
            r = p.generate(Request([{"role": "user", "content": "add"}], tools=[{"name": "add_numbers",
                                                                                   "parameters": {"type": "object"}}]))
            self.assertEqual(r.tool_calls[0]["arguments"], {"a": 1, "b": 2})
            self.assertEqual((r.usage.kind, r.usage.input_tokens), ("actual", 20))
            path, body, headers = api.requests[-1]["path"], api.requests[-1]["body"], api.requests[-1]["headers"]
            self.assertTrue(path.endswith("/chat/completions"))
            self.assertEqual(body["tools"][0]["function"]["name"], "add_numbers")
            self.assertEqual(headers.get("authorization"), "Bearer xk")
        finally:
            api.close()

    def test_base_url_override(self):
        p = make("openrouter", model="m", env={"OPENROUTER_API_KEY": "k", "BUBS_OPENROUTER_BASE_URL": "https://proxy.example/v1"})
        self.assertEqual(p.base, "https://proxy.example/v1")


class DefaultsTest(unittest.TestCase):
    def test_current_defaults_have_prices(self):
        self.assertEqual(DEFAULT_MODELS["openai"], "gpt-6.2-sol")
        self.assertEqual(DEFAULT_MODELS["gemini"], "gemini-3.8-flash")
        for name in ("anthropic", "openai", "gemini"):
            p = REGISTRY[name]
            for m in [DEFAULT_MODELS[name], *getattr(p, "tier_models", {}).values()]:
                self.assertIsNotNone(prices.lookup(m)[0], m)   # so a cost limit works out of the box

    def test_openai_and_gemini_cache_rules(self):
        g = {"kind": "actual", "provider": "openai", "model": "gpt-6-luna", "input_tokens": 1_000_000,
             "output_tokens": 0, "cache_read_tokens": 500_000, "cache_write_tokens": None}
        self.assertAlmostEqual(prices.group_cost(g), 0.5 * 0.10 + 0.5 * 0.01)
        c = {"kind": "actual", "provider": "anthropic", "model": "claude-haiku-5-5", "input_tokens": 0,
             "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 1_000_000}
        self.assertAlmostEqual(prices.group_cost(c), 0.125)


if __name__ == "__main__":
    unittest.main()
