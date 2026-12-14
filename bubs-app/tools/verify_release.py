#!/usr/bin/env python3
"""Verify THIS folder (a checkout of bubs-app or an extracted release zip): compile, run the offline test
suite, and build a wheel if setuptools is available. Prints a JSON result. Makes no network calls."""
import json
import os
import platform
import re
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd, **kw):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace", **kw)
    return p.returncode, p.stdout, p.stderr


def main():
    env = {k: v for k, v in os.environ.items() if k not in ("BUBS_LIVE", "BUBS_SKILL_DIR")}
    env["BUBS_HOME"] = tempfile.mkdtemp(prefix="bubs-verify-")
    result = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "platform": platform.platform()}
    code, _, err = run([sys.executable, "-m", "compileall", "-q", "bubs_core", "bubs_app", "tests"], env=env)
    result["compile"] = "ok" if code == 0 else err[-500:]
    code, _, err = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], env=env, timeout=900)
    m = re.search(r"Ran (\d+) tests", err)
    skipped = re.search(r"skipped=(\d+)", err)
    failures = re.search(r"FAILED \((.*)\)", err)
    result["tests"] = {"exit": code, "ran": int(m.group(1)) if m else 0,
                       "skipped": int(skipped.group(1)) if skipped else 0,
                       "status": "OK" if code == 0 else (failures.group(1) if failures else "error"),
                       "tail": "" if code == 0 else err[-1500:]}
    # The standalone upload zip the wizard points to: one top folder, SKILL.md with name and description.
    sys.path.insert(0, ROOT)
    from bubs_core import BubsError, skillzip
    shipped = skillzip.find_shipped()
    if not shipped:
        result["skill_zip"] = {"error": f"{skillzip.NAME} not found in dist/"}
    else:
        try:
            info = skillzip.check(shipped)
            # It must also match a fresh build from the vendored skill, byte for byte.
            fresh = os.path.join(tempfile.mkdtemp(prefix="bubs-skillzip-"), skillzip.NAME)
            skillzip.build(fresh)
            with open(shipped, "rb") as a, open(fresh, "rb") as b:
                info["matches_vendored_skill"] = a.read() == b.read()
            info["path"] = os.path.relpath(shipped, ROOT).replace(os.sep, "/")
            result["skill_zip"] = info
        except BubsError as e:
            result["skill_zip"] = {"error": str(e)}
    try:
        import setuptools  # noqa: F401
        out = tempfile.mkdtemp(prefix="bubs-wheel-")
        # First with the installed setuptools (no network); if that setuptools is a broken distro build,
        # retry in pip's isolated build environment (downloads setuptools from the package index).
        code, _, err = run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation",
                            "-w", out, "-q"], env=env, timeout=300)
        result["wheel_build"] = "installed setuptools"
        if code != 0:
            code, _, err = run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "-w", out, "-q"],
                               env=env, timeout=600)
            result["wheel_build"] = "isolated build environment (installed setuptools failed)"
        wheels = [f for f in os.listdir(out) if f.endswith(".whl")] if code == 0 else []
        if wheels:
            import zipfile
            with zipfile.ZipFile(os.path.join(out, wheels[0])) as z:
                names = z.namelist()
            result["wheel"] = {"file": wheels[0], "how": result["wheel_build"], "has_skill": any(n.startswith("bubs_core/skill/SKILL.md") for n in names),
                               "has_migrations": any(n.startswith("bubs_core/migrations/") for n in names),
                               "has_ui": "bubs_app/static/index.html" in names}
        else:
            result["wheel"] = {"error": err[-500:]}
    except ImportError:
        result["wheel"] = "skipped: setuptools not installed"
    print(json.dumps(result, indent=2))
    zip_ok = "error" not in result["skill_zip"] and result["skill_zip"].get("matches_vendored_skill")
    return 0 if result["compile"] == "ok" and result["tests"]["exit"] == 0 and zip_ok else 1


if __name__ == "__main__":
    sys.exit(main())
