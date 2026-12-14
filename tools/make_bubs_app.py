#!/usr/bin/env python3
"""Build dist/bubs-app-<version>.zip: the Application Mode code, its docs, and a vendored copy of the
bubs-v2 skill (bubs_core/skill/) so the zip works on its own. Deterministic: sorted entries, fixed times."""
import os
import re
import sys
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
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for n in sorted(names):
            if not n.endswith((".pyc", ".db")):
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
    with zipfile.ZipFile(out, "w") as z:
        for p, arc in sorted(entries, key=lambda e: e[1]):
            add(z, p, arc)
    return out


if __name__ == "__main__":
    path = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"{path} ({os.path.getsize(path)} bytes)")
