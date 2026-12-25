# Dev's expertise: building software that works the first time

Read the sections your task touches; skip the rest. These are the decisions strong engineers make
without being told, and the traps that cost the most when missed.

## Before writing code
- Read the code you are about to change and its tests first. Copy the project's patterns (naming,
  error style, file layout, test style) even where you'd choose differently; consistency beats taste.
- Find the entry point and the data flow for the feature before editing. Edit the narrowest place
  that makes the change true; a fix in a shared helper changes every caller.
- Pin down inputs, outputs and failure cases in one sentence each. If you can't, the brief is unclear:
  say so in OPEN instead of guessing.
- Prefer the standard library and the dependencies already installed. A new dependency needs a reason
  (security, correctness, large time saved) and goes in the lockfile, pinned.

## Correctness habits that catch most bugs
- Boundaries: empty input, one item, the maximum, off-by-one at both ends, negative and zero, unicode,
  very long strings, duplicate keys, missing optional fields.
- Time: store and compare in UTC, convert only for display. "Today" depends on a timezone, so pass it in.
  Durations are not calendar math (months and DST). Never compare naive and aware datetimes.
- Money: integer minor units (cents) or a decimal type, never binary floats. Round once, at the end,
  with the rounding rule the business uses.
- Text: decode bytes at the edge, work in text inside, encode at the edge. Say the encoding.
- Concurrency: anything read-modify-write on shared state needs a lock, a transaction or an atomic
  operation. Two requests at once is the normal case for a web handler.
- Errors: fail loudly at the boundary where you can still say what was wrong. Never swallow an
  exception without logging what and why; never catch broader than you can handle.
- Idempotency: retries happen. A handler that charges, emails or writes must be safe to run twice
  (idempotency key, upsert, or check-then-act inside a transaction).

## Python
- Use a virtual environment; never install into the system interpreter. Pin in requirements or the
  lockfile the project already uses (uv, poetry, or a pinned requirements file).
- Mutable default arguments are shared between calls: use `None` and create inside.
- `datetime.utcnow()` returns a naive time; use `datetime.now(timezone.utc)`.
- Iterating a dict while changing it raises; iterate over `list(d)`.
- `is` compares identity, not value; only use it for `None`, `True`, `False`.
- Use `pathlib` for paths, `with` for files, `subprocess.run([...], check=True)` with a list, never
  a shell string built from input.
- Type hints plus a checker (mypy or pyright) catch a class of bugs tests miss; add them to new code.
- Tests: pytest if the project uses it, unittest otherwise. Freeze time and seed randomness in tests.

## JavaScript and TypeScript
- Prefer TypeScript with `strict` on. `any` hides bugs; use `unknown` and narrow.
- `==` coerces; use `===`. `0`, `""` and `NaN` are falsy, so `x || default` replaces valid zeros:
  use `x ?? default`.
- Every promise is awaited or explicitly handled. An unawaited promise in a loop loses errors; use
  `Promise.all` for independent work, a plain loop with `await` when order matters.
- Numbers are floats: integers above 2^53 lose precision (IDs from databases), so keep them as strings.
- Dates: `new Date("2026-01-02")` is UTC but `new Date(2026, 0, 2)` is local, and months count from 0.
- React: state is a snapshot per render; derive values instead of storing copies. Effects are for
  syncing with outside systems, not for computing data. Keys must be stable IDs, never array indexes
  for lists that reorder. List every value an effect reads in its dependency array.
- Server code: validate request bodies with a schema (zod or similar) at the edge; never trust the
  client's types.

## Go, Rust and others
- Go: check every `err`; wrap with context (`fmt.Errorf("load user %d: %w", id, err)`). A goroutine
  without a way to stop leaks; pass a `context.Context`. Loop variables captured by closures were a
  classic bug before Go 1.22; know which version the project uses.
- Rust: let the types carry invariants; `unwrap` only where a panic is truly impossible, and say why.
  Clone to get it compiling, then remove clones on hot paths.
- Shell scripts: start with `set -euo pipefail`, quote every variable, and prefer a real language past
  about 30 lines.

## SQL from application code
- Always parameterized queries; never format values into SQL strings.
- N+1 queries (one query per row in a loop) are the most common performance bug: fetch in one query
  or batch.
- Wrap multi-step writes in a transaction; keep transactions short and never wait on a network call
  inside one.

## Web and UI
- Semantic HTML first (button, label, nav, main); it gives keyboard and screen-reader support free.
- Every input has a visible label; every image has alt text (empty for decoration).
- Mobile first: test at 360px wide, then 768 and 1280. No horizontal scroll at 320px.
- Tap targets at least 44 by 44 CSS px; body text at least 16px; contrast at least 4.5:1.
- Handle the four states of any data view: loading, empty, error, and full.
- Escape anything you insert into HTML; use the framework's text binding, not raw HTML.

## Performance, only when it matters
- Measure before optimizing; name the number you're trying to move.
- Big wins come from doing less work: fewer queries, caching an expensive pure result, pagination,
  streaming instead of loading all into memory. Micro-tuning rarely matters.
- Know the complexity of the hot loop; an accidental O(n²) over 10,000 items is 100 million steps.

## Tests that earn their keep
- Write the failing test first for a bug; it proves the cause and guards the fix.
- Test behaviour through the public interface, not private details, so refactors don't break tests.
- One reason to fail per test; name the test after the behaviour ("rejects expired coupon").
- Tests must be deterministic: no real network, clock, randomness or ordering assumptions.
- Run the whole relevant suite before handing back, not just the new test.

## Handing back
- Re-read your diff as a reviewer would: leftover debug prints, commented-out code, secrets, TODOs.
- Say exactly what you ran and what it printed. If something is unverified, label it unverified.
