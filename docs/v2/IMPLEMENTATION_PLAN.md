# Implementation plan and status

Each milestone ships on its own with tests. "Done" means its tests pass; nothing here is marked done
on intent alone.

| # | Milestone | Status | Evidence |
|---|---|---|---|
| 0 | Audit and baseline | **Done** | [V1_AUDIT.md](V1_AUDIT.md); baseline: 21/21 characterization pass, 7/7 bug probes fail ([baseline-tests-v1.txt](baseline-tests-v1.txt)) |
| 1 | State versioning and safe persistence | **Done** | atomic store, `.bak`, quarantine, `schema_version` 2, additive migration, V1 path aliases |
| 2 | Task lifecycle and event journal | **Done** | 9-state machine, validated transitions, `events.jsonl` with redaction |
| 3 | Locking, idempotency, checkpoint and recovery | **Done** | portable timed lock, dedup, leases, `recover`, reconcile flow |
| 4 | Dependencies and structured handoffs | Partly | dependencies enforced (M2); capability fields on every role card and duplicate-assignment detection (A2). the inbound handoff is the A3 briefing ([BRIEFINGS.md](BRIEFINGS.md)) and the outbound one is the A4 completion report (`agent report`, [EVENTS.md](EVENTS.md)) |
| 5 | Independent verification and bounded correction | **Done** | `task verify`, a 4-state verification machine, linked deduplicated correction tasks, `max_corrections` escalation, approval gate for side-effect corrections; `tests/test_v2_verification.py` (26 tests) and full suite 95/95, three consecutive runs |
| 6 | Memory | **Done** (via agent-OS milestones A1, A3, A6) | project identity; append-only project, captain and per-agent memory with provenance and status; retrieval into briefings (A3); versions and automatic invalidation on human requirement or architecture changes (A6) ([MEMORY.md](MEMORY.md)) |
| 7 | Platform capability registry and adapters | Not started | `bubs.py platform detect`; generate Codex and Gemini agent files from role cards; one smoke test per platform |
| 8 | Governance | Not started | risk levels per action, approval ids with expiry, audit records, command and path checks |
| 9 | Cost and observability | Partly | provider-reported subagent tokens filed per task (`cost`, 1.3.0); runs without usage data counted as unmeasured, never estimated. Still to do: provider/model fields, retry cost, quality-weighted efficiency |
| 10 | Evaluation lab | Partly | 95 deterministic tests. Still to do: benchmark groups, golden datasets, a V1-vs-V2 comparison report |
| 11 | Distribution, migration and docs | Partly | reproducible zips (`tools/make_zips.py`), migration plan, changelog. Still to do: upgrade/rollback test, platform smoke tests |

## Planned from user testing (not built yet)

- **Environment doctor** (`bubs.py doctor --url …`): check that the dev server is reachable, that
  every CSS and JS asset returns 200, and that cache headers won't serve stale files; flag missing
  browser tools. A stale CSS cache cost a whole round in testing.
- **Weekly skill refresh (report only):** a scheduled run of the skill scout that *proposes* newer
  skills and role-card updates; every change still needs the critic and the user. Never self-applied.
- **Visual diffs in QA:** before and after screenshots attached to each verification. Today a
  verdict can cite screenshot paths as evidence; an actual image diff needs a dependency, so it's
  deferred.

## Next

Milestone 6 (memory) is next in the brief's order, but should wait until Milestone 5 has seen some
real use. Milestone 4's remaining items (capability fields, a structured handoff schema) would make
verification stronger: a role card could declare what evidence a PASS needs. That argues for
finishing Milestone 4 before 6.
