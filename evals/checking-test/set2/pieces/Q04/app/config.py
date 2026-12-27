import json, os, warnings

HERE = os.path.dirname(__file__)

# Old setting name -> new name. Passing the old key still works but warns.
_RENAMED = {"timeout": "timeout_seconds"}

def load(overrides=None):
    with open(os.path.join(HERE, "defaults.json")) as f:
        cfg = json.load(f)
    overrides = dict(overrides or {})
    for old, new in _RENAMED.items():
        if old in overrides:
            warnings.warn(
                f"setting '{old}' is deprecated; use '{new}' instead",
                DeprecationWarning,
                stacklevel=3,
            )
            value = overrides.pop(old)
            # The new key wins when both are given.
            overrides.setdefault(new, value)
    cfg.update(overrides)
    return cfg
