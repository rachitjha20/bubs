"""Normalised provider interface. Every adapter maps its wire format to these shapes.

Messages: [{"role": "user"|"assistant"|"tool", "content": str, "tool_calls"?: [...], "tool_call_id"?: str, "name"?: str}]
Tools:    [{"name": str, "description": str, "parameters": <JSON schema>}]
"""
import json
import re
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from .. import BubsError, __version__
from ..context import estimate_tokens

USER_AGENT = f"bubs-app/{__version__}"


class ProviderError(BubsError):
    """kind: auth | rate_limit | server | timeout | network | bad_request | refusal | config"""

    def __init__(self, message, kind="server", status=None, retry_after=None):
        super().__init__(message)
        self.kind, self.status, self.retry_after = kind, status, retry_after
        # Tokens a call spent before it failed (a stream that broke part way, a reply that couldn't be read).
        # Set by Provider.stream/generate, so the usage ledger and the spending limits count failed calls too.
        self.usage = None
        self.provider, self.model = "", ""

    @property
    def retryable(self):
        return self.kind in ("rate_limit", "server", "timeout", "network")


@dataclass
class Usage:
    kind: str = "unknown"            # actual | estimated | unknown
    input_tokens: int = None
    output_tokens: int = None
    cache_read_tokens: int = None    # only from provider fields, never inferred
    cache_write_tokens: int = None

    def as_dict(self):
        return dict(self.__dict__)


# How each API says a reply stopped because it hit the output limit (max_tokens): Anthropic max_tokens (and
# model_context_window_exceeded), OpenAI Chat Completions and Ollama "length", OpenAI Responses
# incomplete_details.reason max_output_tokens, Gemini MAX_TOKENS.
CUT_OFF = frozenset({"max_tokens", "model_context_window_exceeded", "length", "max_output_tokens", "MAX_TOKENS"})


@dataclass
class Result:
    text: str
    usage: Usage
    model: str = ""
    stop_reason: str = ""
    tool_calls: list = field(default_factory=list)   # [{"id", "name", "arguments": dict}]
    latency_ms: int = 0
    provider: str = ""
    # Opaque data the provider needs back on the next step of a tool loop (Gemini thought signatures,
    # OpenAI reasoning items). Keyed by provider; kept in memory only, never logged or written to the DB.
    provider_data: dict = field(default_factory=dict)

    @property
    def cut_off(self):
        """True when the reply stopped at the output limit: its text is unfinished and any tool call in it
        may be half written, so it must never run."""
        return self.stop_reason in CUT_OFF


@dataclass
class Request:
    messages: list
    system: str = ""
    cache_prefix: str = ""           # stable part of the system prompt, sent where the provider can cache it
    # How many characters at the start of cache_prefix every call of a run shares (the security policy), so
    # an adapter with explicit cache points (Anthropic) can cache that part on its own: then every role
    # reads it instead of each writing its own copy. 0 = no shared part known.
    cache_shared: int = 0
    cache_rest: bool = True          # also cache the rest of the prefix (worth it only if it is sent again)
    model: str = ""
    max_tokens: int = 2048
    tools: list = field(default_factory=list)
    timeout: float = 120
    context_window: int = 0          # total tokens (input + output) the provider should allocate; 0 = adapter decides
    web_search: bool = False         # ask for the provider's own web search (only adapters that offer it use this)
    # Also cache the conversation so far (a tool loop sends it again on every step). Adapters with explicit
    # cache points (Anthropic) mark the newest message; the others cache by themselves or not at all.
    cache_history: bool = False
    # A JSON Schema the reply must follow (2.0.0b37: the Captain's plan), sent as the provider's structured
    # output setting where it has one. Adapters without one ignore it; the prompt still asks for the JSON.
    json_schema: dict = None

    def full_system(self):
        return "\n\n".join(p for p in (self.cache_prefix, self.system) if p)


