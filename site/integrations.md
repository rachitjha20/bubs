# Bubs integrations

> Where Bubs runs and which AI services it works with, in the current public release (v2.0.0b54), with how far each one is tested. Last checked: 31 December 2026.

## AI assistants (plugin and skills)

| Assistant | How Bubs is installed | What runs | Tested |
|---|---|---|---|
| Claude Code | Plugin: `/plugin install bubs --marketplace rachitjha20/bubs`, then `/bubs:bubs-setup` | 11 skills, 31 real subagents, hooks, status line, widget | End to end |
| Google Antigravity | Portable skill folder in `~/.gemini/config/skills/bubs/` | Roles played in one conversation | Evaluation round eight (36 runs) |
| ChatGPT | Skill upload (`dist/chatgpt/bubs.zip`) or a Custom GPT | Roles played in one conversation | Skill text in evaluation round six; installing not yet tested |
| Claude.ai and Claude desktop | Skill upload (`dist/bubs.zip`), code execution on | Roles one after another | Not yet |
| Gemini CLI | `gemini extensions install https://github.com/rachitjha20/bubs` | Skills and a context file | Not yet |
| Gemini app | Upload the portable skill folder (Customize, Skills) | Roles in one conversation | Not yet |
| Cursor, GitHub Copilot, Codex, Windsurf, Cline | `npx skills add rachitjha20/bubs -a <cursor / github-copilot / codex / windsurf / cline>` (open Agent Skills format) | Roles in one conversation | Not yet |

Step-by-step guide for each: https://bubs.getarq.in/install/

## AI services (Bubs app and Bubs Desktop)

| Service | Kind | Used in real runs |
|---|---|---|
| Anthropic (Claude) | Cloud | Yes: whole-app builds on Claude Haiku 5.5 |
| Groq | Cloud | One small real run, as the checker (31 Dec) |
| OpenAI, Gemini, Mistral, DeepSeek, Qwen, xAI, OpenRouter, Together | Cloud | Offline tests only |
| Ollama, LM Studio | Local | Offline tests only |
| Any OpenAI-compatible server | Local or cloud | Offline tests only |
| Offline demo | Built in, no key | Used for screenshots and tests |

Bubs Desktop can use one AI for everything, or a different AI per kind of job and per helper (one real run: Claude wrote, Groq checked). `python3 -m bubs_core live-check` runs a short, capped check against the services you have keys for.

## Model Context Protocol (MCP)

- **Client:** the app's roles can use tools from MCP servers you add. Tried against ten published MCP servers with an offline model.
- **Server:** `bubs-app mcp-server` lets an AI app on your computer hand work to Bubs over stdio, locally only. Tested with the official MCP Python SDK; not yet inside Claude Desktop or Cursor.

## Browsers (for the browser test)

Chrome, Chromium, Edge, Brave or Firefox already on your computer. Nothing is downloaded. Needs Run code on.

## Not integrated

No hosted API, no Slack or email bot, no CI service integration, no multi-user server.
