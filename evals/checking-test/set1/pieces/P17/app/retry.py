from . import config

def total_wait(overrides=None):
    cfg = config.load(overrides)
    return cfg["timeout_seconds"] * cfg["retries"]
