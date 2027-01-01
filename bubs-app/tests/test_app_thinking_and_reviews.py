"""The fourth real cafe-system run (app 2.0.0b22, Anthropic, Haiku 5.5, $0.045) stopped when the developer's
next call came back HTTP 400: "Invalid `signature` in `thinking` block. The block is bound to a different
conversation." Current Claude models bind each thinking block to the exact content before it (Anthropic's
"prefix check"), and b22 changed earlier turns: it shortened the file text of earlier write_file calls, and
sent a message as a plain string in one request and as a list of blocks in the next. The developer failed,
so the security review and the critic were skipped, the final answer said no code was written although two
files were, and the Captain's plan gave the work to 7 roles where a squad allows 4.

FakeThinkingAPI copies the prefix check, so a change to an earlier turn fails here the way it fails there.
Local fakes only, no network."""
import copy
import hashlib
import json
import os
import re

from test_app_cut_off import AKEY, CAFE
from test_app_provider_correctness import RunBase
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
from bubs_core.providers.base import Result, Usage
from bubs_core.providers.mock import Mock

BOUND = ("messages.{k}.content.{j}: Invalid `signature` in `thinking` block. The block is bound to a different "
         "conversation. Remove the block, or set `thinking.block_binding.prefix_mismatch_behavior` to "
         "\"drop_block\".")


def canon(x):
    """What the prefix check compares: parsed content, without cache_control markers (they don't count)."""
    if isinstance(x, dict):
        return {k: canon(v) for k, v in x.items() if k != "cache_control"}
    if isinstance(x, list):
        return [canon(v) for v in x]
    return x


def sign(body, msgs, before):
    prefix = {"system": body.get("system"), "tools": body.get("tools"),
              "messages": msgs + [{"role": "assistant", "content": before}]}
    return hashlib.sha256(json.dumps(canon(prefix), sort_keys=True).encode()).hexdigest()


class FakeThinkingAPI:
    """A Messages API whose every reply starts with a thinking block signed over everything before it. A
    request whose earlier thinking no longer matches what came before it gets the real 400, unless it asks
    to drop failing blocks (thinking.block_binding plus the beta header)."""

    def __init__(self, script):
        self.script, self.calls, self.rejected, self.dropped = list(script), [], [], []

    def check(self, req):
        body = req["body"]
        drop = ((body.get("thinking") or {}).get("block_binding") or {}).get("prefix_mismatch_behavior") == "drop_block" \
            and "thinking-binding-controls" in req["headers"].get("anthropic-beta", "")
        for k, m in enumerate(body["messages"]):
            if m["role"] != "assistant" or not isinstance(m["content"], list):
                continue
            for j, b in enumerate(m["content"]):
                if b.get("type") == "thinking" and b.get("signature") != sign(body, body["messages"][:k], m["content"][:j]):
                    if not drop:
                        return BOUND.format(k=k, j=j)
                    self.dropped.append(f"messages.{k}.content.{j}")
        return None

    def __call__(self, req):
        body = req["body"]
        self.calls.append(copy.deepcopy(body))
        bad = self.check(req)
        if bad:
            self.rejected.append(bad)
            return 400, {"type": "error", "error": {"type": "invalid_request_error", "message": bad}}
        blocks, stop = self.script.pop(0)(body)
        think = {"type": "thinking", "thinking": "working it out", "signature": sign(body, body["messages"], [])}
        return 200, {"type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": [think] + blocks,
                     "stop_reason": stop, "usage": {"input_tokens": 900, "output_tokens": 400}}


def write(path, n):
    text = "".join(f"export const line{i} = {i};\n" for i in range(n))
    return lambda body: ([{"type": "tool_use", "id": f"toolu_{path}", "name": "write_file",
                           "input": {"path": path, "content": text}}], "tool_use")


def cut_off(body):
    return [{"type": "text", "text": "Writing the whole app now: package.json, src/server.js, src/app.js, ..."}], "max_tokens"


def done(body):
    return [{"type": "text", "text": "Wrote the core."}], "end_turn"


