# Verification of bubs-app-2.0.0b20.zip

Generated 2026-12-27 18:29 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `8f2158dfc5f636119207a6dcaa4eb280f4e6c347cb8d452360c33eb5c3169845` |
| Source commit | `2357f73207e25238ee48cb6f171c842ad5922428` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 607, skipped 54 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b20-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `52294020810b654ff247211a3bc980fc792afa8eb7cc39bfeb9c29e1b82bd6bd` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b20.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
