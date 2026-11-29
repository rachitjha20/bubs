# Changelog

## Unreleased: A6, versions and invalidation

### Added
- `bubs.py memory versions`: requirements, architecture, project, per-scope and task-graph versions,
  computed from the log and the ledger.
- When a human adds or supersedes a requirement or architecture record, agents' older next actions
  go stale and their older affected records (decisions, findings, statuses; plus files and test
  results for architecture changes) become `needs_review`. Nothing is deleted, human records are never
  touched, agents can't trigger it, and task-scoped changes stay within their task.
- `bubs.py memory confirm <id>`: re-check a flagged record and keep it.
- Briefings: `[re-check: … changed]` tags, the agent's own decisions, a one-time "CHANGED since your
  last briefing" line, and a "Re-plan" next action after a change.
- `tests/test_a6_invalidation.py` (14 tests).

## A5: real wakers (opt-in), commit 76d2dad

### Added
- `waker: claude-hook`: the SessionStart, UserPromptSubmit, PostToolUse(Agent) and Stop hooks hand
  pending wake requests to the open Claude Code session as `additionalContext`. Once per request,
  re-offered after `wake_redeliver_after` if unacknowledged, 5 attempts at most. Opt-in
  `wake_on_stop` keeps a session going for high or critical requests, never when
  `stop_hook_active` is set.
- `waker: claude-headless`: `claude -p` with `--resume` of the Captain's session, a dollar budget,
  a timeout, an hourly rate limit, and tools limited to Read/Grep/Glob plus this project's bubs.py
  (`--permission-prompts none`). Records session id, provider token usage and cost; failures are
  recorded and retried. `--max-turns` is optional because not every CLI version lists it.
- `dispatch --watch SECONDS [--max-runs N]`: an optional lightweight dispatcher loop.
- `setup --waker …`, with a cost warning for headless.
- A SessionStart hook, and a 10 s timeout on every plugin hook.
- `tests/test_a5_wakers.py` (19 tests, using `tests/fake_claude.py`) and a live test, skipped
  unless `BUBS_LIVE=1`.

## A4: events, Captain cycle and dispatcher, commit 70e30ce

### Added
- Event registry (brief §8.4 types, `CUSTOM_*`, and the kernel events that need the Captain), each
  with a priority and a wake flag. Progress never wakes; critical always does; config `wake_threshold`.
- `bubs.py event emit`, `dispatch [--waker none|outbox]` and `wake list|show|ack`. The dispatcher is
  one-shot and keeps a cursor into the journal: one open wake request per project, each event
  batched at most once, delivery at least once with acknowledgement by id, bounded retries, no
  self-wake loops.
- Captain states and `captain wake|decide|dispatch|sleep|fail|status`. `wake` shows the batch to
  review; `sleep --ack --note` checkpoints into captain memory and acknowledges.
- `agent report`: a structured completion report. It completes the task as unverified (never
  verifies), stores files and tests in agent memory, emits AGENT_TASK_COMPLETED/FAILED, and the
  session goes IDLE.
- `tests/test_a4_events.py` (22 tests), including injected crashes before and after delivery.

### Fixed (found while building A4)
- A wake request whose delivery failed was only retried when new events arrived.

## A3: startup briefings, commit f16f5f2

### Added
- `bubs.py brief <task> [--session S] [--budget N] [--instruction …] [--json]`: a compact briefing
  in 16 sections, built from the task ledger, project memory and the agent's own memory, with no
  conversation history. A restored agent gets its own notes back.
- Every memory item shows its status and author. Only human-entered records count as user
  instructions, so agent-stored text can't pose as one.
- Token cap (config `briefing_budget`, default 1500, estimated): drops the oldest low-priority
  items first, and never drops the task, criteria, user decisions or the next action.
- Context versions are recorded on the session (`last_briefing`) and in the journal (no text).
- `SKILL.md` §4 tells the manager to use `brief` for registered tasks.
- `tests/test_a3_briefing.py` (14 tests).

## A2: agent registry and lifecycle manager, commit 8f056fe

### Added
- `bubs.py agent spawn|run|block|idle|checkpoint|shutdown|fail|list|show|select`: agent sessions
  with 10 validated lifecycle states. They reuse a free session, then restore a dormant one, then
  retry a failed one (bounded), then create one. No duplicate agents per task.
- Every lifecycle event is marked `actual` (the host really started or ended it, e.g. Claude Code
  subagents seen by the hooks) or `logical` (record only).
- Shutdown, failure and max-runtime checkpoint into the agent's memory and hand unfinished tasks back
  through the recovery rules; an assignment is never dropped.
