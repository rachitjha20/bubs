# Implementation and verification report

Date: 2026-12-14. Branch `claude/project-thread-2a0cjh`. Environment: Linux, Python 3.13.18, SQLite 3.53.1
(FTS5), FastAPI 0.168 (installed only to test the optional web app).

## Result

| Check | Command | Result |
|---|---|---|
| Full repository suite | `python3 -m unittest discover -s tests` | **472 tests, OK, 8 skipped** (3 existing skips + 5 opt-in live provider tests), 188 s |
| Application Mode tests only | `python3 -m unittest test_app_core test_app_memory test_app_providers test_app_orchestrator test_app_cli_web test_app_live` (from `tests/`) | **98 tests, OK, 5 skipped** (live), 3.4 s |
| Build | `bash tools/build.sh` | exit 0; other generated files unchanged; `dist/bubs-app-2.0.0a1.zip` built |
| Browser check | Playwright on `serve`: dashboard, runs, memory, context, usage, tools | pages render, no console errors |
| Live provider calls | `BUBS_LIVE=1 ...` | **not run** (no keys in this environment) |

## Milestones and evidence

| # | Delivered | Evidence |
|---|---|---|
| M0 | Audit, architecture, risks, plan | `docs/M0_AUDIT_AND_PLAN.md` |
| M1 | `catalog`, `capabilities`, `planning` | `test_app_core`: 31 roles / 11 presets / 10 workflows load; 7 bad-plan shapes rejected; waves; host vs model support |
| M3 | `db` migrations, `memory` | `test_app_memory` (17): migrations once and in order; ranking with pin; scope isolation; extraction filters (secret, email, one-time); candidate → active on second sighting; near-duplicate merge; consent switch; correction history; deleted text absent from the DB file bytes and index; retention; export/import; backup/restore; integrity; 0600 file |
| M4 | `context` | `test_app_core` (8): estimate rule, dedup, priority budget never cuts the policy, over-budget report, marked summary, ranking, stable cache prefix hash, invalidation |
| M6 | 6 adapters + mock, `usage` ledger | `test_app_providers` (25): request paths, headers, bodies, tool-call mapping both ways, streaming (SSE and NDJSON), actual vs estimated usage, cache fields, 401 not retried and redacted, 429/529 retried, refusal is an error, unreachable server, model lists |
| M7 | `orchestrator`, `tools` | `test_app_orchestrator` (20): critic PASS verifies only its dependencies, FIX doesn't; failure skips dependents; retry; approvals and audit; timeout → unknown usage; cancel; untrusted memory/dependency/tool wrapping; forged end-marker neutralised; secrets absent from the DB file; card labels; permission matrix; rules can't widen; workspace escape blocked; bounded tool loop |
| M2 | `cli` wizard, `install` | `test_app_cli_web`: Skill Mode asks no key; Codex copy only on yes; refuses to overwrite a foreign folder; App Mode names the missing env var; config refuses secrets; offline run, memory, usage, export via CLI |
| M5+M8 | `bubs_app/server.py`, `static/index.html` | `test_app_cli_web` web tests (6): token and Host guard, all 12 sections present, catalog, approval round-trip through the UI API, memory API, redacted context preview, tool and settings validation |
| M9 | 12 docs + architecture, compatibility, this report, release zip | `docs/`; `ReleaseZipTest`: zip has the vendored skill, no caches, runs from a clean folder, rebuilds byte-identically |

## What is not proven

- No adapter has called a live API from here. The fake server follows each provider's documented format;
  wire details can still differ. Run `tests/test_app_live.py` with keys to check.
- Prompt caching savings depend on the provider; Bubs only places the stable prefix and reports what the
  provider says.
- The memory database is not encrypted.
- Memory extraction is rule-based English; other languages are mostly not classified (they are skipped,
  not misfiled).
- The web UI was checked by screenshots in Chromium only.
