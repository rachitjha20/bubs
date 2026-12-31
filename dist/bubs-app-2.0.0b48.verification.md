# Verification of bubs-app-2.0.0b48.zip

Generated 2026-12-31 09:53 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `c4c9958589c682655fca34801adacb8e9dd64a5d3c9137dccced6192126fc424` |
| Source commit | `bafafb8084cb0907188019d3a84b92be877b0a9e` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1030, skipped 11 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b48-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 120 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `99e876c94443bf1a8149394a349555117696176852c5303fe6659ae8a4abf452` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b48.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
