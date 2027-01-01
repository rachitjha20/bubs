"""A new person's first run: setup offers every provider and says where the key goes, doctor checks the
key and the model name without tokens and ends with what to do, and a refused key or a wrong model name
stops a run at once with a message that says how to fix it (never a half-run of failed roles)."""
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error

import app_helpers  # noqa: F401
from app_helpers import FakeAPI
from bubs_core import cli, keys
from bubs_core.app import doctor_text, model_check
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import DEFAULT_MODELS, REGISTRY, ProviderError, make
from bubs_core.providers.base import KEY_PAGES, _http_error, key_hint
from bubs_core.usage import Ledger

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except Exception:
    HAVE_WEB = False

GONE = {"error": {"message": "The model `gtp-6` does not exist", "type": "invalid_request_error",
                  "code": "model_not_found"}}


def http_error(status, body):
    return urllib.error.HTTPError("https://x.test", status, "err", {}, io.BytesIO(json.dumps(body).encode()))


class MessagesTest(unittest.TestCase):
    def test_key_hint_names_the_variable_the_page_and_both_shells(self):
        h = key_hint("mistral")
        self.assertIn("MISTRAL_API_KEY", h)
        self.assertIn("export MISTRAL_API_KEY=", h)
        self.assertIn('$env:MISTRAL_API_KEY="..."', h)
        self.assertIn(KEY_PAGES["mistral"], h)
        self.assertIn("needs no key", key_hint("ollama"))
        for name in KEY_PAGES:
            self.assertTrue(KEY_PAGES[name].startswith("https://"), name)
            self.assertIn(name, keys.ENV_NAMES)

    def test_a_refused_key_says_which_variable(self):
        e = _http_error("anthropic", http_error(401, {"error": {"type": "authentication_error"}}))
        self.assertEqual(e.kind, "auth")
        self.assertIn("refused the key", str(e))
        self.assertIn("ANTHROPIC_API_KEY", str(e))

    def test_a_wrong_model_is_a_setup_error(self):
        for status, body in ((404, GONE), (404, {"error": {"message": "models/gemini-9 is not found for API version"}}),
                             (400, {"message": "Invalid model: mistral-hug"}),
                             (404, {"type": "error", "error": {"type": "not_found_error", "message": "model: x"}})):
            e = _http_error("p", http_error(status, body))
            self.assertEqual(e.kind, "config", body)
            self.assertIn("doctor", str(e))

    def test_other_bad_requests_stay_bad_requests(self):
        e = _http_error("p", http_error(400, {"error": {"message": "max_tokens is too large"}}))
        self.assertEqual(e.kind, "bad_request")

    def test_a_missing_key_names_the_variable(self):
        from bubs_core.providers import Request
        with self.assertRaises(ProviderError) as e:
            make("xai", model="m", env={}).generate(Request([{"role": "user", "content": "hi"}]))
        self.assertIn("XAI_API_KEY", str(e.exception))


class WrongModelRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-first-")
        self.db = Database(os.path.join(self.tmp, "b.db"))
        self.api = FakeAPI()

    def tearDown(self):
        self.api.close()
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_wrong_model_stops_the_run_before_any_role(self):
        for _ in range(4):
            self.api.add(GONE, status=404)
        p = make("openai-compatible", model="gtp-6", base_url=self.api.url + "/v1", env={"BUBS_COMPAT_API_KEY": "k"})
        o = Orchestrator(Catalog(), p, self.db, None, Ledger(self.db))
        with self.assertRaises(ProviderError) as e:
            o.plan("Check if a dog-walking app could work in Pune", None, "auto")
        self.assertEqual(e.exception.kind, "config")
        self.assertEqual(len(self.api.requests), 1)          # one planning call, then stop: no repair, no fallback plan


class ModelCheckTest(unittest.TestCase):
    def test_listed_close_and_unchecked(self):
        h = {"ok": True, "models": ["models/gemini-3.8-flash", "models/gemini-3.5-flash-lite"]}
        self.assertTrue(model_check("gemini-3.8-flash", h)["listed"])
        miss = model_check("gemini-3.8-flsh", h)
        self.assertFalse(miss["listed"])
        self.assertIn("gemini-3.8-flash", miss["close"])
        self.assertIsNone(model_check("x", {"ok": False, "models": []})["listed"])
        self.assertFalse(model_check(None, h)["listed"])


