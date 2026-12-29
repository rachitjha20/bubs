"""A developer writing a whole app in one reply. Found by the second real cafe-system run (27 Dec 2026,
app 2.0.0b19, Anthropic, Haiku 5.5): planning and the team were right, but the developer's one reply ran
past 8,192 and then 16,384 output tokens, so no code was saved, and the critic was skipped. Bubs now
briefs writing roles to work file by file, asks a cut-off role to go on one file at a time, lets a role
that used all its tool steps sum up instead of failing, and lets the critic check what did finish.
Local fake servers only."""
import json
import os
import re

from test_app_cut_off import AKEY, CAFE, payload
from test_app_provider_correctness import RunBase
from bubs_core.providers import make
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock

FILES = ["server.js", "db/schema.sql", "routes/orders.js", "public/menu.html"]


def code(name, lines):
    return "".join(f"// {name} line {n}\nconst v{n} = {n};\n" for n in range(lines))


class WholeAppModel:
    """Like the real developer: its first try is the whole app in one write (about 20,000 tokens, past
    any ceiling). Told to go on one file at a time, it writes one ~1,500-token file per reply, then sums
    up. Other roles answer briefly; the critic checks."""

    def __init__(self):
        self.calls = []

    def __call__(self, req):
        body = req["body"]
        self.calls.append(body)
        dump = json.dumps(body)
        who = re.search(r"ROLE: (\S+)  TASK: (\w+)", dump)
        role = who.group(1) if who else ""
        out = lambda blocks: (200, payload(body, blocks))   # noqa: E731
        if role == "captain":
            return out([{"type": "text", "text": "## Executive summary\nBuilt in stages; see the files."}])
        if role == "critic":
            return out([{"type": "text", "text": "PASS t1: files present\nVERDICT: PASS\nChecked."}])
        written = dump.count('"name": "write_file", "input"')        # earlier write turns in this task
        told = "ONE file now" in dump
        if not told:
            big = "".join(code(f, 600) for f in FILES)
            return out([{"type": "tool_use", "id": "toolu_all", "name": "write_file",
                         "input": {"path": "app.js", "content": big}}])
        if written < len(FILES):
            f = FILES[written]
            return out([{"type": "tool_use", "id": f"toolu_{written}", "name": "write_file",
                         "input": {"path": f"cafe/{f}", "content": code(f, 150)}}])
        return out([{"type": "text", "text": "Wrote " + ", ".join(FILES) + ". Payments are a stub."}])


class FileByFileTest(RunBase):
    STREAMING = True

    def setUp(self):
        super().setUp()
        self.p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)

    def plan(self):
        return {"goal": CAFE, "tasks": [
            {"id": "t1", "role": "developer", "task": "Build the cafe system's backend and pages as files.", "deps": []},
            {"id": "t2", "role": "critic", "task": "Check the build.", "deps": ["t1"]}]}

    def test_a_developer_writing_the_whole_app_at_once_ends_up_writing_it_file_by_file(self):
        model = WholeAppModel()
        for _ in range(30):
            self.api.add(model)
        r = self.orch(self.p, max_tokens=8192, max_tokens_ceiling=16384, synthesize=True).run(self.plan())
        self.assertEqual(r["tasks"]["t1"]["status"], "verified", r["tasks"]["t1"].get("reason"))
        for f in FILES:
            with open(os.path.join(self.tmp, "ws", "cafe", f), encoding="utf-8") as fh:
                self.assertIn("line 149", fh.read())                    # each whole file was saved
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "ws", "app.js")))   # the cut-off one never ran
        # It was told once to go on one file at a time, at the same limit, not given more room first. A code
        # role starts at 16,384 (2.0.0b31), the critic at max_tokens.
        self.assertEqual(len(self.db.q("SELECT 1 FROM trace WHERE event = 'reply_cut_off_split'")), 1)
        dev = [c["max_tokens"] for c in model.calls if "ROLE: developer" in json.dumps(c)]
        self.assertEqual(set(dev), {16384})
        self.assertIn("Payments are a stub", r["tasks"]["t1"]["output"])

    def test_writing_roles_are_briefed_to_work_file_by_file(self):
        model = WholeAppModel()
        for _ in range(30):
            self.api.add(model)
        self.orch(self.p, synthesize=False).run(self.plan())
        dev = [c for c in model.calls if "ROLE: developer" in json.dumps(c)][0]
        crit = [c for c in model.calls if "ROLE: critic" in json.dumps(c)][0]
        self.assertIn("write each file with its own write_file call", json.dumps(dev))
        self.assertNotIn("write each file with its own write_file call", json.dumps(crit))

    def test_no_file_by_file_brief_when_files_cant_be_written(self):
        self.tools.mode = "read-only"
        seen = []
        o = self.orch(Mock(responder=lambda req: seen.append(req) or "done"))
        o.run({"goal": "g", "tasks": [{"id": "a", "role": "developer", "task": "t", "deps": []}]})
        self.assertNotIn("write_file call", seen[0].messages[-1]["content"])


