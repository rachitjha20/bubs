# Verification of bubs-app-2.0.0a2.zip

Generated 2026-12-14 13:30 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `5ce2c5dad958e202a6ddcbb1b3ee54597df5d38d558f288bba54e18195be99a0` |
| Source commit | `ca5cc74d36e91c727d89173944347701c68558fc` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.53.1 |
| Platform | Linux-6.18.44-fc-v1607-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 117, skipped 6 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a2-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a2.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
