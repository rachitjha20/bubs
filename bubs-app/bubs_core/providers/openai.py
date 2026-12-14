"""OpenAI Responses API (POST /v1/responses)."""
import json

from .base import Provider, ProviderError, Result, Usage, args_json, sse


class OpenAI(Provider):
    name = "openai"
    default_base = "https://api.openai.com/v1"
    capabilities = {"streaming": True, "tools": True, "prompt_cache": "automatic (reported as cached_tokens)",
                    "usage": True, "web_search": True}

    def headers(self):
        return {"authorization": f"Bearer {self.key}"}

    def build(self, req, stream=False):
        items = []
        for m in req.messages:
            if m["role"] == "tool":
                items.append({"type": "function_call_output", "call_id": m["tool_call_id"], "output": m["content"]})
            elif m["role"] == "assistant" and m.get("tool_calls"):
                if m.get("content"):
                    items.append({"role": "assistant", "content": m["content"]})
                for c in m["tool_calls"]:
                    items.append({"type": "function_call", "call_id": c["id"], "name": c["name"],
                                  "arguments": json.dumps(c["arguments"])})
            else:
                items.append({"role": m["role"], "content": m["content"]})
        body = {"model": req.model, "input": items, "max_output_tokens": req.max_tokens}
        if req.full_system():
            body["instructions"] = req.full_system()
        if req.tools:
            body["tools"] = [{"type": "function", "name": t["name"], "description": t.get("description", ""),
                              "parameters": t.get("parameters", {"type": "object", "properties": {}})} for t in req.tools]
        if stream:
            body["stream"] = True
        return self.base + "/responses", body

    def parse(self, data):
        if data.get("error"):
            raise ProviderError(f"openai: {data['error'].get('message', data['error'])}", "bad_request")
        text, calls = [], []
        for item in data.get("output", []):
            if item.get("type") == "message":
                for c in item.get("content", []):
                    if c.get("type") == "output_text":
                        text.append(c.get("text", ""))
                    elif c.get("type") == "refusal":
                        raise ProviderError("openai: the model refused", "refusal")
            elif item.get("type") == "function_call":
                calls.append({"id": item.get("call_id"), "name": item.get("name"),
                              "arguments": args_json(item.get("arguments"))})
        u = data.get("usage") or {}
        usage = Usage()
        if isinstance(u.get("input_tokens"), int):
            usage = Usage("actual", u["input_tokens"], u.get("output_tokens"),
                          (u.get("input_tokens_details") or {}).get("cached_tokens"))
        return Result("".join(text), usage, data.get("model", ""), data.get("status", ""), calls)

    def stream_events(self, lines):
        for event, d in sse(lines):
            t = d.get("type") or event
            if t == "response.output_text.delta":
                yield "text", d.get("delta", "")
            elif t in ("response.completed", "response.incomplete"):
                yield "done", self.parse(d.get("response", {}))
            elif t in ("error", "response.failed"):
                raise ProviderError(f"openai stream: {d.get('message') or d}", "server")
