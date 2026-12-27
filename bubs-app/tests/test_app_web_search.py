"""Anthropic and OpenAI: opt-in web search, and Anthropic turns replayed exactly (thinking blocks and
signatures) across tool steps and pause_turn. Local fake servers only: nothing here proves live behaviour."""
import json
import unittest

from test_app_provider_correctness import TOOLS, RunBase, db_text, sse
from bubs_core.providers import Request, make

AKEY = {"ANTHROPIC_API_KEY": "sk-ant-test-0123456789abcdef"}
OKEY = {"OPENAI_API_KEY": "sk-test-0123456789abcdefgh"}
THINK = {"type": "thinking", "thinking": "", "signature": "SIG-opaque-123"}
SEARCH = {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "pune dog walkers"}}
RESULTS = {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [
    {"type": "web_search_result", "url": "https://example.com/a", "title": "A", "encrypted_content": "ENC"}]}


def msg(*blocks, stop="end_turn"):
    return {"type": "message", "model": "claude-opus-5-5", "content": list(blocks), "stop_reason": stop,
            "usage": {"input_tokens": 7, "output_tokens": 3}}


def call(path="a.txt"):
    return {"type": "tool_use", "id": "toolu_1", "name": "read_file", "input": {"path": path}}


def text(t, **kw):
    return {"type": "text", "text": t, **kw}


def stream_of(message):
    """The SSE form of a whole message, delta by delta, as the Messages API streams it."""
    ev = [{"type": "message_start", "message": {"model": message["model"], "usage": {"input_tokens": 7}}}]
    for i, b in enumerate(message["content"]):
        start = dict(b)
        if b["type"] == "text":
            start["text"] = ""
        elif b["type"] == "thinking":
            start.update(thinking="", signature="")
        elif b["type"] in ("tool_use", "server_tool_use"):
            start["input"] = {}
        ev.append({"type": "content_block_start", "index": i, "content_block": start})
        if b["type"] == "text":
            ev.append({"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": b["text"]}})
        elif b["type"] == "thinking":
            ev.append({"type": "content_block_delta", "index": i, "delta": {"type": "signature_delta", "signature": b["signature"]}})
        elif b["type"] in ("tool_use", "server_tool_use"):
            raw = json.dumps(b["input"])
            for part in (raw[:5], raw[5:]):
                ev.append({"type": "content_block_delta", "index": i, "delta": {"type": "input_json_delta", "partial_json": part}})
        ev.append({"type": "content_block_stop", "index": i})
    ev.append({"type": "message_delta", "delta": {"stop_reason": message["stop_reason"]}, "usage": {"output_tokens": 3}})
    ev.append({"type": "message_stop"})
    return sse(*ev)


