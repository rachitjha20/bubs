"""Ollama local server (POST /api/chat, newline-delimited JSON when streaming)."""
import json

from .base import Provider, ProviderError, Result, Usage, args_json


class Ollama(Provider):
    name = "ollama"
    default_base = "http://localhost:11434"
    needs_key = False
    capabilities = {"streaming": True, "tools": "model-dependent", "prompt_cache": False,
                    "usage": "token counts reported by the local server", "web_search": False}

    def build(self, req, stream=False):
        msgs = [{"role": "system", "content": req.full_system()}] if req.full_system() else []
        for m in req.messages:
            if m["role"] == "tool":
                msgs.append({"role": "tool", "content": m["content"], "tool_name": m.get("name", "")})
            elif m["role"] == "assistant" and m.get("tool_calls"):
                msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": [
                    {"function": {"name": c["name"], "arguments": c["arguments"]}} for c in m["tool_calls"]]})
            else:
                msgs.append({"role": m["role"], "content": m["content"]})
        body = {"model": req.model, "messages": msgs, "stream": stream, "options": {"num_predict": req.max_tokens}}
        if req.tools:
            body["tools"] = [{"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object", "properties": {}})}} for t in req.tools]
        return self.base + "/api/chat", body

    @staticmethod
    def _usage(d):
        if isinstance(d.get("prompt_eval_count"), int):
            return Usage("actual", d["prompt_eval_count"], d.get("eval_count"))
        return Usage()

    def parse(self, data):
        if data.get("error"):
            raise ProviderError(f"ollama: {data['error']}", "bad_request")
        msg = data.get("message", {})
        calls = [{"id": f"call-{i}", "name": c["function"]["name"], "arguments": args_json(c["function"].get("arguments"))}
                 for i, c in enumerate(msg.get("tool_calls") or [])]
        return Result(msg.get("content", ""), self._usage(data), data.get("model", ""), data.get("done_reason", ""), calls)

    def stream_events(self, lines):
        text, calls = [], []
        for line in lines:
            if not line.strip():
                continue
            d = json.loads(line)
            if d.get("error"):
                raise ProviderError(f"ollama: {d['error']}", "server")
            piece = (d.get("message") or {}).get("content", "")
            if piece:
                text.append(piece)
                yield "text", piece
            for c in (d.get("message") or {}).get("tool_calls") or []:
                calls.append({"id": f"call-{len(calls)}", "name": c["function"]["name"],
                              "arguments": args_json(c["function"].get("arguments"))})
            if d.get("done"):
                yield "done", Result("".join(text), self._usage(d), d.get("model", ""), d.get("done_reason", ""), calls)
                return

    def models_path(self):
        return "/api/tags"

    def parse_models(self, data):
        return sorted(m.get("name", "") for m in data.get("models", []))
