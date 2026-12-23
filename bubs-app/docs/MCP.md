# MCP servers (tools from other programs)

Bubs can use the tools of [MCP](https://modelcontextprotocol.io) servers: a GitHub server, a database
server, a browser server, anything that speaks the Model Context Protocol. Each server tool becomes a Bubs
tool named `mcp__<server>__<tool>` and goes through the same permission check, approvals and audit trail
as the built-in tools.

Bubs speaks MCP revision `2025-11-25` (servers that answer with an older revision are accepted) over:

- **stdio**: Bubs starts the server program and talks to it over its standard input and output.
- **Streamable HTTP**: JSON-RPC by POST to one URL; the reply may be JSON or a short event stream. The
  session id the server hands out is sent back on every request, and the session is ended when Bubs stops.

Only tools are used. Prompts, resources and sampling requests from a server are not supported (a server
that asks Bubs for something gets "method not found").

## Adding a server

Servers live only in `config.json` in your Bubs folder (`~/.bubs/` or `BUBS_HOME`), under
`mcp_servers`. They can't be added from the web app or `config set`, so a web page can never make Bubs
start a program. Restart Bubs after an edit.

```json
{
  "mcp_servers": {
    "github": {
      "command": ["npx", "-y", "@modelcontextprotocol/server-github"],
      "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "$GITHUB_TOKEN"},
      "level": "external",
      "tools": ["search_repositories", "get_file_contents", "create_issue"],
      "tool_levels": {"search_repositories": "read", "get_file_contents": "read"}
    },
    "docs": {
      "url": "https://mcp.example.com/mcp",
      "headers": {"Authorization": "$DOCS_MCP_AUTH"},
      "timeout": 30
    }
  }
}
```

| Field | Meaning |
|---|---|
| `command` | a local program and its arguments, as a list (stdio). Give this **or** `url` |
| `url` | a remote server (Streamable HTTP). Must be `https://`; plain `http://` only for this computer (localhost) |
| `env`, `headers` | extra environment variables (stdio) or HTTP headers (HTTP). Write `"$NAME"` to read a secret from your environment at start |
| `cwd` | working folder for the program (stdio) |
| `level` | the permission level of the server's tools: `read`, `write`, `destructive` or `external` (default `external`, which always asks) |
| `tool_levels` | a level per tool, overriding `level` |
| `tools` | an allowlist: only these tools are offered to the roles. Leave it out to offer them all |
| `timeout` | seconds per request, 1-600 (default 60) |
| `enabled` | `false` skips the server |

Server names are 1-40 letters, digits, `-` or `_`. A bad entry is skipped and reported; it never stops
Bubs from starting.

## Keys stay out of config

A value that looks like a key or token is refused, with a message telling you to put it in an
environment variable and write `"$NAME"` instead. A `"$NAME"` that isn't set is an error for that server
only. A stdio server gets a small environment (what a program needs to run, such as `PATH` and `HOME`,
plus the `env` you gave it), not the rest of yours, so your provider keys don't reach it.

## Permissions

- A server's tools start at its `level`, or the `tool_levels` entry for that tool.
- A server can mark a tool `destructiveHint`; Bubs then treats it as `destructive`. A server's hints can
  raise a level but never lower it, because they come from the server.
- The tool mode and your per-tool rules (see [TOOL_PERMISSIONS](TOOL_PERMISSIONS.md)) apply as for any
  tool, and every call is written to the audit trail with arguments redacted.
- Tool output goes back to the model wrapped as untrusted data, and a server's tool descriptions are cut
  to 1,000 characters. A server you add is code you trust to run on your computer: add only servers you
  would run yourself.

## Checking

```
python3 -m bubs_core mcp       # each server: connected or the error, its tools, their level and decision
python3 -m bubs_core doctor    # includes the MCP status
```

The web app's Tools page has an "MCP servers" card with the same information.

## Limits

- Tested against a local fake server (stdio and HTTP) in `tests/test_app_mcp.py`, not yet against
  public MCP servers.
- No OAuth sign-in flow: an HTTP server that needs a token gets it from a header you set.
- A task may take at most 6 tool steps, MCP calls included.
