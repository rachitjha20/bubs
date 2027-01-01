"""OpenAI-compatible Chat Completions (POST /chat/completions): LM Studio, vLLM, llama.cpp server, gateways."""
import json

from .base import Provider, ProviderError, Result, Usage, args_json, sse, text_tool_call


class OpenAICompatible(Provider):
    name = "openai-compatible"
    default_base = ""
    needs_key = False   # many local servers need none; a key is sent if one is set
    stream_usage = True
    capabilities = {"streaming": True, "tools": "depends on the server and model", "prompt_cache": False,
                    "usage": "if the server reports it", "web_search": False}

    def _check(self, req):
        if not self.base:
            raise ProviderError(f"{self.name}: no base URL set", "config")
        super()._check(req)

    def headers(self):
        return {"authorization": f"Bearer {self.key}"} if self.key else {}

    def build(self, req, stream=False):
        msgs = [{"role": "system", "content": req.full_system()}] if req.full_system() else []
        for m in req.messages:
            if m["role"] == "tool":
                msgs.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
            elif m["role"] == "assistant" and m.get("tool_calls"):
                msgs.append({"role": "assistant", "content": m.get("content") or None, "tool_calls": [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}} for c in m["tool_calls"]]})
            elif m.get("images") and m["role"] == "user":
                msgs.append({"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": f"data:{i['media_type']};base64,{i['data']}"}} for i in m["images"]]
                    + ([{"type": "text", "text": m["content"]}] if m.get("content") else [])})
            else:
                msgs.append({"role": m["role"], "content": m["content"]})
        body = {"model": req.model, "messages": msgs, "max_tokens": req.max_tokens}
        if req.tools:
            body["tools"] = [{"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object", "properties": {}})}} for t in req.tools]
        if req.json_schema:
            # LM Studio, vLLM and most OpenAI-compatible servers take this; one that refuses it gets the
            # request again without it (the orchestrator's planning retry).
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "bubs_reply",
                                                                             "schema": req.json_schema}}
        if stream:
            body["stream"] = True
            if self.stream_usage:
                body["stream_options"] = {"include_usage": True}
        return self.base + "/chat/completions", body

    def _usage(self, u):
        if u and isinstance(u.get("prompt_tokens"), int):
            return Usage("actual", u["prompt_tokens"], u.get("completion_tokens"),
                         (u.get("prompt_tokens_details") or {}).get("cached_tokens"))
        return Usage()

    def parse(self, data):
        if data.get("error"):
            raise ProviderError(f"{self.name}: {data['error']}", "bad_request")
        choices = data.get("choices") or [{}]
        msg = choices[0].get("message", {})
        calls = [{"id": c.get("id"), "name": c["function"]["name"], "arguments": args_json(c["function"].get("arguments"))}
                 for c in msg.get("tool_calls") or []]
        text = msg.get("content") or ""
        if not calls and (tc := text_tool_call(text)):
            calls, text = [tc], ""
        return Result(text, self._usage(data.get("usage")), data.get("model", ""),
                      choices[0].get("finish_reason") or "", calls)

    def stream_events(self, lines):
        text, usage, model, stop, calls = [], Usage(), "", "", {}
        for _, d in sse(lines):
            model = d.get("model", model)
            if d.get("usage"):
                usage = self._usage(d["usage"])
            for ch in d.get("choices") or []:
                delta = ch.get("delta") or {}
                if delta.get("content"):
                    text.append(delta["content"])
                    yield "text", delta["content"]
                for tc in delta.get("tool_calls") or []:
                    slot = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "arguments": ""})
                    slot["id"] = tc.get("id") or slot["id"]
                    fn = tc.get("function") or {}
                    slot["name"] = fn.get("name") or slot["name"]
                    slot["arguments"] += fn.get("arguments") or ""
                stop = ch.get("finish_reason") or stop
        out = [{"id": c["id"], "name": c["name"], "arguments": args_json(c["arguments"])} for _, c in sorted(calls.items())]
        said = "".join(text)
        if not out and (tc := text_tool_call(said)):
            out, said = [tc], ""
        yield "done", Result(said, usage, model, stop, out)


