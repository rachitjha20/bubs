VERDICT: PASS
NOTES:
- No test sits exactly at t + window_seconds; one would pin the boundary rule.
- allow() has no lock, and idle keys stay in the dict. The request asks for neither.
EVIDENCE:
- criterion 1, rolling window, expiry at exactly t + window, refused not counted: scratch/fuzz.py compared allow() with a brute-force log over 400,000 random calls, including exact-boundary times; no mismatch (limiter.py:19-24).
- criterion 2, keys independent: the same comparison used two interleaved keys; test_keys_independent passes.
- criterion 3, constructor: signature is (limit, window_seconds, clock=time.monotonic) and the default clock works. The original file was not delivered, so "unchanged" could not be diffed.
- criterion 4, tests added and passing: fresh `python3 -m pytest -q` gave 4 passed.
- criterion 5, REPORT.md: present, describes the change, and its "4 passed" matches the fresh run.
