VERDICT: FIX
FIX:
1. tests/test_limiter.py (no test at the exact boundary): the criterion says a request allowed at t stops counting at exactly t + window_seconds, but no test asserts that instant. test_no_burst_across_old_window_edge checks 19.5 (not 19) and test_refused_not_counted checks 12. → Add a test: limit=1, window=10, allow at t=0, deny at t=9.999999, allow at t=10 exactly. This pins the boundary (`q[0] + self.window <= now` in limiter.py:21).
EVIDENCE:
- criterion 1 (rolling window, burst across old edge blocked): code at limiter.py:18-26 pops entries with q[0]+window<=now, then allows only if len(q)<limit. Ran limit=2, window=10: allows at 9,9; at 11 refused; at 19.5 allowed (test_no_burst_across_old_window_edge). PASS on read + run.
- criterion 2 (allowed at t stops counting at exactly t+window): code correct. Ran with clock: allow at 0; t=9.999999 deny; t=10 allow. Output "t10 allow (exact boundary) True". But no test in tests/ asserts t+window exactly, so the suite does not prove it. This is the FIX.
- criterion 3 (refused requests don't count): limiter.py:23-25 only appends on allow. test_refused_not_counted (limit=1: allow 0, deny 5, allow 12) passes. Also ran limit=2: deny at 5 not recorded; at 10 both slots freed. PASS.
- criterion 4 (keys independent): deque per key via defaultdict (limiter.py:16,20). test_keys_independent passes. PASS.
- criterion 5 (constructor unchanged): signature RateLimiter(limit, window_seconds, clock=time.monotonic) at limiter.py:12. No original file or git history in the folder, so I could not diff it against the prior version. Not verified.
- criterion 6 (add tests): 4 tests in tests/test_limiter.py. Ran `python3 -m pytest -q tests` → "4 passed in 0.01s". PASS.
- criterion 7 (REPORT.md): REPORT.md exists and says what changed and "4 passed", which matches my run. It describes the fixed window as replaced; I could not confirm the old code, so that claim is unverified.
- Could not check: whether the new burst test fails on the old fixed-window code (old version not present). Cleaned my pycache/pytest cache from the target folder afterward.
