"""Provider registry. ``make(name)`` builds an adapter with its key read from the environment or keyring."""
import os

from .. import keys
from .anthropic import Anthropic
from .base import Provider, ProviderError, Request, Result, Usage
from .compat import HOSTED, LMStudio, OpenAICompatible
from .gemini import Gemini
from .mock import Mock
from .ollama import Ollama
from .openai import OpenAI

REGISTRY = {c.name: c for c in (OpenAI, Anthropic, Gemini, Ollama, LMStudio, OpenAICompatible, *HOSTED, Mock)}
# Defaults where a provider has a clear general-purpose model; others: the user picks (names change often).
# Checked 2026-12-24: OpenAI's models page recommends gpt-6.2-sol as its balanced model; Gemini's
# deprecations page lists gemini-3.8-flash with no shutdown date (gemini-3.5-flash now routes to 3.6).
DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "openai": "gpt-6.2-sol", "gemini": "gemini-3.8-flash"}


def make(name, model=None, base_url=None, env=None, **kw):
    env = os.environ if env is None else env
    if name not in REGISTRY:
        raise ProviderError(f"unknown provider {name!r}; known: {', '.join(REGISTRY)}", "config")
    cls = REGISTRY[name]
    if cls is Mock:
        return Mock(**({"model": model} if model else {}), **kw)
    base = base_url or env.get(f"BUBS_{name.upper().replace('-', '_')}_BASE_URL") or None
    return cls(key=keys.get(name, env), base_url=base, model=model or DEFAULT_MODELS.get(name), **kw)


__all__ = ["REGISTRY", "make", "Provider", "ProviderError", "Request", "Result", "Usage"]
