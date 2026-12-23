# Verification of bubs-app-2.0.0a8.zip

Generated 2026-12-23 15:38 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `fbb55f05d3047669972d63f43a33dcf2f6f57de1331e4e9b068b137ff2f6c6b7` |
| Source commit | `6097f1ac15df8e395aaf233b31d884e78e3b9bf5` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 337, skipped 32 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a8-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 73 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `fbf46c807f3eeb52b519801683ebada1b4773df5b3ae442a53d90dcec5941045` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a8.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
