# Bubs V1 audit (Milestone 0)

Audited commit: `dd7c099` (main, 2026-11-29). Working tree was clean before V2 work began.
Baseline test run: [`baseline-tests-v1.txt`](baseline-tests-v1.txt).

## Corrections to the V2 brief

The brief was written against an older picture of the repository. What the code actually contains:

| Brief says | Repository actually has |
|---|---|
| "All 13 specialist agent roles" | **23** role cards: the original 13 plus 10 added in `616c37c` (product-manager, designer, qa-tester, devops, security, data-analyst, content-writer, support, finance, legal). All 23 are preserved. |
| `squad.py`, `.squad/` | Renamed in `616c37c` to `skills/bubs/scripts/bubs.py` and `.bubs/`, **with no compatibility shim**. Anyone on plugin v1.0.0 (`efd2260`–`771abe4`) used `skills/agent-squad/scripts/squad.py`, `.squad/`, `SQUAD_DIR`, `SQUAD_CONFIG`, `~/.agent-squad/`. Milestone 1 restores these as aliases. |
| "Existing examples and evaluation cases" | `evals/` holds 4 LLM-graded cases (prompt + graders) and **no automated tests**. `examples/` holds one company-mode run. |

## 1. Architecture

One stdlib-only Python CLI (`skills/bubs/scripts/bubs.py`, 732 lines) plus Markdown that the host LLM
follows. **Bubs executes nothing itself.** The host agent (Claude Code, Codex, …) reads `SKILL.md`,
decides what to do, spawns its own subagents, and calls `bubs.py` to record what happened. The
"orchestrator" is a prompt; the CLI is a ledger, status feed, installer and packager.

```
host agent ──reads──▶ skills/bubs/SKILL.md (+ roles/*.md, references/*.md, quick-start skills)
     │ spawns subagents (Claude Code only: claude-agents/bubs-*.md)
     │ runs `bubs.py task …` / Claude Code hooks run `bubs.py hook`
     ▼
bubs.py ──▶ <project>/.bubs/state.json ──▶ statusline · report · GET /status.json ──▶ widget
```

## 2. Dependencies

| Dependency | Used for | Required? |
|---|---|---|
| Python ≥ 3.8 standard library | everything in `bubs.py` | yes |
| `git` | `skills install` (sparse clone) | only for installs |
| `gh` CLI | `skills search` (falls back to anonymous HTTPS) | no |
| `bash`, `zip` | `install.sh`, `tools/build.sh` | install/build only |
| `claude` CLI | `claude plugin validate` in `tools/build.sh` | no (skipped if absent) |
| Node + Playwright | preview screenshots only; not shipped | no |

No third-party Python packages.

## 3. Commands (`bubs.py`)

`init`, `set`, `task add|done|fail`, `report [--json]`, `statusline`, `hook`, `serve [--port]`,
`skills search|install`, `roles list|add|remove|sync`, `team list|show|use|save`, `setup`, `config [set]`.
Claude Code slash commands: `/bubs:bubs`, `/bubs:bubs-setup` and six quick-start skills.

## 4. Agents and roles

23 role cards in `skills/bubs/roles/` (frontmatter: id, name, emoji, color, team, model, tools,
summary; body: the prompt). Teams: core (6), strategy (2), product (2), engineering (6), growth (4),
operations (3). Plus the implicit `manager` (Captain). Roles load in order: built-in → `~/.bubs/roles`
→ `<state dir>/roles`; later overrides earlier. `roles sync` renders them as Claude Code agents
(`bubs-<id>.md`); `tools/build.sh` writes the plugin copies to `claude-agents/`.
Seven team presets in `skills/bubs/teams.json`; custom ones in `~/.bubs/teams.json`.

## 5. Configuration

`~/.bubs/config.json` (env `BUBS_CONFIG`): `install_mode` (ask|trusted|direct, default trusted),
`trusted_owners` (default anthropics, openai, microsoft, google, vercel-labs), `budget` (60000), `team`.
Project files: `.bubs/team`, `.bubs/roles/`. Env: `BUBS_DIR` (state dir, default `./.bubs`).

## 6. State schema (implicit, unversioned)