class Provider:
    name = "base"
    needs_key = True
    default_base = ""
    # What the provider's API offers. The host runtime may still lack these (see capabilities.py).
    capabilities = {"streaming": True, "tools": True, "prompt_cache": False, "usage": True, "web_search": False}

    def __init__(self, key=None, base_url=None, model=None, retries=2, opener=None):
        self.key = key
        self.base = (base_url or self.default_base).rstrip("/")
        self.model = model
        self.retries = retries
        self._open = opener or urllib.request.urlopen

    def __repr__(self):  # never show the key
        return f"<{type(self).__name__} base={self.base} model={self.model} key={'set' if self.key else 'none'}>"

    # ---- to implement
    def headers(self):
        return {}

    def build(self, req, stream=False):
        raise NotImplementedError

    def parse(self, data):
        raise NotImplementedError

    def stream_events(self, lines):
        """Yield ("text", str) and finally ("done", Result) from response lines."""
        raise NotImplementedError

    def models_path(self):
        return "/models"

    def context_limit(self):
        """The model's context window in tokens, if this adapter can find it out. None means unknown."""
        return None

    def plan_window(self, budget, max_tokens):
        """How a task's tokens fit this provider's context window. Returns a dict with the effective input
        budget, output tokens, the window to request (0 = leave it to the provider), the model's limit
        (None = unknown) and a list of notes. The base class leaves everything as configured."""
        return {"budget": budget, "max_tokens": max_tokens, "window": 0, "limit": None,
                "source": "not checked for this provider", "notes": []}

    def parse_models(self, data):
        return sorted(m.get("id", "") for m in data.get("data", []))

    # ---- shared
    def _check(self, req):
        if self.needs_key and not self.key:
            raise ProviderError(f"{self.name}: no API key. {key_hint(self.name)}", "config")
        req.model = req.model or self.model
        if not req.model:
            raise ProviderError(f"{self.name}: no model chosen. Set one with the `model` setting (setup, or the "
                                f"web app's Settings); `python3 -m bubs_core doctor` lists the models your key can use.",
                                "config")

    def _http(self, method, url, body=None, timeout=60, stream=False, extra_headers=None):
        data = json.dumps(body).encode() if body is not None else None
        # A named client: Groq's front door (Cloudflare) answers Python's default User-Agent with 403 "error code:
        # 1010" (found 31 Dec in a live test), which looked like a refused key.
        h = {"content-type": "application/json", "user-agent": USER_AGENT, **self.headers(), **(extra_headers or {})}
        r = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            resp = self._open(r, timeout=timeout)
        except urllib.error.HTTPError as e:
            raise _http_error(self.name, e) from None
        except (socket.timeout, TimeoutError):
            raise ProviderError(f"{self.name}: timed out after {timeout}s", "timeout") from None
        except urllib.error.URLError as e:
            kind = "timeout" if isinstance(e.reason, (socket.timeout, TimeoutError)) else "network"
            raise ProviderError(f"{self.name}: can't reach {self.base} ({e.reason})", kind) from None
        if stream:
            return resp
        with resp:
            raw = resp.read()
        try:
            return json.loads(raw or b"{}")
        except json.JSONDecodeError:
            raise ProviderError(f"{self.name}: response is not JSON", "server") from None

    def _retry(self, fn):
        last = None
        for attempt in range(self.retries + 1):
            try:
                return fn()
            except ProviderError as e:
                last = e
                if not e.retryable or attempt == self.retries:
                    raise
                time.sleep(min(e.retry_after or (0.5 * 2 ** attempt), 20))
        raise last

    def generate(self, req):
        self._check(req)
        url, body = self.build(req)
        t0 = time.monotonic()
        data = self._retry(lambda: self._http("POST", url, body, req.timeout))
        try:
            res = self.parse(data)
        except ProviderError as e:      # the service answered (and billed) but the reply can't be used
            raise _spent(e, self, req, data_usage=data) from None
        res.latency_ms = int((time.monotonic() - t0) * 1000)
        res.provider, res.model = self.name, res.model or req.model
        return _fill_estimate(self.text_calls(res, req), req)

    def stream(self, req):
        """Yield text chunks; the last item yielded is the final Result."""
        self._check(req)
        url, body = self.build(req, stream=True)
        t0 = time.monotonic()
        resp = self._retry(lambda: self._http("POST", url, body, req.timeout, stream=True))
        final, seen = None, []
        try:
            with resp:
                lines = (ln.decode("utf-8", "replace").rstrip("\r\n") for ln in resp)
                for kind, value in self.stream_events(lines):
                    if kind == "text":
                        seen.append(value)
                        yield value
                    elif kind == "done":
                        final = value
            if final is None:
                raise ProviderError(f"{self.name}: stream ended without a final event", "server")
        except ProviderError as e:      # the stream had started, so the call cost tokens: say roughly how many
            raise _spent(e, self, req, text="".join(seen)) from None
        final.latency_ms = int((time.monotonic() - t0) * 1000)
        final.provider, final.model = self.name, final.model or req.model
        yield _fill_estimate(self.text_calls(final, req), req)

    reads_text_calls = False

    def text_calls(self, res, req):
        """A reply that is nothing but one tool call written out as text becomes that call, only for an adapter
        that reads them (OpenAI-compatible) and only for a tool this request offered. The call then goes the
        same way as any other: the orchestrator hands it to tools.Registry.call, which applies the mode, the
        approvals and the folder limits. A tool the request didn't offer (a read-only run's write_file, the run
        tools while running code is off) stays text, so the reply can't reach a tool the model wasn't given."""
        if not self.reads_text_calls or res.tool_calls or not req.tools:
            return res
        tc = text_tool_call(res.text)
        if tc and tc["name"] in {t.get("name") for t in req.tools}:
            res.tool_calls, res.text = [tc], ""
        return res

    # Some services list their models to anyone (31 Dec fake-key probe: OpenRouter, NVIDIA, Hugging Face), so a
    # listed model doesn't prove the key. key_check is a free address that needs the key (a path under base, or
    # a whole https address); with none, public_models says the key is only checked by the first real call.
    key_check = None
    public_models = False

    def health(self):
        """Cheap check that needs no tokens: list models. Returns {ok, detail, models}."""
        if self.needs_key and not self.key:
            return {"ok": False, "detail": "no API key", "models": []}
        try:
            data = self._http("GET", self.base + self.models_path(), timeout=10)
            models = self.parse_models(data)
            if self.needs_key and self.key_check:
                url = self.key_check if self.key_check.startswith("https://") else self.base + self.key_check
                self._http("GET", url, timeout=10)
            elif self.needs_key and self.public_models:
                return {"ok": True, "detail": f"{len(models)} models (this list is public, so the key is only "
                                              "checked by the first real request)", "models": models,
                        "key_checked": False}
            return {"ok": True, "detail": f"{len(models)} models", "models": models}
        except ProviderError as e:
            return {"ok": False, "detail": str(e), "models": [], "kind": e.kind}


