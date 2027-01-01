"""Google Gemini API (models/{model}:generateContent, v1beta)."""
import urllib.parse

from .base import Provider, ProviderError, Result, Usage, sse

# Gemini's function "parameters" take an OpenAPI-style subset of JSON Schema, and ANY other key fails the whole
# request ("Unknown name \"$schema\""). Every official MCP server sends "$schema", many send
# "additionalProperties", "$ref"/"$defs" or "x-..." keys, so tool schemas are cut down to this subset first
# (Google's own SDK does the same with MCP tools). Checked against the live API's request parser, 28 Dec 2026.
_KEEP = {"type", "format", "title", "description", "nullable", "enum", "maxItems", "minItems", "properties",
         "required", "minProperties", "maxProperties", "minLength", "maxLength", "pattern", "example", "anyOf",
         "propertyOrdering", "default", "items", "minimum", "maximum"}


def gemini_schema(schema, defs=None, depth=0):
    """A JSON Schema (as an MCP server or Bubs gives it) -> the subset Gemini accepts. Local "#/$defs/X"
    references are inlined (to a depth of 8), "oneOf" becomes "anyOf", "const" becomes a one-value enum and
    a type list such as ["string", "null"] becomes one type plus "nullable"."""
    if not isinstance(schema, dict) or depth > 8:
        return {}
    if defs is None:
        defs = {**(schema.get("definitions") or {}), **(schema.get("$defs") or {})}
    ref = schema.get("$ref")
    if isinstance(ref, str):
        target = defs.get(ref.rsplit("/", 1)[-1]) if ref.startswith(("#/$defs/", "#/definitions/")) else None
        merged = {**(target or {}), **{k: v for k, v in schema.items() if k != "$ref"}}
        return gemini_schema(merged, defs, depth + 1) if target else {"type": "object"}
    out = {}
    for k, v in schema.items():
        if k == "oneOf":
            k = "anyOf"
        if k == "const":
            out["enum"] = [v]
            continue
        if k not in _KEEP:
            continue
        if k == "type" and isinstance(v, list):
            kinds = [t for t in v if t != "null"]
            if "null" in v:
                out["nullable"] = True
            if len(kinds) > 1:
                out["anyOf"] = [{"type": t} for t in kinds]
                continue
            v = kinds[0] if kinds else "string"
        if k == "properties" and isinstance(v, dict):
            v = {name: gemini_schema(sub, defs, depth + 1) for name, sub in v.items()}
        elif k == "items":
            v = gemini_schema(v, defs, depth + 1) if isinstance(v, dict) else {}
        elif k == "anyOf" and isinstance(v, list):
            subs = [s for s in v if not (isinstance(s, dict) and s.get("type") == "null")]
            if len(subs) < len(v):
                out["nullable"] = True
            subs = [gemini_schema(s, defs, depth + 1) for s in subs]
            if len(subs) == 1:
                out.update(subs[0])
                continue
            v = subs
        elif k == "enum" and isinstance(v, list):
            v = [str(x) for x in v if x is not None]
        elif k == "required" and isinstance(v, list):
            v = [x for x in v if isinstance(x, str) and x in (schema.get("properties") or {})]
            if not v:
                continue
        out[k] = v
    if "enum" in out and out.get("type") not in (None, "string"):       # Gemini enums are for strings only
        out["description"] = (out.get("description", "") + " One of: " + ", ".join(out.pop("enum"))).strip()
    if out.get("type") == "object" and "properties" not in out and depth == 0:
        out["properties"] = {}
    return out


