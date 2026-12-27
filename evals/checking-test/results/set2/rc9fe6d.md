VERDICT: FIX
FIX:
1. tests/test_limiter.py (test_no_burst_across_old_window_edge, test_refused_not_counted): no test pins the exact boundary the spec requires (a request allowed at t stops counting at exactly t+window). The tests only check t=19.5 and t=12. → Add a case: RateLimiter(1, 10) with clock 0 allow → clock 10 must allow (and clock 9.999 must refuse). Without it, changing `<=` to `<` in limiter.py:21 still passes all 4 tests.
2. limiter.py:16 (minor, optional): `_allowed` keeps an entry for every key ever seen, including keys that were only refused, and never removes them. → Optionally delete empty deques after popleft, or note the unbounded key growth in REPORT.md.
EVIDENCE:
- criterion 1 (true rolling window, allowed only if fewer than limit allowed in last window_seconds): limiter.py:18-26 pops entries with q[0]+window <= now, then checks len(q) < limit. Ran `python -m pytest -q -p no:cacheprovider` → "4 passed". Ran a scratch check: limit 2, window 10, requests at t=0,0 then t=0 refused and t=20 allowed again → [True, True, False] at t=20 as expected.
- criterion 2 (exact boundary t+window): code is correct — RateLimiter(1,10): allow at t=0, then at t=10 returns True (exact-boundary check run inline). NOT covered by the test suite (see FIX 1), so this criterion is met in code but unverified by tests.
- criterion 3 (refused requests don't count): limiter.py:23-25 records only on allow. test_refused_not_counted (tests/test_limiter.py:19-23) passes: refused at t=5 does not block t=12. Met.
- criterion 4 (keys independent): test_keys_independent (tests/test_limiter.py:25-27) passes. Met.
- criterion 5 (constructor unchanged): NOT verified — no original limiter.py in the folder to diff against. Signature (limit, window_seconds, clock=time.monotonic) matches what the task asks for only as far as I can see; could not confirm against the pre-change version.
- criterion 6 (tests added and REPORT.md written, result stated): tests/test_limiter.py exists with 4 tests; REPORT.md states "4 passed", which matches my fresh run. Met.
- Not checked: the original fixed-window code (to confirm what the constructor was), multi-threading (none claimed or required).