class LMStudio(OpenAICompatible):
    name = "lmstudio"
    default_base = "http://localhost:1234/v1"


class _Hosted(OpenAICompatible):
    """A hosted service with an OpenAI-compatible Chat Completions API: its address and key name are
    built in, so `provider` alone is enough. Model names change often, so you pick the model."""
    needs_key = True
    stream_usage = True
    capabilities = {"streaming": True, "tools": True, "prompt_cache": False, "usage": True, "web_search": False}


# Base URLs from each service's own API docs (checked 2026-12-24). Override any of them with
# BUBS_<NAME>_BASE_URL or the base_url setting.
class Mistral(_Hosted):
    name = "mistral"
    default_base = "https://api.mistral.ai/v1"


class DeepSeek(_Hosted):
    name = "deepseek"
    default_base = "https://api.deepseek.com/v1"


class XAI(_Hosted):
    name = "xai"
    default_base = "https://api.x.ai/v1"


class Groq(_Hosted):
    name = "groq"
    default_base = "https://api.groq.com/openai/v1"


class OpenRouter(_Hosted):
    name = "openrouter"
    default_base = "https://openrouter.ai/api/v1"
    key_check = "/key"              # free; the model list answers any key
    # Many models from many makers: whether tools work depends on the model you pick.
    capabilities = dict(_Hosted.capabilities, tools="depends on the model")


class Together(_Hosted):
    name = "together"
    default_base = "https://api.together.xyz/v1"
    # Many models from many makers: whether tools work depends on the model you pick.
    capabilities = dict(_Hosted.capabilities, tools="depends on the model")


class Qwen(_Hosted):
    """Alibaba Cloud Model Studio (Qwen models), international region (Singapore). Checked 2026-12-30: the
    docs now recommend an address per workspace, https://<WorkspaceId>.<region>.maas.aliyuncs.com/compatible-mode/v1,
    and say the older shared address still works. A key only works in its own region: for the US, China or
    your workspace's address, set base_url or BUBS_QWEN_BASE_URL."""
    name = "qwen"
    default_base = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"


# Added 31 Dec 2026 (app 2.0.0b55). Addresses from each service's own OpenAI-compatibility docs, checked that day.
class Fireworks(_Hosted):
    name = "fireworks"
    default_base = "https://api.fireworks.ai/inference/v1"
    # Many models from many makers: whether tools work depends on the model you pick.
    capabilities = dict(_Hosted.capabilities, tools="depends on the model")


class Cerebras(_Hosted):
    name = "cerebras"
    default_base = "https://api.cerebras.ai/v1"


class Moonshot(_Hosted):
    name = "moonshot"
    default_base = "https://api.moonshot.ai/v1"


class ZAI(_Hosted):
    name = "zai"
    default_base = "https://api.z.ai/api/paas/v4"


class Nvidia(_Hosted):
    name = "nvidia"
    default_base = "https://integrate.api.nvidia.com/v1"
    public_models = True            # the model list answers any key, and no free key check is documented
    # Many models from many makers: whether tools work depends on the model you pick.
    capabilities = dict(_Hosted.capabilities, tools="depends on the model")


class HuggingFace(_Hosted):
    name = "huggingface"
    default_base = "https://router.huggingface.co/v1"
    key_check = "https://huggingface.co/api/whoami-v2"     # free; the model list answers any key
    # Many models from many makers: whether tools work depends on the model you pick.
    capabilities = dict(_Hosted.capabilities, tools="depends on the model")


class DeepInfra(_Hosted):
    name = "deepinfra"
    default_base = "https://api.deepinfra.com/v1/openai"
    # Many models from many makers: whether tools work depends on the model you pick.
    capabilities = dict(_Hosted.capabilities, tools="depends on the model")


HOSTED = (Mistral, DeepSeek, XAI, Groq, Qwen, OpenRouter, Together, Fireworks, Cerebras, Moonshot, ZAI, Nvidia, HuggingFace, DeepInfra)
