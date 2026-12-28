# Compatibility matrix

**Verified** means installed and exercised from this repository, with the evidence named.
**Built, unverified** means the files follow the platform's published format but were never
installed here, because the runtime isn't available in the build environment. Nothing in the
unverified column should be advertised as working until it has a smoke test.

## Installation

| Platform | Mechanism | Status | Evidence / gap |
|---|---|---|---|
| Claude Code | plugin + marketplace (`.claude-plugin/`) | **Verified** | `claude plugin validate .` passes; `claude plugin marketplace add` + `install` from GitHub worked on Claude Code 2.1.332 when the plugin had 8 skills, 23 agents and 4 hooks. Main now ships 11 skills, 31 agents and 10 hook events; `tests/` checks the files, but a fresh marketplace install has not been repeated since |
| Claude Code | `install.sh` into `~/.claude` | **Verified** | run into a temp `$HOME`; skills and agents written; settings and hooks only after a yes or `--yes` (tests/test_installer_consent.py) |
| Claude plugin directory | `directory-edition/` (Markdown, JSON, images only; no engine, hooks or widget) | **Ready to submit; not listed yet** | `claude plugin validate --strict` passes; installed from a local marketplace when it had 7 skills and 23 agents (it now has 11 skills, no agents and no hooks, and that install has not been repeated); `tests/test_directory_edition.py` encodes the portal's rules for unverified publishers. The full edition was refused there: command hooks and scripts need a Verified organization |
| Claude.ai / desktop | upload `dist/bubs.zip` | Built, unverified | upload is a web UI; zip layout follows the published rule (folder at the zip's top level) |
| ChatGPT | upload `dist/bubs.zip`, or Custom GPT instructions | Built, unverified | skills upload documented only in search results at audit time |
| Codex CLI | `npx skills add … -a codex` (`.agents/skills`) | Built, unverified | `npx skills` was blocked from running in the build environment |
| Gemini CLI | `gemini extensions install` (`gemini-extension.json`, `GEMINI.md`) | Built, unverified | `gemini` not installed in the build environment |
| Cursor, Copilot, Windsurf, Cline, OpenCode | `npx skills add` | Built, unverified | as Codex |

## Capabilities by platform

What the host gives Bubs, which determines how much of Bubs can work there. "Yes" for platforms
other than Claude Code comes from the platform's documentation, not from a test here.

| Capability | Claude Code | Codex CLI | Gemini CLI | Cursor | Copilot | Windsurf / Cline / OpenCode | Claude.ai / ChatGPT |
|---|---|---|---|---|---|---|---|
| Agent Skills (SKILL.md) | yes | yes | yes | yes | yes | yes | yes (upload) |
| Native subagents Bubs can target | yes (`bubs-<role>`) | no* | preview* | yes* | yes* | unknown | no |
| Parallel subagents | yes | no | unknown | unknown | unknown | unknown | no |
| Hooks feeding the ledger | yes (5 events) | no | not wired | not wired | not wired | not wired | no |
| Waking a sleeping Captain | `claude-hook` (open session) and `claude-headless` (`claude -p --resume`): tested against a fake CLI; live run not executed | outbox / queue only | outbox / queue only | outbox / queue only | outbox / queue only | outbox / queue only | none (a chat can't be woken) |
| Shell, so `bubs.py` runs | yes | yes | yes | yes | yes | yes | sandboxed code execution only |
| Status line | yes (opt-in setup) | no | no | no | no | no | no |
| Corner widget | yes (`bubs.py serve`) | yes | yes | yes | yes | yes | no |
| Model choice per role | yes (agent frontmatter) | no | no | no | no | no | no |

\* The platform has the feature, but Bubs ships no agent files in its format yet.

Where subagents or parallelism are missing, `SKILL.md` already tells the manager to play each role in
sequence, still writing each brief. That is the defined fallback.
