"""Replies cut off at the output limit (max_tokens), failed calls in the usage ledger, and the fallback plan
for a software build. Found by a real run (27 Dec 2026, Anthropic, Haiku 5.5): a large build request had
both planning calls stop at exactly 2,048 tokens, and every role's file write broke with "a tool call's
input was not valid JSON", because the retry used the same limit. Local fake servers only."""
import json
import os
import re
import unittest

from test_app_provider_correctness import RunBase, sse
from bubs_core import planning
from bubs_core.catalog import Catalog
from bubs_core.providers import make
from bubs_core.providers.base import ProviderError, Result, Usage
from bubs_core.providers.fallback import FallbackProvider
from bubs_core.providers.mock import Mock

AKEY = {"ANTHROPIC_API_KEY": "sk-ant-test-0123456789abcdef"}
CAFE = ("help me make an cafe management system with qr menues, backend admin panel, frontend pageswith all "
        "the necessary pages including whatsapp, order system payment gateway (of user choice) offers for cafe "
        "theme it is based in alwar and we need to use alwars color")


def tokens(s):
    return max(1, len(s) // 4)


def stream(blocks, max_tokens, model="claude-haiku-5-5", input_tokens=900):
    """What the Messages API streams for a reply that WANTS to be `blocks`: whole if it fits max_tokens,
    else cut at max_tokens part way through, the way the real API cuts it (a tool call's input JSON
    stops mid-string, stop_reason max_tokens)."""
    budget = max_tokens * 4                     # characters the reply may use (~4 per token)
    ev = [{"type": "message_start", "message": {"model": model, "usage": {"input_tokens": input_tokens}}}]
    used, stop = 0, "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    for i, b in enumerate(blocks):
        raw = b["text"] if b["type"] == "text" else json.dumps(b["input"])
        cut = raw[: max(0, budget - used)]
        used += len(cut)
        start = {"type": "text", "text": ""} if b["type"] == "text" else {
            "type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}
        ev.append({"type": "content_block_start", "index": i, "content_block": start})
        kind = "text_delta" if b["type"] == "text" else "input_json_delta"
        key = "text" if b["type"] == "text" else "partial_json"
        for n in range(0, len(cut), 4000):
            ev.append({"type": "content_block_delta", "index": i, "delta": {"type": kind, key: cut[n:n + 4000]}})
        ev.append({"type": "content_block_stop", "index": i})
        if len(cut) < len(raw):
            stop = "max_tokens"
            break
    out = max_tokens if stop == "max_tokens" else tokens("".join(
        b["text"] if b["type"] == "text" else json.dumps(b["input"]) for b in blocks))
    ev.append({"type": "message_delta", "delta": {"stop_reason": stop}, "usage": {"output_tokens": out}})
    ev.append({"type": "message_stop"})
    return sse(*ev)


def payload(body, blocks):
    """stream() for a streamed request; for a plain one, the same reply as one Messages API object."""
    if body.get("stream"):
        return stream(blocks, body["max_tokens"])
    budget, used, content = body["max_tokens"] * 4, 0, []
    stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    for b in blocks:
        raw = b["text"] if b["type"] == "text" else json.dumps(b["input"])
        keep = raw[: max(0, budget - used)]
        used += len(keep)
        cut = len(keep) < len(raw)
        content.append({"type": "text", "text": keep} if b["type"] == "text" else
                       {"type": "tool_use", "id": b["id"], "name": b["name"], "input": {} if cut else b["input"]})
        if cut:
            stop = "max_tokens"
            break
    out = body["max_tokens"] if stop == "max_tokens" else max(1, used // 4)
    return {"type": "message", "model": "claude-haiku-5-5", "content": content, "stop_reason": stop,
            "usage": {"input_tokens": 900, "output_tokens": out}}


class BigBuildModel:
    """A stand-in for a model doing a LARGE build job: a long plan, then every role writes a big file
    (about 5,000 tokens of code) before it answers. Real small tests all passed while the real run failed,
    so this one is sized like the real job: nothing fits in 2,048 output tokens."""

    PLAN_TOKENS, FILE_TOKENS = 3000, 5000

    def __init__(self):
        self.calls = []

    def __call__(self, req):
        body = req["body"]
        self.calls.append(body)
        stream = lambda blocks, _max: payload(body, blocks)    # noqa: E731  (streamed or plain, as asked)
        system = "".join(b.get("text", "") for b in body.get("system") or [])
        last = body["messages"][-1]["content"]
        last_text = last if isinstance(last, str) else json.dumps(last)
        if "You are planning only" in system:
            pad = "Use the blueprint and keep it runnable. " * 60
            plan = {"goal": "Cafe management system for a cafe in Alwar", "tasks": [
                {"id": "t1", "role": "architect", "task": "Blueprint: pages, data model, stack. " + pad, "deps": []},
                {"id": "t2", "role": "developer", "task": "Stage 1: backend and admin panel. " + pad, "deps": ["t1"]},
                {"id": "t3", "role": "designer", "task": "Alwar theme and page designs. " + pad, "deps": ["t1"]},
                {"id": "t4", "role": "developer", "task": "Stage 2: QR menu, order and pages. " + pad,
                 "deps": ["t2", "t3"]},
                {"id": "t5", "role": "critic", "task": "Check every stage.", "deps": ["t1", "t2", "t3", "t4"]}]}
            text = json.dumps(plan)
            assert tokens(text) > 2048
            return 200, stream([{"type": "text", "text": text}], body["max_tokens"])
        if "TASK: synthesis" in last_text:
            return 200, stream([{"type": "text", "text": "## Executive summary\nThe cafe system is built in stages. " * 40}],
                               body["max_tokens"])
        who = re.search(r"ROLE: (\S+)  TASK: (t\d)", json.dumps(body))
        if who.group(1) == "critic":
            lines = "\n".join(f"PASS {t}: file present and matches its stage" for t in ("t1", "t2", "t3", "t4"))
            return 200, stream([{"type": "text", "text": lines + "\nVERDICT: PASS\nAll stages checked."}], body["max_tokens"])
        if isinstance(last, list) and last and last[0].get("type") == "tool_result":
            return 200, stream([{"type": "text", "text": "Wrote the file; it is in the workspace."}], body["max_tokens"])
        task = who.group(2)
        code = "".join(f"def handler_{n}(order):\n    return {{'id': {n}, 'total': order.total}}\n\n" for n in range(300))
        assert tokens(code) > 2048
        return 200, stream([{"type": "text", "text": "Writing the code now."},
                            {"type": "tool_use", "id": f"toolu_{task}", "name": "write_file",
                             "input": {"path": "design.md" if who.group(1) == "designer" else f"cafe/{task}.py",
                                       "content": "# Design\n" + code if who.group(1) == "designer" else code}}],
                      body["max_tokens"])      # the designer saves design.md (2.0.0b62: no design.md = unfinished)


class BigBuildEndToEnd(RunBase):
    """The cafe request, end to end, with the settings of the failed run (max_tokens 2,048)."""

    def test_the_cafe_build_finishes_with_every_stage_written_and_every_call_counted(self):
        model = BigBuildModel()
        for _ in range(80):
            self.api.add(model)
        p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)
        o = self.orch(p, max_tokens=2048, synthesize=True, revise=True, streaming=True)
        plan = o.plan(CAFE)
        self.assertEqual([t["role"] for t in plan["tasks"]], ["architect", "developer", "designer", "developer", "critic"])
        self.assertNotIn("note", plan)                  # the Captain's plan was used, not Bubs's fallback
        r = o.run(plan)
        self.assertEqual(r["status"], "ok", json.dumps({k: (v["status"], v.get("reason")) for k, v in r["tasks"].items()}))
        for t in ("t1", "t2", "t3", "t4"):
            self.assertEqual(r["tasks"][t]["status"], "verified")
            path = ("design.md",) if t == "t3" else ("cafe", f"{t}.py")
            with open(os.path.join(self.tmp, "ws", *path), encoding="utf-8") as f:
                self.assertIn("def handler_299(order):", f.read())     # the whole file, not a cut-off half
        self.assertEqual(r["final"]["status"], "done")
        # Each cut-off reply was asked again with twice the room, never with the same limit.
        limits = [c["max_tokens"] for c in model.calls]
        # Code roles start with more room (2.0.0b31: 16,384, the ceiling here); the rest start at max_tokens.
        self.assertEqual(sorted(set(limits)), [2048, 4096, 8192, 16384])
        cut = [json.loads(d) for (d,) in self.db.q("SELECT detail FROM trace WHERE event = 'reply_cut_off'")]
        self.assertTrue(cut and all(c["retry_with"] == 2 * c["max_tokens"] for c in cut))
        # Every call, the cut-off ones included, is in the ledger with the provider's own count.
        rows = self.db.q("SELECT kind, output_tokens FROM usage WHERE run_id = ?", (r["id"],))
        self.assertEqual(len(rows), len(model.calls))
        self.assertTrue(all(k == "actual" for k, _ in rows))
        self.assertGreaterEqual(sum(o for _, o in rows), sum(c["max_tokens"] for c in cut))   # cut-off calls too


class CutOffTest(RunBase):
    STREAMING = True

    def setUp(self):
        super().setUp()
        self.p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)

    def write_call(self, chars):
        return [{"type": "tool_use", "id": "toolu_1", "name": "write_file",
                 "input": {"path": "big.py", "content": "x = 1\n" * (chars // 6)}}]

    def test_a_half_written_tool_call_is_a_cut_off_reply_not_a_server_error(self):
        self.api.add(lambda r: (200, stream(self.write_call(20000), r["body"]["max_tokens"])))
        self.api.add(lambda r: (200, stream([{"type": "text", "text": "short"}], r["body"]["max_tokens"])))
        res = list(self.p.stream(self.req(1024)))[-1]
        self.assertTrue(res.cut_off)
        self.assertEqual(res.tool_calls, [])           # never runs
        self.assertEqual((res.usage.kind, res.usage.output_tokens), ("actual", 1024))

    def req(self, max_tokens):
        from bubs_core.providers.base import Request
        return Request([{"role": "user", "content": "go"}], max_tokens=max_tokens)

    def test_broken_tool_json_without_a_cut_off_is_still_an_error_and_carries_its_usage(self):
        bad = sse({"type": "message_start", "message": {"model": "m", "usage": {"input_tokens": 50}}},
                  {"type": "content_block_start", "index": 0,
                   "content_block": {"type": "tool_use", "id": "t", "name": "write_file", "input": {}}},
                  {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": "{\"pa"}},
                  {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 30}})
        self.api.add(lambda r: (200, bad))
        with self.assertRaises(ProviderError) as cm:
            list(self.p.stream(self.req(1024)))
        self.assertIn("not valid JSON", str(cm.exception))
        self.assertEqual((cm.exception.usage.kind, cm.exception.usage.input_tokens, cm.exception.usage.output_tokens),
                         ("actual", 50, 30))

    def test_at_the_ceiling_a_cut_off_tool_call_fails_clearly_and_is_not_retried(self):
        for _ in range(8):
            self.api.add(lambda r: (200, stream(self.write_call(400000), r["body"]["max_tokens"])))
        r = self.run_one(self.p, max_tokens=2048, max_tokens_ceiling=8192)
        a = r["tasks"]["a"]
        self.assertEqual(a["status"], "failed")
        self.assertIn("cut off at the reply limit (8,192", a["reason"])
        # First asked three times to go on one file at a time, then with more room, never the same call again.
        self.assertEqual([q["body"]["max_tokens"] for q in self.api.requests], [2048] * 4 + [4096, 8192])
        self.assertEqual(len(self.db.q("SELECT 1 FROM trace WHERE event = 'reply_cut_off_split'")), 3)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "ws", "big.py")))
        self.assertEqual(len(self.db.q("SELECT 1 FROM usage WHERE task_id = 'a'")), 6)   # all six counted

    def test_at_the_ceiling_cut_off_text_is_kept_and_says_it_is_incomplete(self):
        self.tools.mode = "read-only"        # no file writes: a cut-off reply just gets more room
        for _ in range(3):
            self.api.add(lambda r: (200, stream([{"type": "text", "text": "word " * 40000}], r["body"]["max_tokens"])))
        r = self.run_one(self.p, max_tokens=2048, max_tokens_ceiling=4096)
        # Kept, but never shown as done (2.0.0b31).
        self.assertEqual(r["tasks"]["a"]["status"], "unfinished")
        self.assertIn("cut off", r["tasks"]["a"]["reason"])
        self.assertIn("so it is incomplete", r["tasks"]["a"]["output"])
        self.assertEqual(r["status"], "partial")

    def test_the_ceiling_never_goes_below_max_tokens(self):
        self.tools.mode = "read-only"        # no file writes: a cut-off reply just gets more room
        self.api.add(lambda r: (200, stream([{"type": "text", "text": "word " * 40000}], r["body"]["max_tokens"])))
        r = self.run_one(self.p, max_tokens=2048, max_tokens_ceiling=256)
        self.assertEqual(len(self.api.requests), 1)
        self.assertIn("so it is incomplete", r["tasks"]["a"]["output"])


class EveryProviderSaysCutOff(unittest.TestCase):
    """Each API words "stopped at the output limit" its own way; Result.cut_off reads them all."""

    def test_stop_reasons(self):
        cases = {
            "openai": {"model": "m", "status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"},
                       "output": [{"type": "message", "content": [{"type": "output_text", "text": "par"}]}]},
            "openai-compatible": {"model": "m", "choices": [{"message": {"content": "par"}, "finish_reason": "length"}]},
            "gemini": {"candidates": [{"content": {"parts": [{"text": "par"}]}, "finishReason": "MAX_TOKENS"}]},
            "ollama": {"model": "m", "message": {"content": "par"}, "done": True, "done_reason": "length"},
            "anthropic": {"model": "m", "content": [{"type": "text", "text": "par"}], "stop_reason": "max_tokens"},
        }
        for name, data in cases.items():
            with self.subTest(name):
                p = make(name, base_url="http://127.0.0.1:9", env={"OPENAI_API_KEY": "sk-x0123456789abcdefghij",
                         "GEMINI_API_KEY": "AIzaTestTestTestTestTestTestTestTest00", **AKEY})
                self.assertTrue(p.parse(data).cut_off)
        done = make("openai", base_url="http://127.0.0.1:9", env={"OPENAI_API_KEY": "sk-x0123456789abcdefghij"})
        self.assertFalse(done.parse({"model": "m", "status": "completed", "output": []}).cut_off)
        content_filter = {"model": "m", "status": "incomplete", "incomplete_details": {"reason": "content_filter"}, "output": []}
        self.assertFalse(done.parse(content_filter).cut_off)


