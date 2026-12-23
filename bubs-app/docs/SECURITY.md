# Security and privacy

- **Keys**: environment variables or the OS keyring only. `config.json` refuses any value that looks
  like a secret. The memory store refuses secret-looking text. Provider error messages are redacted.
  An adapter's `repr` never shows its key.
- **Redaction** runs before anything is written to the run record, trace, audit log or memory event log.
  A test plants a key in a goal, a task and a model reply and checks the database file's bytes.
- **Local only**: the web app binds to 127.0.0.1, refuses requests whose Host isn't localhost (blocks DNS
  rebinding), and needs a per-launch token on every API call (blocks other web pages in your browser).
- **Cancel is cooperative**: it stops new model calls, tool calls and approvals for that run only; it does
  not interrupt or undo a step already under way (see Application Mode, Runs and cancelling).
- **Untrusted content**: memories, dependency outputs, tool results and the user's request are wrapped as
  untrusted data with an unforgeable end marker. The security policy is always first and never budget-cut.
  Memory can't override it.
- **Memory leaves the machine** only inside a prompt for a run you started, and only the memories
  retrieval picked for that task. There is no sync. Turn memory off and nothing is retrieved.
- **What providers keep** (cloud providers only; Ollama and LM Studio run on your machine):
  - *OpenAI*: every request sends `store: false`, so OpenAI does not keep the response as application
    state (its default is at least 30 days). This is **not** zero data retention. OpenAI may still keep
    abuse-monitoring logs under its own policy; only a separate zero-data-retention agreement with OpenAI
    changes that, and Bubs can't see or set it. If a server refuses `store: false`, Bubs stops with a
    config error and does not resend without it.
  - *Reasoning items*: with `store: false`, OpenAI reasoning models return their reasoning encrypted, and
    Bubs passes it back on the next step of a tool loop. Bubs can't read it, and keeps it in memory for
    that task only: it is never written to the trace, run record or database. Gemini thought signatures are
    handled the same way.
  - *Anthropic and Gemini*: Bubs sets no retention option for them; their own data policies apply.
  - *Web search* (`web_search`, off by default) lets the provider (Google, OpenAI or Anthropic) run
    searches based on the prompt, billed by that provider. The queries and source links go in the run
    trace; turn it on only if that is acceptable. Search results are the provider's, not Bubs's
    untrusted-data wrapping, so treat cited pages as you would any web source.
- **Encryption**: the database is not encrypted by Bubs. Its file is created with owner-only permissions
  (0600, folder 0700). Use OS disk encryption. Bubs never claims otherwise.
- **Deletion** has two levels, and Bubs says which one happened:
  - *Delete* removes the row and its search-index entry, zeroes the freed pages (SQLite secure-delete) and
    checkpoints and truncates the write-ahead log, so the text is gone from `bubs.db` and `bubs.db-wal`.
    If another program is reading the database at that moment, the log can't be truncated; Bubs reports
    `wal_cleared: false` and the purge clears it later.
  - *Privacy purge* (`memory purge`, or the button in Memory) rebuilds the search index, VACUUMs the
    database and truncates the log.
  - Neither reaches copies outside the database: backups you made, exports, filesystem or cloud
    snapshots, or blocks an SSD keeps internally. This is deletion from Bubs's files, not forensic erasure.
- **Approvals**: side-effect tasks and destructive, external or financial tool calls always need a yes.
- **Reporting**: see the repository's `SECURITY.md`.
