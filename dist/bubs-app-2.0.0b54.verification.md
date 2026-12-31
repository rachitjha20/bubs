# Verification of bubs-app-2.0.0b54.zip

Generated 2026-12-31 12:11 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `15fb358d0bbaac894c6ef68284debdf4103ce2ecf88a9d39213eb5d297dde0eb` |
| Source commit | `094ddb5c7b77f3eb2bf221126d68fbfea0bc19da` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | errors=1, skipped=12: ran 1182, skipped 12 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b54-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 115 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `07d5ee310fbf1fd7aba161fd60ae0bb7cd898fb7f28460ac02869cacd2a8801d` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b54.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.

## Test failures

```
 at 0x7f02dd0d13f0>
  self.model_tiers = {k: v for k, v in (model_tiers or {}).items() if v}
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/tmp/bubs-release-6vp3dkz8/bubs-app/bubs_core/orchestrator.py:195: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7f02dce72f20>
  self.model_tiers = {k: v for k, v in (model_tiers or {}).items() if v}
ResourceWarning: Enable tracemalloc to get the object allocation traceback
.........................................
======================================================================
ERROR: test_ai_pictures_only_from_the_request_never_a_sent_plan (test_app_look_photos.WebApp.test_ai_pictures_only_from_the_request_never_a_sent_plan)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/bubs-release-6vp3dkz8/bubs-app/tests/test_app_look_photos.py", line 233, in test_ai_pictures_only_from_the_request_never_a_sent_plan
    rid = self.c.post("/api/runs", headers=self.h, json={"goal": "a site for my yoga studio",
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
                                                         "ai_pictures": True}).json()["id"]
                                                         ~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^
KeyError: 'id'

----------------------------------------------------------------------
Ran 1182 tests in 316.005s

FAILED (errors=1, skipped=12)

```
