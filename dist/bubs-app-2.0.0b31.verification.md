# Verification of bubs-app-2.0.0b31.zip

Generated 2026-12-29 11:12 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `3c8da20740c5f3c618a02a4778ea2b2e207da406ed3415c98d997fbff7a95134` |
| Source commit | `af538158d05163aa1cc67fe4191b848ac7d5347b` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 778, skipped 9 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b31-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `6c76e542784941dcbc0f09e40e5a2a00dcb820e3bdb221319bf94d39edacc4ae` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b31.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
