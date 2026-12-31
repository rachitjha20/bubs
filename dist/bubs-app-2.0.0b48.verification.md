# Verification of bubs-app-2.0.0b48.zip

Generated 2026-12-31 09:14 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `10b6d2b394b4ad192f71c71f70ec7b446811ed843148629a95722ef2eb4dff27` |
| Source commit | `06e93434ea171d6288d35efc6850359981e7112a` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 1030, skipped 11 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b48-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 121 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `9b03cf15229e7dd69b611df86e561890838778285275aa72da3d4b2d9cbf92d1` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b48.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
