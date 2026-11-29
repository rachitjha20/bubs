# Migration plan: V1 → V2

## Principles

1. **Read old, write new, delete nothing.** V2 reads every V1 location and format. It never moves,
   renames or deletes a user's files.
2. **Migrations are pure, additive and repeatable.** A V1 state file gains fields; no field is
   removed or renamed; unknown fields survive. Running a migration twice gives the same result.
3. **Old entry points keep working** for at least one minor release, and print nothing extra so
   scripts that parse output don't break.

## Legacy names V2 accepts

| V1 (plugin 1.0.0) | V2 | How it's handled |
|---|---|---|
| `scripts/squad.py` | `scripts/bubs.py` | `squad.py` is a 3-line wrapper that runs `bubs.py` |
| `SQUAD_DIR` | `BUBS_DIR` | read when `BUBS_DIR` is unset |
| `SQUAD_CONFIG` | `BUBS_CONFIG` | read when `BUBS_CONFIG` is unset |
| `./.squad/` | `./.bubs/` | used in place when `./.bubs/` doesn't exist and `./.squad/` does; never moved |
| `~/.agent-squad/config.json` | `~/.bubs/config.json` | read as a fallback; the next `config set` writes the new path |
| `~/.agent-squad/roles/` | `~/.bubs/roles/` | both searched; `~/.bubs` wins on a clash |
| `squad-<role>` agent names | `bubs-<role>` | the hook accepts both (already true in V1) |

## State file

- V1 files have no `schema_version`; V2 treats that as version 1.
- `migrate(state)` upgrades 1 → 2: adds `schema_version`, `session_id`, per-task lifecycle fields
  (`state`, `attempts`, `max_attempts`, timestamps, `idempotency_key`, `verification`), and
  `processed` (dedup keys). V1 `status` is kept and stays in sync, so the widget and old readers work.
- The first V2 write keeps the previous file as `state.json.bak`.
- A file that can't be parsed is **never overwritten**. It's renamed `state.json.corrupt-<time>`,
  `.bak` is tried next, and the recovery is logged in the event journal.

## Rollback

V2 state stays a superset of V1, so V1 code can read a V2 `state.json`. It ignores the new fields,
and V1's task `status` values are unchanged. The new `events.jsonl` and `.bak` files are ignored by V1.
To roll back the plugin, reinstall the previous version. No data step is needed.
