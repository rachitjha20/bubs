"""Round 4 API probe: POST /api/runs and /api/plan refuse a missing, empty, non-text or huge goal with a 400."""
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class GoalChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-r4-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_app.server import create_app, MAX_GOAL_CHARS
        self.max = MAX_GOAL_CHARS
        self.app = create_app(token="t0k")
        self.c = TestClient(self.app, raise_server_exceptions=False)
        self.h = {"x-bubs-token": "t0k"}

    def tearDown(self):
        self.app.state.bubs.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_bad_goals_are_400_and_start_nothing(self):
        for body in ({}, {"goal": ""}, {"goal": "   "}, {"goal": "\x00\x1b"}, {"goal": 5}, {"goal": ["x"]},
                     {"goal": "a" * (self.max + 1)}):
            for path in ("/api/runs", "/api/plan"):
                r = self.c.post(path, json=body, headers=self.h)
                self.assertEqual(r.status_code, 400, (path, str(body)[:40], r.text))
        r = self.c.get("/api/runs", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json() if isinstance(r.json(), list) else r.json().get("runs"))

    def test_goal_only_still_starts_a_run(self):
        r = self.c.post("/api/runs", json={"goal": "write a haiku about tea"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("id", r.json())


if __name__ == "__main__":
    unittest.main()