def _spent(e, provider, req, text="", data_usage=None):
    """Attach to a failed call's error the tokens it most likely spent: the provider's own count when its
    reply had one (and this adapter can read it), else an estimate labelled as one. Never overwrites a
    count the adapter already set."""
    e.provider, e.model = e.provider or provider.name, e.model or req.model
    if e.usage is None:
        u = None
        reader = getattr(provider, "_usage", None)
        if isinstance(data_usage, dict) and callable(reader):
            raw = data_usage.get("usage") or data_usage.get("usageMetadata") or data_usage
            try:
                u = reader(raw)
            except Exception:
                u = None
        if u is None or u.kind != "actual":
            prompt = req.full_system() + "".join(m.get("content") or "" for m in req.messages)
            u = Usage("estimated", estimate_tokens(prompt), estimate_tokens(text))
        e.usage = u
    return e


def _fill_estimate(res, req):
    """If the provider gave no usage, record an ESTIMATE and label it so."""
    if res.usage.kind == "actual":
        return res
    prompt = req.full_system() + "".join(m.get("content") or "" for m in req.messages)
    pics = sum(m.get("image_tokens") or 0 for m in req.messages)
    res.usage = Usage("estimated", estimate_tokens(prompt) + pics, estimate_tokens(res.text))
    return res


def _http_error(name, e):
    try:
        body = e.read().decode("utf-8", "replace")[:300]
    except Exception:
        body = ""
    status = e.code
    retry_after = None
    try:
        retry_after = float(e.headers.get("retry-after")) if e.headers and e.headers.get("retry-after") else None
    except ValueError:
        pass
    kind = ("auth" if status in (401, 403) else "rate_limit" if status == 429 else
            "server" if status >= 500 or status == 529 else "bad_request")
    # A firewall in front of the service (Cloudflare's "error code: 1010" and friends) blocks the client, not
    # the key: saying "refused the key" there sends people to replace a key that works.
    blocked = status == 403 and re.search(r"error code:\s*10\d\d|cloudflare|access denied", body, re.I)
    if blocked:
        kind = "network"
    # Gemini answers a wrong key with HTTP 400 "API key not valid", xAI with 400 "Incorrect API key provided"
    # (both seen live, xAI in the 31 Dec fake-key probe): that is a setup problem, so
    # it must stop a run like a 401 does, not fall back to an offline plan as a bad request would.
    if kind == "bad_request" and re.search(r"API key not valid|API_KEY_INVALID|invalid api key|Incorrect API key", body, re.I):
        kind = "auth"
    from ..security import redact
    hint = ""
    if blocked:
        hint = (" The service's firewall blocked the request before it looked at the key, so the key may be fine. "
                "Try again later; if it keeps happening, tell the Bubs team.")
    elif status == 410:
        # A retired model (NVIDIA answers 410 Gone "has reached its end of life"): every call fails the same.
        kind = "config"
        hint = " This model has been retired by the service. Pick another; `python3 -m bubs_core doctor` lists the models your key can use."
    elif kind == "auth":
        hint = f" The service refused the key. {key_hint(name, refused=True)}"
    elif kind == "bad_request" and (status == 404 or MODEL_MISSING.search(body)):
        # A wrong model name (or a wrong address) fails every call the same way, so it is a setup problem:
        # it stops the run at once instead of planning offline and failing each task.
        kind = "config"
        hint = (" The model name, or the service address, looks wrong. `python3 -m bubs_core doctor` "
                "lists the models your key can use.")
    return ProviderError(f"{name}: HTTP {status}.{hint} Service said: {redact(body)}", kind, status, retry_after)


