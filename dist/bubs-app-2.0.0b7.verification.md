# Verification of bubs-app-2.0.0b7.zip

Generated 2026-12-25 11:41 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `665e32607cd9e93369374570b420bd19ad29a3e1d368cde8b734c7d4ec98a1ae` |
| Source commit | `cd6255f08c619cdbe9b6348d7d41ee9f9747def5` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 561, skipped 51 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b7-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 107 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `8f464d9274d212b5e83337e07e45c5c418d6942cedceaaf0dc916ad11d9a007c` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b7.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
