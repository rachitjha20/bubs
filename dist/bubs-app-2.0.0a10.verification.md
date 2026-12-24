# Verification of bubs-app-2.0.0a10.zip

Generated 2026-12-24 09:02 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `2b0c112fb9b2188db6dd83d99e9d361ef67cf0927fd88046d6fb26169dffe983` |
| Source commit | `2ac88f0aa65e98f64a141d9317fd5fef7ec8aa06` |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 457, skipped 35 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a10-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 75 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `fc47220334da629db081c32f25a5d8041d249c8194910ac2d7fb79006d33253f` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a10.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