class AnthropicTest(RunBase):
    def setUp(self):
        super().setUp()
        self.p = make("anthropic", base_url=self.api.url, env=AKEY, retries=0)

    def add(self, message):
        self.api.add((lambda r: (200, stream_of(message))) if self.STREAMING else message)

    def test_web_search_tool_is_added_only_when_asked_and_matches_the_model(self):
        _, body = self.p.build(Request([{"role": "user", "content": "x"}], model="claude-opus-5-5", web_search=True))
        self.assertEqual(body["tools"][-1], {"type": "web_search_20260318", "name": "web_search", "max_uses": 5})
        _, body = self.p.build(Request([{"role": "user", "content": "x"}], model="claude-sonnet-4-5", web_search=True))
        self.assertEqual(body["tools"][-1]["type"], "web_search_20250305")
        _, body = self.p.build(Request([{"role": "user", "content": "x"}], model="claude-opus-5-5"))
        self.assertNotIn("tools", body)

    def test_thinking_blocks_come_back_verbatim_on_the_next_tool_step(self):
        first = msg(THINK, text("Let me read it."), call(), stop="tool_use")
        self.add(first)
        self.add(msg(THINK, text("A says: contents of a.txt")))
        r = self.run_one(self.p)
        self.assertEqual(r["tasks"]["a"]["status"], "done", r["tasks"]["a"].get("reason"))
        sent = self.api.requests[-1]["body"]["messages"]
        self.assertEqual(sent[1], {"role": "assistant", "content": first["content"]})   # unchanged, signature and all
        self.assertEqual(sent[2]["content"][0]["type"], "tool_result")
        self.assertNotIn("SIG-opaque-123", db_text(self.db))                           # never stored

    def test_pause_turn_is_continued_and_searches_are_traced(self):
        paused = msg(SEARCH, RESULTS, text("Found some. "), stop="pause_turn")
        self.add(paused)
        self.add(msg(text("Two walkers operate in Pune.", citations=[{"type": "web_search_result_location",
                                                                       "url": "https://example.com/a"}])))
        r = self.run_one(self.p, web_search=True)
        self.assertEqual(r["tasks"]["a"]["status"], "done", r["tasks"]["a"].get("reason"))
        self.assertEqual(r["tasks"]["a"]["output"], "Found some. Two walkers operate in Pune.")
        second = self.api.requests[1]["body"]
        self.assertEqual(second["messages"][-1], {"role": "assistant", "content": paused["content"]})
        self.assertEqual(second["tools"][-1]["name"], "web_search")
        traced = [json.loads(t[0]) for t in self.db.q("SELECT detail FROM trace WHERE event = 'web_search'")]
        self.assertEqual(traced[0]["queries"], ["pune dog walkers"])
        self.assertEqual(traced[0]["sources"][0]["uri"], "https://example.com/a")
        self.assertNotIn("ENC", db_text(self.db))                                       # result payloads stay out

    def test_a_turn_cut_off_at_max_tokens_runs_no_tool_and_is_asked_again_with_more_room(self):
        self.tools.mode = "read-only"        # no file writes: a cut-off reply just gets more room
        self.add(msg(text("I'll read"), call(), stop="max_tokens"))
        self.add(msg(text("Done without the tool.")))
        r = self.run_one(self.p, max_tokens=2048)
        self.assertEqual(len(self.api.requests), 2)
        self.assertEqual([q["body"]["max_tokens"] for q in self.api.requests], [2048, 4096])
        self.assertEqual(r["tasks"]["a"]["output"], "Done without the tool.")
        self.assertFalse(self.db.q("SELECT 1 FROM trace WHERE event = 'tool_call'"))     # the half call never ran
        self.assertEqual(len(self.db.q("SELECT 1 FROM trace WHERE event = 'reply_cut_off'")), 1)


class AnthropicStreamingTest(AnthropicTest):
    STREAMING = True

    def test_streamed_blocks_rebuild_the_whole_message(self):
        m = msg(THINK, text("hi"), call(), stop="tool_use")
        self.api.add(stream_of(m))
        final = list(self.p.stream(Request([{"role": "user", "content": "go"}], tools=TOOLS)))[-1]
        self.assertEqual(final.provider_data["anthropic_content"], m["content"])
        self.assertEqual(final.tool_calls[0]["arguments"], {"path": "a.txt"})


class OpenAIWebSearchTest(RunBase):
    def setUp(self):
        super().setUp()
        self.p = make("openai", model="o-test", base_url=self.api.url, env=OKEY, retries=0)

    def test_search_tool_and_citations(self):
        self.api.add({"model": "o-test", "status": "completed", "usage": {"input_tokens": 4, "output_tokens": 2},
                      "output": [{"type": "web_search_call", "id": "ws_1", "status": "completed",
                                  "action": {"type": "search", "query": "pune dog walkers"}},
                                 {"type": "message", "id": "m1", "role": "assistant", "content": [
                                     {"type": "output_text", "text": "Two walkers.", "annotations": [
                                         {"type": "url_citation", "url": "https://example.com/a", "title": "A"}]}]}]})
        r = self.run_one(self.p, web_search=True, streaming=False)
        self.assertEqual(r["tasks"]["a"]["output"], "Two walkers.")
        self.assertIn({"type": "web_search"}, self.api.requests[0]["body"]["tools"])
        traced = json.loads(self.db.q("SELECT detail FROM trace WHERE event = 'web_search'")[0][0])
        self.assertEqual(traced, {"task": "a", "queries": ["pune dog walkers"],
                                  "sources": [{"title": "A", "uri": "https://example.com/a"}]})

    def test_off_by_default(self):
        _, body = self.p.build(Request([{"role": "user", "content": "x"}], model="o-test"))
        self.assertNotIn("tools", body)


if __name__ == "__main__":
    unittest.main()
