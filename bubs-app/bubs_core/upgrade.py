"""`upgrade` for a copy made by the Bubs installer (install.sh / install.ps1): back up, download the new
release zip and its checksum from the GitHub release, check it, and pip-install it into the installer's own
virtual environment. Since 2.0.0b11 only published releases are installed, never the main branch.

Nothing outside that environment and BUBS_HOME/backups changes. If the checksum doesn't match, nothing is
installed. The database is upgraded the first time the new version opens it, as with any upgrade.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

from . import BubsError, updates



def _get(url, dest, opener):
    req = urllib.request.Request(url, headers={"user-agent": "bubs-app-upgrade"})
    with opener(req, timeout=60) as resp, open(dest, "wb") as f:
        shutil.copyfileobj(resp, f)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extras():
    try:
        with open(updates.install_marker(), encoding="utf-8-sig") as f:   # PowerShell 5 writes a BOM
            data = json.load(f)
        ex = data.get("extras") or ""
        return ex if all(c.isalnum() or c in ",-_" for c in ex) else ""
    except (OSError, ValueError):
        return ""


def run(version, opener=None, pip=None, backup_db=True, tag=None):
    """Upgrade to the published release of ``version`` (its tag is looked up when not given). Returns what
    was done, as lines. Raises BubsError and installs nothing if a step fails before pip."""
    if not updates.parse(version):
        raise BubsError(f"not a Bubs version: {version!r}")
    opener = opener or urllib.request.urlopen
    if not tag:
        rel = updates.latest_release(opener, version=version)
        if not rel:
            raise BubsError(f"Bubs app {version} isn't a published release on GitHub (or GitHub couldn't be "
                            "reached); nothing was installed")
        tag = rel["tag"]
    lines = []
    if backup_db:
        from . import backup
        from .db import Database, default_path
        if os.path.exists(default_path()):
            db = Database(default_path())
            try:
                m = backup.backup(db)
            finally:
                db.close()
            lines.append(f"Backed up the database to {m['path']}")
    tmp = tempfile.mkdtemp(prefix="bubs-upgrade-")
    try:
        name = f"bubs-app-{version}.zip"
        zpath, spath = os.path.join(tmp, name), os.path.join(tmp, name + ".sha256")
        try:
            url = updates.download_url(version, tag)
            _get(url, zpath, opener)
            _get(url + ".sha256", spath, opener)
        except Exception as e:
            raise BubsError(f"couldn't download {name}: {e}") from None
        with open(spath, encoding="utf-8") as f:
            want = (f.read().split() or [""])[0].lower()
        got = _sha256(zpath)
        if not want or got != want:
            raise BubsError(f"{name} doesn't match its checksum (expected {want[:16]}..., got {got[:16]}...); nothing was installed")
        lines.append(f"Downloaded {name} and checked it (SHA-256 {got[:16]}...)")
        ex = extras()
        target = zpath + (f"[{ex}]" if ex else "")
        cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "--disable-pip-version-check", "-q", target]
        p = (pip or subprocess.run)(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            raise BubsError(f"pip couldn't install {name}: {(p.stderr or p.stdout).strip()[-400:]}")
        lines.append(f"Installed Bubs app {version}. Run `bubs-app doctor` to check it; restart the service "
                     "if you use one (`bubs-app service install` again).")
        return lines
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
