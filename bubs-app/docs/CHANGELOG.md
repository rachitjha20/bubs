# Changelog (Bubs app)

## Unreleased (on top of 2.0.0a7): provider correctness and privacy

- Gemini: tool-calling turns are replayed with the model's original parts, so Gemini 3+ thought signatures
  survive; all function responses for one step go in one content; ids are echoed only when Gemini gave them.
- Gemini streams raise on an `error` payload and on a `SAFETY` finish, as `generate` does. Default model
  `gemini-3.5-flash` when none is set.
- Gemini web search: new `web_search` setting (off by default) adds the `google_search` tool; with Bubs's
  tools it also sends `includeServerSideToolInvocations` + `VALIDATED` (a Gemini preview feature).
  Server-side `toolCall`/`toolResponse` parts are replayed verbatim with their signatures. Queries and
  source links are traced as `web_search`; Google's Search Suggestions widget is not rendered.
- OpenAI: `store: false` on every Responses request; `include: ["reasoning.encrypted_content"]` with the
  model's output items (reasoning, message, function calls) replayed verbatim on the next tool step. A
  refused `include` is dropped once per model; a refused `store` stops with a config error.
- Ollama: `options.num_ctx` on every request, sized from budget + output and capped by the model's
  `/api/show` context length (or the new `num_ctx` setting). A smaller window lowers the input budget,
  is reported in the Context view and traced as `context_window`. `doctor` has a `context` block.
- `Result.provider_data` carries opaque replay data; the orchestrator keeps it in memory and never traces
  or stores it. New tests: `tests/test_app_provider_correctness.py` (fake servers only, no live calls).

## 2.0.0a7 (2026-12-14): no-replace publish, after the 2.0.0a6 audit

- New `bubs_core.fsutil.publish_new`: a hard link (atomic, fails if the name exists), or, only where the file
  system can't make hard links, an exclusive-create (`O_CREAT | O_EXCL`) copy. The check-then-rename
  fallback is gone: on POSIX `rename` replaces, so a file created between the check and the rename was lost
  (reproduced by the audit on 2.0.0a6).
- Only "links unsupported" errors use the fallback; permission, I/O, full-disk and read-only errors fail
  closed with nothing written at the destination.
- Backups and `skill-zip` without overwrite both use it.

## 2.0.0a6 (2026-12-14): collision-safe staging, after the 2.0.0a5 audit

- Backup, restore, the skill zip and config saves stage into a new file created exclusively under a unique
  hidden name (`mkstemp`), never `<file>.part`. An unrelated file at an old predictable name is not opened.
- A backup refuses an existing destination or `<file>.json` manifest, publishes the database with an
  exclusive hard link (check-then-rename where links aren't available), writes the manifest with exclusive
  create, and withdraws its own file if the manifest name was taken meanwhile. Staging is removed on every
  failure.
- `skill-zip --out` and `memory export FILE` refuse to overwrite an existing file.

## 2.0.0a5 (2026-12-14): backup, restore and upgrade safety

- `bubs backup` (online, consistent, integrity-checked, 0600, manifest with checksum; never overwrites),
  `bubs backup --list`, `bubs restore FILE` (typed RESTORE; verifies, upgrades a staged copy, keeps the
  current database as a pre-restore backup, then swaps; nothing changes if any check fails).
- Restore refuses garbage, truncated files, other SQLite files, backups from a newer release and backups
  whose checksum no longer matches their manifest.
- An older Bubs refuses to open a database written by a newer one, and leaves it byte-for-byte unchanged.
- Upgrade tests open real databases written by 2.0.0a1, a2 and a3 (fixtures made from those releases' code)
  and check memories, the search index, runs, memory switches and tool rules; a failing migration rolls back.
- `MemoryStore.backup/restore` now use the checked path.

## 2.0.0a4 (2026-12-14): run concurrency, after the 2.0.0a3 audit

- The web API reserves the run slot under a lock before planning: two simultaneous starts give exactly one
  run and one 409. A planning or validation failure releases the slot.
- The orchestrator refuses a second concurrent run itself (CLI included), so a new run can no longer clear
  another run's cancel.
- Cancel is scoped to a run id and checked under the same lock; a cancel during planning is applied when
  that run starts; a cancel for any other run changes nothing.
- The UI and docs say what cancel does: nothing new starts, an action already under way may still finish
  and is not rolled back.

## 2.0.0a3 (2026-12-14): hardening after the 2.0.0a2 follow-up audit

Safety and correctness
- Cancel and timeout now stop tool use. Bubs checks before each provider call, after each response and
  before each tool call; a stop token reaches tool execution and every approval wait. A timed-out task is
  abandoned at once instead of being waited on, and its late results are discarded.
- Approvals accept only a JSON boolean `true`. The web API returns 400 for strings, numbers or null.
- Per-tool rules are saved in the database and reloaded on start.
- A finished run no longer reads as done in the web API before its Bubs Card is stored (found by macOS CI).
- Tool and settings requests are validated whole (fields, modes, providers, numeric ranges, loopback host)
  before anything is applied; a bad request changes nothing.

Release
- The standalone upload zip `bubs-v2-skill.zip` ships inside the app zip (`bubs-app/dist/`) and as its own
  asset with a checksum. It is built deterministically by `bubs_core.skillzip`, and the verifier checks the
  layout (one top folder, `SKILL.md`, `name`, `description`) and that it matches a fresh build.
- `python -m bubs_core skill-zip` writes one anywhere; the wizard prints the exact path, or offers to write it.
- The Gemini CLI route is labelled unverified, and the docs say it installs the V1 extension.

Estimates
- Token estimates count non-ASCII characters as whole tokens, so Hindi and other non-Latin text is no
  longer undercounted. Still an estimate, still labelled so.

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
