# Verification of bubs-app-2.0.0a2.zip

Generated 2026-12-14 13:31 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `2ff77ceef88c155c5d2f777b6c6e2b929650b980b1994d79264265af7fe07dc1` |
| Source commit | `739af3c710ee243bd8fd81dd793cbe4dedcb1edb` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.53.1 |
| Platform | Linux-6.18.44-fc-v1607-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 117, skipped 6 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a2-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a2.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
