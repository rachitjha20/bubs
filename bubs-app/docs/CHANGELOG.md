# Changelog (Bubs app)

## 2.0.0a2 (2026-12-14): hardening after the 2.0.0a1 audit

Safety and correctness
- Installer replaces only folders carrying Bubs's install marker, backs up the old copy, and refuses
  foreign skills (even with a `SKILL.md`), plain folders, files and symlinks. `restore()` puts a backup back.
- Memory switches live only in the database; a restart or `config.json` can no longer turn memory back on
  or learning off. Legacy values are imported once.
- Delete checkpoints and truncates the write-ahead log (deleted text was left there in a1); new privacy
  purge; docs now separate deletion from forensic erasure.
- `memory wipe` asks you to type DELETE (or `--yes`) and shows the count first.
- Memory import validates every entry before writing and is all-or-nothing.

Reproducible engineering
- The app tests moved to `bubs-app/tests/` and ship in the zip; the zip test runs them from the extracted
  zip. `tools/verify_release.py` (in the zip) and `tools/verify_bubs_app.py` (repository) produce a
  checksum and a verification report tied to the exact archive. CI workflow for Linux, macOS, Windows.

Behaviour
- The context cache is now used by the orchestrator, invalidated by any memory change.
- Team size triage: solo, duo, squad or full; presets are trimmed unless `full`.
- Feedback on runs and opt-in run summaries become reviewable memory.
- Budget subtracts tool definitions and records over-budget tasks; docs call it an estimate.
- Gemini CLI listed in the wizard (prints the install command) and the capability model.
- Streaming documented as adapter-only.

## 2.0.0a1 (2026-12-14)

First release of Application Mode, alongside the unchanged Skill Mode package.

- Standard-library core: skill catalog, runtime capability model, plan validation and wave scheduling.
- SQLite + FTS5 memory: 6 categories, extraction pipeline, candidate policy, lifecycle, consent and
  retention, export/import, backup/restore, integrity checks, secure delete.
- Context optimiser: dedup, summaries, ranking, priority budget, cache-aware split, invalidation.
- Provider adapters: OpenAI, Anthropic, Gemini, Ollama, LM Studio, OpenAI-compatible, offline mock.
- Orchestrator: approvals, retries, timeouts, cancellation, tool loop, tracing, critic verification.
- Tool registry: permission levels and modes, per-tool rules, audit trail.
- Usage ledger labelled actual / estimated / unknown.
- Install wizard and command line; optional FastAPI web app with 12 sections.
