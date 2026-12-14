# Contributing

- The core (`bubs_core`) stays standard-library only. New dependencies go behind an optional extra.
- Roles, workflows and presets are edited in the skill sources (`tools/v2-text/`, the role cards), never
  copied into the app. Rebuild with `bash tools/build.sh`.
- Schema changes: add `bubs_core/migrations/00N_name.sql`; never edit a shipped migration.
- A new provider: subclass `Provider` with `headers`, `build`, `parse`, `stream_events`; add it to the
  registry; add a test class in `tests/test_app_providers.py` using `FakeAPI` with the provider's
  documented request and response shapes.
- Tests live in `bubs-app/tests/` and ship in the release zip. From `bubs-app/`:
  `python3 -m unittest discover -s tests`. They must pass offline with no keys. Live tests go in
  `tests/test_app_live.py` behind `BUBS_LIVE=1`.
- Release: `python3 tools/verify_bubs_app.py` (from the repository) builds the zip, writes its SHA-256 and
  verifies the zip itself in a clean folder. `bubs-app/tools/verify_release.py` does the in-folder part
  and is what CI and recipients run.
- Don't claim what wasn't run: no invented usage numbers, no "verified" without a separate check.
