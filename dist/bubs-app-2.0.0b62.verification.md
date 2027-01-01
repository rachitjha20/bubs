# Verification of bubs-app-2.0.0b62.zip

Generated 2027-01-01 21:00 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `42233e60dd9580b95cdbdc72e84608a61a9fcb7da846a1ad0444de7c1a749aa3` |
| Source commit | `42a9ed47a6cba73abff8c89445100a7a53dea4de` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1234, skipped 12 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b62-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 139 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `c83be814252f96f65ef0ab3fb7170b9114fc36a4c359c324915b843d8f497cec` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b62.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
