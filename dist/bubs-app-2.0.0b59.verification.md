# Verification of bubs-app-2.0.0b59.zip

Generated 2027-01-01 13:38 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `d7db3f4d6af3aa314b3adc48b75dec481055202eb314baa46cd2fa57b19b5390` |
| Source commit | `7e0e057a5ae7baef9af590c533ad9ff4de8bfc1b` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1201, skipped 122 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b59-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 139 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `c83be814252f96f65ef0ab3fb7170b9114fc36a4c359c324915b843d8f497cec` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b59.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
