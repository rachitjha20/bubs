# Verification of bubs-app-2.0.0b56.zip

Generated 2027-01-01 07:49 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `36a51734e03799d305dcea17ec3e50a9cc46f4504de3c02f2d08f1a5a4130755` |
| Source commit | `a7822d3ed1e4b7f1cbba97fb3c017e7792ff7fad` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1195, skipped 12 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b56-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 134 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `c791cd1bad27811a52742d34aa622d10b22625e6d47ce533a189ab5ef3837354` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b56.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
