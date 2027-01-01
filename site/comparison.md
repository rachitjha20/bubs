# Bubs compared with other multi-agent tools

> A factual comparison, written by the Bubs project. Facts about other tools come from their own package pages (PyPI) or documentation, on the dates shown; we have not benchmarked Bubs against any of them. Tell us on [GitHub](https://github.com/rachitjha20/bubs/issues) if something is out of date. Last checked: 31 December 2026.

## The short version

- **Bubs** is a ready-made team (a Captain and 31 roles) that you add to an AI assistant you already use, or run in its own local app. You talk to it in plain words. No code.
- **Agent frameworks** (CrewAI, LangGraph, AutoGen, MetaGPT, CAMEL) are libraries for writing your own multi-agent programs in Python.
- **Claude Code subagents** are the building block Bubs uses in Claude Code; **Claude Code agent teams** are a separate, experimental feature where teammates message each other.
- **Coding agents** such as OpenHands are single products focused on software work.

## Side by side

| | What it is | You use it by | Licence | Checked |
|---|---|---|---|---|
| Bubs | A team of 31 roles with triage, short briefs and a check by a different role; plugin, skills, local app and desktop app | Installing it, then asking in plain words | Apache 2.0 | v2.0.0b54 |
| Claude Code subagents | A Claude Code feature: agents defined in Markdown files | Writing the files yourself | Part of Claude Code | 27 Dec 2026 ([page](https://bubs.getarq.in/compare/bubs-vs-claude-code-subagents/)) |
| Claude Code agent teams | Experimental Claude Code feature: full sessions that message each other and share a task list | A setting, then asking | Part of Claude Code | 27 Dec 2026 |
| CrewAI | Python framework "for orchestrating role-playing, autonomous AI agents" | Writing Python | MIT (checked 26 Dec 2026) | 1.15.56 on PyPI, 31 Dec 2026 |
| LangGraph | Python library for "stateful, multi-actor applications with LLMs" | Writing Python (Python 3.11+) | MIT | 1.3.6 on PyPI, 31 Dec 2026 |
| AutoGen (agentchat) | Microsoft's "agents and teams library" | Writing Python | MIT | 0.7.5 on PyPI, 31 Dec 2026 |
| MetaGPT | "The Multi-Agent Framework" | Writing Python (3.9 to 3.11) | MIT | 0.8.2 on PyPI, 31 Dec 2026 |
| CAMEL | "Communicative Agents for AI Society Study" | Writing Python | Apache 2.0 | 0.2.90 on PyPI, 31 Dec 2026 |
| OpenHands | An AI coding agent: "Code Less, Make More" | Its own app or CLI (Python 3.12+) | MIT | 1.11.0 on PyPI, 31 Dec 2026 |

Many other Claude Code plugins also add teams of agents. We have not compared them.

## How Bubs differs, factually

- **No code:** you don't write agents, graphs or crews; the roles and rules are already written.
- **Triage first:** a small question gets a plain answer and no team.
- **Independent check:** a task counts as verified only when a different role checks it with evidence; self-checks are labelled.
- **Where it runs:** inside Claude Code (tested), other assistants (mostly not yet tested), or on your computer through the Bubs app and Bubs Desktop with 14 AI provider choices.
- **Costs more tokens:** 8% to 57% more than the same model alone in our tests, and no measurable quality gain on fresh one-agent tasks.

## When to pick something else

- You are building a product on agents and need control in code: pick a framework such as LangGraph, CrewAI or AutoGen.
- You already know which specialists you want in Claude Code: plain subagents are cheaper.
- You want agents that debate each other: Claude Code agent teams fit that better; Bubs' roles report only to the Captain.

Detailed pages: [Bubs vs Claude Code subagents and agent teams](https://bubs.getarq.in/compare/bubs-vs-claude-code-subagents/) · [Bubs vs CrewAI and LangGraph](https://bubs.getarq.in/compare/bubs-vs-crewai-langgraph/)
