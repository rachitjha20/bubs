"""The b30 cafe run (Bubs Desktop 0.11.0, app 2.0.0b30, Haiku 5.5, 29 Dec 2026) built about a third of the
app: the core installed, migrated, seeded and started, but no pages, no admin panel, and a "Pay now" link to a
page nobody wrote. What stopped it was in Bubs, not the model:

1. replacing a file still asked, and two developers each waited the full ten minutes for a yes nobody saw;
2. a task that wrote nothing, or ran out of steps with its work unfinished, was marked done;
3. the critic checked the security report only, so its FIX revised that report and never the code;
4. developers ran out of tool steps (20) and reply room (11 cut-off replies at 8,192);
5. the Captain's first plan was invalid JSON (in every cafe run), and "7 roles" counted tasks;
6. the code check didn't look at the pages the server serves;
7. the audit log showed every automatic grant as the person clicking yes;
8. the designer was sent to read product.md, which no planned role writes;
9. with running code off, nobody ran the build, and only a role's reply said how to change that.

Each is covered here, offline (a local mock model; nothing is sent anywhere)."""
import json
import os
import shutil
import tempfile
import unittest

from test_app_core_starts import tool_call
from test_app_provider_correctness import RunBase
from bubs_core import codecheck, planning
from bubs_core import tools as T
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.orchestrator import RUN_FOOTER, Orchestrator
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock

CAFE = ("help me make an cafe management system with qr menues, backend admin panel, frontend pages with all "
        "the necessary pages including whatsapp, order system payment gateway")


def role_of(req):
    import re
    m = re.search(r"ROLE: (\S+)  TASK: (\S+)", req.messages[0]["content"])
    return (m.group(1), m.group(2)) if m else ("", "")


def tools_done(req):
    return sum(1 for m in req.messages if m["role"] == "tool")


class UnfinishedIsNotDone(RunBase):
    def test_a_code_task_that_saved_nothing_is_unfinished_and_the_run_partial(self):
        def answer(req):
            role, _ = role_of(req)
            return "I couldn't save the admin panel files." if role == "developer" else "done"
        r = self.orch(Mock(responder=answer)).run(
            {"goal": "Build the admin panel", "tasks": [{"id": "t5", "role": "developer", "task": "admin panel"}]})
        self.assertEqual(r["tasks"]["t5"]["status"], "unfinished")
        self.assertIn("saved no file", r["tasks"]["t5"]["reason"])
        self.assertEqual(r["status"], "partial")

    def test_later_tasks_still_build_on_an_unfinished_one(self):
        def answer(req):
            role, tid = role_of(req)
            if role == "developer" and tid == "t1":
                return "Wrote nothing."
            if role == "developer":
                return tool_call("pages/menu.html", "<h1>Menu</h1>") if not tools_done(req) else "Wrote the menu."
            return "done"
        r = self.orch(Mock(responder=answer)).run({"goal": "Build the cafe", "tasks": [
            {"id": "t1", "role": "developer", "task": "core"},
            {"id": "t2", "role": "developer", "task": "pages", "deps": ["t1"]}]})
        self.assertEqual(r["tasks"]["t1"]["status"], "unfinished")
        self.assertEqual(r["tasks"]["t2"]["status"], "done")

    def test_a_writer_whose_saves_were_never_answered_is_unfinished(self):
        self.tools.mode = "restricted"
        self.tools.approver = lambda tool, args, should_stop: None
        r = self.orch(Mock(responder=lambda req: "done" if tools_done(req) else tool_call("design.md", "x"))).run(
            {"goal": "Design it", "tasks": [{"id": "t1", "role": "designer", "task": "theme"}]})
        self.assertEqual(r["tasks"]["t1"]["status"], "unfinished")
        self.assertIn("not allowed or not answered", r["tasks"]["t1"]["reason"])

    def test_a_text_role_that_saves_nothing_is_still_done(self):
        r = self.orch(Mock(responder=lambda req: "Here is the plan.")).run(
            {"goal": "Plan it", "tasks": [{"id": "t1", "role": "architect", "task": "plan"}]})
        self.assertEqual(r["tasks"]["t1"]["status"], "done")


