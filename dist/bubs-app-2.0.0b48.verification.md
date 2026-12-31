# Verification of bubs-app-2.0.0b48.zip

Generated 2026-12-31 09:31 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `2e1ae93462f7d4add922d120aaf392d7631be8d91d5e6623cc1510d19e8d88cc` |
| Source commit | `35e26b9a7e1296aaa6336f5e4e1f27c9317be423` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1031, skipped 102 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b48-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 134 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `c791cd1bad27811a52742d34aa622d10b22625e6d47ce533a189ab5ef3837354` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b48.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