# How the services word "no such model" (OpenAI/Groq model_not_found, Gemini "is not found",
# Anthropic not_found_error, Mistral "Invalid model").
MODEL_MISSING = re.compile(r"model_not_found|not_found_error|model\W.{0,120}?(does not exist|not found|is not "
                           r"supported|unknown)|(invalid|unknown) model|no such model", re.I | re.S)

# Where each service hands out keys (checked 2026-12-24; a docs page where the console path moves often).
KEY_PAGES = {
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://platform.claude.com/docs/en/get-api-key",
    "gemini": "https://aistudio.google.com/apikey",
    "mistral": "https://console.mistral.ai",
    "deepseek": "https://platform.deepseek.com",
    "xai": "https://console.x.ai",
    "groq": "https://console.groq.com/keys",
    "qwen": "https://www.alibabacloud.com/help/en/model-studio/get-api-key",
    "openrouter": "https://openrouter.ai/keys",
    "together": "https://docs.together.ai/docs/api-keys-authentication",
    "fireworks": "https://docs.fireworks.ai/getting-started/quickstart",
    "cerebras": "https://inference-docs.cerebras.ai/introduction",
    "moonshot": "https://platform.kimi.ai/docs/api/overview",
    "zai": "https://docs.z.ai/guides/develop/openai/python",
    "nvidia": "https://build.nvidia.com",
    "huggingface": "https://huggingface.co/settings/tokens",
    "deepinfra": "https://docs.deepinfra.com/chat/overview",
}


def key_hint(name, refused=False):
    """One line on where a key goes (and where to get one). Never includes a key."""
    from .. import keys
    var = keys.ENV_NAMES.get(name)
    if not var:
        return "This provider needs no key."
    page = KEY_PAGES.get(name)
    get = f" Get one at {page}." if page and not refused else (f" Make a new one at {page} if it was revoked." if page else "")
    return (f"Bubs reads the key from the environment variable {var} (never from its config).{get} "
            f"Set it in the same terminal before starting Bubs: export {var}=... on macOS or Linux, "
            f"$env:{var}=\"...\" in Windows PowerShell.")


def sse(lines):
    """Parse server-sent events into (event, data_dict) pairs."""
    event, data = None, []
    for line in lines:
        if line == "":
            if data:
                payload = "\n".join(data)
                if payload != "[DONE]":
                    try:
                        yield event, json.loads(payload)
                    except json.JSONDecodeError:
                        pass
            event, data = None, []
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if data and "\n".join(data) != "[DONE]":
        try:
            yield event, json.loads("\n".join(data))
        except json.JSONDecodeError:
            pass


_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$")


def text_tool_call(text):
    """A tool call that a model wrote out as its reply instead of making it, or None.

    Some open models served over OpenAI-compatible APIs (1 Jan 2027: openai/gpt-oss-20b on Groq, as the
    designer) answer with the call's JSON, {"name": "write_file", "arguments": {...}}, as plain text. The file
    was never written and the task still counted as done. Only a reply that is nothing but one such object
    (optionally in a ```json fence) counts."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", t).strip()
    if not (t.startswith("{") and t.endswith("}")):
        return None
    try:
        d = json.loads(t)
    except ValueError:
        return None
    if not isinstance(d, dict) or set(d) - {"name", "arguments", "parameters", "type", "id"}:
        return None
    name, args = d.get("name"), d.get("arguments", d.get("parameters"))
    if not isinstance(name, str) or not _NAME.match(name) or not isinstance(args, (dict, str)):
        return None
    args = args_json(args)
    if "_raw" in args:
        return None
    return {"id": str(d.get("id") or "text-call-1"), "name": name, "arguments": args}


def args_json(a):
    if isinstance(a, dict):
        return a
    try:
        return json.loads(a or "{}")
    except json.JSONDecodeError:
        return {"_raw": a}
