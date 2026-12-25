# Verification of bubs-app-2.0.0b6.zip

Generated 2026-12-25 07:25 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `08dc019e17f3d19505e4daeb64c625eceaf92519f75bc487db7251a2f164c5e1` |
| Source commit | `90c04e1c60f14754bd125f8b5745f10a5787fd58` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 558, skipped 51 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b6-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 75 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `4a881164bddaacc02216cd13edecd89e5a2244d29f719f4525bb119f374b029b` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b6.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
