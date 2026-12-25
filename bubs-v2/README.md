# Bubs V2 (runtime-aware)

Bubs turns one assistant into a small, token-efficient team, or a whole company: a Captain triages each
request, picks the fewest of **31 roles**, runs them in dependency order with tight briefs, and has
another role verify the result. V2 keeps all of that and adds one rule: **Bubs checks what the runtime
can really do, and reports only what actually happened.**

- 31 roles (same names, emojis and personalities as V1), each with a Contract: inputs, output, needed
  capabilities and fallback, security limits, handoff.
- 10 workflows, the same steps, gates and checks as V1, rewritten to say what runs in parallel only when
  the runtime has independent agents, and what is simulated, user-assisted or unavailable.
- 11 team presets, unchanged.
- A security policy every role follows (prompt injection, untrusted files and pages, secrets,
  destructive commands, installs, external actions, personal data, approvals).
- An honest Bubs Card: tasks, status, roles, verified or not, open issues. No invented token numbers.

## Layout

```
SKILL.md                    the V2 Captain (the skill entry point)
roles/                      31 role cards with Contract blocks
workflows/                  10 workflows
teams/teams.json            11 presets
references/                 V1 references (company mode, discovery brief, taste, frames, images…)
security/security-policy.md
runtimes/                   chatgpt.md · openai-api.md · claude-codex.md · gemini-cli.md · gemini-app.md · other-assistants.md
compatibility/              capability-matrix.md · tool-mapping.md · limitations.md
tests/                      compatibility-tests.md · regression-tests.md
chatgpt/                    custom-gpt-instructions.md · knowledge/ (6 consolidated files)
openai-api/bubs_runner.py   standard-library runner: one API call per role
MIGRATION.md · CHANGELOG.md
```

## Install

| Runtime | How | Details |
|---|---|---|
| **ChatGPT Skills** (workspaces with Skills on) | upload `bubs-v2-skill.zip` as a skill | `runtimes/chatgpt.md` |
| **Custom GPT** | paste `chatgpt/custom-gpt-instructions.md`, upload `chatgpt/knowledge/*` | `runtimes/chatgpt.md` |
| **OpenAI API** | upload the skill zip to the Skills endpoint, or run `openai-api/bubs_runner.py` | `runtimes/openai-api.md` |
| **Claude Code** | the V1 plugin (full edition), or copy `bubs/` from the skill zip into a skills folder | `runtimes/claude-codex.md` |
| **Codex** | copy `bubs/` from the skill zip into `.agents/skills/` | `runtimes/claude-codex.md` |
| **Gemini CLI** or **Antigravity** (unverified) | Gemini CLI: copy `bubs/` into `~/.gemini/skills/` (or a project's `.gemini/skills/`). Antigravity: `~/.gemini/config/skills/` (or a project's `.agents/skills/`) | `runtimes/gemini-cli.md` |
| **Gemini app** skills (unverified) | on the web: Customize, Skills, Upload, and select the unzipped `bubs/` folder | `runtimes/gemini-app.md` |
| **Any other assistant** | a skill upload, or instructions plus files, or the Bubs app's API providers | `runtimes/other-assistants.md` |

`bubs-v2-skill.zip` holds this package as one `bubs/` folder (the Agent Skills layout). The runner and
the ChatGPT files are in the package too; the skill ignores them.

## What's been tested

The package checks (31 roles, 10 workflows, presets, links, security rules, no fake telemetry,
reproducible zip) and the runner's mechanics against a fake API run in the repository's unit tests.
The runner's hardening (strict validation, 10,000 malformed plans, JSON extraction, timeouts, rate
limits, resets, cut-off responses, approvals, resume, redaction) is tested the same way.
**No OpenAI runtime, ChatGPT product, Gemini CLI, Antigravity CLI or Gemini app has been exercised from this repository**, and the
behaviour cases in `tests/compatibility-tests.md` are written, not yet run. See
`compatibility/limitations.md`.

## Sources for the platform claims (checked 2026-12-13)

- OpenAI Academy, Skills: https://academy.openai.com/public/resources/skills
- OpenAI docs, Build skills: https://learn.chatgpt.com/docs/build-skills
- OpenAI docs, Codex subagents: https://learn.chatgpt.com/docs/agent-configuration/subagents
- OpenAI Help, Knowledge in GPTs: https://help-lb.openai.com/en/articles/8843948-knowledge-in-gpts
- OpenAI API docs, Skills: https://developers.openai.com/api/docs/guides/tools-skills
- OpenAI API docs, Using tools: https://developers.openai.com/api/docs/guides/tools
- OpenAI Agents SDK: https://openai.github.io/openai-agents-python
- Claude Code docs, Subagents: https://code.claude.com/docs/en/sub-agents
- OpenAI Help, Skills in ChatGPT (checked 2026-12-14): https://help.openai.com/en/articles/20001066-skills-in-chatgpt
- Gemini CLI docs, Agent Skills and Subagents (checked 2026-12-14):
  https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/skills.md and
  https://github.com/google-gemini/gemini-cli/blob/main/docs/core/subagents.md

- Google Gemini Apps Help, Create & manage skills (checked 2026-12-24):
  https://support.google.com/gemini/answer/17094296
- Antigravity skill folders, a developer's tests (2026-07-01, checked 2026-12-24):
  https://atamel.dev/posts/2026/07-01_where_agy_agent_skills/

Apache-2.0 licence, as V1 (see LICENSE in the repository).
