# Verification of bubs-app-2.0.0a9.zip

Generated 2026-12-23 17:02 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `38b1a4f2cc438918410dae68e2c3673879e1fc604fdc1b8a1b5f724d3e75250b` |
| Source commit | `273f156f282f2224a9a02f5cbda63ae6d248b31f` |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 348, skipped 32 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a9-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 73 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `fbf46c807f3eeb52b519801683ebada1b4773df5b3ae442a53d90dcec5941045` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a9.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
