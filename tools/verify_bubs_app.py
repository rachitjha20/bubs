#!/usr/bin/env python3
"""Build the Bubs app release zip, then verify THAT zip: extract it to a clean folder and run its own
tools/verify_release.py (compile, the shipped tests, a wheel build). Writes next to the zip:
  bubs-app-<v>.zip.sha256           checksum of the exact archive
  bubs-app-<v>.verification.md      results tied to that checksum and the source commit
  bubs-v2-skill.zip.sha256          checksum of the standalone upload zip (also inside the app zip)
"""
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import make_bubs_app  # noqa: E402


def main():
    zpath = make_bubs_app.build()
    digest = hashlib.sha256(open(zpath, "rb").read()).hexdigest()
    name = os.path.basename(zpath)
    with open(zpath + ".sha256", "w") as f:
        f.write(f"{digest}  {name}\n")
    tmp = tempfile.mkdtemp(prefix="bubs-release-")
    with zipfile.ZipFile(zpath) as z:
        z.extractall(tmp)
    p = subprocess.run([sys.executable, os.path.join(tmp, "bubs-app", "tools", "verify_release.py")],
                       capture_output=True, encoding="utf-8", errors="replace", timeout=1200)
    try:
        res = json.loads(p.stdout)
    except json.JSONDecodeError:
        print(p.stdout, p.stderr)
        return 1
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, encoding="utf-8", errors="replace").stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "bubs-app", "bubs-v2"], cwd=REPO,
                                capture_output=True, encoding="utf-8", errors="replace").stdout.strip())
    t = res["tests"]
    sz = res.get("skill_zip") or {"error": "not reported"}
    skill_zip = (f"FAILED: {sz['error']}" if "error" in sz else
                 f"`{sz['path']}`: top folder `{sz['top']}/`, {sz['files']} files, name `{sz['name']}`, description "
                 f"{sz['description_chars']} chars, matches a fresh build: {sz['matches_vendored_skill']}")
    skill_path = os.path.join(os.path.dirname(zpath), "bubs-v2-skill.zip")
    skill_digest = hashlib.sha256(open(skill_path, "rb").read()).hexdigest()
    with open(skill_path + ".sha256", "w") as f:
        f.write(f"{skill_digest}  bubs-v2-skill.zip\n")
    wheel = res["wheel"] if isinstance(res["wheel"], str) else (
        f"built {res['wheel'].get('file')} ({res['wheel'].get('how')}); skill {res['wheel'].get('has_skill')}, migrations "
        f"{res['wheel'].get('has_migrations')}, UI {res['wheel'].get('has_ui')}" if "file" in res["wheel"]
        else f"FAILED: {res['wheel'].get('error')}")
    md = f"""# Verification of {name}

Generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `{digest}` |
| Source commit | `{commit}`{' (with uncommitted changes in bubs-app/ or bubs-v2/)' if dirty else ''} |
| Python / SQLite | {res['python']} / {res['sqlite']} |
| Platform | {res['platform']} |
| Compile | {res['compile']} |
| Shipped tests (`python -m unittest discover -s tests`) | {t['status']}: ran {t['ran']}, skipped {t['skipped']} (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | {wheel} |
| Skill zip (for ChatGPT and Claude.ai upload) | {skill_zip} |
| Skill zip SHA-256 | `{skill_digest}` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c {name}.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
"""
    if t["tail"]:
        md += f"\n## Test failures\n\n```\n{t['tail']}\n```\n"
    out = zpath.replace(".zip", ".verification.md")
    with open(out, "w") as f:
        f.write(md)
    print(md)
    return 0 if t["exit"] == 0 and res["compile"] == "ok" and p.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
