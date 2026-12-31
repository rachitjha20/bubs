"""Provider requests name Bubs (31 Dec live test: Groq's Cloudflare front door answers Python's default
User-Agent with 403 "error code: 1010"), and a firewall 403 isn't reported as a refused key."""
import io
import json
import unittest
import urllib.error

import app_helpers  # noqa: F401
from bubs_core import __version__, keys
from bubs_core.providers import make
from bubs_core.providers.base import ProviderError

ENV = {v: "test" for v in keys.ENV_NAMES.values() if v}


class Resp(io.BytesIO):
    status = 200
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class UserAgent(unittest.TestCase):
    def test_every_hosted_request_names_bubs(self):
        seen = []

        def opener(req, timeout=None):
            seen.append(req.get_header("User-agent"))
            return Resp(json.dumps({"data": [{"id": "openai/gpt-oss-20b"}]}).encode())

        for name in ("groq", "openai", "deepseek", "qwen", "xai", "mistral", "openrouter", "together"):
            p = make(name, model="m", opener=opener, env=ENV)
            p.health()
        self.assertTrue(seen)
        self.assertTrue(all(ua == f"bubs-app/{__version__}" for ua in seen), seen)

    def test_a_firewall_block_is_not_called_a_refused_key(self):
        def opener(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"error code: 1010"))

        p = make("groq", model="openai/gpt-oss-20b", opener=opener, env=ENV)
        h = p.health()
        self.assertFalse(h.get("ok"))
        self.assertNotIn("refused the key", json.dumps(h))
        self.assertIn("firewall", json.dumps(h))


class FakeKeyProbe(unittest.TestCase):
    """What the 31 Dec fake-key probe found, from each service's real answer."""
    def test_xai_wrong_key_400_is_a_refused_key(self):
        body = b'{"code":"invalid-argument","error":"Incorrect API key provided. You can obtain an API key from https://console.x.ai."}'

        def opener(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(body))

        h = make("xai", model="grok-4", opener=opener, env=ENV).health()
        self.assertEqual(h["kind"], "auth")
        self.assertIn("refused the key", h["detail"])

    def test_openrouter_public_model_list_does_not_pass_a_bad_key(self):
        def opener(req, timeout=None):
            if req.full_url.endswith("/models"):
                return Resp(json.dumps({"data": [{"id": "openai/gpt-oss-20b"}]}).encode())
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":{"message":"No auth credentials found"}}'))

        h = make("openrouter", model="openai/gpt-oss-20b", opener=opener, env=ENV).health()
        self.assertFalse(h["ok"])
        self.assertEqual(h["kind"], "auth")

    def test_openrouter_good_key_still_lists_models(self):
        def opener(req, timeout=None):
            return Resp(json.dumps({"data": [{"id": "openai/gpt-oss-20b"}]} if req.full_url.endswith("/models")
                                   else {"data": {"label": "x"}}).encode())

        h = make("openrouter", model="openai/gpt-oss-20b", opener=opener, env=ENV).health()
        self.assertTrue(h["ok"])
        self.assertEqual(h["models"], ["openai/gpt-oss-20b"])


if __name__ == "__main__":
    unittest.main()