`.bubs/state.json`:
```json
{"goal": str, "budget": int, "started": epoch,
 "agents": {"<id>": {"state": "idle|thinking|working|done|error", "task": str, "tokens": int, "updated": epoch}},
 "tasks": [{"id": str, "title": str, "agent": str, "status": "todo|done|error",
            "deps": [str], "tokens": int, "created": epoch}],
 "events": [{"t": epoch, "msg": str}]}          // capped at the last 50
```

## 7. Hook lifecycle (Claude Code)

| Event | Effect |
|---|---|
| `UserPromptSubmit` | manager → thinking |
| `PreToolUse` (Task\|Agent) | subagent → working, manager → working |
| `PostToolUse` (Task\|Agent) | subagent → done, adds tokens (provider number if present, else `len(text)/4`) |
| `Stop` | manager → done |

## 8. Widget protocol

`bubs.py serve` binds `127.0.0.1:8765`. `GET /status.json` →
`{goal, metrics, agents, tasks[-12:], events[-8:], roster}` with `Access-Control-Allow-Origin: *`;
`GET /` → `widget.html`; other paths serve `skills/bubs/ui/`. The widget polls every second and
falls back to a demo when the endpoint is unreachable. Embed: `<script src=…/bubs-widget.js data-src=…>`.

## 9. Platform integrations

See [COMPATIBILITY_MATRIX.md](COMPATIBILITY_MATRIX.md). Only Claude Code has been installed and
checked from this repository.

## 10. Test coverage at baseline

- **Before this audit: none automated.** `evals/` cases need an LLM and a human or LLM grader.
- **Added by this audit:** `tests/test_v1_cli.py` (21 characterization tests: ledger, budget modes,
  hooks, roles, teams, config, setup, widget server). **All 21 pass on V1.**
- `tests/test_v1_known_bugs.py`: 7 probes stating the correct behaviour. **All 7 fail on V1**,
  confirming the bugs below.
- `claude plugin validate .` passes (Claude Code 2.1.332).

## 11. Known bugs and weaknesses

Confirmed by a failing probe:

| # | Bug | Impact |
|---|---|---|
| B1 | Corrupt or torn `state.json` is read as an empty session and **overwritten** on the next write | silent data loss |
| B2 | `task add` with an existing id appends a duplicate | duplicate work, wrong counts |
| B3 | `init` without `--budget` crashes (`fmt_k(None)`) after writing state | user-visible traceback |
| B4 | `hook` exits non-zero when state has the wrong shape | error shown inside Claude Code |
| B5 | V1 `.squad/` sessions are ignored after the rename | users "lose" sessions |
| B6 | `SQUAD_DIR` / `SQUAD_CONFIG` ignored | V1 scripts write to the wrong place |
| B7 | `scripts/squad.py` entry point removed | V1 commands and hooks fail |

Found by reading the code (no probe yet, addressed in later milestones):

- No task lifecycle: `status` is a free string; anything can move to anything; `deps` are recorded but never enforced.
- No session id, no durable history: `events` keeps the last 50 one-line messages.
- No locking on Windows (`fcntl` missing means writes are unprotected), and no lock timeout on
  POSIX, so a stuck process can hang hooks and therefore Claude Code.
- Token numbers mix provider-reported counts with `len/4` estimates without saying which is which.
- `skills install` runs `git` without a timeout.
- `tools/build.sh` zips are not byte-reproducible (timestamps change every build).
- Role-card frontmatter parsing is a naive `key: value` split (no lists, no quotes inside values).

## 12. Safe extension points

- New code can live beside `bubs.py` as modules in `skills/bubs/scripts/` and be imported by it;
  every distribution (plugin, zips, `npx skills`, install.sh) ships the whole skill folder.
- `state.json` can grow new top-level keys: every reader uses `.get` or fixed keys, and the widget
  only reads `goal`, `metrics`, `agents`, `tasks`, `events`, `roster`.
- Tasks can gain fields as long as `id`, `title`, `agent`, `status` (todo|done|error), `deps`,
  `tokens` and `created` keep their meaning.
- New subcommands can be added to argparse without touching existing ones.

## 13. Backward-compatibility risks

- Changing the meaning of `status` would break the widget, `report` and `metrics`.
- Moving `bubs.py` again would break installed hooks (`${CLAUDE_PLUGIN_ROOT}/skills/bubs/scripts/bubs.py`).
- Changing agent ids would break hook matching and custom team presets.
- Rewriting the role-card format would break user roles in `~/.bubs/roles`.
