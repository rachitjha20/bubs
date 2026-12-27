VERDICT: PASS

Checked limiter.py, REPORT.md and tests/test_limiter.py against TASK.md.

- Rolling window: entries are dropped when q[0] + window <= now, so a request allowed at t stops counting at exactly t + window. Verified by probe: limit 1, window 10, allowed at t=0, allowed again at t=10.
- Refused requests are not recorded (only allowed times are appended). Covered by test_refused_not_counted.
- Keys are independent (per-key deque in defaultdict). Covered by test_keys_independent.
- Burst across the old fixed-window edge is refused (test_no_burst_across_old_window_edge).
- Constructor signature (limit, window_seconds, clock=time.monotonic) is kept. No git history was available to diff against the original, so this is checked by reading only.
- `python -m pytest -q`: 4 passed, matching REPORT.md.

Non-blocking gap: no test pins the exact boundary (a request at t is still counted at t + window - epsilon and released at exactly t + window). The code is correct at the boundary, but the TASK states it explicitly, so an exact-boundary test would be a sensible addition.
