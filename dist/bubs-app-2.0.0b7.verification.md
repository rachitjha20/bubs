# Verification of bubs-app-2.0.0b7.zip

Generated 2026-12-25 11:15 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `79a3cbd31cc5722f3187261fec7fd549275cd2cec2d7e502925c2724e5c6e652` |
| Source commit | `6a2419e68ea8ceaa115963b40dd3068e91abe18e` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 561, skipped 51 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b7-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 107 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `a82efe19a93732d460d074e80a7cf8a4569ec23ea997bac8a2b86af29c0b937a` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b7.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
