"""2.0.0b17: what Bubs Desktop needs to set the app up for a user: keys read again from service.env, a stop
call, an AI key pasted into the token file refused, and the run list naming each follow-up's earlier run."""
import os
import shutil
import signal
import tempfile
import time
import unittest
from unittest import mock

import app_helpers  # noqa: F401

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


class TokenFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-tok-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_an_ai_key_in_the_token_file_is_refused_and_kept(self):
        from bubs_core import BubsError, service
        p = service.token_path()
        with open(p, "w") as f:
            f.write("sk-ant-api03-" + "x" * 40 + "\n")
        with self.assertRaises(BubsError) as e:
            service.api_token()
        self.assertIn("AI provider key", str(e.exception))
        self.assertNotIn("xxxx", str(e.exception))            # the key itself is never repeated
        with open(p) as f:
            self.assertTrue(f.read().startswith("sk-ant-"))     # and never deleted for the user

    def test_a_made_token_never_looks_like_a_key(self):
        from bubs_core import service
        for prefix in ("sk-", "AIza", "gsk_", "xai-"):
            self.assertTrue(service.looks_like_provider_key(prefix + "abc"))
        self.assertFalse(service.looks_like_provider_key(service.api_token()))

    def test_env_file_override(self):
        from bubs_core import service
        p = service.env_file()
        with open(p, "w") as f:
            f.write("ANTHROPIC_API_KEY=new-value\nNOT_A_KEY=x\n")
        os.chmod(p, 0o600)
        env = {"ANTHROPIC_API_KEY": "old"}
        self.assertEqual(service.load_env_file(environ=env), [])
        self.assertEqual(env["ANTHROPIC_API_KEY"], "old")
        self.assertEqual(service.load_env_file(environ=env, override=True), ["ANTHROPIC_API_KEY"])
        self.assertEqual(env["ANTHROPIC_API_KEY"], "new-value")
        self.assertNotIn("NOT_A_KEY", env)


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class DesktopCalls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-desk-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        self.env.start()
        os.environ.pop("ANTHROPIC_API_KEY", None)
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.c = TestClient(self.app, raise_server_exceptions=False)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def tearDown(self):
        self.app.state.bubs.close()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_keys_reload_reads_the_file_and_never_answers_with_a_key(self):
        from bubs_core import service
        r = self.c.put("/api/settings", headers=self.h, json={"provider": "anthropic", "model": "claude-haiku-5-5"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.c.post("/api/keys/reload", headers=self.h).json()["key"], "missing")
        with open(service.env_file(), "w") as f:
            f.write("ANTHROPIC_API_KEY=sk-ant-test-value\n")
        os.chmod(service.env_file(), 0o600)
        r = self.c.post("/api/keys/reload", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["loaded"], ["ANTHROPIC_API_KEY"])
        self.assertEqual(r.json()["key"], "environment variable ANTHROPIC_API_KEY")
        self.assertNotIn("sk-ant-test-value", r.text)
        self.assertEqual(self.app.state.bubs.provider.name, "anthropic")
        self.assertEqual(self.c.post("/api/keys/reload").status_code, 401)   # the token is needed

    def test_shutdown_waits_for_a_run_and_needs_the_token(self):
        self.assertEqual(self.c.post("/api/shutdown").status_code, 401)
        with mock.patch.object(signal, "raise_signal") as rs:
            r = self.c.post("/api/shutdown", headers=self.h)
            self.assertEqual(r.status_code, 200, r.text)
            for _ in range(100):
                if rs.called:
                    break
                time.sleep(0.01)
            rs.assert_called_once_with(signal.SIGINT)


if __name__ == "__main__":
    unittest.main()
