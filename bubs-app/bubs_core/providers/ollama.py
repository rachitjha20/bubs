"""Ollama local server (POST /api/chat, newline-delimited JSON when streaming).

Context window: Ollama allocates a fixed context per loaded model (by default 4k tokens on machines with
under 24 GB of VRAM) and silently drops the start of a longer prompt. So every request sets
``options.num_ctx`` explicitly, sized from Bubs's input budget plus the output tokens, and never larger
than the model's own limit from ``/api/show`` unless the user set ``num_ctx`` themselves.
"""
import json
import threading

from .base import Provider, ProviderError, Result, Usage, args_json

MIN_WINDOW = 512        # below this nothing useful fits; treated as bad metadata
TEMPLATE_MARGIN = 64    # tokens the chat template adds around messages


class Ollama(Provider):
    name = "ollama"
    default_base = "http://localhost:11434"
    needs_key = False
    capabilities = {"streaming": True, "tools": "model-dependent", "prompt_cache": False,
                    "usage": "token counts reported by the local server", "web_search": False}

    def __init__(self, *a, num_ctx=None, **kw):
        super().__init__(*a, **kw)
        self.num_ctx = int(num_ctx) if num_ctx else None   # the user's explicit override, trusted as given
        self._limits = {}                                    # model -> limit (int) or None, from /api/show
        self._limit_lock = threading.Lock()

    # ---- context window
    @staticmethod
    def _limit_from_show(data):
        """The model's trained context length from /api/show model_info, or None if absent or invalid."""
        info = data.get("model_info") if isinstance(data, dict) else None
        if not isinstance(info, dict):
            return None
        for k, v in info.items():
            if isinstance(k, str) and k.endswith(".context_length"):
                if isinstance(v, bool) or not isinstance(v, int) or v < MIN_WINDOW:
                    return None
                return v
        return None

    def context_limit(self):
        """Ask the local server once per model; None when the server, model or metadata isn't available."""
        model = self.model
        if not model:
            return None
        with self._limit_lock:
            if model in self._limits:
                return self._limits[model]
        try:
            limit = self._limit_from_show(self._http("POST", self.base + "/api/show", {"model": model}, timeout=10))
        except ProviderError:
            limit = None
        with self._limit_lock:
            self._limits[model] = limit
        return limit

    def plan_window(self, budget, max_tokens):
        notes = []
        needed = budget + max_tokens + TEMPLATE_MARGIN
        if self.num_ctx:
            limit, source = self.num_ctx, "your num_ctx setting"
        else:
            limit = self.context_limit()
            source = "the model's metadata (/api/show)" if limit else "unknown: the server gave no context length"
        if limit is None:
            notes.append("the model's context length is unknown; Bubs asks for exactly what it needs "
                         f"({needed} tokens). Set num_ctx if the model supports less.")
            return {"budget": budget, "max_tokens": max_tokens, "window": needed, "limit": None,
                    "source": source, "notes": notes}
        window = min(needed, limit)
        out, inp = max_tokens, budget
        if window < needed:
            out = min(max_tokens, window // 2)           # output never takes more than half a small window
            inp = max(0, window - out - TEMPLATE_MARGIN)
            notes.append(f"the model allows {limit} tokens, less than the {needed} configured "
                         f"(input budget {budget} + output {max_tokens}); using input {inp} and output {out}. "
                         f"To avoid this, set budget_tokens to {max(500, limit - max_tokens - TEMPLATE_MARGIN)} "
                         "or less, or use a model with a longer context.")
        return {"budget": inp, "max_tokens": out, "window": window, "limit": limit, "source": source, "notes": notes}

    def _window_for(self, req):
        """num_ctx for a request: what the orchestrator planned, else the estimated prompt plus output,
        capped by a limit already known (no network call from here)."""
        if req.context_window:
            return int(req.context_window)
        from ..context import estimate_tokens
        prompt = req.full_system() + "".join(m.get("content") or "" for m in req.messages)
        needed = estimate_tokens(prompt) + req.max_tokens + TEMPLATE_MARGIN
        needed = -(-needed // 1024) * 1024                 # round up so repeated calls reuse one allocation
        limit = self.num_ctx or self._limits.get(self.model)
        return min(needed, limit) if limit else needed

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
                if m.get("images") and m["role"] == "user":
                    msgs[-1]["images"] = [i["data"] for i in m["images"]]      # Ollama takes plain base64
        body = {"model": req.model, "messages": msgs, "stream": stream, "options": {"num_predict": req.max_tokens, "num_ctx": self._window_for(req)}}
        if req.tools:
            body["tools"] = [{"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object", "properties": {}})}} for t in req.tools]
        if req.json_schema:
            body["format"] = req.json_schema          # Ollama 0.5+: structured output from a JSON Schema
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
