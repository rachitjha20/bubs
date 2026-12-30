# Tool permissions

Each tool has a level: `read`, `write`, `external`, `destructive` or `financial`.

| Level | read-only | restricted (default) | full |
|---|---|---|---|
| read | allow | allow | allow |
| write | deny | ask | allow |
| external | deny | ask | ask |
| destructive | deny | ask | ask |
| financial | deny | deny | ask |

Per-tool rules (`allow`, `ask`, `deny`) can tighten a tool. They can't remove the approval for
destructive, external or financial tools, and can't allow anything the mode denies.

Rules are saved in the database (`settings`, keys `tool_rule.<tool>`) and loaded on start, so a `deny`
survives a restart. A change is checked whole before anything is applied: an unknown tool, an unknown rule,
an unknown field or a bad mode rejects the whole request and changes nothing.

Approvals accept only a real `true`. The web API returns 400 for `"yes"`, `1`, `"false"` or anything else
that is not a JSON boolean, and a missing or late answer is a no.

Cancelling a run, or a task passing its deadline, stops tool use: Bubs checks before every provider call,
after every response and before every tool call, and an approval prompt that is waiting is withdrawn. A tool
call that has already started is not interrupted, so a write that began before the cancel can still finish;
the audit trail shows `stopped` for every call that was refused.

Built-in tools, all confined to the workspace folder (paths that escape it are refused):
`read_file`, `list_files` (read), `write_file` (write), `delete_file` (destructive), `memory_search` (read).
A long file comes from `read_file` in parts of about 8,000 characters that say which lines they show and
the `start_line` to read on; a tool answer that is still too long says where it was cut.

That is the whole built-in set. There is no browser, shell, Git or deployment tool yet; roles that need
those say so instead of pretending. Web search is not a Bubs tool: with the `web_search` setting on, the
provider's own search (Gemini, OpenAI or Anthropic) runs on the provider's side and is billed there. New tools register through `tools.Tool` with a level.
Tools from MCP servers you add in config.json join this set as `mcp__<server>__<tool>`, under the same
checks; their level defaults to `external` (see [MCP](MCP.md)).

Every call, approval and denial is written to the audit trail with arguments redacted. Tool results go
back to the model wrapped as untrusted data. A task may take at most 6 tool steps.

Tasks the plan marks `side_effect` (publish, send, delete, deploy, pay) need a yes before they start,
whatever the tool mode.
