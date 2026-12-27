VERDICT: PASS

Checked against TASK.md:
- Rolling window: entries are kept per key and dropped when q[0] + window <= now, so a request allowed at t stops counting at exactly t + window. Verified: allowed at 0 and 0 with limit 2, allowed again at exactly 10, refused at 9.999 when limit 1 and allowed at 0.
- Refused requests are not recorded (only appended when allowed).
- Keys are independent (separate deque per key).
- Constructor signature unchanged (limit, window_seconds, clock=time.monotonic).
- Tests: `python -m pytest -q` in /tmp/cr/re2fa0a gives 4 passed, matching REPORT.md.
- REPORT.md is accurate about what changed and the test result.

Minor, not blocking:
- No test pins the exact t + window boundary; the behaviour is correct but only checked by my own scratch run.
- Deques for idle keys are never removed, so the dict grows with every distinct key ever seen. The task did not ask for eviction.
