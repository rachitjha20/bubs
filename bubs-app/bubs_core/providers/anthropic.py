"""Anthropic Messages API (POST /v1/messages), raw HTTP so the core stays standard-library only."""
import json

from .base import Provider, ProviderError, Result, Usage, sse

API_VERSION = "2026-10-21"


class Anthropic(Provider):
    name = "anthropic"
    default_base = "https://api.anthropic.com/v1"
    capabilities = {"streaming": True, "tools": True, "prompt_cache": "explicit (cache_control on the stable prefix)",
                    "usage": True, "web_search": "server tool, not wired in Bubs yet"}

    def headers(self):
        return {"x-api-key": self.key, "anthropic-version": API_VERSION}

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
            elif m["role"] == "assistant" and m.get("tool_calls"):
                content = [{"type": "text", "text": m["content"]}] if m.get("content") else []
                content += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]}
                            for c in m["tool_calls"]]
                msgs.append({"role": "assistant", "content": content})
            else:
                msgs.append({"role": m["role"], "content": m["content"]})
        body = {"model": req.model, "max_tokens": req.max_tokens, "messages": msgs}
        system = []
        if req.cache_prefix:
            system.append({"type": "text", "text": req.cache_prefix, "cache_control": {"type": "ephemeral"}})
        if req.system:
            system.append({"type": "text", "text": req.system})
        if system:
            body["system"] = system
        if req.tools:
            body["tools"] = [{"name": t["name"], "description": t.get("description", ""),
                              "input_schema": t.get("parameters", {"type": "object", "properties": {}})} for t in req.tools]
        if stream:
            body["stream"] = True
        return self.base + "/messages", body

    @staticmethod
    def _usage(u):
        if u and isinstance(u.get("input_tokens"), int):
            return Usage("actual", u["input_tokens"], u.get("output_tokens"),
                         u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens"))
        return Usage()

    def parse(self, data):
        if data.get("type") == "error":
            raise ProviderError(f"anthropic: {data.get('error', {}).get('message')}", "bad_request")
        if data.get("stop_reason") == "refusal":
            raise ProviderError("anthropic: the model declined this request (stop_reason refusal)", "refusal")
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        calls = [{"id": b["id"], "name": b["name"], "arguments": b.get("input") or {}}
                 for b in data.get("content", []) if b.get("type") == "tool_use"]
        return Result(text, self._usage(data.get("usage")), data.get("model", ""), data.get("stop_reason") or "", calls)

    def stream_events(self, lines):
        text, usage_in, out_tokens, model, stop = [], {}, None, "", ""
        blocks = {}
        for event, d in sse(lines):
            t = d.get("type") or event
            if t == "message_start":
                msg = d.get("message", {})
                model, usage_in = msg.get("model", ""), msg.get("usage", {})
            elif t == "content_block_start":
                b = d.get("content_block", {})
                if b.get("type") == "tool_use":
                    blocks[d.get("index")] = {"id": b["id"], "name": b["name"], "json": ""}
            elif t == "content_block_delta":
                delta = d.get("delta", {})
                if delta.get("type") == "text_delta":
                    text.append(delta["text"])
                    yield "text", delta["text"]
                elif delta.get("type") == "input_json_delta" and d.get("index") in blocks:
                    blocks[d["index"]]["json"] += delta.get("partial_json", "")
            elif t == "message_delta":
                stop = (d.get("delta") or {}).get("stop_reason") or stop
                out_tokens = (d.get("usage") or {}).get("output_tokens", out_tokens)
            elif t == "error":
                raise ProviderError(f"anthropic stream: {d.get('error', {}).get('message')}", "server")
        if stop == "refusal":
            raise ProviderError("anthropic: the model declined this request (stop_reason refusal)", "refusal")
        u = dict(usage_in)
        if out_tokens is not None:
            u["output_tokens"] = out_tokens
        calls = [{"id": b["id"], "name": b["name"], "arguments": json.loads(b["json"] or "{}")}
                 for _, b in sorted(blocks.items())]
        yield "done", Result("".join(text), self._usage(u), model, stop, calls)
