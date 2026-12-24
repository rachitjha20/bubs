# Running Bubs V2 in Gemini CLI (and Antigravity CLI)

Status: **unverified**. This page follows Gemini CLI's own documentation (Agent Skills, subagents and
built-in tools); nobody has run Bubs V2 in a clean Gemini CLI install yet. Check each point in your
session before relying on it.

**Antigravity CLI.** Since June 2026, Google's consumer plans (free, Google One, AI Pro, Ultra) use
Antigravity CLI instead of Gemini CLI. Gemini CLI still works with paid API keys and Gemini Code Assist
licences. Antigravity (the IDE and its CLI) reads Agent Skills from different folders: globally
`~/.gemini/config/skills/` (checked first) and `~/.agents/skills/`, and per project `.agents/skills/`
(Antigravity's own docs, antigravity.google/docs/skills, checked 2026-12-24). It does not list
`~/.gemini/skills/`, so for Antigravity put `bubs/` at `~/.gemini/config/skills/bubs` or in the project's
`.agents/skills/bubs`. The Bubs app's setup wizard has an Antigravity route that copies it there on your yes. Everything below applies to both CLIs unless it says otherwise. For the Gemini app on
the web, see `runtimes/gemini-app.md`.

## Install

Gemini CLI reads Agent Skills: folders with a `SKILL.md` (name and description frontmatter), the same
format as this package.

- **User skill:** put the `bubs/` folder at `~/.gemini/skills/bubs` (or `~/.agents/skills/bubs`). The
  Bubs app's setup wizard copies it there on your yes.
- **Workspace skill:** `.gemini/skills/bubs` (or `.agents/skills/bubs`) inside a project, shared through
  version control.
- Run `/skills list` to see that `bubs` is discovered. The first time Gemini activates it, Gemini CLI
  asks you to approve it and the folder it may read. Approve only if you trust this copy.
- The repository's older Gemini extension (V1) is a different package. Don't install both.

Only the skill's name and description are loaded at the start. `SKILL.md` and the files it points to
are read when the skill activates, so the Captain reads role cards and workflows one at a time, when it
needs them.

## Capabilities, as Bubs marks them

| Bubs capability | Gemini CLI tool | Mark it `y` only if |
|---|---|---|
| `web` | `google_web_search`, `web_fetch` | the tool is in your session and allowed |
| `code` | `run_shell_command` (asks you to confirm) | the tool is there and you allow it |
| `files` | `read_file`, `glob`, `grep_search`, `write_file`, `replace` (edits ask you to confirm) | the tools are there |
| `agents` | subagents (each with its own context), shown to the model as tools | a subagent tool is visible and Bubs can brief it |
| `parallel` | not documented as concurrent subagent calls | mark `no` unless you see several running at once |
| `browser` | the browser agent (off by default, opt-in in settings) | it is enabled and visible |
| `images` | none built in | a tool or extension adds one |
| `storage` | files on disk; the task tracker tools where enabled | you can read the state back |
| `external` | MCP servers you configured | the server's tools are visible |

## How Bubs runs here

- **Roles are `simulated` by default.** Gemini CLI's built-in subagents (codebase investigator, CLI
  help, browser agent) are not Bubs roles. A custom subagent you define in `.gemini/agents/` can run a
  Bubs role as `independent` only if you set it up with that role card and the Captain can see and call
  it. Bubs never says a role ran in its own agent unless it did.
- **No parallel claims.** Run tasks one after another unless the session really runs several agents at
  once.
- **Approvals stack.** Gemini CLI's own confirmations (shell commands, file edits, browser form filling)
  come on top of Bubs's approval gates in `security/security-policy.md`. A YOLO or auto-approve mode in
  Gemini CLI does not count as the user's yes for an outward action; Bubs still asks in the chat.
- **Usage numbers:** Gemini CLI may show token use to you; the model usually can't read it. The Bubs Card
  shows tokens only when the session gives the model real numbers, and names their source.
- Plan Mode (read-only) means `files` writes and `code` are `unavailable` for that session.
