# Bubs: product profile

> The authoritative short description of Bubs, for search engines, AI assistants and directory editors. Every claim here is checked against the source code and the published tests of the current public release. Last checked: 31 December 2026, public beta 9 (v2.0.0b38).

## In one sentence

Bubs is a free, open-source multi-agent AI team: a Captain triages each request, delegates to the fewest of 31 specialist roles, and counts work as verified only when a different role checks it with evidence.

## Category

- Primary: open-source multi-agent AI orchestration (an AI workforce for one person).
- Also: AI agent orchestration, multi-agent systems, AI agent teams, task delegation, local AI automation (Bubs app and Bubs Desktop), desktop AI agent management (Bubs Desktop).
- Not: a hosted service, a Python framework for building agent products (see [comparison](https://bubs.getarq.in/comparison.md)), or an autonomous agent that acts without asking.

## The four parts, kept apart

| Part | What it is | Where it runs |
|---|---|---|
| **Bubs** (the platform) | The Captain, 31 role cards, 11 quick-start skills and the rules for triage, briefs and checking. Ships as a Claude Code plugin, a portable Agent Skill, a ChatGPT edition and a Gemini CLI extension. | Inside the AI assistant you already use |
| **The Bubs engine** (`bubs_core`, shipped as the Bubs app) | A local Python engine that plans, schedules tasks on a task board, enforces token and cost limits, keeps local memory, asks before tools act, and calls the AI service you choose. Web app, CLI, API, Docker, MCP client and MCP server. | On your own computer |
| **Bubs Desktop** | A desktop app (Tauri 2) with the engine inside: projects and chats, the team's progress, approvals that name each file, Files and Preview, see-and-undo for every request, voice input. | Linux, Windows 10 and 11, and Macs with Apple Silicon (beta 0.28.0). Windows and Mac versions are unsigned |
| **Specialist roles** | 31 role cards in six groups, each with declared capabilities, a default model size and its own skill pack. The same cards are used by every edition. | Everywhere Bubs runs |

## Canonical descriptions

Use these word for word where a fixed length is needed.

- **Up to 60 characters:** Open-source AI team: a Captain and 31 specialist roles
- **Up to 160 characters:** Open-source multi-agent AI team. A Captain delegates to 31 specialist roles and a different role verifies each result. Claude Code, ChatGPT, Gemini, local models.
- **Up to 260 characters (GitHub, directories):** Bubs turns one AI assistant into a coordinated team. A Captain triages each request, delegates to the fewest of 31 specialist roles and won't mark work done until another role checks it. Free and open source for Claude Code, ChatGPT, Gemini and local models.
- **Bubs Desktop, up to 160 characters:** Free, open-source desktop app for a Bubs AI team: projects, live team chat, approvals that name each file, spending limits, local or cloud models. Linux, Windows and Mac beta.
- **Bubs engine, up to 160 characters:** Local, open-source multi-agent engine: Captain-led planning, a task board with workload-aware scheduling, cost limits, local memory and 14 AI provider choices.

## Facts

| | |
|---|---|
| Name | Bubs |
| Maker | [GetARQ](https://getarq.in/); maintained on GitHub by rachitjha20 |
| Licence | Apache 2.0, free |
| Source | https://github.com/rachitjha20/bubs |
| Website | https://bubs.getarq.in/ |
| Status | Public beta. Latest release v2.0.0b54 (31 Dec 2026): plugin 1.6.6, app 2.0.0b54, Bubs Desktop 0.28.0 |
| Languages | Python standard library (engine), FastAPI (local web API), Rust and Tauri 2 (Desktop), Markdown role cards |
| Data | No Bubs server, account or telemetry. Prompts go only to the AI service you choose, with your own key |
| AI services (app and Desktop) | Anthropic, OpenAI, Gemini, Mistral, DeepSeek, Qwen, xAI, Groq, OpenRouter, Together, Ollama, LM Studio, any OpenAI-compatible server, offline demo |
| Assistants (plugin and skills) | Claude Code (tested end to end); Google Antigravity and ChatGPT (used in evaluations); Claude.ai, Gemini CLI, Gemini app, Cursor, GitHub Copilot, Codex, Windsurf, Cline (not yet tested live) |
| Operating systems | Plugin and skills: wherever the assistant runs. App: Linux, macOS, Windows (installer tested in CI). Desktop: Linux, Windows 10 and 11, macOS on Apple Silicon (unsigned; Windows and Mac tested only on GitHub's machines) |
| Store | Snap Store: `bubs-desktop` |

## What is proven, and what isn't

- **Measured:** on fresh one-agent tasks, Bubs scored the same as the assistant alone and used about 11% more tokens (evaluation round five, 3 Claude models, 3 runs each). A real multi-role code review found all 10 planted problems, for about 4 times the tokens. In Google Antigravity, Bubs won 8 of 18 pairs and lost none, all on tasks whose criteria ask for sources or a board. [All rounds](https://bubs.getarq.in/evals/).
- **Real builds:** whole apps built with Claude Haiku 5.5 took about 20 minutes and 26 to 30 US cents each; they are starting points, not finished products. [What to expect](https://bubs.getarq.in/guides/what-to-expect/).
- **Not yet tested:** real runs with providers other than Anthropic, a real local model, two providers in one run, Bubs Desktop on Wayland, GNOME/KDE variants and multiple monitors.

## Who it is for

- Developers and solo founders who use an AI assistant and want planning, delegation and an independent check built in.
- People who want an AI team on their own computer, with their own key or a local model.
- Not for: teams that need a hosted, multi-user service, or developers building their own agent product in code.

## More

[Features](https://bubs.getarq.in/features.md) · [Architecture](https://bubs.getarq.in/architecture.md) · [Install locally](https://bubs.getarq.in/local-installation.md) · [Integrations](https://bubs.getarq.in/integrations.md) · [Security](https://bubs.getarq.in/security.md) · [Changelog](https://bubs.getarq.in/changelog.md) · [FAQ](https://bubs.getarq.in/faq.md) · [Comparison](https://bubs.getarq.in/comparison.md)