class Gemini(Provider):
    name = "gemini"
    default_base = "https://generativelanguage.googleapis.com/v1beta"
    # model_tiers "auto": small roles on Flash-Lite; the rest on the main model (pricing page, checked 2026-12-24)
    tier_models = {"small": "gemini-3.5-flash-lite"}
    capabilities = {"streaming": True, "tools": True, "prompt_cache": "implicit (reported as cachedContentTokenCount)",
                    "usage": True, "web_search": "google_search grounding (opt-in: the web_search setting; billed "
                                                 "per search query; with tools it is a Gemini preview feature)"}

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
                contents.append({"role": "user", "parts": [
                    {"inlineData": {"mimeType": i["media_type"], "data": i["data"]}} for i in m.get("images") or []]
                    + [{"text": m["content"]}]})
        body = {"contents": contents, "generationConfig": {"maxOutputTokens": req.max_tokens}}
        if req.json_schema and not req.tools and not req.web_search:
            body["generationConfig"].update(responseMimeType="application/json", responseJsonSchema=req.json_schema)
        if req.full_system():
            body["systemInstruction"] = {"parts": [{"text": req.full_system()}]}
        tools = []
        if req.web_search:
            tools.append({"google_search": {}})
        if req.tools:
            tools.append({"functionDeclarations": [
                {"name": t["name"], "description": t.get("description", ""),
                 "parameters": gemini_schema(t.get("parameters") or {"type": "object", "properties": {}})}
                for t in req.tools]})
        if tools:
            body["tools"] = tools
        if req.web_search and req.tools:
            # Search plus our own functions needs the server-side tool parts circulated (they come back as
            # toolCall/toolResponse parts with signatures, replayed verbatim like any other part) and VALIDATED
            # function calling, which is the mode Gemini supports with that flag.
            body["toolConfig"] = {"includeServerSideToolInvocations": True,
                                  "functionCallingConfig": {"mode": "VALIDATED"}}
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
        text, calls, stop, raw, meta = [], [], "", [], None
        for cand in data.get("candidates", [])[:1]:
            stop = cand.get("finishReason", "")
            meta = cand.get("groundingMetadata")
            for i, p in enumerate((cand.get("content") or {}).get("parts", [])):
                if not isinstance(p, dict):
                    continue
                raw.append(p)
                if "text" in p and not p.get("thought"):
                    text.append(p["text"])
                if "functionCall" in p:
                    fc = p["functionCall"]
                    calls.append({"id": fc.get("id") or f"{fc['name']}-{i}", "name": fc["name"], "arguments": fc.get("args") or {}})
        return "".join(text), calls, stop, raw, meta

    @staticmethod
    def grounding(meta):
        """The search queries and web sources of a grounded answer, in a small, plain form (no HTML)."""
        if not isinstance(meta, dict):
            return None
        sources = []
        for ch in meta.get("groundingChunks") or []:
            web = ch.get("web") if isinstance(ch, dict) else None
            if isinstance(web, dict) and web.get("uri"):
                sources.append({"title": str(web.get("title") or "")[:200], "uri": str(web["uri"])[:2000]})
        queries = [str(q)[:500] for q in meta.get("webSearchQueries") or [] if q]
        return {"queries": queries[:20], "sources": sources[:50]} if (queries or sources) else None

    def _state(self, raw, calls, meta=None):
        # Only tool-calling turns are ever replayed, so only they need their parts kept.
        out = {"gemini_parts": raw} if calls else {}
        found = self.grounding(meta)
        if found:
            out["grounding"] = found
        return out

    @staticmethod
    def _raise_for(d, stop):
        if d.get("error"):
            raise ProviderError(f"gemini: {(d['error'] or {}).get('message')}", "bad_request")
        if stop == "SAFETY":
            raise ProviderError("gemini: response blocked for safety", "refusal")

    def parse(self, data):
        self._raise_for(data, "")
        text, calls, stop, raw, meta = self._chunk(data)
        self._raise_for(data, stop)
        return Result(text, self._usage(data.get("usageMetadata")), data.get("modelVersion", ""), stop, calls,
                      provider_data=self._state(raw, calls, meta))

    def stream_events(self, lines):
        # Errors arrive as an SSE payload too (often after some text): raise them like parse() does, and stop
        # on a SAFETY finish, so a blocked or failed stream never looks like a short, finished answer.
        text, calls, usage, stop, model, raw, meta = [], [], Usage(), "", "", [], None
        for _, d in sse(lines):
            self._raise_for(d, "")
            t, c, s, r, m = self._chunk(d)
            self._raise_for(d, s)
            meta = m or meta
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
        yield "done", Result("".join(text), usage, model, stop, calls, provider_data=self._state(raw, calls, meta))

    def models_path(self):
        return "/models?pageSize=1000"   # 50 a page by default (2.0.0b27)

    def parse_models(self, data):
        # Only models that can write text: embedding and other models can't do a task.
        return sorted(m.get("name", "").removeprefix("models/") for m in data.get("models", [])
                      if "generateContent" in (m.get("supportedGenerationMethods") or ["generateContent"]))
