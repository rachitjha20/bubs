# Bubs features

> What each part of Bubs does in the current public release, v2.0.0b38 (30 Dec 2026), with its status. "Tested" means used for real; "offline tests" means covered by automated tests without a real AI service. Last checked: 31 December 2026.

## Feature matrix

| Feature | Plugin and skills | Bubs app (engine) | Bubs Desktop | Status |
|---|---|---|---|---|
| Captain triages before forming a team (no team for small questions) | Yes | Yes | Yes | Tested in Claude Code and real app runs |
| 31 specialist roles in six groups, each with its own skill pack | Yes | Yes | Yes | Shipped |
| Short briefs (about 150 tokens: goal, inputs, what done means) | Yes | Yes | Yes | Shipped |
| Verification by a different role, with evidence; self-checks labelled | Yes | Yes | Yes | Shipped |
| Critic can send work back for a correction round, then a person decides | Rules only | Yes (1 round by default) | Yes | Offline tests and real runs |
| Task board with Kanban states, claims and leases | Ledger in `.bubs/` | Yes | Yes | Offline tests |
| Workload-aware scheduling (load, failure rate, speed and role match) | No | Yes | Yes | Offline tests |
| Parallel work, up to four roles at once by default | Claude Code subagents | Yes | Yes | Shipped |
| Model per role (small model for search and QA, large for critic and architect) | Yes | Yes | Yes | Shipped |
| Token and cost limit per run, checked before every model call | Token-capped briefs | Yes | Yes | Real runs |
| Lasting project memory | Ledger in `.bubs/` | SQLite with full-text search | Yes | Shipped |
| 11 quick-start skills (idea check, MVP, grow a company, launch plan, pitch deck, research report, code review, website audit, animated site, discovery, setup) | Yes | As workflows and team presets | As workflows and team presets | Shipped |
| Company mode: one idea, a whole team, a run ledger | Yes | | | Shipped (plugin) |
| Tools that ask permission; audit log | Assistant's own | Yes | Approvals name the file and folder | Shipped |
| Asks which technology and which look before a build | | Yes | Yes | Real run (engine); Desktop screen not yet in a real run |
| Run code (off by default): install, test and start what the team built | | Yes | Yes | Real runs |
| Browser test of what it built, phone and desktop sizes, with screenshots | | Yes | Yes | Real Chrome and Firefox, offline model |
| Finish this: send the team back only for the gaps its checks found | | Yes | Yes | Listed the right gaps in a real run; not pressed yet |
| Projects: chats sharing one folder, permissions and knowledge | | | Yes | Shipped |
| Reply to one teammate's part; only that part is redone | | | Yes | Shipped |
| Voice input (on-device, or through an OpenAI or Gemini key) | | | Yes | Not tried with a real microphone |
| Files tab with a small code editor, and Preview | | | Yes | Shipped |
| Local web app, CLI, JSON API, Docker | | Yes | Engine inside | Shipped |
| MCP client (use other programs' tools) | Assistant's own | Yes | Yes | Tried against 10 published MCP servers with an offline model |
| MCP server (other AI apps on your computer use Bubs) | | Yes, local stdio | | Tested with the official MCP Python SDK |
| 13 AI provider choices, local models included | Assistant's model | Yes | Yes | Only Anthropic used for real |

## The roles

- **Lead:** the Captain plans, delegates, verifies and is the only one who talks to you.
- **Core (6):** researcher, critic, skill scout, builder, monitor, token economist.
- **Strategy (5):** discovery researcher, company analyst, idea analyst, data analyst, strategist.
- **Product (3):** product manager, designer, design critic.
- **Engineering (6):** architect, developer, database engineer, QA tester with a browser, DevOps, security.
- **Growth (5):** marketer, content and SEO writer, sales, calling, customer success.
- **Operations (6):** forecaster, finance, operations manager, people lead, legal, support.

Full list with what each role does and its default model: https://bubs.getarq.in/team/

## Limits in this release

- A whole app is a starting point. In real runs, contact details were placeholders, no email or SMS was sent, and Bubs' own checks raised false alarms (fewer since 2.0.0b38).
- The app runs one job at a time; for several projects at once, use the plugin.
- No measurable quality gain over the assistant alone on fresh one-agent tasks, for about 11% more tokens.
- Run code runs what the team wrote on your computer. It is off by default.
- Only Anthropic has been used for real; other services and local models pass offline tests only.

Source of truth: [release notes for v2.0.0b38](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b38), [capabilities page](https://bubs.getarq.in/capabilities/).
