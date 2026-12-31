# Verification of bubs-app-2.0.0b48.zip

Generated 2026-12-31 08:59 UTC by `tools/verify_bubs_app.py`
from the archive itself (extracted to a clean folder), not from the repository checkout.

| | |
|---|---|
| SHA-256 | `d008853214be8ef097cc2b77578de4351851cef2d2f0b8202205d270f522687c` |
| Source commit | `0e81e09af1800146032abdbe36f57088591eb7c6` (with uncommitted changes in bubs-app/ or bubs-v2/) |
| Python / SQLite | 3.13.18 / 3.55.0 |
| Platform | Linux-6.18.44-fc-v5796-x86_64-with-glibc2.39 |
| Compile | ok |
| Shipped tests (`python -m unittest discover -s tests`) | failures=1, skipped=102: ran 1030, skipped 102 (skips are opt-in live provider tests and checks that need the repository) |
| Wheel | built bubs_app-2.0.0b48-py3-none-any.whl (isolated build environment (installed setuptools failed)); skill True, migrations True, UI True |
| Skill zip (for ChatGPT and Claude.ai upload) | `dist/bubs-v2-skill.zip`: top folder `bubs/`, 134 files, name `bubs`, description 716 chars, matches a fresh build: True |
| Skill zip SHA-256 | `9b0d3d8a4282d3765f10107e9698b5add41ef6f51fc6bfcadc80367c4129aa2d` |

Not covered: live provider calls (need keys and `BUBS_LIVE=1`), browsers other than Chromium, Windows and macOS.
To check this yourself: `sha256sum -c bubs-app-2.0.0b48.zip.sha256`, unzip, then `python3 bubs-app/tools/verify_release.py`.

## Test failures

```
)) for d in sorted(deps))
ResourceWarning: Enable tracemalloc to get the object allocation traceback
.........................................ssss..................................................................................................ss.........................s......s.........s..........sss.................s.....................................ssss..s....s...ss..........................sssssss......s..........F........s...........s............................ssss.....................................................sss...........................s...............sssssssss.....................ssssss..........
======================================================================
FAIL: test_two_critics_give_independent_feedback_and_no_task_is_revised_twice (test_app_synthesis.RevisionTest.test_two_critics_give_independent_feedback_and_no_task_is_revised_twice)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/bubs-release-713tix_q/bubs-app/tests/test_app_synthesis.py", line 276, in test_two_critics_give_independent_feedback_and_no_task_is_revised_twice
    self.assertIn("ca says fix", r["tasks"]["a"]["revision"]["feedback"])
    ~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 'ca says fix' not found in 'VERDICT: FIX\n1. cab says fix'

----------------------------------------------------------------------
Ran 1030 tests in 246.931s

FAILED (failures=1, skipped=102)

```
