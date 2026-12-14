# Running Bubs V2 in Claude Code and Codex

Both run real, independent subagents, often in parallel, and both read Agent Skills (`SKILL.md`).

## Claude Code

- **Full edition (V1, recommended for Claude Code):** the Bubs plugin with its ledger, agents
  (`bubs-<role>`, one per role with its own model and tools), hooks and widget. Nothing about it changes.
- **V2 package:** copy the `bubs/` folder from `bubs-v2-skill.zip` into a skills folder (the project's
  or your personal one). Roles run as general subagents briefed with their card; subagents can run
  concurrently, so `agents=independent parallel=yes` is usually true.
- Storage: files on disk, so `storage=yes`.

## Codex

- Skills: put the `bubs/` folder in `.agents/skills/` in the repository (or a parent folder up to the
  repo root) or in `.agents/skills/` in your home folder. Invoke it with `$` or `/skills`, or let Codex
  pick it from the description.
- Subagents: Codex runs subagents, in parallel, and they inherit the parent's sandbox and approval
  settings. Custom agents are TOML files in `.codex/agents/` (project) or in your home folder's
  `.codex/agents/`, with `name`, `description` and `developer_instructions`. Bubs doesn't ship these
  files yet; the Captain briefs the built-in worker agent with the role card instead.
- Parallel write-heavy work can conflict: Bubs runs two builders in parallel only on different files.

## Detecting the runtime

The Captain doesn't trust the name; it looks for the tools. A tool that starts a separate agent means
`agents=independent`. Several such calls at once mean `parallel=yes`. A writable working folder means
`files=yes` and `storage=yes`.
