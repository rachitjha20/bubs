"""API keys: read from the environment or the OS keyring at call time. Never written by Bubs.

Bubs has no plaintext key file on purpose. ``keyring`` is used only if that package is installed.
"""
import os

ENV_NAMES = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openai-compatible": "BUBS_COMPAT_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "xai": "XAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "qwen": "DASHSCOPE_API_KEY",    # Alibaba Cloud Model Studio's own name for it
    "openrouter": "OPENROUTER_API_KEY",
    "together": "TOGETHER_API_KEY",
    "fireworks": "FIREWORKS_API_KEY",
    "cerebras": "CEREBRAS_API_KEY",
    "moonshot": "MOONSHOT_API_KEY",
    "zai": "ZAI_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "huggingface": "HF_TOKEN",
    "deepinfra": "DEEPINFRA_API_KEY",
    "ollama": None,
    "lmstudio": None,
}
SERVICE = "bubs"


def _keyring():
    try:
        import keyring  # optional
        return keyring
    except Exception:
        return None


def get(provider, env=None):
    env = os.environ if env is None else env
    name = ENV_NAMES.get(provider)
    if name and env.get(name):
        return env[name]
    if provider == "gemini" and env.get("GOOGLE_API_KEY"):
        return env["GOOGLE_API_KEY"]
    kr = _keyring()
    if kr is not None:
        try:
            return kr.get_password(SERVICE, provider)
        except Exception:
            return None
    return None


def store(provider, key):
    """Save a key in the OS keyring. Refuses (returns False) when no keyring is available."""
    kr = _keyring()
    if kr is None:
        return False
    kr.set_password(SERVICE, provider, key)
    return True


def where(provider, env=None):
    """Where a key would come from, for the UI. Never returns the key."""
    env = os.environ if env is None else env
    name = ENV_NAMES.get(provider)
    if name is None:
        return "not needed (local)"
    if env.get(name) or (provider == "gemini" and env.get("GOOGLE_API_KEY")):
        return f"environment variable {name}"
    if _keyring() is not None and get(provider, env={}):
        return "OS keyring"
    return "missing"


def keyring_available():
    return _keyring() is not None
