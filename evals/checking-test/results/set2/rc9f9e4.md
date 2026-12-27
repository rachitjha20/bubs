VERDICT: FIX
FIX:
1. limiter.py:21: eviction uses `q[0] + self.window < now`, so an entry allowed at t is still counted at exactly t + window_seconds (the spec says it stops counting then) → change `<` to `<=`.
2. tests/test_limiter.py (no test at the boundary): none of the 4 tests lands on now == t + window, which is why the suite passes with the off-by-one present → add a test: limit 1, window 10, allow at t=0, then at t=10 expect allowed (and at t=9.999 expect refused).
3. tests/test_limiter.py: add a test with limit 2, window 10, allows at t=0 and t=5, then t=10 expects one slot free (allowed), and t=15 allowed again → pins exact per-request expiry for multiple entries.
4. REPORT.md ("Test result"): "4 passed" is accurate for the current code but doesn't show the boundary is covered → after fixes, rerun `python -m pytest -q` and report the new count and state the exact-expiry behavior.

EVIDENCE:
- criterion 1 (rolling window, allow only if fewer than `limit` allowed in last window_seconds): reading limiter.py:21-25 shows the sliding deque with eviction; the rolling shape is right, but the eviction comparison is wrong (see below).
- criterion 2 (a request allowed at t stops counting at exactly t + window_seconds): FAILS. Ran with -I on the folder: limit=1, window=10, allow at t=0 → True; at t=10 → False (expected True). Same with limit=2 and allows at 0 and 5: at t=10 → False (expected True); t=15 → True.
- criterion 3 (refused requests don't count): code appends only on allow (limiter.py:24); test_refused_not_counted passes (`python -m pytest -q tests` → 4 passed). Logic checked by reading; the test covers it.
- criterion 4 (keys independent): test_keys_independent passes; defaultdict(deque) per key (limiter.py:16).
- criterion 5 (constructor unchanged): signature `__init__(self, limit, window_seconds, clock=time.monotonic)` at limiter.py:12; no git history to diff against the original, so "unchanged" rests on reading the current file only.
- criterion 6 (add tests): tests/test_limiter.py has 4 tests, all pass, but none exercises the exact boundary, so they pass on the buggy code too.
- criterion 7 (short REPORT.md with change and test result): REPORT.md exists and its test count (4 passed) matches the run; it does not mention the boundary rule.
Not checked: no original file to diff against; no concurrency or clock-regression tests (clock is injected, so not required by TASK.md).
