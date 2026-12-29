# Verification of bubs-app-2.0.0b32.zip

Generated 2026-12-29 13:15 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `54e2f7cca09b06e8c1c2c0881b4b6886ae07ff441560f9d0887930ff49b6e6b8` |
| Source commit | `58ea58fe8616cc48c44322d8bd8e602cdf4ac25d` |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 785, skipped 9 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b32-py3-none-any.whl (installed setuptools); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `6c76e542784941dcbc0f09e40e5a2a00dcb820e3bdb221319bf94d39edacc4ae` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b32.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
