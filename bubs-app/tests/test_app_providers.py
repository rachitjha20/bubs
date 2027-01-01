"""Provider adapters against a local fake server: request mapping, headers, usage (actual vs estimated),
tool calls, streaming, error kinds, retries and health checks. No network, no keys, no paid calls."""
import json
import unittest

import app_helpers
from app_helpers import FakeAPI
from bubs_core.providers import REGISTRY, ProviderError, Request, make

TOOLS = [{"name": "read_file", "description": "Read a file", "parameters": {"type": "object",
          "properties": {"path": {"type": "string"}}, "required": ["path"]}}]
TOOL_TURN = [{"role": "user", "content": "read a.txt"},
             {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "read_file", "arguments": {"path": "a.txt"}}]},
             {"role": "tool", "tool_call_id": "c1", "name": "read_file", "content": "hello"}]


def sse(*events):
    out = []
    for e in events:
        if isinstance(e, tuple):
            out.append(f"event: {e[0]}\ndata: {json.dumps(e[1])}\n\n")
        else:
            out.append(f"data: {e if isinstance(e, str) else json.dumps(e)}\n\n")
    return "".join(out)


class Base(unittest.TestCase):
    name = None
    env = {}

    def setUp(self):
        self.api = FakeAPI()
        self.p = make(self.name, model="m-1", base_url=self.api.url, env=self.env, retries=2)

    def tearDown(self):
        self.api.close()

    def req(self, **kw):
        return Request(kw.pop("messages", [{"role": "user", "content": "hi"}]), system="volatile part",
                       cache_prefix="stable policy", **kw)

    @property
    def sent(self):
        return self.api.requests[-1]


class OpenAITest(Base):
    name, env = "openai", {"OPENAI_API_KEY": "sk-test-0123456789abcdefgh"}

    def test_generate_maps_request_and_actual_usage(self):
        self.api.add({"model": "m-1", "status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "Hello"}]}],
            "usage": {"input_tokens": 12, "output_tokens": 3, "input_tokens_details": {"cached_tokens": 8}}})
        r = self.p.generate(self.req(tools=TOOLS))
        self.assertEqual(self.sent["path"], "/responses")
        self.assertEqual(self.sent["headers"]["authorization"], "Bearer sk-test-0123456789abcdefgh")
        self.assertEqual(self.sent["body"]["instructions"], "stable policy\n\nvolatile part")
        self.assertEqual(self.sent["body"]["tools"][0]["type"], "function")
        self.assertEqual((r.text, r.usage.kind, r.usage.input_tokens, r.usage.cache_read_tokens), ("Hello", "actual", 12, 8))

    def test_tool_calls_both_ways(self):
        self.api.add({"output": [{"type": "function_call", "call_id": "c9", "name": "read_file",
                                  "arguments": "{\"path\": \"b.txt\"}"}], "usage": {"input_tokens": 1, "output_tokens": 1}})
        r = self.p.generate(self.req(messages=TOOL_TURN, tools=TOOLS))
        items = self.sent["body"]["input"]
        self.assertEqual([i.get("type", i.get("role")) for i in items], ["user", "function_call", "function_call_output"])
        self.assertEqual(r.tool_calls, [{"id": "c9", "name": "read_file", "arguments": {"path": "b.txt"}}])

    def test_stream(self):
        self.api.add(sse({"type": "response.output_text.delta", "delta": "Hel"},
                         {"type": "response.output_text.delta", "delta": "lo"},
                         {"type": "response.completed", "response": {"output": [{"type": "message", "content": [
                             {"type": "output_text", "text": "Hello"}]}], "usage": {"input_tokens": 5, "output_tokens": 2}}}))
        out = list(self.p.stream(self.req()))
        self.assertEqual(out[:2], ["Hel", "lo"])
        self.assertEqual((out[-1].text, out[-1].usage.kind), ("Hello", "actual"))
        self.assertTrue(self.sent["body"]["stream"])

    def test_auth_error_is_not_retried_and_hides_key(self):
        self.api.add({"error": {"message": "bad key sk-test-0123456789abcdefgh"}}, status=401)
        with self.assertRaises(ProviderError) as cm:
            self.p.generate(self.req())
        self.assertEqual(cm.exception.kind, "auth")
        self.assertNotIn("0123456789abcdefgh", str(cm.exception))
        self.assertEqual(len(self.api.requests), 1)

    def test_rate_limit_is_retried(self):
        self.api.add({"error": "slow down"}, status=429, headers={"retry-after": "0"})
        self.api.add({"output": [{"type": "message", "content": [{"type": "output_text", "text": "ok"}]}]})
        r = self.p.generate(self.req())
        self.assertEqual(r.text, "ok")
        self.assertEqual(len(self.api.requests), 2)
        self.assertEqual(r.usage.kind, "estimated")   # no usage in the response -> labelled estimate

    def test_missing_key_or_model_is_a_config_error(self):
        p = make("openai", base_url=self.api.url, env={})
        with self.assertRaises(ProviderError) as cm:
            p.generate(Request([{"role": "user", "content": "x"}], model="m"))
        self.assertEqual(cm.exception.kind, "config")
        self.assertFalse(p.health()["ok"])
        p2 = make("openai", base_url=self.api.url, env=self.env)
        with self.assertRaises(ProviderError):
            p2.generate(Request([{"role": "user", "content": "x"}]))

    def test_health_lists_models(self):
        self.api.add({"data": [{"id": "b"}, {"id": "a"}]})
        self.assertEqual(self.p.health()["models"], ["a", "b"])
        self.assertEqual(self.sent["path"], "/models")


