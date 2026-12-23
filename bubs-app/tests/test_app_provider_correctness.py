"""Provider correctness and privacy (2.0.0a8): Gemini thought signatures, OpenAI store:false and reasoning
replay, Ollama context windows. Every check runs against a local fake server; none proves live behaviour."""
import json
import os
import shutil
import tempfile
import types
import unittest

import app_helpers
from app_helpers import FakeAPI
from bubs_core import BubsError
from bubs_core import config as cfgmod
from bubs_core import tools as T
from bubs_core.app import context_check, make_provider
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import ProviderError, Request, make
from bubs_core.usage import Ledger

TOOLS = [{"name": "read_file", "description": "Read a file", "parameters": {"type": "object",
          "properties": {"path": {"type": "string"}}, "required": ["path"]}}]


def sse(*events):
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events)


def db_text(db):
    """Everything Bubs wrote to its database, as one string, to look for things that must not be there."""
    out = []
    for (name,) in db.q("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'memories_fts%'"):
        for row in db.q(f"SELECT * FROM {name}"):
            out.append(json.dumps([str(v) for v in tuple(row)]))
    return "\n".join(out)


def as_sse(req, body):
    """The same response as the provider's stream would send it: text deltas, then the final event."""
    if "streamGenerateContent" in req["path"]:          # Gemini: each chunk is a partial response
        parts = body.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        first = {"candidates": [{"content": {"role": "model", "parts": parts[:1]}}]}
        rest = dict(body)
        rest["candidates"] = [dict(body["candidates"][0], content={"role": "model", "parts": parts[1:]})]
        return sse(first, rest) if len(parts) > 1 else sse(body)
    if "/responses" in req["path"]:                      # OpenAI Responses
        deltas = [{"type": "response.output_text.delta", "delta": c.get("text", "")}
                  for i in body.get("output", []) if i.get("type") == "message"
                  for c in i.get("content", []) if c.get("type") == "output_text"]
        return sse(*deltas, {"type": "response.completed", "response": body})
    if "/api/chat" in req["path"]:                       # Ollama: NDJSON lines, the last one done
        msg = body.get("message", {})
        return json.dumps({"message": {"role": "assistant", "content": msg.get("content", "")}}) + "\n" + \
            json.dumps(dict(body, message=dict(msg, content=""), done=True)) + "\n"
    raise AssertionError(f"no SSE form for {req['path']}")


class RunBase(unittest.TestCase):
    """A real orchestrator, database and tool registry around a provider that talks to the fake server."""

    def setUp(self):
        self.api = FakeAPI()
        if self.STREAMING:
            self.api.sse_wrap = as_sse
        self.tmp = tempfile.mkdtemp(prefix="bubs-prov-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)
        ws = os.path.join(self.tmp, "ws")
        self.tools = T.builtin(T.Registry(self.db, "full"), ws, self.store)
        for n in ("a.txt", "b.txt"):
            with open(os.path.join(ws, n), "w", encoding="utf-8") as f:
                f.write(f"contents of {n}")

    def tearDown(self):
        self.api.close()
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    STREAMING = False     # the *StreamingTest subclasses run every orchestrator test through provider.stream()

    def orch(self, provider, **kw):
        kw.setdefault("streaming", self.STREAMING)
        return Orchestrator(Catalog(), provider, self.db, self.store, self.ledger, tools=self.tools, **kw)

    def run_one(self, provider, **kw):
        return self.orch(provider, **kw).run({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "read"}]})


# ---------------------------------------------------------------------------------------------- Gemini
GKEY = {"GEMINI_API_KEY": "AIzaTestTestTestTestTestTestTestTest00"}


def gemini_turn(*parts, usage=True):
    d = {"candidates": [{"content": {"role": "model", "parts": list(parts)}, "finishReason": "STOP"}]}
    if usage:
        d["usageMetadata"] = {"promptTokenCount": 5, "candidatesTokenCount": 2}
    return d


