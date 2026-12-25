# Verification of bubs-app-2.0.0b11.zip

Generated 2026-12-25 17:22 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `1f6d459dcee12daa070050ed05efe847e409cc92de88d397046f1560600db18c` |
| Source commit | `3f5f08ac083ea465b306be2a1e8f77cf8400eba4` |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 567, skipped 9 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | skipped: setuptools not installed |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `e132b611e3ead120daff60bd09119b2c64a3173bb68c20d5ac5aa0a4c44c3874` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b11.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
