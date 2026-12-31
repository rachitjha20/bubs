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
  - *Run code* (`run_check`, off by default; a project can set it when it is set up): the developer,
    tester and critic may run the build's own commands in the run's workspace, `run_project_script` with
    "install", "test" or a script named in package.json (for Python: pip install -r requirements.txt and
    pytest), start the app on a free local port (`start_app_for_testing`), open its pages on 127.0.0.1 only
    (`open_app_page`, GET or POST), walk one journey through it in a headless browser on this computer
    (`try_in_browser`, local pages only) and stop it. Nothing else runs: no free-form shell commands.
    Since 2.0.0b38 tests, the test app and Bubs' own start check and browser test run in a scratch copy of
    the folder (dependency folders are linked in, not copied), so what they add, such as test bookings, is
    thrown away and data that was already in the folder is never written to; only "install" and "build"
    run in the folder itself. A folder over 5,000 files or 200 MB runs in place, and the result says so.
    Database files (.db, .sqlite) that still appear during a run without a role saving them are moved out
    to `BUBS_HOME/test-data/<run>/` at the end, never deleted, and the answer says which. Since 2.0.0b46, an
    app that uses PostgreSQL or Redis (read from its package.json, requirements.txt, pyproject.toml or
    .env.example) gets a temporary server of Bubs' own for these runs: started from a PostgreSQL or Redis
    already installed on this computer, or from a postgres or redis Docker image already on it, in a new
    temporary folder, on 127.0.0.1 only, with no password, and deleted with its data when the run ends.
    Bubs never installs a server or downloads an image (`docker run --pull=never`). The computer's own
    database server is never used, and `DATABASE_URL`, `REDIS_URL` and `PG*` variables set on this
    computer never reach built code. Without PostgreSQL the app is not started or tested, and the answer
    says "not tested"; without Redis it runs with no `REDIS_URL` (built apps must work without Redis), and
    the answer says Redis wasn't tried. PostgreSQL refuses to run as the root user. After a build
    run Bubs also installs and starts the app for 15 seconds itself. Time limits: install 300 s, a script
    180 s; output is cut to its last lines and redacted. Any app a role started is stopped when the run
    ends. How often this asks is `run_check_ask`: "never" (the default once you turn running code on),
    "run" (once per run) or "each" (every command). In read-only mode these tools never run. What runs is
    code a model wrote, and `npm install` runs the packages' install scripts, so turn it on only for builds
    you would run yourself. The code check itself (imports, exported names, packages, the start file) only
    reads files.
  - *Web search* (`web_search`, off by default) lets the provider (Google, OpenAI or Anthropic) run
    searches based on the prompt, billed by that provider. The queries and source links go in the run
    trace; turn it on only if that is acceptable. Search results are the provider's, not Bubs's
    untrusted-data wrapping, so treat cited pages as you would any web source.
- **Encryption**: the database is not encrypted by Bubs. Its file is created with owner-only permissions
  (0600, folder 0700). Use OS disk encryption. Bubs never claims otherwise.
- **Undo copies (2.0.0b40)**: so a request can be undone, the database keeps how each file a run's own saves
  touched was before and after (up to 5 MB a file), in `change_blobs`. That is the text of your project
  files, kept the same way as everything else in the database (not encrypted). Undo writes only inside the
  run's folder, and only over a file that is still exactly as the run left it, unless you pick "Undo anyway".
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
- **API token**: `serve` keeps its token in `BUBS_HOME/api-token` (mode 600) so scripts work across restarts.
  Anyone who can read your files can read it, as they could your database. `token --rotate` replaces it.
  `GET /health` is the only call without a token, and returns only whether it's up and its version.
- **Web page sign-in (2.0.0b41)**: the page holds no token. It signs in with a one-time code from `bubs-app open`
  and keeps an HttpOnly, SameSite=Strict cookie signed with the token; page calls also need an `X-Bubs-Web`
  header. Rotating the token signs every browser out.
- **MCP server** (`bubs-app mcp-server`, see [MCP_SERVER.md](MCP_SERVER.md)): local only, over stdio, for AI
  apps on your computer. It reads the token itself, so the AI app never sees it. It has no tool that answers
  an approval or changes a setting, and it refuses to start a run that could bill you unless a cost limit is
  set. `serve` writes its address (no secret) to `BUBS_HOME/app-address.json`, mode 600.
- **Service keys**: a background service reads keys from the OS keyring, or from `BUBS_HOME/service.env`, a
  file you write. Bubs reads only key variable names from it, never writes it, and refuses it on macOS and
  Linux if other users can read it.
- **Update check**: at most once a day Bubs fetches GitHub's list of published releases (it reads
  the newest version number from it). It sends no data about you or your runs. Off with `update_check: false` or
  `BUBS_NO_UPDATE_CHECK=1`. `upgrade` installs a new version only if its SHA-256 matches the published one.
- **Fallbacks** send the same request to your backup model, so a backup at another company sees what the
  main model would have. List only services you're happy to send your work to.
- **Reporting**: see the repository's `SECURITY.md`.