def fc(name, path, sig=None, cid=None):
    p = {"functionCall": {"name": name, "args": {"path": path}}}
    if cid:
        p["functionCall"]["id"] = cid
    if sig:
        p["thoughtSignature"] = sig
    return p


def gemini_validator(next_body):
    """Like Gemini 3: every model turn with function calls must carry the signature it was given on its
    first functionCall part, and the function responses for one step must come in one user content."""
    def check(req):
        contents = req["body"]["contents"]
        for i, c in enumerate(contents):
            calls = [p for p in c["parts"] if "functionCall" in p]
            if c["role"] == "model" and calls and "thoughtSignature" not in calls[0]:
                return 400, {"error": {"code": 400, "message": f"Function call is missing a thought_signature "
                                                             f"in content block {i}"}}
            if c["role"] == "model" and calls:
                nxt = contents[i + 1] if i + 1 < len(contents) else None
                if not nxt or len([p for p in nxt["parts"] if "functionResponse" in p]) != len(calls):
                    return 400, {"error": {"code": 400, "message": "function responses must follow in one content"}}
        return 200, next_body
    return check


class GeminiSignatureTest(RunBase):
    def setUp(self):
        super().setUp()
        self.p = make("gemini", model="gemini-3-test", base_url=self.api.url, env=GKEY, retries=0)

    def test_multiple_calls_in_one_response_keep_their_parts(self):
        self.api.add(gemini_turn({"text": "Reading both."}, fc("read_file", "a.txt", sig="sig-A"),
                                 fc("read_file", "b.txt")))
        r = self.p.generate(Request([{"role": "user", "content": "go"}], tools=TOOLS))
        self.assertEqual([c["arguments"]["path"] for c in r.tool_calls], ["a.txt", "b.txt"])
        self.assertEqual(len({c["id"] for c in r.tool_calls}), 2)
        parts = r.provider_data["gemini_parts"]
        self.assertEqual(parts[1]["thoughtSignature"], "sig-A")
        self.assertNotIn("thoughtSignature", parts[2])          # parallel calls: only the first is signed

    def test_replay_is_verbatim_and_responses_are_grouped(self):
        original = [{"text": "Reading both."}, fc("read_file", "a.txt", sig="sig-A", cid="g1"),
                    fc("read_file", "b.txt", cid="g2")]
        # survives the trip through JSON (what any later persistence would do) unchanged
        state = json.loads(json.dumps({"gemini_parts": original}))
        msgs = [{"role": "user", "content": "go"},
                {"role": "assistant", "content": "Reading both.", "provider_data": state,
                 "tool_calls": [{"id": "g1", "name": "read_file", "arguments": {"path": "a.txt"}},
                                {"id": "g2", "name": "read_file", "arguments": {"path": "b.txt"}}]},
                {"role": "tool", "tool_call_id": "g1", "name": "read_file", "content": "A"},
                {"role": "tool", "tool_call_id": "g2", "name": "read_file", "content": "B"}]
        _, body = self.p.build(Request(msgs, model="m"))
        c = body["contents"]
        self.assertEqual([x["role"] for x in c], ["user", "model", "user"])
        self.assertEqual(c[1]["parts"], original)                       # signature, order, ids: untouched
        frs = [p["functionResponse"] for p in c[2]["parts"]]
        self.assertEqual([(f["id"], f["response"]["result"]) for f in frs], [("g1", "A"), ("g2", "B")])

    def test_model_without_signatures_still_works_and_nothing_is_invented(self):
        self.api.add(gemini_turn(fc("read_file", "a.txt")))
        r = self.p.generate(Request([{"role": "user", "content": "go"}], tools=TOOLS))
        msgs = [{"role": "user", "content": "go"},
                {"role": "assistant", "content": "", "tool_calls": r.tool_calls, "provider_data": r.provider_data},
                {"role": "tool", "tool_call_id": r.tool_calls[0]["id"], "name": "read_file", "content": "A"}]
        _, body = self.p.build(Request(msgs, model="m"))
        self.assertNotIn("thoughtSignature", json.dumps(body))
        self.assertNotIn("id", body["contents"][2]["parts"][0]["functionResponse"])   # Gemini gave no id

    def test_fake_gemini_3_rejects_a_rebuilt_turn_without_its_signature(self):
        rebuilt = [{"role": "user", "content": "go"},       # what 2.0.0a7 sent: name and args only
                   {"role": "assistant", "content": "", "tool_calls": [
                       {"id": "c1", "name": "read_file", "arguments": {"path": "a.txt"}}]},
                   {"role": "tool", "tool_call_id": "c1", "name": "read_file", "content": "A"}]
        self.api.add(gemini_validator(gemini_turn({"text": "done"})))
        with self.assertRaises(ProviderError) as cm:
            self.p.generate(Request(rebuilt, tools=TOOLS))
        self.assertEqual((cm.exception.kind, cm.exception.status), ("bad_request", 400))
        self.assertIn("thought_signature", str(cm.exception))

    def test_multi_step_tool_run_completes_and_signatures_stay_out_of_the_database(self):
        self.api.add(gemini_turn(fc("read_file", "a.txt", sig="sig-STEP1-secret")))
        self.api.add(gemini_validator(gemini_turn(fc("read_file", "b.txt", sig="sig-STEP2-secret"),
                                                  fc("list_files", "."))))
        self.api.add(gemini_validator(gemini_turn({"text": "Both files read."})))
        r = self.run_one(self.p)
        self.assertEqual(r["tasks"]["a"]["status"], "done", r["tasks"]["a"].get("reason"))
        self.assertEqual(r["tasks"]["a"]["output"], "Both files read.")
        last = self.api.requests[-1]["body"]["contents"]
        self.assertEqual([c["role"] for c in last], ["user", "model", "user", "model", "user"])
        self.assertEqual(len(last[4]["parts"]), 2)                         # two responses, one content
        self.assertEqual(last[3]["parts"][0]["thoughtSignature"], "sig-STEP2-secret")
        self.assertNotIn("sig-STEP", db_text(self.db))

    def test_streamed_signature_on_a_later_chunk_is_kept(self):
        self.api.add(sse({"candidates": [{"content": {"parts": [fc("read_file", "a.txt")]}}]},
                         {"candidates": [{"content": {"parts": [{"text": "", "thoughtSignature": "sig-S"}]},
                                          "finishReason": "STOP"}],
                          "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2}}))
        final = list(self.p.stream(Request([{"role": "user", "content": "go"}], tools=TOOLS)))[-1]
        self.assertEqual(final.tool_calls[0]["name"], "read_file")
        self.assertIn({"text": "", "thoughtSignature": "sig-S"}, final.provider_data["gemini_parts"])

    def test_plain_text_answer_keeps_no_replay_state(self):
        self.api.add(gemini_turn({"text": "hi", "thoughtSignature": "sig-T"}))
        self.assertEqual(self.p.generate(Request([{"role": "user", "content": "go"}])).provider_data, {})


# ---------------------------------------------------------------------------------------------- OpenAI
OKEY = {"OPENAI_API_KEY": "sk-test-0123456789abcdefgh"}
REASONING = {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "ENC-REASONING-SECRET"}


def oa_call(cid, path, item_id="fc_1"):
    return {"type": "function_call", "id": item_id, "call_id": cid, "name": "read_file",
            "arguments": json.dumps({"path": path})}


def oa_text(text):
    return {"type": "message", "id": "msg_1", "role": "assistant",
            "content": [{"type": "output_text", "text": text}]}


def oa(*items):
    return {"model": "o-test", "status": "completed", "output": list(items),
            "usage": {"input_tokens": 4, "output_tokens": 2}}


class OpenAIPrivacyTest(RunBase):
    def setUp(self):
        super().setUp()
        self.p = make("openai", model="o-test", base_url=self.api.url, env=OKEY, retries=0)

    def test_every_request_sends_store_false_and_asks_for_encrypted_reasoning(self):
        self.api.add(oa(oa_text("hi")))
        self.p.generate(Request([{"role": "user", "content": "hi"}]))
        b = self.api.requests[-1]["body"]
        self.assertIs(b["store"], False)
        self.assertEqual(b["include"], ["reasoning.encrypted_content"])

    def test_reasoning_items_are_replayed_in_order_across_tool_steps(self):
        self.api.add(oa(REASONING, oa_call("c1", "a.txt")))
        self.api.add(oa(oa_text("A says: contents of a.txt")))
        r = self.run_one(self.p)
        self.assertEqual(r["tasks"]["a"]["status"], "done", r["tasks"]["a"].get("reason"))
        items = self.api.requests[-1]["body"]["input"]
        self.assertEqual([i.get("type", i.get("role")) for i in items],
                         ["user", "reasoning", "function_call", "function_call_output"])
        self.assertEqual(items[1], REASONING)                             # verbatim
        self.assertEqual(items[2]["call_id"], items[3]["call_id"])
        self.assertIs(self.api.requests[-1]["body"]["store"], False)

    def test_reasoning_never_reaches_the_database_or_trace(self):
        self.api.add(oa(REASONING, oa_call("c1", "a.txt")))
        self.api.add(oa(oa_text("done")))
        self.run_one(self.p)
        self.assertNotIn("ENC-REASONING-SECRET", db_text(self.db))

    def test_non_reasoning_model_replays_just_its_call(self):
        self.api.add(oa(oa_call("c1", "a.txt")))
        self.api.add(oa(oa_text("done")))
        self.run_one(self.p)
        items = self.api.requests[-1]["body"]["input"]
        self.assertEqual([i.get("type", i.get("role")) for i in items], ["user", "function_call", "function_call_output"])

    def test_refused_include_is_dropped_once_and_store_false_stays(self):
        self.api.add({"error": {"message": "Unsupported parameter: 'include' for this model"}}, status=400)
        self.api.add(oa(oa_text("ok")))
        self.api.add(oa(oa_text("again")))
        self.assertEqual(self.p.generate(Request([{"role": "user", "content": "hi"}])).text, "ok")
        self.assertEqual(self.p.generate(Request([{"role": "user", "content": "hi"}])).text, "again")
        first, retry, later = (r["body"] for r in self.api.requests)
        self.assertIn("include", first)
        self.assertNotIn("include", retry)
        self.assertNotIn("include", later)                              # remembered for this model
        self.assertTrue(all(b["store"] is False for b in (first, retry, later)))

    def test_refused_store_stops_instead_of_sending_a_storable_request(self):
        self.api.add({"error": {"message": "Unknown parameter: 'store'."}}, status=400)
        self.api.add(oa(oa_text("should not be asked for")))
        with self.assertRaises(ProviderError) as cm:
            self.p.generate(Request([{"role": "user", "content": "hi"}]))
        self.assertEqual(cm.exception.kind, "config")
        self.assertEqual(len(self.api.requests), 1)                     # no retry without store:false

    def test_stream_also_retries_without_include(self):
        self.api.add({"error": {"message": "include is not supported"}}, status=400)
        self.api.add(sse({"type": "response.output_text.delta", "delta": "Hi"},
                         {"type": "response.completed", "response": oa(oa_text("Hi"))}))
        out = list(self.p.stream(Request([{"role": "user", "content": "hi"}])))
        self.assertEqual((out[0], out[-1].text), ("Hi", "Hi"))
        self.assertNotIn("include", self.api.requests[-1]["body"])
        self.assertIs(self.api.requests[-1]["body"]["store"], False)

    def test_other_bad_requests_are_not_retried(self):
        self.api.add({"error": {"message": "max_output_tokens too large"}}, status=400)
        with self.assertRaises(ProviderError) as cm:
            self.p.generate(Request([{"role": "user", "content": "hi"}]))
        self.assertEqual(cm.exception.kind, "bad_request")
        self.assertEqual(len(self.api.requests), 1)


# ---------------------------------------------------------------------------------------------- Ollama
def show(limit=None, raw=None):
    if raw is not None:
        return raw
    return {"model_info": {"general.architecture": "llama", "llama.context_length": limit}}


class OllamaContextTest(RunBase):
    def setUp(self):
        super().setUp()
        self.p = make("ollama", model="llama-test", base_url=self.api.url, env={}, retries=0)

    def test_default_request_sets_num_ctx_from_the_prompt_without_extra_calls(self):
        self.api.add({"message": {"content": "hi"}, "done": True})
        self.p.generate(Request([{"role": "user", "content": "hello"}], max_tokens=100))
        self.assertEqual(len(self.api.requests), 1)
        n = self.api.requests[0]["body"]["options"]["num_ctx"]
        self.assertGreaterEqual(n, 100)
        self.assertEqual(n % 1024, 0)

    def test_smaller_model_limit_lowers_the_budget_and_keeps_output_room(self):
        self.api.add(show(4096))
        w = self.p.plan_window(12000, 2048)
        self.assertEqual(self.api.requests[0]["path"], "/api/show")
        self.assertEqual(self.api.requests[0]["body"], {"model": "llama-test"})
        self.assertEqual((w["window"], w["limit"], w["max_tokens"]), (4096, 4096, 2048))
        self.assertEqual(w["budget"], 4096 - 2048 - 64)
        self.assertTrue(w["notes"] and "budget_tokens" in w["notes"][0])

    def test_output_never_takes_more_than_half_a_small_window(self):
        self.api.add(show(2048))
        w = self.p.plan_window(12000, 2048)
        self.assertEqual((w["window"], w["max_tokens"], w["budget"]), (2048, 1024, 2048 - 1024 - 64))

    def test_larger_model_limit_requests_only_what_is_needed(self):
        self.api.add(show(131072))
        w = self.p.plan_window(12000, 2048)
        self.assertEqual((w["window"], w["budget"], w["max_tokens"], w["notes"]), (12000 + 2048 + 64, 12000, 2048, []))

    def test_missing_metadata_is_unknown_not_guessed(self):
        self.api.add(show(raw={"modelfile": "FROM x"}))
        w = self.p.plan_window(12000, 2048)
        self.assertIsNone(w["limit"])
        self.assertEqual((w["window"], w["budget"]), (12000 + 2048 + 64, 12000))
        self.assertIn("unknown", w["notes"][0])

    def test_invalid_metadata_is_treated_as_unknown(self):
        from bubs_core.providers.ollama import Ollama
        for bad in ("131072", -1, 0, 100, True, None, 1.5):
            self.assertIsNone(Ollama._limit_from_show(show(bad)), bad)
        for bad in (None, [], "x", {"model_info": "x"}):
            self.assertIsNone(Ollama._limit_from_show(bad))

    def test_unreachable_or_unknown_model_is_unknown(self):
        self.api.add({"error": "model 'llama-test' not found"}, status=404)
        self.assertIsNone(self.p.context_limit())
        down = make("ollama", model="m", base_url="http://127.0.0.1:9", env={}, retries=0)
        self.assertIsNone(down.plan_window(1000, 100)["limit"])

    def test_limit_is_asked_once_per_model(self):
        self.api.add(show(8192))
        self.p.plan_window(12000, 2048)
        self.p.plan_window(6000, 1000)
        self.assertEqual(len(self.api.requests), 1)

    def test_user_override_is_used_as_given_without_asking_the_server(self):
        p = make("ollama", model="m", base_url=self.api.url, env={}, retries=0, num_ctx=32768)
        w = p.plan_window(12000, 2048)
        self.assertEqual((w["window"], w["limit"], w["budget"]), (12000 + 2048 + 64, 32768, 12000))
        self.assertEqual(self.api.requests, [])
        self.assertEqual(p.plan_window(40000, 2048)["window"], 32768)

    def test_orchestrated_request_carries_the_planned_num_ctx_and_reports_it(self):
        self.api.add(show(4096))
        self.api.add({"message": {"content": "short answer"}, "done": True, "prompt_eval_count": 9, "eval_count": 2})
        o = self.orch(self.p, budget_tokens=12000, max_tokens=2048)
        r = o.run({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"}]})
        self.assertEqual(r["tasks"]["a"]["status"], "done", r["tasks"]["a"].get("reason"))
        chat = self.api.requests[-1]["body"]
        self.assertEqual((chat["options"]["num_ctx"], chat["options"]["num_predict"]), (4096, 2048))
        rep = o.last_context["a"]["report"]
        self.assertEqual((rep["budget_total"], rep["budget_configured"]), (4096 - 2048 - 64, 12000))
        self.assertEqual(rep["context_window"]["limit"], 4096)
        self.assertTrue(self.db.q("SELECT 1 FROM trace WHERE run_id = ? AND event = 'context_window'", (r["id"],)))

    def test_doctor_reports_the_effective_window_and_suggests_a_fix(self):
        self.api.add(show(4096))
        o = self.orch(self.p, budget_tokens=12000, max_tokens=2048)
        c = context_check(types.SimpleNamespace(orch=o))
        self.assertFalse(c["ok"])
        self.assertEqual((c["effective_budget"], c["model_limit"], c["context_window_requested"]), (1984, 4096, 4096))
        self.assertIn("budget_tokens", c["warnings"][0])
        ok = context_check(types.SimpleNamespace(orch=self.orch(make("mock"))))
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["context_window_requested"], "left to the provider")


class GeminiSignatureStreamingTest(GeminiSignatureTest):
    STREAMING = True


class OpenAIPrivacyStreamingTest(OpenAIPrivacyTest):
    STREAMING = True


class OllamaContextStreamingTest(OllamaContextTest):
    STREAMING = True


class ConfigTest(unittest.TestCase):
    def test_num_ctx_setting_is_validated(self):
        self.assertEqual(cfgmod.validate({"num_ctx": 8192}), {"num_ctx": 8192})
        self.assertEqual(cfgmod.validate({"num_ctx": None}), {"num_ctx": None})
        for bad in (100, "8192", True, 3_000_000, 1.5):
            with self.assertRaises(BubsError):
                cfgmod.validate({"num_ctx": bad})

    def test_num_ctx_goes_only_to_ollama(self):
        self.assertEqual(make_provider({"provider": "ollama", "model": "m", "num_ctx": 8192}).num_ctx, 8192)
        self.assertIsNone(make_provider({"provider": "ollama", "model": "m"}).num_ctx)
        self.assertEqual(make_provider({"provider": "mock", "num_ctx": 8192}).name, "mock")


if __name__ == "__main__":
    unittest.main()


class WebSearchSettingTest(unittest.TestCase):
    def test_setting_is_validated_and_off_by_default(self):
        from bubs_core import BubsError
        from bubs_core import config as cfgmod
        self.assertIs(cfgmod.DEFAULTS["web_search"], False)
        self.assertEqual(cfgmod.validate({"web_search": True}), {"web_search": True})
        with self.assertRaises(BubsError):
            cfgmod.validate({"web_search": "yes"})

    def test_orchestrator_asks_only_providers_that_offer_search(self):
        from bubs_core.catalog import Catalog
        from bubs_core.db import Database
        from bubs_core.orchestrator import Orchestrator
        db = Database(":memory:")
        try:
            o = Orchestrator(Catalog(), make("mock"), db, web_search=True)
            self.assertFalse(o.web_search_on())                     # mock offers no web search
            o.provider = make("gemini", model="g", env=GKEY)
            self.assertTrue(o.web_search_on())
            o.web_search = False
            self.assertFalse(o.web_search_on())
        finally:
            db.close()
