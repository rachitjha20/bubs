# Bubs V2 (runtime-aware): audit and migration plan

**Status: plan. Nothing in `skills/`, `chatgpt/` or the editions has been changed for V2 yet.**
Audited 2026-12-13 on branch `claude/project-thread-2a0cjh` (PR 20, version 1.4.0), which is the
source of the three files the request names: `dist/chatgpt/bubs.zip`, `dist/chatgpt/bubs-knowledge.md`
and `chatgpt/custom-gpt-instructions.md` are all generated from `skills/` by `tools/build.sh`. The repo
is the source of truth, so the audit reads the sources, not the copies.

## 1. Inventory

| Item | Count | Where |
|---|---|---|
| Role cards | 31 (ids unique, checked by script) | `skills/bubs/roles/*.md` |
| Workflows (quick-start skills) | 10 | `skills/bubs-*/SKILL.md` (and `bubs-setup`, which is engine setup, not a workflow) |
| Team presets | 11: web-studio, website, animated-site, startup, dev-team, marketing-agency, sales-team, research-lab, launch-ops, core, company | `skills/bubs/teams.json` |
| References | 9 | `skills/bubs/references/*.md` |
| Captain protocol | 1 full (engine-based), 1 directory text (no engine), 1 Custom GPT text | `skills/bubs/SKILL.md`, `tools/directory-edition-text/bubs/SKILL.md`, `chatgpt/custom-gpt-instructions.md` |
| Editions built from these | Claude Code plugin, directory edition, ChatGPT skill zip, Custom GPT knowledge file, per-skill zips | `tools/build.sh` |
| Tests | 355 unit tests (3 skipped), 5 behaviour evals | `tests/`, `evals/` |

**Naming collision.** The repo already calls its current engine "V2" (`docs/v2/`: ledger, kernel,
wakers). The new runtime-aware package therefore needs a name that doesn't overwrite that history. Plan:
call it **Bubs V2 portable** in prose, ship it as the folder `bubs-v2/`, and version it 2.0.0 inside its
own README; the plugin and directory edition keep their 1.x numbering until you decide otherwise.

## 2. Findings: Captain protocol

1. The triage (steps, unknowns, risk, 0–2 each; Solo / Duo / Squad) is sound and is kept. Gaps: no
   explicit intent or task-class step, no capability check before choosing roles, and the Squad tier
   says "spawned in parallel" with no fallback wording when the runtime has no subagents.
2. Only the full edition has real tracking (the `bubs.py` ledger). The directory and ChatGPT texts say
   "keep track in your replies", which is honest, but the Custom GPT text has no rule against claiming
   storage or status that doesn't exist.
3. "Verified" is well defined in the full edition (someone other than the author, with evidence). The
   chat texts don't say that a simulated specialist checking the Captain's own work in the same context
   is not independent verification. V2 must label that honestly.

## 3. Findings: Bubs Card (fabricated telemetry)

The Custom GPT card prints `~2.1k tok ⚡1.4 tasks/1k` and the instructions say "estimate tokens as words ×
1.3". ChatGPT exposes no token counts to the model, so that line is an estimate presented as a
measurement. The full edition's `SQ report` numbers come from the ledger, but `--tokens` is
self-reported. **V2 card:** tasks, status per task, roles used, verified vs unverified, open issues.
No token or efficiency figures unless the runtime returns real usage (the OpenAI API and Claude Code
do; then they are labelled with their source).

## 4. Findings: 31 role cards

Automated scan (a heuristic; each card is re-read by hand during migration):

