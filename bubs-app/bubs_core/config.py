"""config.json in BUBS_HOME. Holds choices only; refuses anything that looks like a secret.

Memory consent switches (memory on/off, learning, personal details, retention) are NOT here: their one
source of truth is the settings table in bubs.db, so the UI, the CLI and a restart all see the same value.
"""
LEGACY_MEMORY_KEYS = ("memory_enabled", "auto_extract")
import json
import os

from . import BubsError, security
from .db import home

DEFAULTS = {
    "mode": None,                 # skill | app | both
    "runtime": None,              # for Skill Mode: chatgpt | claude-ai | claude-code | codex | gemini-cli | other
    "provider": "mock",
    "model": None,
    "base_url": None,
    "tool_mode": "restricted",
    "workspace": None,
    "budget_tokens": 12000,
    "max_tokens": 2048,
    "parallel": 4,
    "task_timeout": 180,
    "host": "127.0.0.1",
    "port": 8765,
}


def path():
    return os.path.join(home(), "config.json")


def load():
    cfg = dict(DEFAULTS)
    if os.path.exists(path()):
        with open(path(), encoding="utf-8") as f:
            cfg.update(json.load(f))
    cfg["workspace"] = cfg["workspace"] or os.path.join(home(), "workspace")
    return cfg


def save(cfg):
    clean = {k: v for k, v in cfg.items() if k in DEFAULTS}
    for k, v in clean.items():
        if isinstance(v, str) and security.has_secret(v):
            raise BubsError(f"refused to save {k}: it looks like a secret. Keys go in environment variables or the OS keyring")
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
    os.replace(tmp, path())
    try:
        os.chmod(path(), 0o600)
    except OSError:
        pass
    return path()
