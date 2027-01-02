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
    "runtime": None,              # for Skill Mode: chatgpt | claude-ai | claude-code | codex | gemini-cli | gemini-app | other
    "provider": "mock",
    "model": None,
    "base_url": None,
    "tool_mode": "restricted",
    "workspace": None,
    "budget_tokens": 12000,
    "max_tokens": 8192,           # output tokens one reply may use at first
    "max_tokens_ceiling": 16384,  # a reply cut off at the limit is asked again with twice the room, up to this
    "num_ctx": None,              # Ollama only: your explicit context window; empty = read it from the model
    "web_search": False,          # let the provider search the web itself (Gemini, OpenAI, Anthropic); costs money
    "voice": "local",             # voice input: "local" (speech model on this computer, free) or "provider" (your AI key)
    "voice_provider": "openai",   # with voice "provider": openai or gemini
    "run_check": False,           # let Bubs run the code it builds: its roles run install, tests and start, and open its pages
    "run_check_ask": "run",       # (b54: was "never") with run_check on, ask before running: "never", "run" (once per run) or "each" (every command)
    "parallel": 4,
    "synthesize": True,           # the Captain writes one final answer from the team's outputs
    "revise": True,               # a critic's FIX sends each flagged task back once, then one more review
    "streaming": True,            # stream model output where the provider can (live text in the web app)
    "captain_plans_teams": True,  # with a team preset, the Captain picks and briefs its roles (one model call)
    "mcp_servers": {},            # MCP servers whose tools Bubs may use; set here only, never through the web API
    "scheduler": {},              # workload balancing (scheduler.py): workers, weights, limits; {} = the defaults
    "split_ai": None,             # "one AI for everything" (false) or "different AIs for different jobs" (true); None = on if team_ai or role_ai has any
    "team_ai": {},                # an AI of its own for a kind of task {"engineering": {"provider", "model"}, ...}; {} = the main AI for all
    "role_ai": {},                # an AI of its own for one helper {"security-engineer": {"provider", "model"}}; wins over team_ai
    "race": False,                # two AIs race (2.0.0b64): offer "Race two AIs" per request; each race costs about twice as much
    "race_ai": {},                # racer B's AI {"provider", "model"}; {} = the main AI again (a second try)
    "model_tiers": {},            # model per role size {"small": .., "medium": .., "large": ..}, or "auto"; {} = one model
    "run_token_limit": 0,         # most tokens one run (or one retry) may use; 0 = no limit
    "run_cost_limit": 0,          # most US dollars one run (or one retry) may spend at your prices; 0 = no limit
    "prices": {},                 # your own prices per model {"model": {"input": $, "output": $}} per million tokens
    "task_timeout": 180,
    "fallbacks": [],              # backup models, tried in order when the main one fails: [{"provider", "model"}], at most 3
    "fallback_on": ["rate_limit", "server", "timeout", "network", "refusal"],   # which failures move on
    "update_check": True,         # look for a newer Bubs app at most once a day (one small request to GitHub)
    "host": "127.0.0.1",
    "port": 8765,
}


RUN_ASK = ("never", "run", "each")   # how often running the build asks first (run_check_ask)

def path():
    return os.path.join(home(), "config.json")


def load():
    cfg = dict(DEFAULTS)
    if os.path.exists(path()):
        with open(path(), encoding="utf-8") as f:
            cfg.update(json.load(f))
    found = scrub_keys(cfg)
    if found:
        # Never used as a model name (it would be sent to the provider and could come back in an error). The
        # next save writes the settings without it. Only the setting's name is said, never the value.
        cfg["_keys_in_settings"] = found
    cfg["workspace"] = cfg["workspace"] or os.path.join(home(), "workspace")
    return cfg


KEY_IN_SETTINGS = ("{k} has what looks like an API key in it. Keys aren't kept in settings: in Bubs Desktop "
                   "paste it under Key for (Settings, AI); otherwise set it as an environment variable")