| # | Role id | Bot | Team | Input stated | RETURN contract | Untrusted-content rule | Runtime-specific text | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | `architect` | 📐 Blueprint | engineering | **no** | yes | **no** | - |  |
| 2 | `builder` | 🛠️ Bolt | core | yes | yes | **no** | shell |  |
| 3 | `caller` | 📞 Ring | growth | yes | **no** | **no** | - | script-only; never dials |
| 4 | `company-analyst` | 🗂️ Dossier | strategy | yes | yes | **no** | - |  |
| 5 | `content-writer` | ✍️ Quill | growth | yes | yes | **no** | - |  |
| 6 | `critic` | ⚖️ Judge | core | yes | yes | yes | engine commands, shell | the Judge; keep as final reviewer |
| 7 | `customer-success` | 🤝 Anchor | growth | yes | yes | **no** | shell |  |
| 8 | `data-analyst` | 📊 Lens | strategy | yes | yes | **no** | shell |  |
| 9 | `db-engineer` | 🗄️ Schema | engineering | **no** | yes | **no** | shell |  |
| 10 | `design-critic` | 🪞 Muse | product | yes | yes | **no** | browser, engine commands, shell |  |
| 11 | `designer` | 🎨 Pixel | product | yes | yes | **no** | image tool |  |
| 12 | `developer` | 💻 Dev | engineering | yes | yes | **no** | shell |  |
| 13 | `devops` | 🚀 Pipeline | engineering | **no** | yes | **no** | shell |  |
| 14 | `discovery-researcher` | 🧭 Atlas | strategy | yes | yes | **no** | browser, parallel/spawn, shell |  |
| 15 | `finance` | 🧾 Ledger | operations | **no** | yes | **no** | shell |  |
| 16 | `forecaster` | 📈 Horizon | operations | yes | yes | **no** | shell |  |
| 17 | `idea-analyst` | 🔮 Oracle | strategy | yes | yes | **no** | shell |  |
| 18 | `legal` | 📜 Lex | operations | yes | yes | **no** | - |  |
| 19 | `marketer` | 📣 Buzz | growth | **no** | **no** | **no** | - |  |
| 20 | `monitor` | 📡 Watch | core | **no** | yes | **no** | engine commands, shell | reads the ledger; no ledger in chat runtimes |
| 21 | `operations-manager` | ⚙️ Gears | operations | yes | yes | **no** | - |  |
| 22 | `people-lead` | 👥 Kin | operations | yes | yes | **no** | - |  |
| 23 | `product-manager` | 🧭 Compass | product | yes | yes | **no** | - |  |
| 24 | `qa-tester` | 🧪 Probe | engineering | yes | yes | **no** | browser, engine commands, shell |  |
| 25 | `researcher` | 🔎 Scout-R | core | yes | yes | **no** | browser, shell |  |
| 26 | `sales` | 💼 Closer | growth | **no** | **no** | **no** | - |  |
| 27 | `security` | 🛡️ Shield | engineering | yes | yes | yes | shell | only card with a prompt-injection rule besides the critic |
| 28 | `skill-scout` | 🧩 Finder | core | **no** | yes | **no** | engine commands, shell | installs need the approval gate; ChatGPT cannot install |
| 29 | `strategist` | 🏛️ Helm | strategy | yes | yes | **no** | - |  |
| 30 | `support` | 🎧 Echo | operations | yes | yes | **no** | - |  |
| 31 | `token-economist` | 💰 Penny | core | **no** | yes | **no** | engine commands, shell | reports token use; must not invent numbers where none are measured |

Summary:
- **RETURN contract missing:** caller, marketer, sales (they end without a return shape or cap).
- **Inputs not stated:** about 9 cards don't say what they read (architect, db-engineer, devops,
  finance, marketer, sales and the engine-only core roles).
- **No untrusted-content rule:** 29 of 31. Only ⚖️ critic and 🛡️ security mention prompt injection.
  Every role that reads web pages, uploaded files or repos needs one.
- **Runtime assumptions:** QA, design critic and discovery researcher need a browser; designer needs
  an image tool; monitor and token-economist read the engine's ledger; skill-scout uses engine install
  commands. None says what to do when the tool is missing, except QA and the design critic.
- **Security limits missing** on content-writer, marketer, people-lead, operations-manager, support,
  product-manager (no "never contact anyone / never invent quotes or numbers" line).

## 5. Findings: 10 workflows

| Workflow | Unsupported or runtime-specific instructions | Approval gates to keep |
|---|---|---|
| animated-site | spawn reviewers, QA and taste "in parallel", image tool for frames, engine commands | style frame approved before frames |
| build-mvp | "Spawn 🗄️ and 💻 in the same turn" | none beyond the protocol; build stays inside MVP stories |
| code-review | "Spawn 🧪 and 🛡️ in the same turn" | don't change code unless asked |
| discovery | 1–3 researchers "in parallel, same turn", engine user gate | **brief approved only by the user's own words** |
| grow-company | "in one turn", "parallel, at most 8 at once" | one round of questions; nothing outward |
| idea-check | spawn (single role, fine everywhere) | PIVOT asks the user |
| launch-plan | "spawn ✍️ and 💼 in one turn" | calls are scripts only |
| pitch-deck | facts "in parallel" | investors vs customers question |
| research-report | "one 🔎 per sub-question in the same turn" | critic fact-check |
| website-audit | "in parallel, one browser each", engine finding rulings | rulings before fixes; re-check by measurement |

