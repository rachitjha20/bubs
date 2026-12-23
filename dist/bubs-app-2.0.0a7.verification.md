# Verification of bubs-app-2.0.0a7.zip

Generated 2026-12-23 15:02 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `fdaa5a188552c64155d2856994624d0f13bcb553a53fb3cf240af8d45b86d6a8` |
| Source commit | `3fa34cd8bc34cf4a3ea57d3194fe9351899bbebe` |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 310, skipped 31 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a7-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 73 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `991c6fcf45513c443a30efd74dbed0a6024b80ecc407581e50de4b20c6baa955` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a7.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
