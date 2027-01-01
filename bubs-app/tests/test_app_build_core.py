"""The third real cafe-system run (app 2.0.0b20, Anthropic, Haiku 5.5, $0.20) finished every role and saved
26 files, but nothing could start. One developer sent its whole conversation again on each of 22 tool steps
(738k input tokens), the other stopped to ask questions nobody could answer, no task had to deliver a core
that starts, and the Captain's first plan failed on a trailing comma. Local fakes only."""
import json
import os
import re

from test_app_cut_off import AKEY, CAFE, payload
from test_app_provider_correctness import RunBase
from bubs_core import planning
from bubs_core.catalog import Catalog
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
from bubs_core.providers.mock import Mock

N_FILES, LINES = 12, 200


def body_of(n):
    return "".join(f"export const item{n}_{i} = {{ id: {i}, price: {i * 10} }};\n" for i in range(LINES))


class ManyFilesModel:
    """A developer that writes one ~1,500-token file per reply, 12 in all, then sums up."""

    def __init__(self):
        self.calls = []

    def __call__(self, req):
        body = req["body"]
        self.calls.append(body)
        done = json.dumps(body["messages"]).count('"type": "tool_result"')
        if done < N_FILES:
            return 200, payload(body, [{"type": "tool_use", "id": f"toolu_{done}", "name": "write_file",
                                        "input": {"path": f"cafe/src/f{done}.js", "content": body_of(done)}}])
        return 200, payload(body, [{"type": "text", "text": f"Wrote {N_FILES} files."}])


class HistoryIsCheap(RunBase):
    STREAMING = True

    def run_dev(self):
        model = ManyFilesModel()
        for _ in range(N_FILES + 3):
            self.api.add(model)
        p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)
        r = self.orch(p).run({"goal": CAFE, "tasks": [{"id": "t1", "role": "developer", "task": "write the core"}]})
        return model, r

    def test_files_already_written_are_not_sent_again_on_every_step(self):
        model, r = self.run_dev()
        self.assertEqual(r["tasks"]["t1"]["status"], "done", r["tasks"]["t1"].get("reason"))
        for n in range(N_FILES):                                           # every file whole on disk
            with open(os.path.join(self.tmp, "ws", "cafe", "src", f"f{n}.js"), encoding="utf-8") as f:
                self.assertEqual(f.read(), body_of(n))
        sizes = [len(json.dumps(c["messages"])) for c in model.calls]
        one_file = len(body_of(0))
        # Only the newest write is ever sent in full: the last step's messages hold about one file, not 12.
        self.assertLess(max(sizes), sizes[0] + 3 * one_file)
        self.assertLess(sum(sizes), 4 * len(sizes) * one_file)
        self.assertIn("characters written to cafe/src/f0.js; read_file to see them", json.dumps(model.calls[-1]))

    def test_the_conversation_gets_a_cache_point_on_each_tool_step(self):
        model, _ = self.run_dev()
        def marked(c):
            last = c["messages"][-1]["content"]
            return isinstance(last, list) and "cache_control" in last[-1]
        self.assertFalse(marked(model.calls[0]))            # the first call has nothing to reuse yet
        self.assertTrue(all(marked(c) for c in model.calls[1:]))
        for c in model.calls:                               # within Anthropic's limit of 4 cache points
            self.assertLessEqual(json.dumps(c).count('"cache_control"'), 4)


class CompactHistory(RunBase):
    def msgs(self, ok=True):
        big = "x" * 5000
        return [{"role": "user", "content": "brief"},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "a", "name": "write_file",
                                                                     "arguments": {"path": "a.js", "content": big}}],
                 "provider_data": {"anthropic_content": [{"type": "tool_use", "id": "a", "name": "write_file",
                                                          "input": {"path": "a.js", "content": big}}]}},
                {"role": "tool", "tool_call_id": "a", "content": '{"result": "wrote"}' if ok else '{"error": "no"}'},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "b", "name": "write_file",
                                                                     "arguments": {"path": "b.js", "content": big}}]},
                {"role": "tool", "tool_call_id": "b", "content": '{"result": "wrote"}'}]

    def test_older_successful_writes_lose_their_text_and_the_newest_turn_is_untouched(self):
        m = self.msgs()
        Orchestrator.compact_history(m)
        self.assertEqual(m[1]["tool_calls"][0]["arguments"]["content"],
                         "[5,000 characters written to a.js; read_file to see them]")
        self.assertEqual(m[1]["provider_data"]["anthropic_content"][0]["input"]["content"],
                         m[1]["tool_calls"][0]["arguments"]["content"])        # the replayed copy agrees
        self.assertEqual(len(m[3]["tool_calls"][0]["arguments"]["content"]), 5000)

    def test_a_failed_write_keeps_its_text(self):
        m = self.msgs(ok=False)
        Orchestrator.compact_history(m)
        self.assertEqual(len(m[1]["tool_calls"][0]["arguments"]["content"]), 5000)


