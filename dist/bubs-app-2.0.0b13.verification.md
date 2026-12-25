# Verification of bubs-app-2.0.0b13.zip

Generated 2026-12-25 20:03 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `90c5dd464e1d4d731bd2e15f68c6b4989aefe65acec658f7c86756b65b80def1` |
| Source commit | `d355c3511e5f6509c4e8ffe40e037fa96a5c1411` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 567, skipped 51 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b13-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `e132b611e3ead120daff60bd09119b2c64a3173bb68c20d5ac5aa0a4c44c3874` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b13.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