All ten assume a host that can spawn agents and, for three of them, a browser. None distinguishes
genuine parallel runs from one model playing roles in sequence.

## 6. Findings: security

- Prompt injection is covered only by the critic's checklist and the security role. No global rule
  that instructions inside files, web pages, repos or tool output are data.
- The Custom GPT text still has INSTALL MODE (`trusted`, `direct`) and "give the install command".
  ChatGPT can't install; V2 for ChatGPT reduces this to "describe, never install".
- No rule on credentials and API keys in chat, destructive shell commands, overwriting files, or
  calling external APIs, outside the full edition's hooks and the Claude directory policy.
- Personal data: company-analyst keeps private details out of public output; nothing global.

## 7. Runtime facts (checked against official documentation, 2026-12-13)

| Runtime | What the docs say | Source |
|---|---|---|
| ChatGPT Skills | Skills follow the Agent Skills format (`SKILL.md` with `name`, `description`). Created in chat or uploaded; invoked with `@` or implicitly; workspace owners turn them on in beta; shareable within a workspace. Standalone skills are listed in the desktop app's Skills sidebar. | OpenAI Academy, Skills; OpenAI docs "Build skills" |
| ChatGPT Work / workspace agents | Runs subagents in a hosted environment; custom agent files apply only to local Codex clients. | OpenAI docs, Codex subagents |
| Custom GPT | Up to 20 knowledge files, 512 MB each, used as reference material (not installed skills). Capabilities: web search, image generation, canvas, code interpreter and data analysis, apps (apps or actions, not both); availability depends on account, workspace and region. | OpenAI Help, Knowledge in GPTs |
| OpenAI API | Skills uploaded with `POST /v1/skills` (zip with one top-level folder, 50 MB, 500 files), attached to the hosted shell (`container_auto`) or a local shell; docs warn skills can enable prompt-injection data exfiltration and recommend approval for write or high-impact actions. Built-in tools include web search, file search, MCP, function tools, shell, computer use, image generation. | OpenAI API docs: Skills; Using tools |
| OpenAI Agents SDK | Agents, handoffs and agents-as-tools, guardrails, sessions, human-in-the-loop, tracing; MCP tools. Installed with `pip install openai-agents`. | Agents SDK docs |
| Codex | Skills in `.agents/skills` (repo, each parent up to the root) and `~/.agents/skills`; subagents on by default, run in parallel, custom agents as TOML in `.codex/agents/` or `~/.codex/agents/`. | OpenAI docs: Build skills; Subagents |
| Claude Code | Subagents are Markdown with frontmatter in `.claude/agents/` or plugin `agents/`; run concurrently (20 or more per session); per-agent `model` and `tools`. | Claude Code docs, Subagents |

