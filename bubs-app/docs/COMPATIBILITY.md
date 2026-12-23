# Compatibility matrix

Model support and host-runtime support are different: the host installs skills and starts agents.

## Skill Mode hosts

| Host | Install | Separate agents | Web | Files / code | Bubs runs roles as |
|---|---|---|---|---|---|
| Claude Code | copy folder (wizard can) | yes | yes | yes | independent / parallel |
| Codex | copy to `.agents/skills` (wizard can) | yes | if enabled | yes | independent / parallel |
| ChatGPT (Skills or Custom GPT) | user uploads | no | toggle | uploads, code toggle | simulated |
| Claude.ai / desktop | user uploads | no | toggle | uploads, code toggle | simulated |
| Gemini CLI (**unverified**) | user runs `gemini extensions install` (wizard prints it); installs the repository's V1 extension (`gemini-extension.json`, `GEMINI.md`, `skills/`), not the V2 skill | not verified | yes | yes | simulated unless checked |
| Plain chat with no skill support | paste the knowledge file | no | no | no | simulated, user-assisted |

## Application Mode providers

| Provider | Generate | Stream | Tools | Usage | Prompt cache evidence | Model list | Tested |
|---|---|---|---|---|---|---|---|
| OpenAI (Responses) | yes | yes | yes | actual | `cached_tokens` | yes | fake server |
| Anthropic (Messages) | yes | yes | yes | actual | `cache_read_input_tokens`, explicit breakpoint | yes | fake server |
| Gemini | yes | yes | yes | actual | `cachedContentTokenCount` | yes | fake server (web search: fake server, opt-in) |
| Ollama | yes | yes | model-dependent | actual (local counts) | none | yes | fake server |
| LM Studio | yes | yes | model-dependent | if reported | none | yes | fake server |
| OpenAI-compatible | yes | yes | server-dependent | if reported | if reported | yes | fake server |
| Offline mock | yes | yes | scripted | estimated | none | yes | real |

Runs stream through these adapters when the `streaming` setting is on (see APPLICATION_MODE.md). Tested against fake streams only.

"fake server" means a local HTTP server that speaks the provider's documented format. Live checks exist
(`tests/test_app_live.py`) but have not been run from this repository yet.

## Platforms

Python 3.10+ on macOS, Linux and Windows (standard library only; paths via `os.path`). Developed and
tested on Linux with Python 3.13 and SQLite 3.53.

The Gemini CLI route is unverified: the manifest is checked by a test for the fields the route relies on
(`name`, `version`, a `contextFileName` that exists, `skills/bubs/SKILL.md`), but nobody has run the install
in a clean Gemini CLI. The wizard says so.
