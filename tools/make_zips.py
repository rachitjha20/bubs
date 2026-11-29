#!/usr/bin/env python3
"""Build dist/<skill>.zip for every folder in skills/, byte-for-byte reproducible.

Fixed timestamps, sorted entries, normalised permissions, no caches. The skill folder sits at the top
of each zip, which is what Claude.ai and ChatGPT skill upload require.
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXED = (1980, 1, 1, 0, 0, 0)
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIX = (".pyc", ".tmp")


def build(skill_dir, out_path):
    entries = []
    base = os.path.dirname(skill_dir)
    for dirpath, dirnames, filenames in os.walk(skill_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if not name.endswith(SKIP_SUFFIX):
                entries.append(os.path.join(dirpath, name))
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(entries):
            info = zipfile.ZipInfo(os.path.relpath(path, base).replace(os.sep, "/"), FIXED)
            executable = os.access(path, os.X_OK)
            info.external_attr = ((0o100755 if executable else 0o100644) & 0xFFFF) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, "rb") as f:
                z.writestr(info, f.read())
    return len(entries)


def main():
    out_dir = os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    skills = os.path.join(ROOT, "skills")
    for name in sorted(os.listdir(skills)):
        d = os.path.join(skills, name)
        if os.path.isfile(os.path.join(d, "SKILL.md")):
            n = build(d, os.path.join(out_dir, f"{name}.zip"))
            print(f"dist/{name}.zip  {n} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