class AnthropicTest(Base):
    name, env = "anthropic", {"ANTHROPIC_API_KEY": "sk-ant-test-0123456789abcdef"}

    def test_generate_caches_stable_prefix_and_reports_cache_usage(self):
        self.api.add({"model": "m-1", "stop_reason": "end_turn", "content": [{"type": "text", "text": "Hi"}],
                      "usage": {"input_tokens": 20, "output_tokens": 4, "cache_read_input_tokens": 15,
                                "cache_creation_input_tokens": 0}})
        r = self.p.generate(self.req())
        b, h = self.sent["body"], self.sent["headers"]
        self.assertEqual(self.sent["path"], "/messages")
        self.assertEqual(h["x-api-key"], "sk-ant-test-0123456789abcdef")
        self.assertIn("anthropic-version", h)
        self.assertEqual(b["system"][0], {"type": "text", "text": "stable policy", "cache_control": {"type": "ephemeral"}})
        self.assertNotIn("cache_control", b["system"][1])
        self.assertNotIn("temperature", b)
        self.assertEqual((r.usage.kind, r.usage.cache_read_tokens, r.usage.cache_write_tokens), ("actual", 15, 0))

    def test_tool_use_mapping(self):
        self.api.add({"content": [{"type": "tool_use", "id": "tu1", "name": "read_file", "input": {"path": "a"}}],
                      "stop_reason": "tool_use", "usage": {"input_tokens": 1, "output_tokens": 1}})
        r = self.p.generate(self.req(messages=TOOL_TURN + [{"role": "tool", "tool_call_id": "c2", "content": "x"}],
                                     tools=TOOLS))
        msgs = self.sent["body"]["messages"]
        self.assertEqual(msgs[1]["content"][0]["type"], "tool_use")
        self.assertEqual([b["tool_use_id"] for b in msgs[2]["content"]], ["c1", "c2"])  # merged into one user turn
        self.assertEqual(self.sent["body"]["tools"][0]["input_schema"]["required"], ["path"])
        self.assertEqual(r.tool_calls[0]["arguments"], {"path": "a"})

    def test_refusal_is_an_error_not_an_answer(self):
        self.api.add({"content": [], "stop_reason": "refusal", "usage": {"input_tokens": 1, "output_tokens": 0}})
        with self.assertRaises(ProviderError) as cm:
            self.p.generate(self.req())
        self.assertEqual(cm.exception.kind, "refusal")

    def test_stream_with_tool_input(self):
        self.api.add(sse(("message_start", {"type": "message_start", "message": {"model": "m-1", "usage": {"input_tokens": 9}}}),
                         ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "A"}}),
                         ("content_block_start", {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t", "name": "read_file"}}),
                         ("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\"path\":"}}),
                         ("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "\"z\"}"}}),
                         ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 7}}),
                         ("message_stop", {"type": "message_stop"})))
        out = list(self.p.stream(self.req()))
        final = out[-1]
        self.assertEqual(out[0], "A")
        self.assertEqual((final.usage.input_tokens, final.usage.output_tokens), (9, 7))
        self.assertEqual(final.tool_calls, [{"id": "t", "name": "read_file", "arguments": {"path": "z"}}])

    def test_overloaded_is_retried(self):
        self.api.add({"type": "error"}, status=529)
        self.api.add({"content": [{"type": "text", "text": "ok"}], "usage": {"input_tokens": 1, "output_tokens": 1}})
        self.assertEqual(self.p.generate(self.req()).text, "ok")

    def test_default_model(self):
        self.assertEqual(make("anthropic", env=self.env).model, "claude-opus-5-5")