- Limits with conservative defaults: `max_concurrent_agents` 4, `max_agents_per_capability` 2,
  `max_agents_per_project` 12, `agent_idle_timeout` 900 s, `agent_max_runtime` 3600 s,
  `max_spawn_retries` 2. `recover` enforces the idle and runtime limits.
- `capabilities:` on all 23 role cards, and capability-based `agent select` (minimal set cover).
- `tests/test_a2_agents.py` (26 tests).

## A1: project identity and project memory, commit 2dfb032

### Added
- `bubs.py project [show|fork]`: a stable project id that survives moving or renaming the folder,
  a git fingerprint (root commit, credential-free remote), a warning for copied projects, and `fork`.
- `bubs.py memory add|list|show|supersede|stale`: append-only memory in three scopes (`project`,
  `captain`, `agent:<id>`), with kind, status, provenance, confidence, tags, task link and expiry.
  Only humans can record or replace user decisions; agent entries start unverified; other
  projects' records are never shown; secrets are redacted; the journal never stores memory content.
- `tests/test_a1_memory.py` (23 tests).

### Fixed
- An append after a torn last line in `events.jsonl` landed on the same line, so the next valid
  event was lost. Appends now start on a fresh line (regression test added; it fails on the
  previous kernel).

## Milestone 5: independent verification and self-correction, commit 7c258bb

### Added
- `task verify T1 --by <agent> --pass --evidence <ref>` / `--fail --reason … [--criterion …]`. Exactly
  one verdict; the verifier must differ from the task's agent (`--by human` is allowed); a PASS needs
  evidence. Every verdict is kept in `verification.history`.
- Verification states: `unverified`, `verified`, `rejected`, `correction_pending`.
- A FAIL opens one linked correction task (`T1.c1`) for the original agent, carrying the failed
  acceptance criteria. Passing it verifies the original. No duplicate corrections; at most
  `max_corrections` (config, default 2; or `task add --max-corrections`), then the task escalates
  to a human.
- `task add --accept "<criterion>"` (repeatable).
- `task approve` / `task deny`: corrections of `--side-effects` tasks wait for a human.
- The report marks verified ✓, rejected ✗ and correction-pending ↻ tasks; `task list` shows verification.
- The critic role and `SKILL.md` now record verdicts with `task verify`.

### Changed
- `task reconcile --outcome done` no longer sets verification to `reconciled` (a human saying
  "it happened" isn't a quality check). It now sets `verification.reconciled: true` and leaves the
  status `unverified`. Existing `reconciled` records are migrated the same way.

## V2 reliability kernel (Milestones 0–3), commit 3311ef5

### Fixed
- A corrupt or torn `state.json` was silently replaced by an empty session. It's now quarantined and
  restored from `state.json.bak`.
- Adding a task with an existing id created a duplicate. It's now a no-op, or refused if the title differs.
- `init` without `--budget` crashed after writing state.
- The Claude Code hook could exit with an error, or wait forever on the lock. It now always exits 0
  and waits at most 2 s.
- No locking on Windows. A portable timed lock is now used on every OS.
- V1 (plugin 1.0.0) users lost access to their data after the rename. `scripts/squad.py`,
  `SQUAD_DIR`, `SQUAD_CONFIG`, `./.squad/`, `~/.agent-squad/config.json` and `~/.agent-squad/roles/`
  work again.
- `init` wiped the previous session. It's now archived to `.bubs/sessions/`.
- Distribution zips changed on every build. They're now byte-reproducible.

### Added
- Task lifecycle with 9 validated states: `task start`, `heartbeat`, `cancel`, `reconcile`, `list`,
  `show`, plus `fail --retry` with bounded attempts, failure categories, deadlines, leases, and
  dependency enforcement.
- `recover`: handles interrupted and overdue tasks. Tasks with side effects go to a human instead
  of being retried blindly.
- Append-only execution journal `.bubs/events.jsonl` with secret redaction, and the `events` command.
- `schema_version` 2 with an additive, repeatable migration from V1.
- Hook deliveries are deduplicated, and token counts are labelled provider-reported or estimated.
- `tests/`: 69 deterministic tests (95 with Milestone 5) (`python3 -m unittest discover -s tests`).
- `docs/v2/`: audit, architecture, compatibility matrix, migration plan, implementation plan, reliability.

### Unchanged
All V1 commands, flags, output formats, agent ids, config keys, widget endpoints and install paths.

## 1.0.0
First release: Bubs skill, 23 roles, team presets, quick-start skills, Claude Code plugin, Gemini
extension, upload zips.
