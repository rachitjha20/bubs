# Bubs V2: skill and local app

Bubs is a team of 31 AI roles: research, strategy, finance, marketing, sales, operations, hiring,
product, design, engineering, QA and security. You can use it in two ways.

| | Skill Mode | Application Mode |
|---|---|---|
| What it is | The `bubs-v2` skill folder: a Captain plus role cards, workflows and team presets | A local program: the same roles, plus memory, context control, a token dashboard and tool permissions |
| Where it runs | Inside ChatGPT, Claude, Claude Code, Codex, the Gemini app, Gemini CLI or Antigravity CLI, or any agent that reads `SKILL.md` folders | On your computer: a command line, and a web page at 127.0.0.1 if you install the optional web part |
| Needs | Nothing to install. No API key | Python 3.10+. A model: a key for a cloud service (Anthropic, OpenAI, Gemini, Mistral, DeepSeek, xAI, Groq, OpenRouter, Together) or a local server (Ollama, LM Studio). An offline demo model works with neither |
| Memory | Whatever the host offers | Local SQLite with full-text search. Never synced anywhere |

## Quick start

This is the 2.0.0b12 public beta. Install it with one command (Linux and macOS:
`curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh`;
Windows: see the [install guide](docs/INSTALLATION.md), which also covers upgrades, running it as a
background service and installing by hand). Scripts and other programs can use it through its [API](docs/API.md).

```bash
cd bubs-app
python3 -m bubs_core setup          # asks: How would you like to use Bubs? and which provider
export ANTHROPIC_API_KEY=...        # the key for the provider you picked (setup names the variable)
python3 -m bubs_core doctor         # checks the key and the model name without using tokens
python3 -m bubs_core run "Check if a dog-walking app could work in Pune" --team startup
pip install "fastapi>=0.110" "uvicorn>=0.29"   # optional: the web app
python3 -m bubs_core serve          # opens on http://127.0.0.1:8765/
```

On Windows, use `py` instead of `python3`, and set the key with `$env:ANTHROPIC_API_KEY="..."` in PowerShell.
Never paste a key into a chat, a config file or an issue: Bubs reads it only from the environment.

The core uses only the Python standard library. The web app is the only part with dependencies.

## What Application Mode does

- **Plans and runs a team.** The Captain picks the smallest team for the goal (or uses a preset with
  `--team`, or a workflow with `--workflow`), each role works with the outputs it depends on, a critic can
  send work back once, and the Captain writes one final answer. `--after last` follows up on a run.
- **Reads your files.** `--file` (or the New run picker) takes text, Markdown, CSV, JSON and code, and
  PDF, Word, Excel and PowerPoint files. Each role gets them in full when they fit, or else the passages that match its task.
- **Shows and caps the cost.** Tokens are labelled actual or estimated; cost is in dollars from built-in
  Claude, OpenAI and Gemini list prices (or yours). `run_token_limit` and `run_cost_limit` stop a run
  early; `model_tiers` sends small roles to a cheaper model.
- **Stays light.** Memory stays flat over hundreds of runs, and on Claude every role reads one cached
  copy of the shared rules instead of paying to write its own.
- **Remembers, locally.** Facts and decisions go in a SQLite database with full-text search, which you can
  review, export and delete. Memory is never sent anywhere except inside a request to your model.
- **Uses tools with permission.** Workspace files and memory search, opt-in web search from the provider,
  and MCP servers. Writes ask first by default; deleting and anything outward always ask.
- **Survives interruptions.** Each task is saved as it ends; `retry` reruns only what didn't finish;
  `export` writes a Markdown report.
- **Lets two AIs race (opt-in).** With `race` on, one request can be done by two AIs, each in its own copy of
  the folder. A checker picks the better one (Bubs' own checks first, then a blind AI comparison) and only the
  pick reaches your folder, where Undo can take it back. It costs about twice as much.
- **Falls back.** If the main model fails or refuses, the task moves to a backup model you list in
  `fallbacks` (a local model, say), and the run says so.
- **Writes for you.** `profile set --name ... --language ... --tone ...` (or Settings, About you) shapes every
  answer. Learning from your requests stays off unless you turn it on.
- **Shows the team at work.** In the web app each role is an animated bot that acts out what it is doing:
  thinking, typing, using a tool, checking, asking for your OK, done or failed.
- **Runs as a service, tells you about updates.** `service install` keeps it running at login with a
  stable API token; `doctor` and the web app say when a newer version is out; `upgrade` installs it.
- **Tells you what's wrong.** `doctor` checks the key and the model name without using tokens and ends
  with the next step; a wrong key or model name stops a run at once with the fix.

## Docs

[Installation](docs/INSTALLATION.md) · [Skill Mode](docs/SKILL_MODE.md) · [Application Mode](docs/APPLICATION_MODE.md) ·
[Memory](docs/MEMORY_ARCHITECTURE.md) · [Token optimisation](docs/TOKEN_OPTIMIZATION.md) ·
[Providers](docs/PROVIDER_SETUP.md) · [API](docs/API.md) · [Security](docs/SECURITY.md) · [Tool permissions](docs/TOOL_PERMISSIONS.md) · [MCP servers](docs/MCP.md) · [Your own roles](docs/CUSTOM_ROLES.md) ·
[Troubleshooting](docs/TROUBLESHOOTING.md) · [Contributing](docs/CONTRIBUTING.md) · [Changelog](docs/CHANGELOG.md) ·
[Architecture](docs/ARCHITECTURE.md) · [Workload balancing](docs/SCHEDULING.md) · [Compatibility](docs/COMPATIBILITY.md) · [Verification report](docs/VERIFICATION_REPORT.md)

## Honest limits

- The memory database is **not encrypted** by Bubs. Use your operating system's disk encryption.
- Token numbers are labelled. "Actual" comes from the provider's response; "estimated" is Bubs counting
  about 4 characters per token for ASCII, one token per character for other scripts such as Hindi. Cache savings are shown only when the provider reports cache reads.
- Memory deletion removes text from Bubs's database and its log, not from your backups or disk snapshots.
- PDFs are read from their text layer: scanned pages, password-protected files and fonts without a text map
  are refused with the reason (installing `pypdf` helps with unusual ones). Old .doc, .xls and .ppt files
  need saving in the newer format.
- Live streamed output is tested against fake streams only, and memory extraction is English-only and keyword-based. The built-in tools are workspace files, memory search and (opt-in) the provider's own web search; MCP servers add more.
- With OpenAI, Bubs sends `store: false` so responses aren't kept as application state. That is not zero
  data retention: OpenAI's abuse-monitoring logs still follow its own policy (see docs/SECURITY.md).
- With Ollama, Bubs sets the context window from the model's own limit and lowers its budget to fit.
  It can't see your GPU memory, so a large window may still be slow on a small machine.
- Every provider adapter is tested against a local fake server that speaks its documented format.
  None has been run against the live service from this repository's test suite; live tests are opt-in.
