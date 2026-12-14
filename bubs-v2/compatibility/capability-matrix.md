# Runtime capability matrix

"Documented" means the platform's own documentation says so (sources at the end). "Tested here" means
this repository exercised it. Nothing OpenAI-side has been tested here: no ChatGPT account or API key
is available to the build, and the API host is not reachable from it.

| Capability | ChatGPT Skills | Custom GPT | OpenAI API: skill in one call | OpenAI API: Bubs runner | Claude Code | Codex |
|---|---|---|---|---|---|---|
| How Bubs runs | skill read by the chat model | instructions + knowledge files | skill in a hosted or local shell | one API call per role | skill + subagents (or the V1 plugin) | skill + subagents |
| Independent agents | no in a normal chat; workspace agents may run hosted subagents (documented) | no | no (one context) | **yes**, one call per role | yes (documented, tested here with V1) | yes (documented) |
| Genuine parallel runs | no in a normal chat | no | no | **yes**, `--parallel N` (tested offline) | yes, concurrent subagents (documented) | yes (documented) |
| Web research | if Web search is on | if Web search is on | web search tool (documented) | per task, web search tool | WebSearch/WebFetch tools | if enabled in Codex |
| Code execution | if the workspace allows code tools | Code Interpreter & Data Analysis toggle | hosted shell (documented) | none (the roles get no code tool) | yes (shell) | yes (sandboxed shell) |
| File generation | downloadable files from code tools | downloadable files from Code Interpreter | files in the container | text in `run.json`; you save files | yes, on disk | yes, on disk |
| Image generation | if image generation is on | Image generation toggle | image generation tool (documented) | not wired | only through a tool or skill the user adds | only through a tool the user adds |
| Browser (render, screenshot) | no, unless an agent or browser tool is offered | no | computer use tool (documented), not wired by Bubs | no | only with a browser tool (Playwright etc.) | only with a browser tool |
| Persistent storage | workspace memory if enabled; else none | none between chats | container is discarded when it expires (documented) | `plan.json`, `run.json` on disk | files on disk; V1 ledger | files on disk |
| External integrations | apps/connectors the workspace has | apps or actions (not both) | MCP and function tools (documented) | none by design | MCP servers, plugins | MCP servers |
| Human approval | ChatGPT's own confirmations; Bubs asks in chat | Bubs asks in chat | your code decides; docs recommend approval for writes | terminal prompt for `side_effect` tasks | Claude Code permission prompts + Bubs gates | Codex approval policy + Bubs gates |
| Usage numbers for the card | none shown to the model | none | in the API response | **yes**, from the API response | V1 ledger (self-reported) | none |

Bubs' rule: the Captain reads this as what's *possible*, then marks only what it can see in the
conversation (`SKILL.md`, section 6).

Sources: OpenAI Academy, Skills; OpenAI docs, Build skills and Codex subagents; OpenAI Help, Knowledge
in GPTs; OpenAI API docs, Skills and Using tools; OpenAI Agents SDK docs; Claude Code docs, Subagents.
Links are in `../README.md`.
