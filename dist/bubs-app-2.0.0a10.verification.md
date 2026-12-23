# Verification of bubs-app-2.0.0a10.zip

Generated 2026-12-23 17:38 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `025cdc0fab11b912326bba2fcbc5b63abce3041a9e62368f8c36788f7018471a` |
| Source commit | `68d83d231cd209952c0e3f8717cccee86a05ae02` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 370, skipped 32 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a10-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 73 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `1ee3735844a20fa549547a8dc72012d367d36212b9725091320adb40e611d3c4` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a10.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
