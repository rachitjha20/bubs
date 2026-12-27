# Verification of bubs-app-2.0.0b18.zip

Generated 2026-12-27 16:54 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `4273ef40bf44bba7c66fbd97c61f3c8685be706931c4b6b25d60d51735e524aa` |
| Source commit | `83e0a9f5d3ef29cac2de0aad83541557eee43c14` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 592, skipped 54 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b18-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `52294020810b654ff247211a3bc980fc792afa8eb7cc39bfeb9c29e1b82bd6bd` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b18.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
