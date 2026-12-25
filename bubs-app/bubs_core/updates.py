"""Upgrade notifier: is there a newer Bubs app than this one?

At most once a day (and only when ``update_check`` is on, the default), Bubs asks GitHub for the list of
published releases and picks the newest one that carries an app zip and its checksum: one small HTTPS
request to GitHub's API that sends nothing about you beyond what any web request does. Since 2.0.0b11 it
follows **releases**, not the main branch, so work that hasn't been released is never offered. The answer
is kept in BUBS_HOME/update-check.json, so commands in between don't ask again. Any failure (offline, a
proxy, GitHub down, its rate limit) is silent: a check never stops Bubs.

Turn it off with ``update_check: false`` in Settings or config.json, or BUBS_NO_UPDATE_CHECK=1.
"""
import json
import os
import re
import time
import urllib.request

from . import __version__
from .db import home

REPO = "rachitjha20/bubs"
RELEASES = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
DOWNLOAD = f"https://github.com/{REPO}/releases/download/{{tag}}/bubs-app-{{v}}.zip"
_ASSET = re.compile(r"^bubs-app-(.+)\.zip$")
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


def pick_release(releases, version=None):
    """From GitHub's releases list, the newest published release that ships ``bubs-app-<v>.zip`` and its
    ``.sha256``: ``{"version", "tag"}``, or None. With ``version``, only that version."""
    best = None
    for r in releases if isinstance(releases, list) else []:
        if not isinstance(r, dict) or r.get("draft") or not isinstance(r.get("tag_name"), str):
            continue
        names = {a.get("name") for a in r.get("assets") or [] if isinstance(a, dict)}
        for n in names:
            m = _ASSET.match(n or "")
            if not m or f"{n}.sha256" not in names or not parse(m.group(1)):
                continue
            v = m.group(1)
            if version and v != version:
                continue
            if best is None or parse(v) > parse(best["version"]):
                best = {"version": v, "tag": r["tag_name"]}
    return best


def latest_release(opener=None, timeout=6, version=None):
    """The newest published release with an app zip (or the one for ``version``), or None. Never raises."""
    opener = opener or urllib.request.urlopen
    try:
        req = urllib.request.Request(RELEASES, headers={"user-agent": f"bubs-app/{__version__}",
                                                        "accept": "application/vnd.github+json"})
        with opener(req, timeout=timeout) as resp:
            data = json.loads(resp.read(4 << 20).decode("utf-8", "replace"))
    except Exception:   # offline, proxy, timeout, rate limit, HTTP error: a check must never break Bubs
        return None
    return pick_release(data, version)


def fetch_latest(opener=None, timeout=6):
    """The newest released version, or None."""
    r = latest_release(opener, timeout)
    return r["version"] if r else None


def download_url(version, tag):
    return DOWNLOAD.format(tag=tag, v=version)


def status(cfg=None, force=False, opener=None, clock=time.time):
    """{current, latest, update_available, checked_at, enabled, download, how}. Uses the day-old answer
    unless ``force``; with checks off and no ``force``, nothing is fetched."""
    on = enabled(cfg)
    cache = _read_cache()
    latest, tag, checked = cache.get("latest"), cache.get("tag"), cache.get("checked_at") or 0
    if not tag:        # a cache from before 2.0.0b11 named main's version, which may not be released
        latest = None
    if force or (on and (not checked or clock() - checked > EVERY)):
        got = latest_release(opener)
        checked = clock()
        if got:
            latest, tag = got["version"], got["tag"]
        _write_cache({"latest": latest, "tag": tag, "checked_at": checked})
    available = bool(tag) and newer(latest)
    return {"current": __version__, "latest": latest, "tag": tag, "update_available": available,
            "checked_at": checked or None, "enabled": on,
            "download": download_url(latest, tag) if available else None,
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
