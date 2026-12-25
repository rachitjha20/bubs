# Verification of bubs-app-2.0.0b7.zip

Generated 2026-12-25 11:54 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `767375de18cdd7999b87a569abeb933fd9c60d9ae33c71220f69a541dfb11dcb` |
| Source commit | `f995466d06977fc35be271d763fa4395fe645cc3` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | failures=1, skipped=51: ran 562, skipped 51 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b7-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 108 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `3183003aa5739bca68f443d78917e4551b92c5e849d16dc12118d9a177b8b760` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b7.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.

## Test failures

```
d: stop. Say in OPEN what you learned; a third guess costs more than a conversation.\n- Slow code: measure first and name the number. Do less work (fewer queries, batch, paginate, stream)\nbefore tuning anything.\n- Money: integer minor units or a decimal type, rounding once at the end with the business\'s rule.\nTime: UTC inside, the user\'s zone only for display, "today" taken as an argument so tests can fix it.\n- A handler that charges, sends or writes must be safe to run twice (idempotency key or upsert).\n\n## Before you hand back\n- Run the whole relevant test suite, not only the new test, and one deliberate bad input.\n- Read your diff as a reviewer: debug prints, commented-out code, secrets, unrelated reformatting.\n- UI: look at 360, 768 and 1280 wide; nothing scrolls sideways at 320; tap targets 44 px; body text\n16 px; contrast 4.5:1. Measure these, don\'t eyeball them.\n- CHECKED holds the exact command and the line of output that shows it passed. Anything you didn\'t run\nis labelled unverified.\n\n## Framework packs\n- Laravel project (an artisan file, laravel/framework in composer.json): also read\n`expertise/developer-laravel.md` before you start.[{"role": "user", "content": "## Task\\nROLE: developer  TASK: a  MODE: independent\\nGOAL: Bake and build\\nDO: fix the date bug\\nCHECK: \\nRETURN: as your role card says; be brief."}]'

----------------------------------------------------------------------
Ran 562 tests in 52.040s

FAILED (failures=1, skipped=51)

```
