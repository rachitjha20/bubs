# Tool mapping

Role cards name capabilities, not product tools. This table maps them.

| Capability | ChatGPT / Custom GPT | OpenAI API | Claude Code | Codex | Gemini CLI |
|---|---|---|---|---|---|
| `web` | Web search | `web_search` tool | WebSearch, WebFetch | web search (when enabled) | `google_web_search`, `web_fetch` |
| `code` | Code Interpreter & Data Analysis (Python) | hosted shell or your local shell | Bash | shell (sandboxed) | `run_shell_command` (confirmed) |
| `files` | files from code tools, offered for download | container files; the runner returns text | Read, Write, Edit | file edits in the workspace | `read_file`, `glob`, `grep_search`, `write_file`, `replace` |
| `images` | Image generation | image generation tool | a tool or skill the user adds | a tool the user adds | none built in |
| `browser` | not available in a plain chat | computer use tool (not wired) | Playwright or a browser MCP | a browser tool the user adds | browser agent (opt-in) |
| `agents` | none (simulated roles) | the Bubs runner: one call per role | Agent/Task tool (subagents) | subagents | custom subagents in `.gemini/agents/` (unverified) |
| `storage` | none, or workspace memory | the runner's JSON files | files; V1 ledger | files | files; tracker tools where enabled |
| `external` | apps/actions | MCP, function tools | MCP servers, plugins | MCP servers | MCP servers |

V1 role-card tool names (`Read, Write, Bash, WebSearch, @browser, @image`) map as: Read/Write/Edit/
Grep/Glob → `files`; Bash → `code`; WebSearch/WebFetch → `web`; `@browser` → `browser`; `@image` →
`images`.
