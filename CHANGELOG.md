# Changelog

## Unreleased: V2 reliability kernel (Milestones 0–3)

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
- `tests/`: 69 deterministic tests (`python3 -m unittest discover -s tests`).
- `docs/v2/`: audit, architecture, compatibility matrix, migration plan, implementation plan, reliability.

### Unchanged
All V1 commands, flags, output formats, agent ids, config keys, widget endpoints and install paths.

## 1.0.0
First release: Bubs skill, 23 roles, team presets, quick-start skills, Claude Code plugin, Gemini
extension, upload zips.
