# Security and privacy

- **Keys**: environment variables or the OS keyring only. `config.json` refuses any value that looks
  like a secret. The memory store refuses secret-looking text. Provider error messages are redacted.
  An adapter's `repr` never shows its key.
- **Redaction** runs before anything is written to the run record, trace, audit log or memory event log.
  A test plants a key in a goal, a task and a model reply and checks the database file's bytes.
- **Local only**: the web app binds to 127.0.0.1, refuses requests whose Host isn't localhost (blocks DNS
  rebinding), and needs a per-launch token on every API call (blocks other web pages in your browser).
- **Untrusted content**: memories, dependency outputs, tool results and the user's request are wrapped as
  untrusted data with an unforgeable end marker. The security policy is always first and never budget-cut.
  Memory can't override it.
- **Memory leaves the machine** only inside a prompt for a run you started, and only the memories
  retrieval picked for that task. There is no sync. Turn memory off and nothing is retrieved.
- **Encryption**: the database is not encrypted by Bubs. Its file is created with owner-only permissions
  (0600, folder 0700). Use OS disk encryption. Bubs never claims otherwise.
- **Deletion** is real: secure-delete is on, so deleted memory text is overwritten in the file and removed
  from the search index.
- **Approvals**: side-effect tasks and destructive, external or financial tool calls always need a yes.
- **Reporting**: see the repository's `SECURITY.md`.