class ThinkingStaysValid(RunBase):
    """The b22 developer's steps: two big files, a reply cut off at the limit, one more file, done."""

    def run_dev(self):
        api = FakeThinkingAPI([write("src/config.js", 40), write("src/server.js", 200), cut_off,
                               write("src/app.js", 200), done])
        for _ in range(8):
            self.api.add(api)
        p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)
        r = self.orch(p).run({"goal": CAFE, "tasks": [{"id": "t6", "role": "developer", "task": "write the core"}]})
        return api, r

    def test_a_thinking_model_gets_its_history_back_unchanged(self):
        api, r = self.run_dev()
        self.assertEqual(api.rejected, [])                   # b22: "messages.3.content.0: Invalid `signature` ..."
        self.assertEqual(api.dropped, [])                    # nothing needed the safety net either
        self.assertEqual(r["tasks"]["t6"]["status"], "done", r["tasks"]["t6"].get("reason"))
        for f in ("src/config.js", "src/server.js", "src/app.js"):
            self.assertTrue(os.path.exists(os.path.join(self.tmp, "ws", f)), f)
        # Every request repeats the one before it word for word (cache points aside), and only adds to it.
        for a, b in zip(api.calls, api.calls[1:]):
            self.assertEqual(canon(b["messages"][:len(a["messages"])]), canon(a["messages"]))

    def test_steps_stay_cheap_through_the_cache_instead(self):
        api, _ = self.run_dev()
        for c in api.calls[1:]:
            self.assertIn("cache_control", json.dumps(c["messages"][-1]))

    def test_without_thinking_older_files_are_still_shortened(self):
        m = [{"role": "user", "content": "brief"},
             {"role": "assistant", "content": "", "tool_calls": [{"id": "a", "name": "write_file",
                                                                  "arguments": {"path": "a.js", "content": "x" * 5000}}]},
             {"role": "tool", "tool_call_id": "a", "content": '{"result": "wrote"}'},
             {"role": "assistant", "content": "", "tool_calls": [{"id": "b", "name": "write_file",
                                                                  "arguments": {"path": "b.js", "content": "y"}}]}]
        thinking = copy.deepcopy(m)
        thinking[1]["provider_data"] = {"anthropic_content": [{"type": "thinking", "thinking": "t", "signature": "s"}]}
        Orchestrator.compact_history(m)
        Orchestrator.compact_history(thinking)
        self.assertIn("characters written to a.js", m[1]["tool_calls"][0]["arguments"]["content"])
        self.assertEqual(len(thinking[1]["tool_calls"][0]["arguments"]["content"]), 5000)

    def test_a_refused_history_is_sent_once_more_asking_to_drop_the_failing_blocks(self):
        self.api.add(lambda req: (400, {"type": "error", "error": {"type": "invalid_request_error",
                                                                   "message": BOUND.format(k=1, j=0)}}))
        self.api.add(lambda req: (200, {"type": "message", "role": "assistant", "model": "claude-haiku-5-5",
                                        "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
                                        "usage": {"input_tokens": 9, "output_tokens": 1}}))
        p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)
        r = self.run_one(p)
        self.assertEqual(r["tasks"]["a"]["status"], "done", r["tasks"]["a"].get("reason"))
        first, second = self.api.requests[-2:]
        self.assertNotIn("thinking", first["body"])
        self.assertEqual(second["body"]["thinking"],
                         {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}})
        self.assertEqual(second["headers"].get("anthropic-beta"), "thinking-binding-controls-2026-08-01")

    def test_other_bad_requests_are_not_retried(self):
        self.api.add(lambda req: (400, {"type": "error", "error": {"type": "invalid_request_error",
                                                                   "message": "max_tokens: too large"}}))
        p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)
        r = self.run_one(p)
        self.assertEqual(r["tasks"]["a"]["status"], "failed")
        self.assertEqual(len([q for q in self.api.requests if q["path"].endswith("/messages")]), 1)


