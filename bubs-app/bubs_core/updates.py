"""Upgrade notifier: is there a newer Bubs app than this one?

At most once a day (and only when ``update_check`` is on, the default), Bubs reads the version number of
the latest app on the project's main branch: one small HTTPS request to GitHub that sends nothing about you
beyond what any web request does. The answer is kept in BUBS_HOME/update-check.json, so commands in between
don't ask again. Any failure (offline, a proxy, GitHub down) is silent: a check never stops Bubs.

Turn it off with ``update_check: false`` in Settings or config.json, or BUBS_NO_UPDATE_CHECK=1.
"""
import json
import os
import re
import time
import urllib.request

from . import __version__
from .db import home

SOURCE = "https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/bubs_core/__init__.py"
DOWNLOAD = "https://github.com/rachitjha20/bubs/raw/main/dist/bubs-app-{v}.zip"
EVERY = 24 * 3600
_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?$")
_PRE = {"a": 0, "b": 1, "rc": 2, None: 3}


def parse(v):
    """'2.0.0b1' -> a tuple that sorts the way versions do (2.0.0a10 < 2.0.0b1 < 2.0.0rc1 < 2.0.0). None if odd."""
    m = _VERSION.match((v or "").strip())
    if not m:
        return None
    major, minor, patch, pre, n = m.groups()
    return (int(major), int(minor), int(patch), _PRE[pre], int(n or 0))


def newer(latest, current=__version__):
    a, b = parse(latest), parse(current)
    return bool(a and b and a > b)


def _cache_path():
    return os.path.join(home(), "update-check.json")


def _read_cache():
    try:
        with open(_cache_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_cache(data):
    try:
        os.makedirs(home(), exist_ok=True)
        tmp = _cache_path() + f".{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, _cache_path())
    except OSError:
        pass


def enabled(cfg):
    if os.environ.get("BUBS_NO_UPDATE_CHECK", "").strip() not in ("", "0"):
        return False
    return bool((cfg or {}).get("update_check", True))


def fetch_latest(opener=None, timeout=4):
    """The version on main, or None. Reads one small file; never raises."""
    opener = opener or urllib.request.urlopen
    try:
        req = urllib.request.Request(SOURCE, headers={"user-agent": f"bubs-app/{__version__}"})
        with opener(req, timeout=timeout) as resp:
            text = resp.read(4096).decode("utf-8", "replace")
    except Exception:   # offline, proxy, timeout, HTTP error: a check must never break Bubs
        return None
    m = re.search(r'__version__ = "([^"]+)"', text)
    return m.group(1) if m and parse(m.group(1)) else None


def status(cfg=None, force=False, opener=None, clock=time.time):
    """{current, latest, update_available, checked_at, enabled, download, how}. Uses the day-old answer
    unless ``force``; with checks off and no ``force``, nothing is fetched."""
    on = enabled(cfg)
    cache = _read_cache()
    latest, checked = cache.get("latest"), cache.get("checked_at") or 0
    if force or (on and (not checked or clock() - checked > EVERY)):
        got = fetch_latest(opener)
        checked = clock()
        if got:
            latest = got
        _write_cache({"latest": latest, "checked_at": checked})
    available = newer(latest)
    return {"current": __version__, "latest": latest, "update_available": available,
            "checked_at": checked or None, "enabled": on,
            "download": DOWNLOAD.format(v=latest) if available else None,
            "how": how_to_upgrade() if available else None}


def how_to_upgrade():
    if installed_by_installer():
        return "Run: bubs-app upgrade"
    return ("Run `python3 -m bubs_core upgrade` for the steps, or download the new zip, back up with "
            "`backup`, and unzip it in a new folder (see INSTALLATION.md).")


def install_marker():
    """installer.json, written next to the virtual environment by install.sh / install.ps1."""
    import sys
    return os.path.join(os.path.dirname(os.path.abspath(sys.prefix)), "installer.json")


def installed_by_installer():
    import sys
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix) and os.path.isfile(install_marker())


def notice(cfg=None, opener=None):
    """One line for the terminal when a newer version exists, else None."""
    try:
        s = status(cfg, opener=opener)
    except Exception:
        return None
    if not s["update_available"]:
        return None
    return f"A newer Bubs app is out: {s['latest']} (you have {s['current']}). {s['how']}"