class CodeRolesGetRoom(RunBase):
    def test_a_code_role_gets_twice_the_tool_steps_and_more_reply_room(self):
        o = self.orch(Mock(responder=lambda req: "x"), max_tool_steps=20, max_tokens=8192, max_tokens_ceiling=16384)
        self.assertEqual(o.steps_for({"role": "developer"}), 40)
        self.assertEqual(o.steps_for({"role": "designer"}), 20)
        self.assertEqual(o.steps_for({"role": "qa-tester"}), 20)
        plan = {"goal": "g", "tasks": [{"id": "a", "role": "developer", "task": "t", "deps": []},
                                       {"id": "b", "role": "designer", "task": "t", "deps": []}]}
        results = {t["id"]: {"status": "queued"} for t in plan["tasks"]}
        self.assertEqual(o.request_for(plan["tasks"][0], plan, results).max_tokens, 16384)
        self.assertEqual(o.request_for(plan["tasks"][1], plan, results).max_tokens, 8192)

    def test_a_cut_off_split_does_not_use_a_tool_step(self):
        n = []

        def answer(req):
            role, _ = role_of(req)
            if role != "developer":
                return "done"
            n.append(1)
            if len(n) <= 3:     # cut off three times: three splits
                return Result("half a file", Usage(), "m", "max_tokens")
            k = tools_done(req)
            return tool_call(f"f{k}.js", "x\n", k) if k < 3 else "Wrote three files."
        r = self.orch(Mock(responder=answer), max_tool_steps=2).run(
            {"goal": "g", "tasks": [{"id": "a", "role": "developer", "task": "t"}]})
        # 2 x 2 = 4 steps; three splits used none of them, so all three files and the summary fit.
        self.assertEqual(r["tasks"]["a"]["status"], "done", r["tasks"]["a"])
        self.assertEqual(sorted(f for f in os.listdir(os.path.join(self.tmp, "ws")) if f.endswith(".js")),
                         ["f0.js", "f1.js", "f2.js"])


