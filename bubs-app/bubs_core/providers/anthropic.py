"""Anthropic Messages API (POST /v1/messages), raw HTTP so the core stays standard-library only.

Replay: current Claude models think on every turn and check, on the next request, that the conversation's
earlier assistant turns come back exactly as they were sent, thinking blocks and signatures included. So
an assistant turn from this adapter is replayed with its ORIGINAL content blocks (kept in
``provider_data["anthropic_content"]``, in memory only), never rebuilt from its text and tool calls.

Web search (opt-in, the ``web_search`` setting) is Anthropic's server tool: Anthropic runs the searches,
bills them per search, and returns ``server_tool_use`` / ``web_search_tool_result`` blocks plus citations
on the text. A long search turn can stop with ``pause_turn``; the orchestrator then sends the turn back
so the model continues.
"""
import json
import re

from .base import Provider, ProviderError, Result, Usage, sse

API_VERSION = "2026-10-21"


class Anthropic(Provider):
    name = "anthropic"
    default_base = "https://api.anthropic.com/v1"
    # model_tiers "auto": small and medium roles on cheaper models; large roles use the main model.
    tier_models = {"small": "claude-haiku-5-5", "medium": "claude-sonnet-5-6"}
    capabilities = {"streaming": True, "tools": True, "prompt_cache": "explicit (cache_control on the stable prefix)",
                    "usage": True, "web_search": "server tool web_search (opt-in: the web_search setting; billed "
                                                 "per search by Anthropic)"}

    @staticmethod
    def search_tool(model):
        """The newest web search tool the model takes: the dynamic-filtering version on Claude 4.6 and later,
        the basic one on older models."""
        m = re.search(r"claude-(?:opus|sonnet|haiku)-(\d+)(?:-(\d{1,2})(?!\d))?", model or "")
        version = (int(m.group(1)), int(m.group(2) or 0)) if m else None
        old = (version is not None and version < (4, 6)) or "claude-3" in (model or "")
        return {"type": "web_search_20250305" if old else "web_search_20260318", "name": "web_search", "max_uses": 5}

    def models_path(self):
        return "/models?limit=1000"      # the API sends 20 a page by default (2.0.0b27: Desktop's model menu)

    def parse_models(self, data):
        # Newest first, as the API sends them, so the first one is a sensible pick.
        return [m.get("id", "") for m in data.get("data", []) if m.get("id")]

    def headers(self):
        return {"x-api-key": self.key, "anthropic-version": API_VERSION}

    BOUND = "bound to a different conversation"
    BINDING_BETA = "thinking-binding-controls-2026-08-01"

    def _http(self, method, url, body=None, timeout=60, stream=False, extra_headers=None):
        """One retry for the thinking prefix check. Current Claude models bind each thinking block to the
        exact conversation before it; if something earlier changed, the API refuses with a 400 that says the
        block "is bound to a different conversation", and the same request can never pass. Bubs keeps its
        history append-only, so this is a safety net: send once more asking the API to drop the blocks that
        fail (they cost a little more output; the rest of the conversation is kept)."""
        try:
            return super()._http(method, url, body, timeout, stream, extra_headers)
        except ProviderError as e:
            if not isinstance(body, dict) or not body.get("messages") or self.BOUND not in str(e) \
                    or (body.get("thinking") or {}).get("block_binding"):
                raise
            body = dict(body, thinking={"type": "adaptive",
                                        "block_binding": {"prefix_mismatch_behavior": "drop_block"}})
            beta = {"anthropic-beta": self.BINDING_BETA}
            return super()._http(method, url, body, timeout, stream, dict(extra_headers or {}, **beta))

    def build(self, req, stream=False):
        msgs = []
        for m in req.messages:
            if m["role"] == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
                if msgs and msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list) \
                        and msgs[-1]["content"] and msgs[-1]["content"][0].get("type") == "tool_result":
                    msgs[-1]["content"].append(block)
                else:
                    msgs.append({"role": "user", "content": [block]})
            elif m["role"] == "assistant" and (m.get("provider_data") or {}).get("anthropic_content"):
                msgs.append({"role": "assistant", "content": [dict(b) for b in m["provider_data"]["anthropic_content"]]})
            elif m["role"] == "assistant" and m.get("tool_calls"):
                content = [{"type": "text", "text": m["content"]}] if m.get("content") else []
                content += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]}
                            for c in m["tool_calls"]]
                msgs.append({"role": "assistant", "content": content})
            elif m.get("images") and m["role"] == "user":
                # Pictures first, then the words (Anthropic's advice for pictures with a question).
                msgs.append({"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": i["media_type"], "data": i["data"]}}
                    for i in m["images"]] + ([{"type": "text", "text": m["content"]}] if m.get("content") else [])})
            elif isinstance(m["content"], str):
                # Always as a list of blocks, never sometimes a plain string: thinking blocks are bound to the
                # exact content before them, so a message must look the same in every request that sends it.
                msgs.append({"role": m["role"], "content": [{"type": "text", "text": m["content"]}]})
            else:
                msgs.append({"role": m["role"], "content": m["content"]})
        if req.cache_history and msgs and msgs[-1]["role"] == "user":     # never mark a replayed turn
            # One cache point on the newest message: the next step reads everything before it from the cache
            # (about a tenth of the input price) instead of paying for the whole conversation again. Moving it
            # is fine: cache_control isn't content the thinking check compares.
            last = msgs[-1]
            if last["content"]:
                last["content"][-1] = dict(last["content"][-1], cache_control={"type": "ephemeral"})
        body = {"model": req.model, "max_tokens": req.max_tokens, "messages": msgs}
        system = []
        if req.cache_prefix:
            # A cache entry is written only at a marked block, for everything up to it. Marking the shared
            # head (the security policy) lets every role of a run read it; the rest (a role card) is marked
            # only if it will be sent again, since writing a cache entry costs 1.25x the input price.
            cut = req.cache_shared if 0 < req.cache_shared < len(req.cache_prefix) else 0
            if cut:
                system.append({"type": "text", "text": req.cache_prefix[:cut], "cache_control": {"type": "ephemeral"}})
            rest = {"type": "text", "text": req.cache_prefix[cut:]}
            if req.cache_rest or not cut:
                rest["cache_control"] = {"type": "ephemeral"}
            system.append(rest)
        if req.system:
            system.append({"type": "text", "text": req.system})
        if system:
            body["system"] = system
        tools = [{"name": t["name"], "description": t.get("description", ""),
                  "input_schema": t.get("parameters", {"type": "object", "properties": {}})} for t in req.tools or []]
        if req.web_search:
            tools.append(self.search_tool(req.model))
        if tools:
            body["tools"] = tools
        if req.json_schema:
            body["output_config"] = {"format": {"type": "json_schema", "schema": req.json_schema}}
        if stream:
            body["stream"] = True
        return self.base + "/messages", body

    @staticmethod
    def _usage(u):
        if u and isinstance(u.get("input_tokens"), int):
            return Usage("actual", u["input_tokens"], u.get("output_tokens"),
                         u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens"))
        return Usage()

    @staticmethod
    def grounding(blocks):
        """Queries and result pages of the server's web searches, small and plain (no page content)."""
        queries, sources, seen = [], [], set()
        for b in blocks:
            if b.get("type") == "server_tool_use" and b.get("name") == "web_search":
                q = (b.get("input") or {}).get("query")
                if q:
                    queries.append(str(q)[:500])
            elif b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
                for r in b["content"]:
                    if isinstance(r, dict) and r.get("url") and r["url"] not in seen:
                        seen.add(r["url"])
                        sources.append({"title": str(r.get("title") or "")[:200], "uri": str(r["url"])[:2000]})
        return {"queries": queries[:20], "sources": sources[:50]} if (queries or sources) else None

    def _result(self, blocks, usage, model, stop):
        if stop == "refusal":
            raise ProviderError("anthropic: the model declined this request (stop_reason refusal)", "refusal")
        if stop == "schema_enforcement_failed":
            raise ProviderError("anthropic: the reply didn't match the tool schema (schema_enforcement_failed)", "server")
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        # Tool calls run only when the model stopped to call them; a cut-off turn's partial calls never run.
        calls = [{"id": b["id"], "name": b["name"], "arguments": b.get("input") or {}}
                 for b in blocks if b.get("type") == "tool_use"] if stop in ("tool_use", "") else []
        state = {}
        if calls or stop == "pause_turn":
            state["anthropic_content"] = blocks
        if stop == "pause_turn":
            state["continue"] = True         # the server paused a long turn: send it back to let it go on
        found = self.grounding(blocks)
        if found:
            state["grounding"] = found
        return Result(text, usage, model, stop or "", calls, provider_data=state)

    def parse(self, data):
        if data.get("type") == "error":
            raise ProviderError(f"anthropic: {data.get('error', {}).get('message')}", "bad_request")
        blocks = [b for b in data.get("content", []) if isinstance(b, dict)]
        return self._result(blocks, self._usage(data.get("usage")), data.get("model", ""), data.get("stop_reason") or "")

    @staticmethod
    def _close_input(block, raw):
        """Parse a streamed tool call's input. False if it isn't valid JSON: a reply cut off at max_tokens
        ends part way through a call's input, which is not an error of the service (see stream_events)."""
        try:
            block["input"] = json.loads(raw) if raw else (block.get("input") or {})
            return True
        except ValueError:
            block["input"] = {}
            return False

    def _failed(self, message, usage_in, out_tokens):
        """A stream error, carrying the tokens the service reported before it broke."""
        e = ProviderError(message, "server")
        u = dict(usage_in or {})
        if out_tokens is not None:
            u["output_tokens"] = out_tokens
        usage = self._usage(u)
        if usage.kind == "actual":
            e.usage = usage
        return e

    def stream_events(self, lines):
        """Rebuild every content block from the stream exactly as the non-streamed reply would hold it
        (thinking with its signature, text with citations, tool and server-tool blocks), so a streamed turn
        can be replayed like any other."""
        usage_in, out_tokens, model, stop = {}, None, "", ""
        blocks, partial, broken = {}, {}, []
        for event, d in sse(lines):
            t = d.get("type") or event
            if t == "message_start":
                msg = d.get("message", {})
                model, usage_in = msg.get("model", ""), msg.get("usage", {})
            elif t == "content_block_start":
                b = dict(d.get("content_block") or {})
                if b.get("type") in ("tool_use", "server_tool_use"):
                    partial[d.get("index")] = ""
                blocks[d.get("index")] = b
            elif t == "content_block_delta":
                delta, kind = d.get("delta") or {}, (d.get("delta") or {}).get("type")
                if d.get("index") not in blocks and kind == "text_delta":   # tolerate a missing block start
                    blocks[d.get("index")] = {"type": "text", "text": ""}
                b = blocks.get(d.get("index"))
                if b is None:
                    continue
                if kind == "text_delta":
                    b["text"] = b.get("text", "") + delta.get("text", "")
                    yield "text", delta.get("text", "")
                elif kind == "input_json_delta" and d.get("index") in partial:
                    partial[d["index"]] += delta.get("partial_json", "")
                elif kind == "thinking_delta":
                    b["thinking"] = b.get("thinking", "") + delta.get("thinking", "")
                elif kind == "signature_delta":
                    b["signature"] = b.get("signature", "") + delta.get("signature", "")
                elif kind == "citations_delta" and delta.get("citation"):
                    b.setdefault("citations", []).append(delta["citation"])
            elif t == "content_block_stop" and d.get("index") in partial:
                if not self._close_input(blocks[d["index"]], partial.pop(d["index"])):
                    broken.append(d["index"])
            elif t == "message_delta":
                stop = (d.get("delta") or {}).get("stop_reason") or stop
                out_tokens = (d.get("usage") or {}).get("output_tokens", out_tokens)
            elif t == "error":
                raise self._failed(f"anthropic stream: {d.get('error', {}).get('message')}", usage_in, out_tokens)
        for i, raw in partial.items():          # a stream that ended without the block's stop event
            if not self._close_input(blocks[i], raw):
                broken.append(i)
        u = dict(usage_in)
        if out_tokens is not None:
            u["output_tokens"] = out_tokens
        # Half a tool call is expected when the reply hit max_tokens: the orchestrator sees the cut-off reply
        # (its usage is counted) and asks again with room to finish. Any other broken input is a real error.
        if broken and stop not in ("max_tokens", "model_context_window_exceeded"):
            raise self._failed("anthropic stream: a tool call's input was not valid JSON", usage_in, out_tokens)
        ordered = [b for _, b in sorted(blocks.items(), key=lambda kv: kv[0] if isinstance(kv[0], int) else 0)]
        yield "done", self._result(ordered, self._usage(u), model, stop)
