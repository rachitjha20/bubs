"""Suggesting a workflow for a goal: offline word matching, and the user decides (command line and web)."""
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import cli, suggest
from bubs_core.catalog import Catalog

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except Exception:
    HAVE_WEB = False

CASES = {"is this a good idea: an app for dog walkers in Pune": "idea-check",
         "plan my launch and pricing": "launch-plan",
         "make an investor deck for my startup": "pitch-deck",
         "review my pull request for security bugs": "code-review",
         "build me a website for my bakery": "discovery",
         "my site looks off on mobile": "website-audit",
         "grow my business, here are our numbers": "grow-company"}


class RankTest(unittest.TestCase):
    def test_common_requests(self):
        c = Catalog()
        for goal, want in CASES.items():
            picks = suggest.workflows(c, goal)
            self.assertTrue(picks, goal)
            self.assertEqual(picks[0]["id"], want, goal)
            self.assertTrue(picks[0]["roles"])
        self.assertIn("is this a good idea", suggest.workflows(c, "is this a good idea?")[0]["why"])

    def test_nothing_fits(self):
        self.assertEqual(suggest.workflows(Catalog(), "translate this poem into French"), [])
        self.assertEqual(suggest.workflows(Catalog(), ""), [])

    def test_every_workflow_has_use_when_text(self):
        c = Catalog()
        for wid in c.workflows():
            self.assertTrue(c.workflow(wid)["use_when"], wid)


class AskTest(unittest.TestCase):
    def setUp(self):
        self.out = []
        self.b = type("B", (), {"catalog": Catalog()})()

    def test_yes_uses_it_and_no_plans_freely(self):
        goal = "is this a good idea: dog walkers in Pune"
        self.assertEqual(cli.suggest_and_ask(self.b, goal, self.out.append, ask=lambda q: ""), "idea-check")
        self.assertIn("Bubs has a workflow for this: Idea check", self.out[0])
        self.assertEqual(cli.suggest_and_ask(self.b, goal, self.out.append, ask=lambda q: "n"), "")

    def test_no_question_when_nothing_fits(self):
        asked = []
        self.assertEqual(cli.suggest_and_ask(self.b, "translate a poem", self.out.append, ask=asked.append), "")
        self.assertEqual(asked, [])

    def test_suggest_command(self):
        out = []
        self.assertEqual(cli.main(["suggest", "plan my launch and pricing"], say=out.append), 0)
        self.assertIn("launch-plan", out[0])
        self.assertIn("--workflow launch-plan", out[-1])


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class WebTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-sugg-")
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

    def test_suggest_endpoint(self):
        r = self.c.get("/api/suggest", params={"goal": "plan my launch"}, headers={"x-bubs-token": "t", "x-bubs-person": "p-t"})
        self.assertEqual(r.json()["workflows"][0]["id"], "launch-plan")
        self.assertEqual(self.c.get("/api/suggest", params={"goal": "x"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