# Settings that hold model names, where a key with no prefix (Mistral, older Together) is caught too.
_MODEL_SETTINGS = ("model", "model_tiers", "team_ai", "role_ai", "race_ai", "fallbacks", "prices")


def _names(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for k, x in v.items():
            yield str(k)
            yield from _names(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _names(x)


def _has_key(k, v):
    """True if a setting's value carries something that looks like an API key."""
    if not isinstance(v, (str, dict, list)):
        return False
    if security.has_secret(v if isinstance(v, str) else json.dumps(v)):
        return True
    return k in _MODEL_SETTINGS and any(security.looks_like_key(n) for n in _names(v))


def _key_free(v):
    """v with every model name that is really a key taken out (dropped for a list or map entry)."""
    if isinstance(v, str):
        return None if security.looks_like_key(v) else v
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            if security.looks_like_key(str(k)):
                continue
            if k == "model" and isinstance(x, str) and security.looks_like_key(x):
                continue                  # {"provider": .., "model": key}: keep the provider, its default model
            if isinstance(x, str) and security.looks_like_key(x):
                continue                  # model_tiers {"small": key}
            out[k] = _key_free(x) if isinstance(x, (dict, list)) else x
        return out
    if isinstance(v, list):
        return [_key_free(x) for x in v if not (isinstance(x, str) and security.looks_like_key(x))]
    return v


def scrub_keys(cfg):
    """Take keys out of settings that hold model names, in place. Returns the names of the settings changed."""
    found = []
    for k in _MODEL_SETTINGS:
        if k in cfg and _has_key(k, cfg[k]):
            cfg[k] = _key_free(cfg[k])
            found.append(k)
    return found


def save(cfg):
    clean = {k: v for k, v in cfg.items() if k in DEFAULTS}
    for k, v in clean.items():
        if _has_key(k, v):
            raise BubsError(KEY_IN_SETTINGS.format(k=k))
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=".config.", suffix=".part", dir=os.path.dirname(path()))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(clean, f, indent=2)
        os.replace(tmp, path())
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    try:
        os.chmod(path(), 0o600)
    except OSError:
        pass
    return path()


SIZES = ("small", "medium", "large")

# Kinds of task that may each have an AI of their own (team_ai). Each is a group of role cards (their
# **Team:**), plus "checking" for the critic. The Captain (planning and the final answer) and custom roles
# always use the main AI, which is the default for every kind left out.
TEAM_GROUPS = ("checking", "engineering", "product", "strategy", "growth", "operations", "core")


ROLE_AI_MAX = 60


def split_on(cfg):
    """Do team_ai and role_ai apply? split_ai says so; left unset, they apply when either has an entry (so a
    setup saved before 2.0.0b47 keeps working). Off keeps them saved: turning it on again brings them back."""
    v = cfg.get("split_ai")
    if v is None:
        return bool(cfg.get("team_ai") or cfg.get("role_ai"))
    return v is True


def _ai_entry(e, providers):
    """{"provider", "model"?} cleaned, None for "the main AI", or False when it's malformed."""
    if e in (None, "", {}):
        return None
    if (not isinstance(e, dict) or not set(e) <= {"provider", "model"}
            or not isinstance(e.get("provider"), str) or e["provider"] not in providers.REGISTRY
            or not (e.get("model") is None or (isinstance(e["model"], str) and len(e["model"]) <= 200))):
        return False
    return {"provider": e["provider"], **({"model": e["model"].strip()} if (e.get("model") or "").strip() else {})}


def group_of(role):
    """The kind of task a role card belongs to, for team_ai: its team, or "checking" for the critic."""
    if role.get("id") == "critic":
        return "checking"
    t = role.get("team") or ""
    return t if t in TEAM_GROUPS else ""


def tiers_for(cfg, provider):
    """The model per role size this config asks for: "auto" takes the provider's suggestions (none for most
    providers), a dict is used as written. A size with no model uses the main model."""
    v = cfg.get("model_tiers") or {}
    if v == "auto":
        v = dict(getattr(provider, "tier_models", {}) or {})
    return {k: m for k, m in v.items() if k in SIZES and m} if isinstance(v, dict) else {}


_INT_RANGES = {"budget_tokens": (500, 2_000_000), "max_tokens": (16, 200_000),
               "max_tokens_ceiling": (256, 200_000), "parallel": (1, 32),
               "task_timeout": (5, 7200), "port": (1024, 65535)}


def validate(changes):
    """Check a whole settings change before anything is applied. Returns the cleaned values or raises
    BubsError naming every problem."""
    from . import providers
    from .tools import MODES
    if not isinstance(changes, dict):
        raise BubsError("settings must be an object")
    errors, out = [], {}
    for k, v in changes.items():
        if k in DEFAULTS and _has_key(k, v):
            # Said plainly, and the key is never repeated: in Bubs Desktop a key pasted into a model box lands here
            # (31 Dec, a Groq key in a model box was saved because nothing knew its shape).
            errors.append(KEY_IN_SETTINGS.format(k=k))
        elif k not in DEFAULTS:
            errors.append(f"unknown setting {k}")
        elif k in _INT_RANGES:
            lo, hi = _INT_RANGES[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or int(v) != v or not lo <= v <= hi:
                errors.append(f"{k} must be a whole number from {lo} to {hi}")
            else:
                out[k] = int(v)
        elif k in ("synthesize", "revise", "streaming", "captain_plans_teams"):
            if not isinstance(v, bool):
                errors.append(f"{k} must be true or false")
            else:
                out[k] = v
        elif k == "mcp_servers":
            errors.append("mcp_servers can only be changed in config.json (so a web page can't add a program to run)")
        elif k == "run_token_limit":
            if isinstance(v, bool) or not isinstance(v, int) or not (v == 0 or 1000 <= v <= 50_000_000):
                errors.append("run_token_limit must be 0 (no limit) or a whole number from 1000 to 50000000")
            else:
                out[k] = v
        elif k == "run_cost_limit":
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (v == 0 or 0.01 <= v <= 100_000):
                errors.append("run_cost_limit must be 0 (no limit) or dollars from 0.01 to 100000")
            else:
                out[k] = round(float(v), 4)
        elif k == "prices":
            from . import prices as pricing
            clean, problems = pricing.validate(v)
            errors.extend(problems)
            if not problems:
                out[k] = clean
        elif k == "model_tiers":
            if v in (None, "", {}):
                out[k] = {}
            elif v == "auto":
                out[k] = "auto"
            elif (not isinstance(v, dict) or not set(v) <= set(SIZES)
                  or not all(x is None or (isinstance(x, str) and len(x) <= 200) for x in v.values())):
                errors.append('model_tiers must be "auto", empty, or an object with small, medium and/or large '
                              "set to model names")
            else:
                out[k] = {s: x.strip() for s, x in v.items() if x and x.strip()}
        elif k == "race":
            if not isinstance(v, bool):
                errors.append("race must be true or false")
            else:
                out[k] = v
        elif k == "race_ai":
            c = _ai_entry(v, providers)
            if c is False:
                errors.append(f"race_ai must be {{\"provider\": one of {', '.join(providers.REGISTRY)}, "
                              "\"model\": a model name or empty}, or empty for the main AI")
            else:
                out[k] = c or {}
        elif k == "split_ai":
            if v is not None and not isinstance(v, bool):
                errors.append("split_ai must be true (different AIs for different jobs), false (one AI) or empty")
            else:
                out[k] = v
        elif k == "team_ai":
            if v in (None, "", {}):
                out[k] = {}
            elif not isinstance(v, dict) or not set(v) <= set(TEAM_GROUPS):
                errors.append(f"team_ai must be an object whose keys are kinds of task: {', '.join(TEAM_GROUPS)}")
            else:
                clean = {}
                for g, e in v.items():
                    c = _ai_entry(e, providers)
                    if c is False:
                        errors.append(f"team_ai.{g} must be {{\"provider\": one of {', '.join(providers.REGISTRY)}, "
                                      "\"model\": a model name or empty}")
                    elif c:
                        clean[g] = c
                out[k] = clean
        elif k == "role_ai":
            import re
            if v in (None, "", {}):
                out[k] = {}
            elif not isinstance(v, dict) or len(v) > ROLE_AI_MAX:
                errors.append(f"role_ai must be an object of role ids ({ROLE_AI_MAX} at most)")
            else:
                clean = {}
                for rid, e in v.items():
                    if not isinstance(rid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", rid):
                        errors.append(f"role_ai: {str(rid)[:40]!r} isn't a role id")
                        continue
                    if rid == "captain":
                        errors.append("role_ai: the Captain always uses the main AI (pick it at the top)")
                        continue
                    c = _ai_entry(e, providers)
                    if c is False:
                        errors.append(f"role_ai.{rid} must be {{\"provider\": one of {', '.join(providers.REGISTRY)}, "
                                      "\"model\": a model name or empty}")
                    elif c:
                        clean[rid] = c
                out[k] = clean
        elif k == "scheduler":
            from . import scheduler
            if v in (None, "", {}):
                out[k] = {}
            else:
                problems = scheduler.validate(v)
                errors.extend(problems)
                if not problems:
                    out[k] = v
        elif k == "num_ctx":
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 512 <= v <= 2_000_000):
                errors.append("num_ctx must be a whole number from 512 to 2000000, or empty")
            else:
                out[k] = v or None
        elif k in ("fallbacks", "fallback_on"):
            from .providers import fallback
            entries = v if k == "fallbacks" else changes.get("fallbacks", [])
            on = v if k == "fallback_on" else changes.get("fallback_on")
            problem = fallback.validate(entries if entries is not None else [], on, providers.REGISTRY)
            if problem:
                errors.append(problem)
            elif k == "fallbacks":
                out[k] = [{x: e[x].strip() if isinstance(e.get(x), str) else e.get(x) for x in e if e.get(x)}
                          for e in (v or [])]
            else:
                out[k] = list(v) if v else list(fallback.KINDS)
        elif k == "update_check":
            if not isinstance(v, bool):
                errors.append("update_check must be true or false")
            else:
                out[k] = v
        elif k == "provider":
            if v not in providers.REGISTRY:
                errors.append(f"provider must be one of {', '.join(providers.REGISTRY)}")
            else:
                out[k] = v
        elif k == "tool_mode":
            if v not in MODES:
                errors.append(f"tool_mode must be one of {', '.join(MODES)}")
            else:
                out[k] = v
        elif k == "web_search":
            if not isinstance(v, bool):
                errors.append("web_search must be true or false")
            else:
                out[k] = v
        elif k == "voice":
            if v not in ("local", "provider"):
                errors.append('voice must be "local" or "provider"')
            else:
                out[k] = v
        elif k == "voice_provider":
            if v not in ("openai", "gemini"):
                errors.append('voice_provider must be "openai" or "gemini"')
            else:
                out[k] = v
        elif k == "run_check":
            if not isinstance(v, bool):
                errors.append("run_check must be true or false")
            else:
                out[k] = v
        elif k == "run_check_ask":
            if v not in RUN_ASK:
                errors.append("run_check_ask must be one of: " + ", ".join(RUN_ASK))
            else:
                out[k] = v
        elif k == "host":
            if v not in ("127.0.0.1", "localhost"):
                errors.append("host must be 127.0.0.1 or localhost")
            else:
                out[k] = v
        elif k == "base_url":
            if v is not None and (not isinstance(v, str) or not v.startswith(("http://", "https://")) or len(v) > 300):
                errors.append("base_url must be an http(s) address or empty")
            else:
                out[k] = v or None
        elif k == "workspace":
            if not isinstance(v, str) or not v.strip():
                errors.append("workspace must be a folder path")
            else:
                out[k] = v
        else:   # model, mode, runtime: short text or empty
            if v is not None and (not isinstance(v, str) or len(v) > 200):
                errors.append(f"{k} must be short text or empty")
            else:
                out[k] = v or None
    if errors:
        raise BubsError("; ".join(errors))
    return out
