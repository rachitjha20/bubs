# Verification of bubs-app-2.0.0b49.zip

Generated 2026-12-31 08:27 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `df28b6b55ce51f49e176fbdc345d7a3279e8b94f652d3dba859f919d5b2644ae` |
| Source commit | `32b3f49dc9a553815cb64070ae22eb91de7adba4` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1058, skipped 12 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b49-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 115 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `07d5ee310fbf1fd7aba161fd60ae0bb7cd898fb7f28460ac02869cacd2a8801d` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b49.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