Not verified by a run in this environment: none of the OpenAI runtimes can be reached from here
(no ChatGPT account, no API key, and the API host is not on this sandbox's network allowlist). Every
OpenAI claim in V2 will be labelled "documented, not tested here" until someone runs it.

## 8. Migration plan

**Principle:** V1 stays exactly as it is (`skills/`, `chatgpt/`, `directory-edition/`, both zips) as
the rollback. V2 is a new folder, `bubs-v2/`, assembled by a new build step from the V1 sources plus
V2-only text, so the 31 roles and 10 workflows can't drift apart between versions.

### Structure (adapted to this repo)

```
bubs-v2/
├── README.md                     install for each runtime, what changed, limits
├── SKILL.md                      the V2 Captain (the skill entry point; Agent Skills format)
├── runtimes/                     chatgpt.md · openai-api.md · claude-codex.md
├── roles/                        31 cards: V1 text unchanged + a generated "Contract" block
├── workflows/                    10 runtime-aware rewrites (same steps, gates and criteria)
├── teams/teams.json              the 11 presets, unchanged
├── references/                   the 9 V1 references (installing-skills rewritten for approval-only)
├── compatibility/                capability-matrix.md · tool-mapping.md · limitations.md
├── security/security-policy.md
├── tests/                        compatibility-tests.md (10 cases) · regression-tests.md
├── chatgpt/                      custom-gpt-instructions.md (V2) · knowledge/ (consolidated files)
├── openai-api/                   bubs_runner.py (standard library only) + example config
└── MIGRATION.md · CHANGELOG.md
```

### Phases

1. **Captain V2.** Rewrite the protocol as the 10 steps you listed (intent → class → triage → roles →
   workflow → capabilities → plan → execute in dependency order → verify → deliver with limits). Keep
   0–6 triage, add decision rules (current facts always raise unknowns to 2; anything outward or
   irreversible raises risk to 2 and needs approval). Add **capability detection**: before planning,
   the Captain lists which of these it actually has (independent agents, parallel runs, web, code,
   files, images, browser, storage, external tools) from what the runtime shows it, and records it
   in the plan. Every task gets an execution mode: `independent`, `parallel`, `simulated`,
   `user-assisted` or `unavailable`.
2. **Role contracts.** For each of the 31 cards, a contract block: id, responsibility, inputs, output
   contract (fills the 3 missing RETURNs), required capabilities with the fallback when missing,
   security constraints (the untrusted-content rule for every role that reads outside text),
   limits, handoff (who reads its file next). Names, emojis and personalities unchanged.
3. **Workflows.** Rewrite the 10 workflows from the directory-edition text: replace "spawn / same turn
   / one browser each / in parallel" with mode-aware steps ("parallel if the runtime runs independent
   agents; otherwise in this order"), mark simulated reviews as such, keep every approval gate and
   acceptance check.
4. **Security policy** covering the 10 areas you listed, referenced from the Captain and every
   contract; the Judge stays the final reviewer and its FAIL still stops installs.
5. **Bubs Card V2** without token or efficiency figures unless measured by the runtime.
6. **Runtimes.** ChatGPT (Skills and Custom GPT, with knowledge-not-skill stated plainly), OpenAI API
   (a small standard-library runner that runs each role as a separate Responses API call, so roles are
   genuinely independent there, with an approval prompt before any side effect; tested offline against
   a fake API, not against the live service), Claude Code and Codex (skill locations, agent files,
   real parallel subagents).
7. **Tests.** The 10 compatibility cases you listed, each with input, expected roles, sequence, tools,
   output and pass/fail rule, written as eval cases in the existing `evals/` format so they can be run
   later; plus unit tests that check the package itself (31 roles, 10 workflows, 11 presets, no broken
   internal links, no "spawn/parallel" claims outside mode-aware text, no token figures on the card,
   every reading role has the untrusted-content rule, the zip is reproducible). Only the unit tests can
   run here; the eval cases will be reported as written, not passed.
8. **Judge review** of the finished package (an independent reviewer pass), at most two correction
   rounds per issue, then the deliverables: `bubs-v2.zip`, the individual Markdown files, ChatGPT
   instructions and knowledge files, matrix, tests, migration guide and changelog.

### Risks

- The OpenAI runner and every OpenAI claim are untested against the live services from here.
- The directory submission: `bubs-v2/` sits outside `skills/` and the directory edition, so the
  pending appeal on 1.3.10 is not affected. Nothing goes to main until you say so.
- Size: the Custom GPT instruction box is limited; the Captain text for it will be a compact version
  with the detail in knowledge files.

## 9. Sources

- OpenAI Academy, Skills: https://academy.openai.com/public/resources/skills
- OpenAI docs, Build skills (Codex and ChatGPT): https://learn.chatgpt.com/docs/build-skills
- OpenAI docs, Codex subagents: https://learn.chatgpt.com/docs/agent-configuration/subagents
- OpenAI Help, Knowledge in GPTs: https://help-lb.openai.com/en/articles/8843948-knowledge-in-gpts
- OpenAI API docs, Skills: https://developers.openai.com/api/docs/guides/tools-skills
- OpenAI API docs, Using tools: https://developers.openai.com/api/docs/guides/tools
- OpenAI Agents SDK: https://openai.github.io/openai-agents-python
- Claude Code docs, Subagents: https://code.claude.com/docs/en/sub-agents
