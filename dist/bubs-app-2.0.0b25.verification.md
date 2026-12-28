# Verification of bubs-app-2.0.0b25.zip

Generated 2026-12-28 18:55 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `449a39b406f5536cbe84dbabe192ef512c40aed017ea7d4e45fbda51a82bfb85` |
| Source commit | `c9308697a2d9c8c3b8ebdf45a88f82c2d7d45eda` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 701, skipped 55 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b25-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `6c76e542784941dcbc0f09e40e5a2a00dcb820e3bdb221319bf94d39edacc4ae` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b25.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