class TheCriticSendsTheCodeBack(RunBase):
    def test_a_build_plan_makes_the_critic_check_the_code_tasks(self):
        plan = {"goal": CAFE, "tasks": [
            {"id": "t1", "role": "architect", "task": "a", "deps": []},
            {"id": "t2", "role": "developer", "task": "core", "deps": ["t1"]},
            {"id": "t3", "role": "developer", "task": "pages", "deps": ["t2"]},
            {"id": "t4", "role": "security", "task": "review", "deps": ["t3"]},
            {"id": "t5", "role": "critic", "task": "check", "deps": ["t4"]}]}
        added = planning.critic_checks_code(plan)
        self.assertEqual(plan["tasks"][4]["deps"], ["t4", "t2", "t3"])
        self.assertTrue(added)
        self.assertEqual(planning.critic_checks_code(plan), [])          # once is enough

    def test_a_fix_reaches_the_developer_and_the_files_change(self):
        seen = {"revision": None}

        def answer(req):
            role, tid = role_of(req)
            first = req.messages[0]["content"]
            if role == "developer":
                if "REVISE" in first:
                    seen["revision"] = first
                    return tool_call("server.js", "// fixed\n") if not tools_done(req) else "Fixed server.js."
                return tool_call("server.js", "// first\n") if not tools_done(req) else "Wrote server.js."
            if role == "critic":
                # the second review (counted: the look kit's guide, in every build since 2.0.0b56, says "second")
                seen["critic"] = seen.get("critic", 0) + 1
                if seen["critic"] > 1:
                    return "PASS t2: fixed\nPASS t3: ok\nVERDICT: PASS"
                return "FIX t2: the order route has no status change\nPASS t3: ok\nVERDICT: FIX"
            return "Security: fine."
        plan = {"goal": CAFE, "tasks": [
            {"id": "t2", "role": "developer", "task": "core", "deps": []},
            {"id": "t3", "role": "security", "task": "review", "deps": ["t2"]},
            {"id": "t4", "role": "critic", "task": "check", "deps": ["t3"]}]}
        planning.critic_checks_code(plan)
        r = self.orch(Mock(responder=answer), revise=True).run(plan)
        self.assertIsNotNone(seen["revision"], "the developer was never sent the critic's fix")
        self.assertIn("FIX THE FILES", seen["revision"])
        with open(os.path.join(self.tmp, "ws", "server.js"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "// fixed\n")
        self.assertEqual(r["tasks"]["t2"]["status"], "verified", r["tasks"]["t2"])

    def test_a_correction_that_finishes_unfinished_work_makes_it_done(self):
        reviews = []

        def answer(req):
            role, _ = role_of(req)
            first = req.messages[0]["content"]
            if role == "developer":
                if "REVISE" in first:
                    self.assertIn("did not finish", first)
                    return tool_call("admin.js", "x\n") if not tools_done(req) else "Wrote the admin panel."
                return "Ran out before writing anything."
            if role == "critic":
                reviews.append(1)
                return "PASS t1: done\nVERDICT: PASS" if len(reviews) > 1 else "FIX t1: nothing written\nVERDICT: FIX"
            return "done"
        r = self.orch(Mock(responder=answer), revise=True).run({"goal": CAFE, "tasks": [
            {"id": "t1", "role": "developer", "task": "admin panel", "deps": []},
            {"id": "t2", "role": "critic", "task": "check", "deps": ["t1"]}]})
        self.assertEqual(r["tasks"]["t1"]["status"], "verified", r["tasks"]["t1"])


class PlansAreRead(unittest.TestCase):
    def test_common_json_slips_are_mended_without_a_repair_call(self):
        cases = {
            "unescaped quote": '{"goal": "g", "tasks": [{"id": "t1", "role": "developer", "task": "Write the "menu" page"}]}',
            "raw line break": '{"goal": "g", "tasks": [{"id": "t1", "role": "developer", "task": "line one\nline two"}]}',
            "comment": '{"goal": "g", "tasks": [ // the core\n {"id": "t1", "role": "developer", "task": "x"}]}',
            "python words": '{"goal": "g", "tasks": [{"id": "t1", "role": "developer", "task": "x", "side_effect": False}]}',
            "missing end": '```json\n{"goal": "g", "tasks": [{"id": "t1", "role": "developer", "task": "x", "deps": []},',
            "smart quotes": "{\u201cgoal\u201d: \u201cg\u201d, \u201ctasks\u201d: [{\u201cid\u201d: \u201ct1\u201d, "
                            "\u201crole\u201d: \u201cdeveloper\u201d, \u201ctask\u201d: \u201cx\u201d}]}",
        }
        for why, text in cases.items():
            with self.subTest(why=why):
                plan = planning.extract_json(text)
                self.assertEqual(plan["tasks"][0]["id"], "t1")
        self.assertEqual(planning.extract_json(cases["unescaped quote"])["tasks"][0]["task"], 'Write the "menu" page')
        self.assertIs(planning.extract_json(cases["python words"])["tasks"][0]["side_effect"], False)

    def test_prose_after_the_plan_is_left_alone(self):
        plan = planning.extract_json('{"goal": "g", "tasks": []} Then {"x": 1}')
        self.assertEqual(plan, {"goal": "g", "tasks": []})


class MissingPagesAreFound(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="bubs-pages-")
        self.addCleanup(shutil.rmtree, self.ws, True)
        os.makedirs(os.path.join(self.ws, "public"))
        self.write("public/index.html", "<h1>Hi</h1>")
        self.write("package.json", json.dumps({"name": "cafe", "dependencies": {"express": "4"},
                                               "scripts": {"start": "node server.js"}}))

    def write(self, rel, text):
        os.makedirs(os.path.dirname(os.path.join(self.ws, rel)) or self.ws, exist_ok=True)
        with open(os.path.join(self.ws, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def test_the_b30_pay_now_page(self):
        self.write("server.js", "const express = require('express'); const path = require('path');\n"
                   "const app = express();\napp.use(express.static(path.join(__dirname, 'public')));\n"
                   "app.get('/', (req, res) => res.sendFile(path.join(__dirname, 'public', 'index.html')));\n"
                   "app.get('/order/:id', (req, res) => res.sendFile(path.join(__dirname, 'public', 'order.html')));\n"
                   "app.get('/admin', (req, res) => res.sendFile('admin.html', { root: path.join(__dirname, 'public') }));\n"
                   "app.get('/x', (req, res) => res.sendFile(path.join(__dirname, 'public', name)));\n"
                   "app.use('/media', express.static('media'));\napp.get('/v', (req, res) => res.render('menu'));\n")
        problems = codecheck.check(self.ws)["problems"]
        self.assertIn("server.js serves public/order.html, which does not exist", problems)
        self.assertIn("server.js serves public/admin.html, which does not exist", problems)
        self.assertIn("server.js serves the folder media, which does not exist", problems)
        self.assertIn("server.js renders the view menu, which does not exist", problems)
        self.assertFalse([p for p in problems if "index.html" in p or "name" in p or "the folder public" in p])
        self.write("public/order.html", "<h1>Order</h1>")
        self.write("public/admin.html", "<h1>Admin</h1>")
        self.write("views/menu.ejs", "<h1>Menu</h1>")
        os.makedirs(os.path.join(self.ws, "media"))
        self.assertEqual(codecheck.check(self.ws)["problems"], [])

    def test_python_templates_and_static_folders(self):
        self.write("app.py", "from flask import render_template\n\n\ndef home():\n    return render_template('home.html')\n")
        self.write("api.py", "from fastapi.staticfiles import StaticFiles\napp.mount('/s', StaticFiles(directory='static'))\n")
        problems = codecheck.check(self.ws)["problems"]
        self.assertIn("app.py renders templates/home.html, which does not exist", problems)
        self.assertIn("api.py serves the folder static, which does not exist", problems)


class AutomaticGrantsAreAuditedAsSuch(unittest.TestCase):
    def test_a_standing_grant_is_not_logged_as_the_persons_yes(self):
        tmp = tempfile.mkdtemp(prefix="bubs-audit-")
        self.addCleanup(shutil.rmtree, tmp, True)
        db = Database(os.path.join(tmp, "bubs.db"))
        self.addCleanup(db.close)
        reg = T.builtin(T.Registry(db, "restricted"), os.path.join(tmp, "ws"))
        reg.approver = lambda tool, args, should_stop: T.Granted("the project's choice to save files")
        self.assertIn("result", reg.call("write_file", {"path": "a.js", "content": "x"}))
        reg.approver = lambda tool, args, should_stop: True
        self.assertIn("result", reg.call("write_file", {"path": "b.js", "content": "x"}))
        rows = [tuple(r) for r in db.q("SELECT actor, decision FROM audit WHERE action = 'approve' ORDER BY id")]
        self.assertEqual(rows, [("bubs", "auto-allow"), ("user", "allow")])
        detail = json.loads(db.q("SELECT detail FROM audit WHERE action = 'approve' ORDER BY id")[0][0])
        self.assertEqual(detail["grant"], "the project's choice to save files")


class FilesNobodyWrites(unittest.TestCase):
    def o(self):
        o = Orchestrator.__new__(Orchestrator)
        o.catalog, o.tools = Catalog(), None
        return o

    def test_the_designer_is_told_there_is_no_product_md(self):
        plan = {"tasks": [{"id": "t1", "role": "architect", "task": "x", "deps": []},
                          {"id": "t2", "role": "designer", "task": "screens", "deps": ["t1"]}]}
        self.assertEqual(self.o().unwritten_inputs(plan["tasks"][1], plan), ["product.md"])

    def test_with_a_product_manager_before_it_nothing_is_said(self):
        plan = {"tasks": [{"id": "t0", "role": "product-manager", "task": "scope", "deps": []},
                          {"id": "t2", "role": "designer", "task": "screens", "deps": ["t0"]}]}
        self.assertEqual(self.o().unwritten_inputs(plan["tasks"][1], plan), [])

    def test_the_brief_carries_the_note(self):
        db = Database(":memory:")
        self.addCleanup(db.close)
        o = Orchestrator(Catalog(), Mock(), db)
        plan = {"goal": "g", "tasks": [{"id": "t2", "role": "designer", "task": "screens", "deps": []}]}
        text = "".join(s.text for s in o.sections(plan["tasks"][0], plan, {"t2": {"status": "queued"}}))
        self.assertIn("No task in this run writes product.md", text)


class NobodyRanTheBuild(RunBase):
    def test_bubs_says_so_itself_when_running_code_is_off(self):
        def answer(req):
            role, _ = role_of(req)
            if role == "developer":
                return tool_call("server.js", "console.log(1)\n") if not tools_done(req) else "Wrote server.js."
            if role == "critic":
                return "VERDICT: PASS"
            return "## Answer\nBuilt the core."
        r = self.orch(Mock(responder=answer), synthesize=True).run({"goal": CAFE, "tasks": [
            {"id": "t1", "role": "developer", "task": "core", "deps": []},
            {"id": "t2", "role": "critic", "task": "check", "deps": ["t1"]}]})
        self.assertTrue(r["final"]["output"].endswith(RUN_FOOTER))
        self.assertEqual(r["run_offer"], RUN_FOOTER)

    def test_no_footer_when_running_code_is_on(self):
        def answer(req):
            role, _ = role_of(req)
            if role == "developer":
                return tool_call("server.js", "console.log(1)\n") if not tools_done(req) else "Wrote server.js."
            return "VERDICT: PASS" if role == "critic" else "## Answer\nBuilt."
        o = self.orch(Mock(responder=answer), synthesize=True, run_check=True)
        o._start_check = lambda run_id: {"ran": False, "detail": "test"}
        r = o.run({"goal": CAFE, "tasks": [{"id": "t1", "role": "developer", "task": "core", "deps": []},
                                          {"id": "t2", "role": "critic", "task": "check", "deps": ["t1"]}]})
        self.assertNotIn("run_offer", r)
        self.assertNotIn("Nobody ran this build", r["final"]["output"])


if __name__ == "__main__":
    unittest.main()
