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

Built-in tools, all confined to the workspace folder (paths that escape it are refused):
`read_file`, `list_files` (read), `write_file` (write), `delete_file` (destructive), `memory_search` (read).

That is the whole built-in set. There is no web search, browser, shell, Git or deployment tool yet; roles
that need those say so instead of pretending. New tools register through `tools.Tool` with a level.

Every call, approval and denial is written to the audit trail with arguments redacted. Tool results go
back to the model wrapped as untrusted data. A task may take at most 6 tool steps.

Tasks the plan marks `side_effect` (publish, send, delete, deploy, pay) need a yes before they start,
whatever the tool mode.