def base_doctor(**kw):
    d = {"provider": "openai", "model": "gpt-6.2-sol", "key": "environment variable OPENAI_API_KEY",
         "provider_health": {"ok": True, "models": ["gpt-6.2-sol"]}, "model_check": {"listed": True},
         "integrity": {"ok": True}, "database": "/x/bubs.db", "workspace": "/x/ws", "tool_mode": "restricted",
         "interrupted_runs": [], "mcp": {}}
    d.update(kw)
    return d


class DoctorTextTest(unittest.TestCase):
    def test_all_set(self):
        t = doctor_text(base_doctor())
        self.assertIn("All set", t)
        self.assertNotIn("To do", t)

    def test_missing_key(self):
        t = doctor_text(base_doctor(key="missing", provider_health={"ok": False, "detail": "no API key"},
                                    model_check={"listed": None}))
        self.assertIn("To do", t)
        self.assertIn("OPENAI_API_KEY", t)

    def test_refused_key(self):
        t = doctor_text(base_doctor(provider_health={"ok": False, "kind": "auth", "detail": "HTTP 401"},
                                    model_check={"listed": None}))
        self.assertIn("refused the key", t)
        self.assertIn("OPENAI_API_KEY", t)

    def test_wrong_model_and_no_model(self):
        t = doctor_text(base_doctor(model="gpt-6.2-soll", model_check={"listed": False, "detail": "not in the list",
                                                                       "close": ["gpt-6.2-sol"]}))
        self.assertIn("Close matches: gpt-6.2-sol", t)
        t = doctor_text(base_doctor(provider="groq", model=None, key="missing", model_check={"listed": None},
                                    provider_health={"ok": False}))
        self.assertIn("Choose a model", t)

    def test_demo_says_so(self):
        self.assertIn("offline demo", doctor_text(base_doctor(provider="mock", key="not needed (local)")))


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-setup-")
        self.old = {k: os.environ.get(k) for k in ("BUBS_HOME", "GROQ_API_KEY")}
        os.environ["BUBS_HOME"] = self.tmp
        os.environ.pop("GROQ_API_KEY", None)

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_provider_is_offered(self):
        self.assertEqual({k for k, _ in cli.PROVIDERS}, set(REGISTRY))

    def test_a_hosted_service_without_a_key(self):
        out = []
        n = [k for k, _ in cli.PROVIDERS].index("groq") + 1
        answers = iter(["2", str(n), "", "", "", ""])
        cli.wizard(ask=lambda q: next(answers), say=out.append)
        text = "\n".join(out)
        self.assertIn("GROQ_API_KEY", text)
        self.assertIn(KEY_PAGES["groq"], text)
        self.assertIn("Don't paste the key here", text)
        self.assertIn("no built-in default model", text)
        self.assertIn("python3 -m bubs_core doctor", text)
        self.assertNotIn("groq", DEFAULT_MODELS)


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class WebTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-web1-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = self.tmp
        from bubs_app.server import create_app
        self.app = create_app(token="t", person="p-t")
        self.c = TestClient(self.app)

    def tearDown(self):
        self.app.state.bubs.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_providers_say_where_the_key_goes_and_the_default_model(self):
        rows = {r["name"]: r for r in self.c.get("/api/providers", headers={"x-bubs-token": "t", "x-bubs-person": "p-t"}).json()}
        self.assertEqual(rows["mistral"]["key_env"], "MISTRAL_API_KEY")
        self.assertEqual(rows["openai"]["default_model"], DEFAULT_MODELS["openai"])
        self.assertIsNone(rows["groq"]["default_model"])

    def test_health_of_the_active_provider_checks_the_model(self):
        h = self.c.post("/api/providers/health", headers={"x-bubs-token": "t", "x-bubs-person": "p-t"}, json={}).json()
        self.assertIn("model_check", h)


if __name__ == "__main__":
    unittest.main()
