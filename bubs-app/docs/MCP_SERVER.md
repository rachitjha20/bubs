# Bubs as an MCP server (for AI apps on your computer)

Since 2.0.0b26 Bubs is also an [MCP](https://modelcontextprotocol.io) **server**: an AI app on your
computer, such as Claude Desktop, Cursor or Claude Code, can start a Bubs team, follow it and read its
results. (The other direction, Bubs using other programs' MCP tools, is in [MCP.md](MCP.md).)

It is **local only**. The AI app starts `bubs-app mcp-server` on your computer and talks to it over stdio.
That server talks to the Bubs app already running on your computer (Bubs Desktop or the web app). Nothing
is hosted, and your keys, files and history stay on your computer. Runs go to whichever AI service you set
up in Bubs. Web versions of AI apps (for example ChatGPT in a browser) can't reach it: they need a server
on the internet, and this isn't one.

## Set it up

1. Have the Bubs app running: open Bubs Desktop, or run `bubs-app serve` (or `bubs-app service install`
   to keep it running from login). If nothing answers, the MCP server tries to start the web app in the
   background once, as `bubs-app open` does.
2. Print the entry for your AI app:

   ```bash
   bubs-app mcp-server --print-config
   ```

   ```json
   {
     "mcpServers": {
       "bubs": {"command": "/home/you/.bubs/app/venv/bin/python3", "args": ["-m", "bubs_core", "mcp-server"]}
     }
   }
   ```

   The command is the full path of the Python that has Bubs installed, so the AI app finds it without
   your shell's `PATH`. With only Bubs Desktop installed (the Linux `.deb`), use the Python inside it:
   `"command": "/usr/lib/Bubs/engine/python/bin/python3"`, `"args": ["-m", "bubs_core", "mcp-server"]`,
   `"env": {"PYTHONPATH": "/usr/lib/Bubs/engine/lib"}`.
3. Paste the `bubs` entry into the AI app's MCP settings and restart the AI app:
   - Claude Desktop: Settings, Developer, Edit Config (`claude_desktop_config.json`), under `mcpServers`.
   - Cursor: `~/.cursor/mcp.json`, under `mcpServers`.
   - Claude Code: `claude mcp add bubs -- <command> -m bubs_core mcp-server`.

## Tools

| Tool | What it does | Spends money |
|---|---|---|
| `bubs_status` | is Bubs running, which AI, the cost and token limits, the run going now, approvals waiting | no |
| `bubs_suggest_workflows` | Bubs workflows that fit a goal (offline word matching) | no |
| `bubs_start_run` | start a team on a goal (`team`, `workflow`, `size`, `after` optional) | **yes** |
| `bubs_get_run` | status, tasks, cost so far, approvals waiting, the final answer; `wait_seconds` up to 50 | no |
| `bubs_get_result` | the whole run as Markdown (`brief` for the answer and a summary) | no |
| `bubs_list_runs` | the latest runs | no |
| `bubs_cancel_run` | stop a run that's going | no |

Bubs runs one job at a time, as in the app: a second `bubs_start_run` while one is going is refused.

## Your money and your approvals

- **A cost limit is needed.** A run started from another app is refused unless a cost limit per run is set
  in Bubs (`run_cost_limit` in dollars: Bubs Desktop's Settings, the web app's Settings, or
  `config.json` in your Bubs folder), or every AI Bubs would call runs on your computer (the offline demo model, Ollama or LM
  Studio). The backup AIs and any AI per kind of task count too. The message tells the AI app to ask you,
  not to set it itself, and the MCP server can't change settings.
- The app's limits hold as for any run: the cost limit, the token limit, unpriced models refused when a
  cost limit is set, tool permissions and the audit trail.
- **Approvals stay with you.** No tool answers, lists the details of, or skips an approval. When a run
  waits for a yes (a file write, a command, another program's tool), `bubs_get_run` says what it waits for
  and that you answer it in Bubs Desktop or the web app. An approval nobody answers is refused after ten
  minutes.
- The AI app never sees the API token: the MCP server reads it from `~/.bubs/api-token` itself. It only
  talks to `127.0.0.1`, never through a proxy.
- Any AI app you add this server to can start runs on your money up to the limit, so add it only to apps
  you trust, as you would with any MCP server. Most AI apps ask you before each tool call; keep that on for
  `bubs_start_run`.

## How it finds the app

`bubs-app serve` (which Bubs Desktop's built-in engine runs on a port of its own) writes
`~/.bubs/app-address.json` (`BUBS_HOME` if set) with its address, readable by you alone, and removes it when
it stops. The MCP server uses that address, else the `port` setting (default 8765). Only loopback addresses
are used.

## Checked

Tested with the offline demo model against the real web app on a loopback port
(`tests/test_app_mcp_server.py`, 19 tests) and with the official MCP Python SDK's stdio client
(`mcp` 2.3.0): initialize on revision 2025-11-25, list tools, start a run, follow it to the end,
read the report. Not yet tried inside Claude Desktop or Cursor themselves, or on Windows or macOS.
