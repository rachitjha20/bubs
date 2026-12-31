"""OpenAI Responses API (POST /v1/responses).

Privacy: every request sends ``store: false``, so OpenAI does not keep the response as application state
(by default it keeps it for at least 30 days). That is not zero data retention: OpenAI may still keep
abuse-monitoring logs under its own policy unless your organisation has a separate agreement. See SECURITY.md.

Because nothing is stored server side, reasoning models get their reasoning back on the next step of a tool
loop as encrypted items (``include: ["reasoning.encrypted_content"]``). Those items are replayed verbatim
and in order; Bubs never reads, logs or saves them.
"""
import json
import re

from .base import Provider, ProviderError, Result, Usage, args_json, sse

INCLUDE = ["reasoning.encrypted_content"]


class OpenAI(Provider):
    name = "openai"
    default_base = "https://api.openai.com/v1"
    # model_tiers "auto": OpenAI's cost-sensitive and lower-cost models (models page, checked 2026-12-24)
    tier_models = {"small": "gpt-6-luna", "medium": "gpt-6.1-terra"}
    capabilities = {"streaming": True, "tools": True, "prompt_cache": "automatic (reported as cached_tokens)",
                    "usage": True, "web_search": "web_search tool (opt-in: the web_search setting; billed per "
                                                 "search by OpenAI)"}

    def headers(self):
        return {"authorization": f"Bearer {self.key}"}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.no_include = set()      # models whose API refused the include parameter

    def build(self, req, stream=False):
        items = []
        for m in req.messages:
            if m["role"] == "tool":
                items.append({"type": "function_call_output", "call_id": m["tool_call_id"], "output": m["content"]})
            elif m["role"] == "assistant" and (m.get("provider_data") or {}).get("openai_output"):
                # The model's own output items, in the order it produced them: reasoning, message, function_call.
                items.extend(dict(i) for i in m["provider_data"]["openai_output"])
            elif m["role"] == "assistant" and m.get("tool_calls"):
                if m.get("content"):
                    items.append({"role": "assistant", "content": m["content"]})
                for c in m["tool_calls"]:
                    items.append({"type": "function_call", "call_id": c["id"], "name": c["name"],
                                  "arguments": json.dumps(c["arguments"])})
            elif m.get("images") and m["role"] == "user":
                items.append({"role": "user", "content": [
                    {"type": "input_image", "image_url": f"data:{i['media_type']};base64,{i['data']}"} for i in m["images"]]
                    + ([{"type": "input_text", "text": m["content"]}] if m.get("content") else [])})
            else:
                items.append({"role": m["role"], "content": m["content"]})
        body = {"model": req.model, "input": items, "max_output_tokens": req.max_tokens, "store": False}
        if req.model not in self.no_include:
            body["include"] = list(INCLUDE)
        if req.full_system():
            body["instructions"] = req.full_system()
        tools = [{"type": "function", "name": t["name"], "description": t.get("description", ""),
                  "parameters": t.get("parameters", {"type": "object", "properties": {}})} for t in req.tools or []]
        if req.web_search:
            tools.append({"type": "web_search"})
        if tools:
            body["tools"] = tools
        if req.json_schema:
            # Not strict: strict mode wants every property required, and a plan's "tech" is optional.
            body["text"] = {"format": {"type": "json_schema", "name": "bubs_reply", "schema": req.json_schema,
                                       "strict": False}}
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
        state = {}
        if calls:   # only a tool-calling turn is replayed; keep its items exactly as returned
            state = {"openai_output": [i for i in data.get("output", []) if isinstance(i, dict)]}
        found = self.grounding(data.get("output", []))
        if found:
            state["grounding"] = found
        stop = data.get("status", "")
        if stop == "incomplete":     # why it stopped early: max_output_tokens (a cut-off reply) or content_filter
            stop = (data.get("incomplete_details") or {}).get("reason") or stop
        return Result("".join(text), usage, data.get("model", ""), stop, calls, provider_data=state)

    @staticmethod
    def grounding(output):
        """What the web_search tool searched for and the pages the answer cites (url_citation annotations)."""
        queries, sources, seen = [], [], set()
        for item in output or []:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "web_search_call":
                action = item.get("action") or {}
                for q in ([action.get("query")] + list(action.get("queries") or [])):
                    if q and str(q)[:500] not in queries:
                        queries.append(str(q)[:500])
            elif item.get("type") == "message":
                for c in item.get("content", []) or []:
                    for a in (c.get("annotations") or []) if isinstance(c, dict) else []:
                        if isinstance(a, dict) and a.get("type") == "url_citation" and a.get("url") and a["url"] not in seen:
                            seen.add(a["url"])
                            sources.append({"title": str(a.get("title") or "")[:200], "uri": str(a["url"])[:2000]})
        return {"queries": queries[:20], "sources": sources[:50]} if (queries or sources) else None

    # The include parameter is an optimisation for reasoning models; store:false is a privacy setting.
    # If an API refuses include, Bubs retries once without it. If it refuses store, Bubs stops: it never
    # quietly sends a request that the provider may keep.
    @staticmethod
    def _refused(e, pattern):
        return e.kind == "bad_request" and e.status == 400 and re.search(pattern, str(e)) is not None

    def _guarded(self, req, call):
        try:
            return call()
        except ProviderError as e:
            if (req.model or self.model) not in self.no_include and self._refused(e, r"\binclude\b|encrypted_content"):
                self.no_include.add(req.model or self.model)
                return self._guarded(req, call)      # once more without include; store:false is still sent
            if self._refused(e, r"\bstore\b"):
                raise ProviderError("openai: this server refused store:false. Bubs will not resend the request "
                                    "without it, because the provider could then keep it. Use a server that "
                                    "accepts store:false, or another provider.", "config", e.status) from None
            raise

    def generate(self, req):
        return self._guarded(req, lambda: super(OpenAI, self).generate(req))

    def stream(self, req):
        # The first chunk is where a refused request fails, so the retry can happen before anything is yielded.
        def attempt():
            gen = super(OpenAI, self).stream(req)
            first = next(gen)
            return first, gen
        first, gen = self._guarded(req, attempt)
        yield first
        yield from gen

    def stream_events(self, lines):
        for event, d in sse(lines):
            t = d.get("type") or event
            if t == "response.output_text.delta":
                yield "text", d.get("delta", "")
            elif t in ("response.completed", "response.incomplete"):
                yield "done", self.parse(d.get("response", {}))
            elif t in ("error", "response.failed"):
                raise ProviderError(f"openai stream: {d.get('message') or d}", "server")
