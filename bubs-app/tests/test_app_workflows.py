"""Running one of the skill's workflows: its roles and order come from its contract, every task carries its
acceptance criteria, the contract goes to each task as a stable (cacheable) section, the Captain plans
inside it when a model can plan, and the CLI and web API take a workflow."""
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError, cli, planning
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
from bubs_core.usage import Ledger


class CatalogTest(unittest.TestCase):
    def test_every_workflow_names_roles_in_order(self):
        c = Catalog()
        self.assertEqual(len(c.workflows()), 10)
        for wid in c.workflows():
            wf = c.workflow(wid)
            with self.subTest(wid=wid):
                self.assertTrue(wf["roles"], wid)
                self.assertTrue(wf["acceptance"], wid)
                self.assertTrue(set(wf["roles"]) <= set(c.roles()))
        self.assertEqual(c.workflow("build-mvp")["roles"][:3], ["product-manager", "architect", "db-engineer"])
        self.assertIn("strategist", c.workflow("grow-company")["optional_roles"])

    def test_unknown_workflow(self):
        with self.assertRaises(BubsError):
            Catalog().workflow("nope")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-wf-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.catalog = Catalog()

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None):
        self.provider = make("mock", responder=responder)
        return Orchestrator(self.catalog, self.provider, self.db, MemoryStore(self.db), Ledger(self.db))


class OfflinePlanTest(Base):
    def test_the_contracts_order_with_checks(self):
        p = self.orch().plan("Review my checkout code", workflow="code-review")
        self.assertEqual([t["role"] for t in p["tasks"]], ["qa-tester", "security", "critic"])
        self.assertEqual(p["tasks"][1]["deps"], ["t1"])                 # each after the one before
        self.assertEqual(p["tasks"][2]["deps"], ["t1", "t2"])           # the critic checks them all
        self.assertTrue(all("confirmed by running code" in t["check"] for t in p["tasks"]))
        self.assertEqual(p["workflow"], "code-review")
        planning.validate(p, self.catalog.roles())

    def test_no_critic_unless_the_workflow_has_one(self):
        p = self.orch().plan("Is a dog-walking app in Pune a good idea?", workflow="idea-check")
        self.assertEqual([t["role"] for t in p["tasks"]], ["idea-analyst", "data-analyst"])

    def test_preset_roles_the_goal_needs(self):
        p = self.orch().plan("Grow my bakery: forecast revenue and plan hiring", workflow="grow-company")
        roles = [t["role"] for t in p["tasks"]]
        self.assertEqual(roles[0], "company-analyst")
        self.assertEqual(roles[-1], "critic")
        self.assertTrue({"forecaster", "people-lead"} & set(roles), roles)

    def test_not_with_a_team(self):
        with self.assertRaises(BubsError):
            self.orch().plan("x", team="startup", workflow="code-review")

    def test_tasks_get_the_contract_and_the_check(self):
        o = self.orch()
        o.run(o.plan("Review my checkout code", workflow="code-review"))
        req = self.provider.calls[0]
        self.assertIn("## Contract (V2)", req.cache_prefix)          # stable: in the cacheable prefix
        self.assertIn("CHECK: each finding is confirmed", req.messages[0]["content"])


class CaptainPlanTest(Base):
    def test_the_captain_plans_inside_the_workflow(self):
        seen = []

        def responder(req):
            if "JSON" in (req.system or ""):
                seen.append(req.system)
                return json.dumps({"goal": "g", "tasks": [
                    {"id": "t1", "role": "qa-tester", "task": "run the checkout tests"},
                    {"id": "t2", "role": "critic", "task": "check t1", "deps": ["t1"]}]})
            return "ok"
        p = self.orch(responder).plan("Review my checkout code", workflow="code-review")
        self.assertIn("Follow this workflow", seen[0])
        self.assertIn("Acceptance criteria", seen[0])
        self.assertNotIn("marketer", seen[0].split("What each role does:")[1].split("Follow this")[0])
        self.assertEqual(p["workflow"], "code-review")
        self.assertTrue(all(t["check"] for t in p["tasks"]))          # filled where the Captain gave none

    def test_a_role_outside_the_workflow_falls_back_to_its_steps(self):
        def responder(req):
            if "JSON" in (req.system or ""):
                return json.dumps({"goal": "g", "tasks": [{"id": "t1", "role": "marketer", "task": "x"}]})
            return "ok"
        p = self.orch(responder).plan("Review my checkout code", workflow="code-review")
        self.assertEqual([t["role"] for t in p["tasks"]], ["qa-tester", "security", "critic"])
        self.assertIn("workflow's own steps", p["note"])


class CliTest(unittest.TestCase):
    def test_workflows_and_run_with_one(self):
        tmp = tempfile.mkdtemp(prefix="bubs-wfcli-")
        try:
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}), redirect_stdout(out):
                self.assertEqual(cli.main(["workflows"]), 0)
                self.assertEqual(cli.main(["run", "Review my checkout code", "--workflow", "code-review"]), 0)
            text = out.getvalue()
            self.assertIn("code-review", text)
            self.assertIn("roles: qa-tester, security, critic", text)
            self.assertIn("qa-tester", text.split("Run one:")[1])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
