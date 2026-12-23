# Compatibility matrix

Model support and host-runtime support are different: the host installs skills and starts agents.

## Skill Mode hosts

| Host | Install | Separate agents | Web | Files / code | Bubs runs roles as |
|---|---|---|---|---|---|
| Claude Code | copy folder (wizard can) | yes | yes | yes | independent / parallel |
| Codex | copy to `.agents/skills` (wizard can) | yes | if enabled | yes | independent / parallel |
| ChatGPT (Skills or Custom GPT) | user uploads | no | toggle | uploads, code toggle | simulated |
| Claude.ai / desktop | user uploads | no | toggle | uploads, code toggle | simulated |
| Gemini CLI (**unverified**) | Bubs copies the V2 skill to `~/.gemini/skills/bubs` on your yes; Gemini CLI loads it as an Agent Skill after you approve it | not verified | yes | yes | simulated unless a subagent tool is visible |
| Plain chat with no skill support | paste the knowledge file | no | no | no | simulated, user-assisted |

## Application Mode providers

| Provider | Generate | Stream | Tools | Usage | Prompt cache evidence | Model list | Tested |
|---|---|---|---|---|---|---|---|
| OpenAI (Responses) | yes | yes | yes | actual | `cached_tokens` | yes | fake server (web search: fake server, opt-in) |
| Anthropic (Messages) | yes | yes | yes | actual | `cache_read_input_tokens`, explicit breakpoint | yes | fake server (web search and pause_turn: fake server, opt-in) |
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

The Gemini CLI route is unverified. Bubs copies the V2 skill folder (the same one every other runtime
gets) to `~/.gemini/skills/bubs`, which Gemini CLI's Agent Skills documentation names as the user skills
folder; nobody has yet run it in a clean Gemini CLI. The wizard says so. The repository's separate V1
Gemini extension (`gemini-extension.json`) is still checked by a test, but it is not the V2 skill.