class Briefs(RunBase):
    def briefs(self, tasks, mode="full"):
        self.tools.mode = mode
        seen = {}

        def responder(req):
            text = req.messages[-1]["content"]
            seen[re.search(r"ROLE: (\S+)", text).group(1)] = text
            return "VERDICT: PASS\nok" if "ROLE: critic" in text else "done"
        self.orch(Mock(responder=responder)).run({"goal": "g", "tasks": tasks})
        return seen

    def test_roles_decide_and_go_on_and_code_starts_first(self):
        seen = self.briefs([{"id": "t1", "role": "architect", "task": "a", "deps": []},
                            {"id": "t2", "role": "developer", "task": "b", "deps": ["t1"]},
                            {"id": "t3", "role": "critic", "task": "c", "deps": ["t1", "t2"]}])
        for role in ("architect", "developer"):
            self.assertIn("DECIDE AND GO ON", seen[role])
            self.assertIn("No role in this run can run code or tests", seen[role])
        self.assertIn("START FIRST", seen["developer"])
        self.assertNotIn("DOCUMENTS:", seen["developer"])
        self.assertIn("DOCUMENTS: write at most 2 short files", seen["architect"])
        self.assertNotIn("DECIDE AND GO ON", seen["critic"])
        self.assertNotIn("START FIRST", seen["critic"])

    def test_without_file_writes_there_is_no_file_advice(self):
        seen = self.briefs([{"id": "t1", "role": "developer", "task": "b", "deps": []}], mode="read-only")
        self.assertIn("DECIDE AND GO ON", seen["developer"])
        self.assertNotIn("START FIRST", seen["developer"])

    def test_the_expertise_pack_says_it_is_already_here(self):
        seen = []
        o = self.orch(Mock(responder=lambda req: seen.append(req.cache_prefix + req.messages[-1]["content"]) or "ok"))
        o.run({"goal": "g", "tasks": [{"id": "a", "role": "developer", "task": "t", "deps": []}]})
        self.assertIn("Expertise: expertise/developer.md (included here; there is no file to open)", seen[0])


class PlansParse(RunBase):
    def captain(self, replies):
        sent = []

        def responder(req):
            sent.append(req)
            return replies.pop(0)
        return Mock(responder=responder), sent

    def plan_text(self, roles=("architect", "developer"), comma=True):
        tasks = ",\n".join('    {"id": "t%d", "role": "%s", "task": "do part %d", "deps": []%s}'
                           % (n, r, n, "," if comma and n == len(roles) else "") for n, r in enumerate(roles, 1))
        return '{\n  "goal": "Cafe system",\n  "tasks": [\n' + tasks + (",\n" if comma else "\n") + "  ]\n}"

    def test_a_trailing_comma_needs_no_repair_call(self):
        text = self.plan_text()
        with self.assertRaises(json.JSONDecodeError):
            json.loads(text)
        p, sent = self.captain([text])
        plan = self.orch(p).plan(CAFE)
        self.assertEqual(len(sent), 1)
        self.assertNotIn("note", plan)
        # a build keeps a designer before the code (2.0.0b56)
        self.assertEqual([t["role"] for t in plan["tasks"]], ["architect", "designer", "developer"])

    def test_role_names_and_unknown_deps_are_tidied_without_a_call(self):
        text = json.dumps({"goal": "g", "tasks": [
            {"id": "t1", "role": "Developer", "task": "build", "deps": ["t0"]},
            {"id": "t2", "role": "QA", "task": "test", "deps": ["t1"]},
            {"id": "t3", "role": "Judge", "task": "check", "deps": ["t1", "t2"]}]})
        p, sent = self.captain([text])
        plan = self.orch(p).plan(CAFE)
        self.assertEqual(len(sent), 1)
        self.assertEqual([t["role"] for t in plan["tasks"]], ["designer", "developer", "qa-tester", "critic"])
        self.assertEqual(plan["tasks"][1]["deps"], ["d1"])       # the unknown t0 dropped; the added designer
        self.assertEqual(len(plan["tidied"]), 5)

    def test_the_captain_is_told_to_put_a_core_that_starts_first(self):
        p, sent = self.captain([json.dumps({"goal": "g", "tasks": [{"id": "t1", "role": "developer", "task": "x"}]})])
        self.orch(p).plan(CAFE)
        self.assertIn("the FIRST code task\ndelivers a core that starts", sent[0].system)

    def test_bubs_own_build_plan_starts_with_a_core_that_starts(self):
        plan = planning.build_plan(CAFE, Catalog().roles(), "squad")
        self.assertIn("package manifest", plan["tasks"][1]["task"])
        self.assertIn("admin side", plan["tasks"][3]["task"])
