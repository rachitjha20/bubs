# Verification of bubs-app-2.0.0b12.zip

Generated 2026-12-25 17:51 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `3ba04d51c4df96037427b33715dc4bb1b73bdc1dbdd895c1096671e8e797b38d` |
| Source commit | `81d5d69137f69d294f791061d1b7854a83afcf0c` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 567, skipped 51 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b12-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `e132b611e3ead120daff60bd09119b2c64a3173bb68c20d5ac5aa0a4c44c3874` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b12.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
