# Verification of bubs-app-2.0.0b61.zip

Generated 2027-01-01 19:06 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `c9ef9a23e9e7264e4f6e6a1de23a7411edf8c1f785bc6aa370a5a8b381a39bb3` |
| Source commit | `d2ac82e110a0ae25e05f2c2a8aed303d97bec134` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1225, skipped 12 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b61-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 139 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `c83be814252f96f65ef0ab3fb7170b9114fc36a4c359c324915b843d8f497cec` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b61.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
