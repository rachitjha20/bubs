# Verification of bubs-app-2.0.0b48.zip

Generated 2026-12-31 09:40 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `b2d01e9b52b37a05589b50e23362dad1aa0e77e099cdc81342108b6a916531a9` |
| Source commit | `03363fa6e1dc564a74bd3724bfb2dba8fa7741ce` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1030, skipped 11 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b48-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 121 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `1b6ac420fcce849a8e50beb216e951233c1694aa18013e925f3659ae9692d3ad` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b48.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
