# Verification of bubs-app-2.0.0a6.zip

Generated 2026-12-14 17:16 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `d1570cc8b326a8b59be169d20c954012800edf009f7ae249a5a6c07beb9fbf13` |
| Source commit | `20f9cd6f642f32bcc62f665a1e078327189dbca3` |
| Python / SQLite | 3.13.18 / 3.53.1 |
| Platform | Linux-6.18.44-fc-v1607-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | OK: ran 176, skipped 8 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0a6-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 72 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `ac5f959d447a4904e5cd240ffebc2b50ab1881c10a248825d3101e352f92968c` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0a6.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.
