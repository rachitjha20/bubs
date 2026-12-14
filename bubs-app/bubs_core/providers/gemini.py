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
        """Map Bubs messages to Gemini contents.

        Gemini 3 and newer return a thoughtSignature on function-call parts and reject the next step if it
        is missing. So an assistant turn that came from Gemini is replayed with its ORIGINAL parts, exactly
        as received (signatures, order and all), never rebuilt from name and args. All function responses
        that answer one step go in ONE user content, in call order (FC1, FC2, then FR1, FR2)."""
        contents, names, real_ids = [], {}, set()
        for m in req.messages:
            if m["role"] == "tool":
                fr = {"name": m.get("name") or names.get(m["tool_call_id"], "tool"), "response": {"result": m["content"]}}
                if m["tool_call_id"] in real_ids:      # echo an id only if Gemini gave one
                    fr["id"] = m["tool_call_id"]
                part = {"functionResponse": fr}
                if contents and contents[-1]["role"] == "user" and contents[-1]["parts"] \
                        and all("functionResponse" in p for p in contents[-1]["parts"]):
                    contents[-1]["parts"].append(part)
                else:
                    contents.append({"role": "user", "parts": [part]})
            elif m["role"] == "assistant":
                for c in m.get("tool_calls") or []:
                    names[c["id"]] = c["name"]
                original = (m.get("provider_data") or {}).get("gemini_parts")
                if original:
                    for p in original:
                        if "functionCall" in p and p["functionCall"].get("id"):
                            real_ids.add(p["functionCall"]["id"])
                    contents.append({"role": "model", "parts": [dict(p) for p in original]})
                    continue
                parts = [{"text": m["content"]}] if m.get("content") else []
                for c in m.get("tool_calls") or []:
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
        """Text, tool calls, finish reason and the raw parts (kept as-is for replay) of one response."""
        if data.get("promptFeedback", {}).get("blockReason"):
            raise ProviderError(f"gemini: blocked ({data['promptFeedback']['blockReason']})", "refusal")
        text, calls, stop, raw = [], [], "", []
        for cand in data.get("candidates", [])[:1]:
            stop = cand.get("finishReason", "")
            for i, p in enumerate((cand.get("content") or {}).get("parts", [])):
                if not isinstance(p, dict):
                    continue
                raw.append(p)
                if "text" in p and not p.get("thought"):
                    text.append(p["text"])
                if "functionCall" in p:
                    fc = p["functionCall"]
                    calls.append({"id": fc.get("id") or f"{fc['name']}-{i}", "name": fc["name"], "arguments": fc.get("args") or {}})
        return "".join(text), calls, stop, raw

    @staticmethod
    def _state(raw, calls):
        # Only tool-calling turns are ever replayed, so only they need their parts kept.
        return {"gemini_parts": raw} if calls else {}

    def parse(self, data):
        if data.get("error"):
            raise ProviderError(f"gemini: {data['error'].get('message')}", "bad_request")
        text, calls, stop, raw = self._chunk(data)
        if stop == "SAFETY":
            raise ProviderError("gemini: response blocked for safety", "refusal")
        return Result(text, self._usage(data.get("usageMetadata")), data.get("modelVersion", ""), stop, calls,
                      provider_data=self._state(raw, calls))

    def stream_events(self, lines):
        text, calls, usage, stop, model, raw = [], [], Usage(), "", "", []
        for _, d in sse(lines):
            t, c, s, r = self._chunk(d)
            raw += r
            if t:
                text.append(t)
                yield "text", t
            calls += c
            stop = s or stop
            model = d.get("modelVersion", model)
            if d.get("usageMetadata"):
                usage = self._usage(d["usageMetadata"])
        # A call without a Gemini id is named by its place in the whole streamed turn, so ids can't collide.
        real = {p["functionCall"].get("id") for p in raw if "functionCall" in p}
        for n, c in enumerate(calls):
            if c["id"] not in real:
                c["id"] = f"{c['name']}-{n}"
        yield "done", Result("".join(text), usage, model, stop, calls, provider_data=self._state(raw, calls))

    def models_path(self):
        return "/models"

    def parse_models(self, data):
        return sorted(m.get("name", "").removeprefix("models/") for m in data.get("models", []))
