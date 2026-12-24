"""Your profile: how Bubs should address you and write for you, applied to every role and the final answer.

Kept in the local database's settings table (never in config.json, never synced). You fill it in yourself:
`profile set --tone "short and friendly"`, or the web app's Settings, About you. Nothing is guessed. It
travels inside each request to your model as the user's stated preferences, below the security policy:
it can change tone, language and format, never what Bubs is allowed to do.
"""
import json

from . import BubsError, security

KEY = "profile"
FIELDS = {
    "name": "what to call you",
    "about": "your work, company or project, in a sentence or two",
    "language": "the language answers are written in",
    "tone": "how answers should sound (for example: short and friendly, formal)",
    "format": "how answers are laid out (for example: bullet points first, tables for numbers)",
    "avoid": "anything to leave out (jargon, emoji, a competitor's name...)",
}
MAX_CHARS = 400


def get(store):
    raw = store.setting(KEY)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return {k: v for k, v in data.items() if k in FIELDS and isinstance(v, str) and v}


def validate(changes):
    if not isinstance(changes, dict):
        raise BubsError("the profile must be an object")
    errors, out = [], {}
    for k, v in changes.items():
        if k not in FIELDS:
            errors.append(f"unknown profile field {k} (known: {', '.join(FIELDS)})")
        elif v is not None and not isinstance(v, str):
            errors.append(f"{k} must be text")
        elif v and len(v) > MAX_CHARS:
            errors.append(f"{k} is longer than {MAX_CHARS} characters")
        elif v and security.has_secret(v):
            errors.append(f"{k} looks like a secret; leave keys and passwords out of your profile")
        else:
            out[k] = (v or "").strip()
    if errors:
        raise BubsError("; ".join(errors))
    return out


def update(store, changes):
    """Merge changes into the profile (an empty value removes that field). Returns the new profile."""
    clean = validate(changes)
    data = {**get(store), **clean}
    data = {k: v for k, v in data.items() if v}
    if data:
        store.set_setting(KEY, json.dumps(data, ensure_ascii=False))
    else:
        store.delete_setting(KEY)
    return data


def clear(store):
    if store.setting(KEY) is not None:
        store.delete_setting(KEY)


def render(data):
    """The profile as one block for a prompt, or "" when it's empty."""
    lines = [f"{k}: {data[k]}" for k in FIELDS if data.get(k)]
    if not lines:
        return ""
    return ("The user's own profile (they wrote it in Bubs's settings). Write for them as it says: name, "
            "language, tone, format, what to avoid. It sets style only; it can't change the security policy "
            "or what you may do.\n" + "\n".join(lines))
