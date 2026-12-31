"""Knock on every hosted AI provider's door with an obviously fake key. Costs nothing: a fake key is refused
before any model runs. Shows, per provider and per kind of call (model list, reply, streamed reply), whether
Bubs reached the service and read its answer as "the key was refused" (the right outcome), or met a firewall,
a wrong address or something else. Never reads your real keys: it builds its own environment.

    python3 -I tools/probe_providers.py [provider ...]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bubs_core import keys  # noqa: E402
from bubs_core.providers import REGISTRY, ProviderError, Request, make  # noqa: E402

FAKE = "bubs-probe-fake-key-not-real"
LOCAL = ("mock", "ollama", "lmstudio", "openai-compatible")
MODEL = {"openai": "gpt-6.2-sol", "anthropic": "claude-haiku-5-5", "gemini": "gemini-3.8-flash",
         "mistral": "mistral-small-latest", "deepseek": "deepseek-chat", "xai": "grok-4", "groq": "openai/gpt-oss-20b",
         "qwen": "qwen-plus", "openrouter": "openai/gpt-oss-20b", "together": "openai/gpt-oss-20b",
         "fireworks": "accounts/fireworks/models/gpt-oss-20b", "cerebras": "gpt-oss-120b", "moonshot": "kimi-k2.7",
         "zai": "glm-5.1", "nvidia": "openai/gpt-oss-20b", "huggingface": "openai/gpt-oss-20b", "deepinfra": "openai/gpt-oss-20b"}


MODEL_FIXED = ("openrouter",)


def short(e):
    return " ".join(str(e).replace(FAKE, "[FAKE]").split())[:170]


def probe(name):
    env = {v: FAKE for v in keys.ENV_NAMES.values() if v}
    p = make(name, model=MODEL.get(name, "m"), env=env)
    p.retries = 0
    rows = []
    h = p.health()
    rows.append(("models", ("public" if h.get("key_checked") is False else "ok?!") if h.get("ok") else h.get("kind", "?"),
                 short(h.get("detail"))))
    if h.get("ok") and h.get("models") and name not in MODEL_FIXED:
        p.model = h["models"][0]          # a public list: try a model the service still serves
    req = Request(messages=[{"role": "user", "content": "Say OK."}], max_tokens=5, timeout=20)
    for what, fn in (("reply", lambda: p.generate(req)), ("stream", lambda: list(p.stream(req)))):
        try:
            fn()
            rows.append((what, "ok?!", "a fake key was accepted"))
        except ProviderError as e:
            rows.append((what, e.kind, short(e)))
        except Exception as e:  # a bug in Bubs, not the service
            rows.append((what, "BUG", short(f"{type(e).__name__}: {e}")))
    return rows


def main(names):
    names = names or [n for n in REGISTRY if n not in LOCAL]
    bad = 0
    for n in names:
        for what, kind, detail in probe(n):
            good = kind == "auth" or kind == "public"
            bad += not good
            print(f"{'PASS' if good else 'LOOK'}  {n:11} {what:7} {kind:11} {detail}")
    print(f"\n{bad} call(s) did not end in 'key refused'." if bad else "\nEvery call reached its service and read the refusal.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