class FailedCallsAreCounted(RunBase):
    def failing(self, usage):
        def responder(req):
            e = ProviderError("mock: broke part way", "server")
            e.usage = usage
            raise e
        return Mock(responder=responder)

    def test_a_failed_call_counts_toward_usage_cost_and_the_token_limit(self):
        p = self.failing(Usage("actual", 1000, 500))
        r = self.run_one(p, task_retries=1)
        self.assertEqual(r["tasks"]["a"]["status"], "failed")
        t = self.ledger.summary(r["id"])["totals"]["actual"]
        self.assertEqual((t["calls"], t["input_tokens"], t["output_tokens"]), (2, 2000, 1000))   # both attempts

    def test_a_failed_planning_call_belongs_to_the_run(self):
        p = self.failing(Usage("actual", 700, 2048))
        o = self.orch(p)
        plan = o.plan("Research the three biggest cafe chains in Rajasthan and compare their menus")
        self.assertIn("note", plan)                           # Bubs planned it itself
        self.assertEqual(len(plan["usage_ids"]), 1)

    def test_what_a_failed_model_spent_before_a_fallback_answered_is_counted(self):
        bad = self.failing(Usage("actual", 300, 100))
        good = Mock(responder=lambda req: Result("fine", Usage("actual", 10, 5), "backup-1", "end_turn"))
        fb = FallbackProvider(bad, [good])
        r = self.run_one(fb)
        self.assertEqual(r["tasks"]["a"]["status"], "done")
        rows = sorted((i, o) for i, o in self.db.q("SELECT input_tokens, output_tokens FROM usage WHERE run_id = ?", (r["id"],)))
        self.assertEqual(rows, [(10, 5), (300, 100)])

    def test_a_broken_stream_without_a_count_is_recorded_as_an_estimate(self):
        broken = sse({"type": "message_start", "message": {"model": "m"}},
                     {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                     {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "partial " * 50}},
                     {"type": "error", "error": {"message": "overloaded"}})
        self.api.add(lambda r: (200, broken))
        self.api.add(lambda r: (200, broken))
        p = make("anthropic", base_url=self.api.url, model="claude-haiku-5-5", env=AKEY, retries=0)
        r = self.run_one(p, streaming=True)
        self.assertEqual(r["tasks"]["a"]["status"], "failed")
        t = self.ledger.summary(r["id"])["totals"]["estimated"]
        self.assertEqual(t["calls"], 2)
        self.assertGreater(t["input_tokens"], 0)
        self.assertEqual(t["output_tokens"], 2 * (len("partial " * 50) // 4))


class BuildFallbackPlan(unittest.TestCase):
    """When the Captain can't plan, a software build gets coders and designers, in stages."""

    def setUp(self):
        self.roles = Catalog().roles()

    def test_the_cafe_request_gets_a_staged_build_team(self):
        plan = planning.fallback_plan(CAFE, self.roles, planning.triage(CAFE))
        planning.validate(plan, self.roles)
        roles = [t["role"] for t in plan["tasks"]]
        self.assertEqual(roles, ["architect", "developer", "designer", "developer", "critic"])
        self.assertTrue(plan["staged"])
        self.assertEqual(plan["tasks"][3]["deps"], ["t2", "t3"])     # the pages build on the backend and the theme
        self.assertNotIn("caller", roles)
        self.assertFalse(any(t["task"].startswith("Your part of") for t in plan["tasks"]))

    def test_smaller_sizes_keep_the_first_stages(self):
        self.assertEqual([t["role"] for t in planning.fallback_plan(CAFE, self.roles, "solo")["tasks"]], ["developer"])
        self.assertEqual([t["role"] for t in planning.fallback_plan(CAFE, self.roles, "duo")["tasks"]],
                         ["developer", "designer", "critic"])

    def test_documents_about_software_are_not_builds(self):
        for goal in ("Make a pitch deck for my app", "Write a cold call script for selling software",
                     "Plan the launch of my new app", "Check if a dog-walking app could work in Pune"):
            with self.subTest(goal):
                self.assertFalse(planning.is_build(goal))
        for goal in ("Make a deck for my app", "Create a marketing plan for my website",
                     "Write an email to customers about the new app"):
            with self.subTest(goal):
                self.assertFalse(planning.is_build(goal))
        # 1 Jan 2027: a shop whose checkout sends a confirmation email was read as a document, so it ran
        # without its technology and services question.
        shop = ("Build a small online shop for Pip's Plant Corner, a plant shop in Pune, India. A cart page and "
                "checkout that asks for name, email and phone. Customers pay on Razorpay. When the payment is "
                "confirmed, the customer gets an order confirmation email.")
        for goal in ("Create a todo app in Flask", "Build a booking website with an admin panel", CAFE, shop,
                     "Build an app that emails a weekly report", "Make an online store for my bakery"):
            with self.subTest(goal):
                self.assertTrue(planning.is_build(goal))


if __name__ == "__main__":
    unittest.main()
