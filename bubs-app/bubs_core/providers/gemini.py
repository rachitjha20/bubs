"""Google Gemini API (models/{model}:generateContent, v1beta)."""
import urllib.parse

from .base import Provider, ProviderError, Result, Usage, sse


class Gemini(Provider):
    name = "gemini"
    default_base = "https://generativelanguage.googleapis.com/v1beta"
    capabilities = {"streaming": True, "tools": True, "prompt_cache": "implicit (reported as cachedContentTokenCount)",
                    "usage": True, "web_search": "google_search tool, not wired in Bubs yet"}

    def headers(self):
        return {"x-goog-api-key": self.key}

    def build(self, req, stream=False):
        contents, names = [], {}
        for m in req.messages:
            if m["role"] == "tool":
                contents.append({"role": "user", "parts": [{"functionResponse": {
                    "name": m.get("name") or names.get(m["tool_call_id"], "tool"), "response": {"result": m["content"]}}}]})
            elif m["role"] == "assistant":
                parts = [{"text": m["content"]}] if m.get("content") else []
                for c in m.get("tool_calls") or []:
                    names[c["id"]] = c["name"]
                    parts.append({"functionCall": {"name": c["name"], "args": c["arguments"]}})
                contents.append({"role": "model", "parts": parts})
            else:
                contents.append({"role": "user", "parts": [{"text": m["content"]}]})
        body = {"contents": contents, "generationConfig": {"maxOutputTokens": req.max_tokens}}
        if req.full_system():
            body["systemInstruction"] = {"parts": [{"text": req.full_system()}]}
        if req.tools:
            body["tools"] = [{"functionDeclarations": [
                {"name": t["name"], "description": t.get("description", ""),
                 "parameters": t.get("parameters", {"type": "object", "properties": {}})} for t in req.tools]}]
        model = urllib.parse.quote(req.model, safe="")
        if stream:
            return f"{self.base}/models/{model}:streamGenerateContent?alt=sse", body
        return f"{self.base}/models/{model}:generateContent", body

    @staticmethod
    def _usage(u):
        if u and isinstance(u.get("promptTokenCount"), int):
            out = (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
            return Usage("actual", u["promptTokenCount"], out, u.get("cachedContentTokenCount"))
        return Usage()

    def _chunk(self, data):
        if data.get("promptFeedback", {}).get("blockReason"):
            raise ProviderError(f"gemini: blocked ({data['promptFeedback']['blockReason']})", "refusal")
        text, calls, stop = [], [], ""
        for cand in data.get("candidates", [])[:1]:
            stop = cand.get("finishReason", "")
            for i, p in enumerate((cand.get("content") or {}).get("parts", [])):
                if "text" in p and not p.get("thought"):
                    text.append(p["text"])
                if "functionCall" in p:
                    fc = p["functionCall"]
                    calls.append({"id": fc.get("id") or f"{fc['name']}-{i}", "name": fc["name"], "arguments": fc.get("args") or {}})
        return "".join(text), calls, stop

    def parse(self, data):
        if data.get("error"):
            raise ProviderError(f"gemini: {data['error'].get('message')}", "bad_request")
        text, calls, stop = self._chunk(data)
        if stop == "SAFETY":
            raise ProviderError("gemini: response blocked for safety", "refusal")
        return Result(text, self._usage(data.get("usageMetadata")), data.get("modelVersion", ""), stop, calls)

    def stream_events(self, lines):
        text, calls, usage, stop, model = [], [], Usage(), "", ""
        for _, d in sse(lines):
            t, c, s = self._chunk(d)
            if t:
                text.append(t)
                yield "text", t
            calls += c
            stop = s or stop
            model = d.get("modelVersion", model)
            if d.get("usageMetadata"):
                usage = self._usage(d["usageMetadata"])
        yield "done", Result("".join(text), usage, model, stop, calls)

    def models_path(self):
        return "/models"

    def parse_models(self, data):
        return sorted(m.get("name", "").removeprefix("models/") for m in data.get("models", []))
