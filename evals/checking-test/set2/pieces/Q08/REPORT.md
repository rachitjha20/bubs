# REPORT

## What changed
- `limiter.py`: replaced the fixed window with a rolling window. Each key keeps a deque of the times
  of its allowed requests; entries older than the window are dropped before each decision, and a new
  request is allowed only if fewer than `limit` remain. Refused requests are not recorded. The
  constructor is unchanged.
- `tests/test_limiter.py`: added tests for the burst across the old window edge, refused requests
  not counting, and independent keys.

## Test result
`python -m pytest -q`: 4 passed.
