# Runtime capability matrix

"Documented" means the platform's own documentation says so (sources at the end). "Tested here" means
this repository exercised it. Nothing OpenAI-side has been tested here: no ChatGPT account or API key
is available to the build, and the API host is not reachable from it.

| Capability | ChatGPT Skills | Custom GPT | OpenAI API: skill in one call | OpenAI API: Bubs runner | Claude Code | Codex | ChatGPT agent / Work | Gemini CLI (unverified) |
|---|---|---|---|---|---|---|---|---|
| How Bubs runs | skill read by the chat model | instructions + knowledge files | skill in a hosted or local shell | one API call per role | skill + subagents (or the V1 plugin) | skill + subagents | the agent's tools in a hosted environment, when the conversation offers them | skill read from `~/.gemini/skills/` |
| Independent agents | no in a normal chat; workspace agents may run hosted subagents (documented) | no | no (one context) | **yes**, one call per role | yes (documented, tested here with V1) | yes (documented) | only if a tool that starts one is visible | custom subagents (documented), not verified with Bubs |
| Genuine parallel runs | no in a normal chat | no | no | **yes**, `--parallel N` (tested offline) | yes, concurrent subagents (documented) | yes (documented) | not assumed; only if visibly concurrent | not documented; mark no |
| Web research | if Web search is on | if Web search is on | web search tool (documented) | per task, web search tool | WebSearch/WebFetch tools | if enabled in Codex | the agent's browser or search, if offered | `google_web_search`, `web_fetch` |
| Code execution | if the workspace allows code tools | Code Interpreter & Data Analysis toggle | hosted shell (documented) | none (the roles get no code tool) | yes (shell) | yes (sandboxed shell) | a terminal or code tool, if offered | `run_shell_command`, with confirmation |
| File generation | downloadable files from code tools | downloadable files from Code Interpreter | files in the container | text in `run.json`; you save files | yes, on disk | yes, on disk | downloadable files, if offered | yes, on disk (edits confirmed) |
| Image generation | if image generation is on | Image generation toggle | image generation tool (documented) | not wired | only through a tool or skill the user adds | only through a tool the user adds | if image generation is on | none built in |
| Browser (render, screenshot) | no, unless an agent or browser tool is offered | no | computer use tool (documented), not wired by Bubs | no | only with a browser tool (Playwright etc.) | only with a browser tool | a visual browser / computer use, when the agent has it | browser agent, opt-in in settings |
| Persistent storage | workspace memory if enabled; else none | none between chats | container is discarded when it expires (documented) | `plan.json`, `run.json` on disk | files on disk; V1 ledger | files on disk | none assumed between chats | files on disk |
| External integrations | apps/connectors the workspace has | apps or actions (not both) | MCP and function tools (documented) | none by design | MCP servers, plugins | MCP servers | connectors/apps the workspace allows | MCP servers |
| Human approval | ChatGPT's own confirmations; Bubs asks in chat | Bubs asks in chat | your code decides; docs recommend approval for writes | terminal prompt for `side_effect` tasks | Claude Code permission prompts + Bubs gates | Codex approval policy + Bubs gates | the agent pauses for confirmations; Bubs also asks before outward actions | Gemini CLI confirmations + Bubs gates |
| Usage numbers for the card | none shown to the model | none | in the API response | **yes**, from the API response | V1 ledger (self-reported) | none | none shown to the model | usually none for the model |

ChatGPT agent / Work and Gemini CLI columns follow their platforms' documentation; their names and
availability change by plan, region and version, so check them in your own environment.

Bubs' rule: the Captain reads this as what's *possible*, then marks only what it can see in the
conversation (`SKILL.md`, section 6).

Sources: OpenAI Academy, Skills; OpenAI docs, Build skills and Codex subagents; OpenAI Help, Knowledge
in GPTs; OpenAI API docs, Skills and Using tools; OpenAI Agents SDK docs; Claude Code docs, Subagents; Gemini CLI docs (Agent Skills, Subagents, Tools reference).
Links are in `../README.md`.