class ToolStepsAndCriticTest(RunBase):
    def test_a_role_that_uses_all_its_tool_steps_sums_up_instead_of_failing(self):
        n = []

        def responder(req):
            n.append(1)
            if "Don't call any more tools" in req.messages[-1]["content"]:
                return "Wrote a.py and b.py. Left: payments."
            return Result("", Usage(), tool_calls=[{"id": str(len(n)), "name": "write_file",
                                                    "arguments": {"path": f"f{len(n)}.py", "content": "x = 1\n"}}])
        o = self.orch(Mock(responder=responder), max_tool_steps=3)
        r = o.run({"goal": "g", "tasks": [{"id": "a", "role": "developer", "task": "build", "deps": []}]})
        a = r["tasks"]["a"]
        # Its summary is kept, and it is "unfinished", not "done" (2.0.0b31). A code role gets twice the steps.
        self.assertEqual(a["status"], "unfinished", a.get("reason"))
        self.assertIn("used all 6 tool steps", a["reason"])
        self.assertEqual(a["files"], ["f1.py", "f2.py", "f3.py", "f4.py", "f5.py", "f6.py"])
        self.assertIn("Left: payments.", a["output"])
        self.assertIn("stopped after 6 tool steps", a["output"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.tmp, "ws"))),
                         ["a.txt", "b.txt"] + [f"f{i}.py" for i in range(1, 7)])
        self.assertEqual(len(self.db.q("SELECT 1 FROM usage WHERE task_id = 'a'")), 8)   # the summary call too

    def test_the_critic_checks_what_finished_when_one_stage_failed(self):
        seen = []

        def responder(req):
            text = req.messages[-1]["content"]
            seen.append(text)
            if "ROLE: developer" in text:
                raise __import__("bubs_core.providers.base", fromlist=["ProviderError"]).ProviderError("boom", "bad_request")
            if "ROLE: critic" in text:
                return "PASS t1: blueprint is sound\nVERDICT: PASS\n"
            return "Blueprint: Node + Postgres."
        o = self.orch(Mock(responder=responder))
        r = o.run({"goal": "g", "tasks": [
            {"id": "t1", "role": "architect", "task": "blueprint", "deps": []},
            {"id": "t2", "role": "developer", "task": "code", "deps": ["t1"]},
            {"id": "t3", "role": "critic", "task": "check", "deps": ["t1", "t2"]}]})
        self.assertEqual(r["tasks"]["t2"]["status"], "failed")
        self.assertEqual(r["tasks"]["t3"]["status"], "done")
        self.assertEqual(r["tasks"]["t1"]["status"], "verified")
        critic = [t for t in seen if "ROLE: critic" in t][0]
        self.assertIn("t2 (failed)", critic)

    def test_a_worker_still_waits_for_all_its_inputs(self):
        from bubs_core.providers.base import ProviderError

        def responder(req):
            if "ROLE: architect" in req.messages[-1]["content"]:
                raise ProviderError("boom", "bad_request")
            return "ok"
        r = self.orch(Mock(responder=responder)).run({"goal": "g", "tasks": [
            {"id": "t1", "role": "architect", "task": "a", "deps": []},
            {"id": "t2", "role": "designer", "task": "b", "deps": []},
            {"id": "t3", "role": "developer", "task": "c", "deps": ["t1", "t2"]}]})
        self.assertEqual(r["tasks"]["t3"]["status"], "skipped")

    def test_a_role_building_on_several_outputs_is_told_who_owns_what(self):
        seen = []
        o = self.orch(Mock(responder=lambda req: seen.append(req.messages[-1]["content"]) or "ok"))
        o.run({"goal": "g", "tasks": [
            {"id": "t1", "role": "architect", "task": "a", "deps": []},
            {"id": "t2", "role": "designer", "task": "b", "deps": []},
            {"id": "t3", "role": "developer", "task": "c", "deps": ["t1", "t2"]}]})
        dev = [t for t in seen if "ROLE: developer" in t][0]
        self.assertIn("the designer for the look, the architect for the structure", dev)
