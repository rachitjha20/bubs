# Changelog (Bubs app)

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
