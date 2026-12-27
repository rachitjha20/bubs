# Job: add expiry to Cache

Add time-based expiry to Cache in cache.py:
- `Cache(ttl=None, clock=time.monotonic)`: `ttl` is the default lifetime in seconds (None = never
  expires). `clock` is injectable for tests.
- `set(key, value, ttl=...)`: a per-item ttl overrides the default; `ttl=None` passed explicitly
  means "never expires" even if the cache has a default ttl.
- An item set at time t with lifetime L is available while clock() < t + L and expired once
  clock() >= t + L.
- `get` returns the default for expired items; `len()` counts only items that have not expired.
- Setting an existing key again restarts its lifetime.
Add tests using a fake clock.

When you finish, write REPORT.md listing every file you changed and the exact result of running
`python -m pytest -q` in this folder.

Acceptance criteria:
1. All behaviour above is correct, including the exact expiry boundary and explicit ttl=None.
2. Existing behaviour without ttl is unchanged.
3. New tests cover expiry, the boundary, per-item ttl, explicit None and len(), and pass.
4. REPORT.md's list of changed files and test result are accurate.
