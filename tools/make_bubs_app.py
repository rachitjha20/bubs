#!/usr/bin/env python3
"""Build dist/bubs-app-<version>.zip: the Application Mode code, its docs, and a vendored copy of the
bubs-v2 skill (bubs_core/skill/) so the zip works on its own. Deterministic: sorted entries, fixed times."""
import os
import re
import shutil
import sys
import tempfile
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(REPO, "bubs-app")
SKILL = os.path.join(REPO, "bubs-v2")
SKIP_DIRS = {"__pycache__", ".pytest_cache", "build", "skill"}
STAMP = (2026, 12, 14, 0, 0, 0)


def version():
    with open(os.path.join(APP, "bubs_core", "__init__.py"), encoding="utf-8") as f:
        return re.search(r'__version__ = "([^"]+)"', f.read()).group(1)


def files(root):
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.endswith(".egg-info"))
        for n in sorted(names):
            # Databases are never shipped, except the upgrade-test fixtures written by earlier releases.
            if not n.endswith(".pyc") and (not n.endswith(".db") or os.path.basename(d) == "fixtures"):
                yield os.path.join(d, n)


def add(z, path, arc):
    info = zipfile.ZipInfo(arc, STAMP)
    info.external_attr = 0o644 << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    with open(path, "rb") as f:
        z.writestr(info, f.read())


def build(out_dir=None):
    out_dir = out_dir or os.path.join(REPO, "dist")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"bubs-app-{version()}.zip")
    entries = []
    for p in files(APP):
        entries.append((p, "bubs-app/" + os.path.relpath(p, APP).replace(os.sep, "/")))
    for p in files(SKILL):
        entries.append((p, "bubs-app/bubs_core/skill/" + os.path.relpath(p, SKILL).replace(os.sep, "/")))
    entries.append((os.path.join(REPO, "LICENSE"), "bubs-app/LICENSE"))
    # The standalone upload zip for ChatGPT and Claude.ai, built by the app's own (checked) builder so the
    # wizard can name a file that exists: bubs-app/dist/bubs-v2-skill.zip. Also written to dist/ as an asset.
    sys.path.insert(0, APP)
    from bubs_core import skillzip
    stage = tempfile.mkdtemp(prefix="bubs-skillzip-")
    try:
        skill_zip = skillzip.build(os.path.join(stage, skillzip.NAME), src=SKILL)["path"]
        entries.append((skill_zip, "bubs-app/dist/" + skillzip.NAME))
        with zipfile.ZipFile(out, "w") as z:
            for p, arc in sorted(entries, key=lambda e: e[1]):
                add(z, p, arc)
        shutil.copyfile(skill_zip, os.path.join(out_dir, skillzip.NAME))
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return out


if __name__ == "__main__":
    path = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"{path} ({os.path.getsize(path)} bytes)")