class GeminiTest(Base):
    name, env = "gemini", {"GEMINI_API_KEY": "AIzaTestTestTestTestTestTestTestTest00"}

    def test_generate(self):
        self.api.add({"candidates": [{"content": {"role": "model", "parts": [{"text": "Hi"},
                      {"functionCall": {"name": "read_file", "args": {"path": "q"}}}]}, "finishReason": "STOP"}],
                      "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 2, "thoughtsTokenCount": 3,
                                        "cachedContentTokenCount": 4}, "modelVersion": "m-1"})
        r = self.p.generate(self.req(messages=TOOL_TURN, tools=TOOLS))
        b = self.sent["body"]
        self.assertEqual(self.sent["path"], "/models/m-1:generateContent")
        self.assertEqual(self.sent["headers"]["x-goog-api-key"], self.env["GEMINI_API_KEY"])
        self.assertEqual(b["systemInstruction"]["parts"][0]["text"], "stable policy\n\nvolatile part")
        self.assertEqual([c["role"] for c in b["contents"]], ["user", "model", "user"])
        self.assertEqual(b["contents"][2]["parts"][0]["functionResponse"]["name"], "read_file")
        self.assertIn("functionDeclarations", b["tools"][0])
        self.assertEqual((r.text, r.usage.output_tokens, r.usage.cache_read_tokens), ("Hi", 5, 4))
        self.assertEqual(r.tool_calls[0]["name"], "read_file")

    def test_mcp_tool_schemas_are_cut_to_what_gemini_accepts(self):
        # Every official MCP server sends "$schema"; Gemini's live API refused the whole request over it
        # ('Unknown name "$schema" ... Cannot find field', checked 28 Dec 2026), and likewise
        # additionalProperties, $ref/$defs and x-... keys.
        from bubs_core.providers.gemini import gemini_schema
        mcp_schema = {
            "type": "object", "$schema": "https://json-schema.org/draft/2020-12/schema", "additionalProperties": False,
            "$defs": {"Item": {"type": "object", "title": "Item", "properties": {
                "sku": {"type": "string"}, "qty": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None}},
                "required": ["sku"]}},
            "properties": {
                "items": {"type": "array", "items": {"$ref": "#/$defs/Item"}},
                "region": {"type": "string", "x-mcp-header": "Region"},
                "mode": {"const": "fast"},
                "tag": {"type": ["string", "null"]},
                "pick": {"oneOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]},
                "level": {"type": "integer", "enum": [1, 2], "description": "How hard."}},
            "required": ["items", "gone"]}
        self.assertEqual(gemini_schema(mcp_schema), {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object", "title": "Item", "properties": {
                    "sku": {"type": "string"}, "qty": {"nullable": True, "type": "integer", "default": None}},
                    "required": ["sku"]}},
                "region": {"type": "string"},
                "mode": {"enum": ["fast"]},
                "tag": {"nullable": True, "type": "string"},
                "pick": {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]},
                "level": {"type": "integer", "description": "How hard. One of: 1, 2"}},
            "required": ["items"]})
        self.assertEqual(gemini_schema({"type": "object"}), {"type": "object", "properties": {}})
        self.assertEqual(gemini_schema({"$ref": "#/$defs/Missing"}), {"type": "object"})
        loop = {"$defs": {"N": {"type": "object", "properties": {"next": {"$ref": "#/$defs/N"}}}}, "$ref": "#/$defs/N"}
        self.assertLess(len(json.dumps(gemini_schema(loop))), 2000)            # a self-reference stops
        self.api.add({"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]})
        self.p.generate(self.req(tools=[{"name": "mcp__x__y", "description": "d", "parameters": mcp_schema}]))
        sent = self.sent["body"]["tools"][0]["functionDeclarations"][0]["parameters"]
        self.assertNotIn("$schema", json.dumps(sent))
        self.assertNotIn("additionalProperties", json.dumps(sent))

    def test_stream_and_block(self):
        self.api.add(sse({"candidates": [{"content": {"parts": [{"text": "a"}]}}]},
                         {"candidates": [{"content": {"parts": [{"text": "b"}]}, "finishReason": "STOP"}],
                          "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2}}))
        out = list(self.p.stream(self.req()))
        self.assertIn("streamGenerateContent?alt=sse", self.sent["path"])
        self.assertEqual((out[-1].text, out[-1].usage.kind), ("ab", "actual"))
        self.api.add({"promptFeedback": {"blockReason": "SAFETY"}})
        with self.assertRaises(ProviderError):
            self.p.generate(self.req())

    def test_models(self):
        self.api.add({"models": [{"name": "models/gemini-x"}]})
        self.assertEqual(self.p.health()["models"], ["gemini-x"])

    # ---- Gemini compliance (thought signatures, grouped replies, stream errors, defaults, grounding)
    def _replay(self, res):
        turn = {"role": "assistant", "content": res.text, "tool_calls": res.tool_calls,
                "provider_data": res.provider_data}
        tools = [{"role": "tool", "tool_call_id": c["id"], "name": c["name"], "content": "out " + c["id"]}
                 for c in res.tool_calls]
        self.api.add({"candidates": [{"content": {"parts": [{"text": "done"}]}, "finishReason": "STOP"}]})
        self.p.generate(self.req(messages=[{"role": "user", "content": "go"}, turn, *tools], tools=TOOLS))
        return self.sent["body"]["contents"]

    SIGNED = [{"functionCall": {"name": "read_file", "args": {"path": "a"}}, "thoughtSignature": "sig-1"},
              {"functionCall": {"name": "read_file", "args": {"path": "b"}}}]

    def test_thought_signature_round_trips_from_parse_to_build(self):
        self.api.add({"candidates": [{"content": {"role": "model", "parts": self.SIGNED}, "finishReason": "STOP"}]})
        res = self.p.generate(self.req(tools=TOOLS))
        contents = self._replay(res)
        self.assertEqual(contents[1], {"role": "model", "parts": self.SIGNED})     # exactly as received
        self.assertEqual(contents[1]["parts"][0]["thoughtSignature"], "sig-1")

    def test_thought_signature_round_trips_from_stream_to_build(self):
        self.api.add(sse({"candidates": [{"content": {"parts": [self.SIGNED[0]]}}]},
                         {"candidates": [{"content": {"parts": [self.SIGNED[1]]}, "finishReason": "STOP"}]}))
        res = list(self.p.stream(self.req(tools=TOOLS)))[-1]
        self.assertEqual(len(res.tool_calls), 2)
        contents = self._replay(res)
        self.assertEqual(contents[1]["parts"], self.SIGNED)

    def test_consecutive_tool_messages_become_one_user_content(self):
        self.api.add({"candidates": [{"content": {"role": "model", "parts": self.SIGNED}, "finishReason": "STOP"}]})
        contents = self._replay(self.p.generate(self.req(tools=TOOLS)))
        self.assertEqual([c["role"] for c in contents], ["user", "model", "user"])
        self.assertEqual([p["functionResponse"]["name"] for p in contents[2]["parts"]], ["read_file", "read_file"])
        self.assertEqual(len(contents[2]["parts"]), 2)

    def test_stream_raises_on_an_error_payload(self):
        self.api.add(sse({"candidates": [{"content": {"parts": [{"text": "part"}]}}]},
                         {"error": {"code": 429, "message": "quota exhausted"}}))
        with self.assertRaises(ProviderError) as e:
            list(self.p.stream(self.req()))
        self.assertIn("quota exhausted", str(e.exception))

    def test_stream_raises_on_a_safety_finish(self):
        self.api.add(sse({"candidates": [{"content": {"parts": [{"text": "a"}]}}]},
                         {"candidates": [{"content": {"parts": []}, "finishReason": "SAFETY"}]}))
        with self.assertRaises(ProviderError) as e:
            list(self.p.stream(self.req()))
        self.assertEqual(e.exception.kind, "refusal")

    def test_make_uses_the_default_gemini_model(self):
        from bubs_core.providers import DEFAULT_MODELS
        p = make("gemini", env=self.env)
        self.assertEqual(p.model, DEFAULT_MODELS["gemini"])
        self.assertTrue(p.model.startswith("gemini-"))

    def test_web_search_is_off_unless_asked_and_adds_google_search(self):
        for asked in (False, True):
            self.api.add({"candidates": [{"content": {"parts": [{"text": "x"}]}, "finishReason": "STOP"}]})
            self.p.generate(self.req(web_search=asked))
            self.assertEqual("tools" in self.sent["body"], asked)
        self.assertEqual(self.sent["body"]["tools"], [{"google_search": {}}])
        self.assertNotIn("toolConfig", self.sent["body"])

    def test_web_search_with_functions_circulates_server_side_tool_parts(self):
        self.api.add({"candidates": [{"content": {"parts": [{"text": "x"}]}, "finishReason": "STOP"}]})
        self.p.generate(self.req(web_search=True, tools=TOOLS))
        b = self.sent["body"]
        self.assertEqual(b["tools"][0], {"google_search": {}})
        self.assertIn("functionDeclarations", b["tools"][1])
        self.assertEqual(b["toolConfig"], {"includeServerSideToolInvocations": True,
                                           "functionCallingConfig": {"mode": "VALIDATED"}})

    def test_server_side_search_parts_are_replayed_verbatim(self):
        parts = [{"toolCall": {"id": "s1", "toolType": "GOOGLE_SEARCH", "args": {"queries": ["q"]}}, "thoughtSignature": "t1"},
                 {"toolResponse": {"id": "s1", "toolType": "GOOGLE_SEARCH", "response": {}}, "thoughtSignature": "t2"},
                 {"functionCall": {"id": "f1", "name": "read_file", "args": {"path": "a"}}, "thoughtSignature": "t3"}]
        self.api.add({"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]})
        res = self.p.generate(self.req(web_search=True, tools=TOOLS))
        contents = self._replay(res)
        self.assertEqual(contents[1]["parts"], parts)
        self.assertEqual(contents[2]["parts"][0]["functionResponse"]["id"], "f1")

    def test_grounding_sources_are_reported_without_html(self):
        meta = {"webSearchQueries": ["euro 2024 winner"],
                "searchEntryPoint": {"renderedContent": "<div>widget</div>"},
                "groundingChunks": [{"web": {"uri": "https://example.com/a", "title": "A"}}, {"retrievedContext": {}}]}
        self.api.add({"candidates": [{"content": {"parts": [{"text": "Spain"}]}, "finishReason": "STOP",
                                      "groundingMetadata": meta}]})
        res = self.p.generate(self.req(web_search=True))
        self.assertEqual(res.provider_data["grounding"], {"queries": ["euro 2024 winner"],
                                                          "sources": [{"title": "A", "uri": "https://example.com/a"}]})
        self.assertNotIn("<div>", json.dumps(res.provider_data))


class OllamaTest(Base):
    name = "ollama"

    def test_generate_needs_no_key_and_reports_local_counts(self):
        self.api.add({"model": "m-1", "message": {"role": "assistant", "content": "yo", "tool_calls": [
            {"function": {"name": "read_file", "arguments": {"path": "x"}}}]}, "done": True,
            "prompt_eval_count": 30, "eval_count": 5})
        r = self.p.generate(self.req(messages=TOOL_TURN, tools=TOOLS, max_tokens=99))
        b = self.sent["body"]
        self.assertEqual(self.sent["path"], "/api/chat")
        self.assertNotIn("authorization", self.sent["headers"])
        self.assertEqual(b["messages"][0]["role"], "system")
        self.assertEqual(b["options"]["num_predict"], 99)
        self.assertFalse(b["stream"])
        self.assertEqual((r.usage.kind, r.usage.input_tokens), ("actual", 30))
        self.assertEqual(r.tool_calls[0]["arguments"], {"path": "x"})

    def test_stream_ndjson(self):
        self.api.add([json.dumps({"message": {"content": "a"}, "done": False}) + "\n",
                      json.dumps({"message": {"content": "b"}, "done": True, "prompt_eval_count": 2, "eval_count": 2}) + "\n"])
        out = list(self.p.stream(self.req()))
        self.assertEqual(out[:2], ["a", "b"])
        self.assertEqual(out[-1].text, "ab")

    def test_unreachable_server_is_a_network_error(self):
        p = make("ollama", model="m", base_url="http://127.0.0.1:9", env={}, retries=0)
        with self.assertRaises(ProviderError) as cm:
            p.generate(self.req())
        self.assertEqual(cm.exception.kind, "network")
        self.assertFalse(p.health()["ok"])

    def test_tags(self):
        self.api.add({"models": [{"name": "llama3:8b"}]})
        self.assertEqual(self.p.health()["models"], ["llama3:8b"])
        self.assertEqual(self.sent["path"], "/api/tags")


class CompatTest(Base):
    name = "lmstudio"

    def test_chat_completions_mapping(self):
        self.api.add({"model": "m-1", "choices": [{"message": {"content": None, "tool_calls": [
            {"id": "k", "type": "function", "function": {"name": "read_file", "arguments": "{\"path\":\"y\"}"}}]},
            "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 7, "completion_tokens": 1}})
        r = self.p.generate(self.req(messages=TOOL_TURN, tools=TOOLS))
        b = self.sent["body"]
        self.assertEqual(self.sent["path"], "/chat/completions")
        self.assertEqual([m["role"] for m in b["messages"]], ["system", "user", "assistant", "tool"])
        self.assertEqual(json.loads(b["messages"][2]["tool_calls"][0]["function"]["arguments"]), {"path": "a.txt"})
        self.assertEqual(r.tool_calls[0]["arguments"], {"path": "y"})
        self.assertEqual(r.usage.input_tokens, 7)

    def test_stream_with_and_without_usage(self):
        self.api.add(sse({"choices": [{"delta": {"content": "x"}}]}, {"choices": [{"delta": {"content": "y"},
                         "finish_reason": "stop"}]}, {"choices": [], "usage": {"prompt_tokens": 4, "completion_tokens": 2}}, "[DONE]"))
        out = list(self.p.stream(self.req()))
        self.assertEqual((out[-1].text, out[-1].usage.kind), ("xy", "actual"))
        self.assertEqual(self.sent["body"]["stream_options"], {"include_usage": True})
        self.api.add(sse({"choices": [{"delta": {"content": "z"}}]}, "[DONE]"))
        self.assertEqual(list(self.p.stream(self.req()))[-1].usage.kind, "estimated")

    def test_generic_compatible_needs_base_url_and_sends_key_if_set(self):
        p = make("openai-compatible", model="m", env={})
        with self.assertRaises(ProviderError):
            p.generate(self.req())
        p = make("openai-compatible", model="m", base_url=self.api.url, env={"BUBS_COMPAT_API_KEY": "gw-key"})
        self.api.add({"choices": [{"message": {"content": "ok"}}]})
        p.generate(self.req())
        self.assertEqual(self.sent["headers"]["authorization"], "Bearer gw-key")


class RegistryTest(unittest.TestCase):
    def test_all_six_providers_and_mock(self):
        self.assertEqual(set(REGISTRY), {"openai", "anthropic", "gemini", "ollama", "lmstudio", "openai-compatible", "mock",
                                         "mistral", "deepseek", "xai", "groq", "qwen", "openrouter", "together",
                                         "fireworks", "cerebras", "moonshot", "zai", "nvidia", "huggingface", "deepinfra"})
        for cls in REGISTRY.values():
            self.assertIn("streaming", cls.capabilities)
        with self.assertRaises(ProviderError):
            make("skynet")

    def test_mock_usage_is_labelled_estimated(self):
        r = make("mock").generate(Request([{"role": "user", "content": "x" * 400}]))
        self.assertEqual((r.usage.kind, r.usage.input_tokens), ("estimated", 100))


class TextToolCallTest(unittest.TestCase):
    """1 Jan 2027: gpt-oss-20b on Groq, as the designer, replied with a write_file call as plain text. The file
    was never written and the task still counted as done. Such a reply now becomes the call it describes."""

    def test_a_tool_call_written_as_text_becomes_a_call(self):
        from bubs_core.providers.base import text_tool_call
        from bubs_core.providers.compat import OpenAICompatible
        said = '{"name":"write_file","arguments":{"path":"design.md","content":"# Look"}}'
        self.assertEqual(text_tool_call(said), {"id": "text-call-1", "name": "write_file",
                                                "arguments": {"path": "design.md", "content": "# Look"}})
        self.assertEqual(text_tool_call("```json\n" + said + "\n```")["name"], "write_file")
        self.assertEqual(text_tool_call('{"name": "write_file", "arguments": "{\\"path\\": \\"a.md\\"}"}')["arguments"],
                         {"path": "a.md"})
        for plain in ("Here is the design.", '{"name": "Pip", "age": 3}', '{"name": "x y", "arguments": {}}',
                      'I will call {"name":"write_file","arguments":{}} next', "{not json}"):
            with self.subTest(plain):
                self.assertIsNone(text_tool_call(plain))
        p = OpenAICompatible.__new__(OpenAICompatible)
        p.name = "groq"
        reply = {"choices": [{"message": {"content": said}, "finish_reason": "stop"}], "model": "gpt-oss-20b"}
        offered = [{"name": "write_file"}, {"name": "read_file"}]
        r = p.text_calls(p.parse(reply), Request([], tools=offered))
        self.assertEqual((r.text, [c["name"] for c in r.tool_calls]), ("", ["write_file"]))
        r = p.text_calls(p.parse({"choices": [{"message": {"content": "All done."}, "finish_reason": "stop"}]}),
                         Request([], tools=offered))
        self.assertEqual((r.text, r.tool_calls), ("All done.", []))

    def test_only_a_tool_the_request_offered_and_only_on_compatible_adapters(self):
        from bubs_core.providers.base import Provider
        from bubs_core.providers.compat import OpenAICompatible
        said = '{"name":"write_file","arguments":{"path":"design.md","content":"# Look"}}'
        p = OpenAICompatible.__new__(OpenAICompatible)
        p.name = "groq"
        reply = {"choices": [{"message": {"content": said}, "finish_reason": "stop"}]}
        # A read-only run offers no write_file, and a request with no tools offers nothing: the reply stays text
        for offered in ([{"name": "read_file"}], [], None):
            with self.subTest(offered=offered):
                r = p.text_calls(p.parse(reply), Request([], tools=offered))
                self.assertEqual((r.text, r.tool_calls), (said, []))
        # A real tool call wins over text; other adapters never read text as a call
        r = p.parse({"choices": [{"message": {"content": said, "tool_calls": [
            {"id": "c1", "function": {"name": "read_file", "arguments": "{}"}}]}}]})
        r = p.text_calls(r, Request([], tools=[{"name": "write_file"}, {"name": "read_file"}]))
        self.assertEqual([c["name"] for c in r.tool_calls], ["read_file"])
        self.assertFalse(Provider.reads_text_calls)

    def test_a_text_call_is_still_checked_by_the_tool_rules(self):
        # The orchestrator gives a converted call to tools.Registry.call like any other: the mode and the
        # approvals still apply, so a write nobody can approve is refused and nothing is written.
        from unittest import mock
        from bubs_core import tools as T
        from bubs_core.providers.compat import OpenAICompatible
        store = mock.MagicMock()
        wrote = []
        reg = T.Registry(store, mode="restricted")       # writes ask; this run has nobody to ask
        reg.register(T.Tool("write_file", "save a file", {"type": "object"}, "write",
                            lambda path, content: wrote.append(path) or "ok"))
        p = OpenAICompatible.__new__(OpenAICompatible)
        p.name = "groq"
        said = '{"name":"write_file","arguments":{"path":"design.md","content":"# Look"}}'
        r = p.text_calls(p.parse({"choices": [{"message": {"content": said}}]}), Request([], tools=reg.specs()))
        c = r.tool_calls[0]
        out = reg.call(c["name"], c["arguments"], actor="designer:t2")
        self.assertIn("error", out)
        self.assertEqual(wrote, [])
        self.assertIn("no-one-to-ask", store.x.call_args[0][1])