class ReviewsRunOnWhatExists(RunBase):
    """Developer writes a file, then its call fails; security and the critic still check what exists."""

    PLAN = {"goal": CAFE, "tasks": [
        {"id": "t3", "role": "architect", "task": "design"},
        {"id": "t6", "role": "developer", "task": "build the core", "deps": ["t3"]},
        {"id": "t7", "role": "security", "task": "review the code", "deps": ["t6"]},
        {"id": "t8", "role": "critic", "task": "check it all", "deps": ["t7"]}]}

    def run_plan(self, dev_writes=True):
        seen = {}

        def answer(req):
            text = req.messages[-1]["content"] if len(req.messages) == 1 else req.messages[0]["content"]
            role = re.search(r"ROLE: (\S+)", text).group(1)
            seen[role] = text
            if role == "developer":
                if dev_writes and len(req.messages) == 1:     # first step: write a file with the real tool
                    return Result("", Usage(), req.model, "tool_use", [{
                        "id": "w1", "name": "write_file",
                        "arguments": {"path": "src/server.js", "content": "require('./app')"}}])
                raise RuntimeError("HTTP 400 from the service")
            return "VERDICT: PASS\nok" if role == "critic" else f"{role} done"
        return self.orch(Mock(responder=answer)).run(self.PLAN), seen

    def test_security_and_the_critic_run_after_the_developer_fails(self):
        r, seen = self.run_plan()
        t = r["tasks"]
        self.assertEqual(t["t6"]["status"], "failed")
        self.assertIn(t["t7"]["status"], ("done", "verified"), t["t7"].get("reason"))   # b22: skipped
        self.assertEqual(t["t8"]["status"], "done", t["t8"].get("reason"))      # b22: skipped
        self.assertIn("src/server.js", seen["security"])                        # told where the work is
        self.assertIn("whether it can start", seen["critic"])

    def test_a_failed_task_says_which_files_it_left(self):
        r, _ = self.run_plan()
        self.assertEqual(r["tasks"]["t6"]["files"], ["src/server.js"])
        self.assertIn("wrote 1 file, unfinished and unchecked: src/server.js", r["tasks"]["t6"]["reason"])

    def test_nothing_to_check_still_skips_the_reviews(self):
        plan = {"goal": "g", "tasks": [{"id": "t6", "role": "developer", "task": "build"},
                                       {"id": "t8", "role": "critic", "task": "check", "deps": ["t6"]}]}

        def answer(req):
            if "ROLE: developer" in req.messages[-1]["content"]:
                raise RuntimeError("HTTP 400 from the service")
            return "VERDICT: PASS\nok"
        r = self.orch(Mock(responder=answer)).run(plan)
        self.assertEqual(r["tasks"]["t8"]["status"], "skipped")


class PlanFitsTheSquad(RunBase):
    def captain(self, replies):
        sent = []

        def responder(req):
            sent.append(req)
            return replies.pop(0)
        return Mock(responder=responder), sent

    @staticmethod
    def plan_json(roles):
        return json.dumps({"goal": "Cafe", "tasks": [{"id": f"t{n}", "role": r, "task": f"part {n}", "deps": []}
                                                      for n, r in enumerate(roles, 1)] +
                           [{"id": "tc", "role": "critic", "task": "check", "deps": ["t1"]}]})

    SEVEN = ("discovery-researcher", "researcher", "architect", "designer", "design-critic", "developer", "security")

    def test_a_plan_over_the_limit_is_asked_once_to_fit(self):
        p, sent = self.captain([self.plan_json(self.SEVEN), self.plan_json(("architect", "designer", "developer"))])
        plan = self.orch(p).plan(CAFE, size="squad")
        self.assertEqual(len(sent), 2)
        # the design critic is a reviewer and doesn't count (2.0.0b56), so 6 of the 7
        self.assertIn("gives the work to 6 roles", sent[1].messages[-1]["content"])
        self.assertIn("keep the designer's task", sent[1].messages[-1]["content"])
        self.assertIn("use at most 4", sent[1].messages[-1]["content"])
        self.assertEqual({t["role"] for t in plan["tasks"]}, {"architect", "designer", "developer", "critic"})

    def test_a_second_plan_over_the_limit_is_kept_with_a_warning(self):
        p, sent = self.captain([self.plan_json(self.SEVEN), self.plan_json(self.SEVEN)])
        plan = self.orch(p).plan("Research the Alwar cafe market, price a menu and plan the launch", size="squad")
        self.assertEqual(len(sent), 2)
        self.assertIn("where squad allows 4", plan["warning"])

    def test_a_build_still_over_the_limit_gets_bubs_own_build_plan(self):     # app 2.0.0b25
        p, sent = self.captain([self.plan_json(self.SEVEN), self.plan_json(self.SEVEN)])
        plan = self.orch(p).plan(CAFE, size="squad")
        self.assertEqual(len(sent), 2)
        self.assertTrue(plan.get("staged"))
        self.assertIn("used its staged build plan", plan["note"])
        self.assertLessEqual(len({t["role"] for t in plan["tasks"] if t["role"] != "critic"}), 4)

    def test_no_research_tasks_when_no_role_can_reach_the_web(self):
        p, sent = self.captain([self.plan_json(("architect", "developer"))])
        self.orch(p).plan(CAFE, size="squad")
        self.assertIn("No role can search or open the web in this run", sent[0].system)

    def test_an_unreadable_first_plan_keeps_the_bad_part(self):
        bad = '{"goal": "g", "tasks": [{"id": "t1" "role": "developer", "task": "x"}]}'
        p, _ = self.captain([bad, self.plan_json(("developer",))])
        plan = self.orch(p).plan(CAFE, size="squad")
        self.assertIn("repaired once", plan["note"])
        self.assertIn('"t1" "role"', plan["rejected_excerpt"])
