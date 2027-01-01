"""What the 31 Dec fake-key probes of every hosted provider found, from each service's real answer."""
import io
import json
import unittest
import urllib.error

import app_helpers  # noqa: F401
from bubs_core import keys
from bubs_core.providers import make

ENV = {v: "test" for v in keys.ENV_NAMES.values() if v}


class Resp(io.BytesIO):
    status = 200
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def refuse(code, body):
    def opener(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(body))
    return opener


def public_list(req, timeout=None):
    if req.full_url.endswith("/models"):
        return Resp(json.dumps({"data": [{"id": "some/model"}]}).encode())
    raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"bad key"}'))


class Probe(unittest.TestCase):
    def test_xai_wrong_key_400_is_a_refused_key(self):
        body = b'{"code":"invalid-argument","error":"Incorrect API key provided. You can obtain an API key from https://console.x.ai."}'
        h = make("xai", model="grok-4", opener=refuse(400, body), env=ENV).health()
        self.assertEqual(h["kind"], "auth")
        self.assertIn("refused the key", h["detail"])

    def test_a_public_model_list_does_not_pass_a_bad_key(self):
        for name in ("openrouter", "huggingface"):
            h = make(name, model="some/model", opener=public_list, env=ENV).health()
            self.assertFalse(h["ok"], name)
            self.assertEqual(h["kind"], "auth", name)

    def test_a_good_key_still_lists_models(self):
        def ok(req, timeout=None):
            return Resp(json.dumps({"data": [{"id": "some/model"}], "name": "me"}).encode())
        for name in ("openrouter", "huggingface"):
            h = make(name, model="some/model", opener=ok, env=ENV).health()
            self.assertTrue(h["ok"], name)
            self.assertEqual(h["models"], ["some/model"])

    def test_nvidia_says_its_list_is_public(self):
        h = make("nvidia", model="some/model", opener=public_list, env=ENV).health()
        self.assertTrue(h["ok"])
        self.assertIs(h["key_checked"], False)
        self.assertIn("public", h["detail"])

    def test_a_retired_model_says_pick_another(self):
        body = b'{"title":"Gone","status":410,"detail":"The model has reached its end of life"}'
        h = make("nvidia", model="old/model", opener=refuse(410, body), env=ENV).health()
        self.assertEqual(h["kind"], "config")
        self.assertIn("retired", h["detail"])


if __name__ == "__main__":
    unittest.main()
