# Project identity and memory (milestone A1)

Implemented in `skills/bubs/scripts/bubs_memory.py` (standard library only), using the kernel's
lock, durable appends and redaction. Tests: `tests/test_a1_memory.py`.

## Project identity

`bubs.py project` shows it, creating it on first use, in `<state dir>/project.json`:

| Field | Meaning |
|---|---|
| `project_id` | `p-` + 16 random hex characters, created once. **This** is the identity, not the folder name |
| `git` | root commit (stable across clones and moves) and `origin` URL with credentials stripped, when it's a git repo |
| `paths` | every folder the project has lived in |
| `lineage` | earlier ids, if this project was forked from a copy |

- **Moved** (the old folder is gone): same id, new path appended, `project_relocated` journaled, memory intact.
- **Copied** (the old folder still has the same id): `bubs.py project` warns. `bubs.py project fork`
  gives the copy its own id; memory recorded before the fork stays readable through `lineage`, and
  memory recorded after it isn't visible to the original.
- Two different projects with the same folder name get different ids.
- `~/.bubs/projects.json` remembers the last path of each id (used for display only).

## Memory

```bash
bubs.py memory add "Tests use pytest" --kind convention --source pyproject.toml
bubs.py memory add "Parser fails on empty rows" --kind finding --scope agent:qa-tester --by qa-tester --task T3
bubs.py memory add "Ship v1 without SSO" --kind decision            # by a human: a user_decision
bubs.py memory list [--in project|captain|agent:<id>] [--for-kind K] [--grep text] [--all] [--json]
bubs.py memory supersede m-1a2b… "Ship v1 with Google SSO only"
bubs.py memory stale m-3c4d… --reason "moved to Node 22" --by devops
bubs.py memory show m-1a2b…                                         # includes what it replaced
```

**Scopes**, one append-only file each under `<state dir>/memory/`:

| Scope | File | For |
|---|---|---|
| `project` | `project.jsonl` | shared knowledge: objective, requirements, architecture, conventions, … |
| `captain` | `captain.jsonl` | coordination notes |
| `agent:<id>` | `agent-<id>.jsonl` | one isolated namespace per agent (the id is sanitised, so it can't escape the folder) |

**Kinds:** objective, requirement, architecture, decision, convention, dependency, file, issue,
status, test_strategy, acceptance, blocker, finding, failed_approach, question, next_action,
test_result, note.

**Every record has:** `id`, `project_id`, `scope`, `agent_id`, `kind`, `content`, `status`, `by`,
`source`, `confidence`, `tags`, `task`, `ts`, `version` (its sequence number in its scope),
`supersedes`, `expires_at`.

**Statuses**, stored: `confirmed`, `assumption`, `user_decision`, `proposed`, `verified`,
`unverified`. Derived when read: `superseded`, `stale`, `expired`.

## Rules (each covered by a test)

- **Append-only.** Records are never edited or deleted. Superseding adds a new record that points
  back; marking stale adds a `stale` entry. `--all` shows the full history.
- **User decisions win.** Only a human (`--by human`, the default) can record a `user_decision` or
  supersede it or mark it stale. An agent that disagrees records a `proposed` decision next to it.
- **Agent claims start unverified.** Memory added by an agent defaults to `unverified`; human entries
  default to `user_decision` (decision, requirement, objective) or `confirmed`.
- **No cross-project leaks.** Each project's memory lives in its own state directory, and records
  whose `project_id` isn't this project (or an ancestor in its lineage) are ignored when read, with a
  warning. That covers files copied in from elsewhere.
- **Secrets are redacted** before writing (same patterns as the journal). The journal records *that*
  memory changed (id, scope, kind, status, author), never the content.
- **Bounded input:** content is at most 2,000 characters and sources at most 300; longer material
  goes in a file and the memory points to it. Control characters are stripped.
- **Durable and concurrent-safe:** writes are under the state lock and fsynced. A torn last line is
  skipped on read and can't corrupt the next write. Tested with 20 parallel writers and 8 parallel
  first uses (exactly one identity created).
- **Memory never touches task state.** The kernel's `state.json` remains the only task authority.

## Not in A1 (planned)

- Versions of requirements and architecture, and marking dependent records stale automatically when
  they change (A6). Today staleness is set by hand with `memory stale`.
- Selecting relevant memory for an agent's startup briefing (A3). Today it's `memory list` with filters.
- Global (cross-project) memory and semantic search: not planned. The brief allows them as optional
  extensions only.
