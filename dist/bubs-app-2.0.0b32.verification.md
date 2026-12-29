# Verification of bubs-app-2.0.0b32.zip

Generated 2026-12-29 14:13 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `546f4360180073697c5e7fce1c9925a29d80438918ca8756ad3c9129529f208f` |
| Source commit | `9f78e048bca05a806f4b2a213e2697afa0925d5b` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 786, skipped 72 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b32-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 115 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `47d2c7e58f48a9e30b7a181e7e04301e513b3d69788c05d6d3cec77c07360aeb` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b32.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
