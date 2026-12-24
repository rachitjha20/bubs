# Bubs V2: skill and local app

Bubs is a team of 31 AI roles: research, strategy, finance, marketing, sales, operations, hiring,
product, design, engineering, QA and security. You can use it in two ways.

| | Skill Mode | Application Mode |
|---|---|---|
| What it is | The `bubs-v2` skill folder: a Captain plus role cards, workflows and team presets | A local program: the same roles, plus memory, context control, a token dashboard and tool permissions |
| Where it runs | Inside ChatGPT, Claude, Claude Code, Codex or any agent that reads `SKILL.md` folders | On your computer: a command line, and a web page at 127.0.0.1 if you install the optional web part |
| Needs | Nothing to install. No API key | Python 3.10+. A model: a key for a cloud service (Anthropic, OpenAI, Gemini, Mistral, DeepSeek, xAI, Groq, OpenRouter, Together) or a local server (Ollama, LM Studio). An offline demo model works with neither |
| Memory | Whatever the host offers | Local SQLite with full-text search. Never synced anywhere |

## Quick start

```bash
cd bubs-app
python3 -m bubs_core setup          # asks: How would you like to use Bubs? and which provider
export ANTHROPIC_API_KEY=...        # the key for the provider you picked (setup names the variable)
python3 -m bubs_core doctor         # checks the key and the model name without using tokens
python3 -m bubs_core run "Check if a dog-walking app could work in Pune" --team startup
pip install "fastapi>=0.110" "uvicorn>=0.29"   # optional: the web app
python3 -m bubs_core serve          # opens on http://127.0.0.1:8765/
```

The core uses only the Python standard library. The web app is the only part with dependencies.
On Windows, use `py` instead of `python3`, and set the key with `$env:ANTHROPIC_API_KEY="..."` in PowerShell.
Never paste a key into a chat, a config file or an issue: Bubs reads it only from the environment.

## Docs

[Installation](docs/INSTALLATION.md) · [Skill Mode](docs/SKILL_MODE.md) · [Application Mode](docs/APPLICATION_MODE.md) ·
[Memory](docs/MEMORY_ARCHITECTURE.md) · [Token optimisation](docs/TOKEN_OPTIMIZATION.md) ·
[Providers](docs/PROVIDER_SETUP.md) · [Security](docs/SECURITY.md) · [Tool permissions](docs/TOOL_PERMISSIONS.md) · [MCP servers](docs/MCP.md) · [Your own roles](docs/CUSTOM_ROLES.md) ·
[Troubleshooting](docs/TROUBLESHOOTING.md) · [Contributing](docs/CONTRIBUTING.md) · [Changelog](docs/CHANGELOG.md) ·
[Architecture](docs/ARCHITECTURE.md) · [Compatibility](docs/COMPATIBILITY.md) · [Verification report](docs/VERIFICATION_REPORT.md)

## Honest limits

- The memory database is **not encrypted** by Bubs. Use your operating system's disk encryption.
- Token numbers are labelled. "Actual" comes from the provider's response; "estimated" is Bubs counting
  about 4 characters per token for ASCII, one token per character for other scripts such as Hindi. Cache savings are shown only when the provider reports cache reads.
- Memory deletion removes text from Bubs's database and its log, not from your backups or disk snapshots.
- Live streamed output is tested against fake streams only, and memory extraction is English-only and keyword-based. The built-in tools are workspace files, memory search and (opt-in) the provider's own web search; MCP servers add more.
- With OpenAI, Bubs sends `store: false` so responses aren't kept as application state. That is not zero
  data retention: OpenAI's abuse-monitoring logs still follow its own policy (see docs/SECURITY.md).
- With Ollama, Bubs sets the context window from the model's own limit and lowers its budget to fit.
  It can't see your GPU memory, so a large window may still be slow on a small machine.
- Every provider adapter is tested against a local fake server that speaks its documented format.
  None has been run against the live service from this repository's test suite; live tests are opt-in.
