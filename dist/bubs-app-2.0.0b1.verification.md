# Verification of bubs-app-2.0.0b1.zip

Generated 2026-12-24 17:43 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `4acdab03b26724ec0df1f69c2ced612f2ffe8c6ba3539e6311e8b78eca62ff9f` |
| Source commit | `a19c5f327a36bf1a96379e44e6266878ff3cd408` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 496, skipped 40 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b1-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 75 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `9393128fcf108b5252cd56b12268c62de0a025f1b0bf539a80c167962d643607` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b1.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
