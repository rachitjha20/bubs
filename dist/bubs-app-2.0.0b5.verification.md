# Verification of bubs-app-2.0.0b5.zip

Generated 2026-12-24 20:54 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `b9c025afdf28565866ea57c972a07473def49b7dcdc1fdfd372e1294d14ef2bc` |
| Source commit | `2bc195655bf634176d68215d563b59a1466d0f4b` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 556, skipped 49 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b5-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 75 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `b98ff68f151488d028ba2c27525bf094873599f00bb42788abcbca9efe210a7d` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b5.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
