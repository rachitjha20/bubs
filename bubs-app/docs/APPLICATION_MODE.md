# Application Mode

## Command line

| Command | Does |
|---|---|
| `setup` | the install wizard |
| `doctor` | provider reachability, where the key comes from, database integrity, encryption status |
| `run "goal" [--team preset or --workflow id] [--size auto/solo/duo/squad/full] [--scope project:x] [--yes] [--details] [--out file.md] [--file notes.md ...] [--after run_id]` | plan with the Captain (or a preset), run, print the Captain's final answer and the Bubs Card; `--details` also prints every role's output (and its output before a revision); `--out` also saves the report (refused before the run if the file exists); `--file` attaches files: text, PDF, Word, Excel or PowerPoint (see below) |
| `export [run id] [--out file.md] [--brief]` | a run as Markdown: final answer, team table, then each role's output (`--brief`: no role outputs). Default: the latest run, printed. Never writes over a file |
| `runs` | recent runs and their status; says which runs were marked interrupted at this start |
| `retry <run id> [--preview] [--yes]` | rerun what didn't finish in an interrupted, partial or cancelled run (shows the plan, then asks you to type RETRY; `--yes` skips that, never a side-effect approval) |
| `feedback <run id> "text" [--rating 1-5]` | your feedback on a run, kept as memory you can review |
| `memory list/search/add/delete/pin/confirm/export/import/stats/wipe/purge` | manage memory (`wipe` asks you to type DELETE unless `--yes`) |
| `memory health`, `memory conflicts`, `memory keep <id> --over <id>`, `memory both <id>,<id>` | what needs a look, memories that may disagree, and settling them ([MEMORY_ARCHITECTURE](MEMORY_ARCHITECTURE.md)) |
| `usage` | token usage labelled actual / estimated / unknown, with its cost |
| `live-check [--provider p] [--model p=m] [--web] [--mcp]` | a short, capped test against the real AI services you have keys for; writes a report that is safe to send back ([LIVE_CHECK](LIVE_CHECK.md)) |
| `prices` | the dollars per million tokens that costs use: built-in Claude, OpenAI and Gemini list prices and your own |
| `roles [new <id>]` | the 31 roles and your own; `new` writes a starter card for your own role ([CUSTOM_ROLES](CUSTOM_ROLES.md)) |
| `suggest "goal"` | the workflows that fit a goal, best first, and the `run --workflow` line to use one |
| `workflows` | the 10 workflows a run can follow, with their roles and what each is for |
| `mcp` | MCP servers from config.json: connected or why not, their tools, level and decision ([MCP](MCP.md)) |
| `serve [--port N]` | the web app on 127.0.0.1 (needs FastAPI) |

Run with `python3 -m bubs_core <command>`.

### Suggested workflows

When a goal matches one of the skill's workflows (an idea check, a launch plan, a pitch deck, a code
review, a website audit...), Bubs says so and asks: in a terminal, `run` asks "Use it?" before planning
(`--no-suggest`, `--team` or `--workflow` skip the question); on New run a card offers "Use it" or "No,
let the Captain plan". `suggest "goal"` lists the matches. Matching is offline word matching against each
workflow's description, so it costs no tokens; nothing is chosen without your answer.

## Web app sections

1. **Dashboard**: provider, key source, memory health, tool mode, token totals by label, waiting approvals.
2. **New run**: goal (with example goals; Ctrl+Enter runs it), optional preset, size, plan preview, run.
3. **Runs**: every run, the Captain's final answer at the top (formatted, with Copy, Download report and Plain text), then each task's status, tries, output, its
   revision (critic feedback, output before and after, second-review verdict), the Bubs Card and the trace.
4. **Approvals**: side-effect tasks and tool calls waiting for a yes; unanswered ones are denied after 10 minutes.
5. **Team**: the 31 roles and the 11 presets.
6. **Workflows**: the 10 workflows.
7. **Memory**: search, add, correct (keeps history), pin, confirm candidates, delete, learn from pasted text
   with a preview, consent switches, retention per category, export/import, delete everything.
8. **Context**: exactly what a role would be sent, with secrets redacted, the budget actions, and the cacheable prefix.
9. **Usage**: totals per label, per provider and model, cache reads only from provider evidence.
10. **Tools**: permission mode, per-tool rules, and the audit trail.
11. **Providers**: the six adapters, where each key would come from, what each API offers, a health check.
12. **Settings**: provider, model, base URL, budget, output cap, parallelism, task timeout, workspace, Ollama
    `num_ctx`, and the switches for the final answer, revision, streaming, Captain planning of presets and web
    search. No key fields, on purpose.

Model output is shown as formatted text by a small renderer that escapes everything first and then turns
only headings, lists, tables, code, bold, italics and http(s) links into markup, so a model can't put
script or HTML into the page. The layout switches to a top bar under 760 px wide.

## Attaching documents

Give the team files to work from: `run "Grow the bakery" --file sales.xlsx --file plan.pdf --file notes.md`,
or the "Attach files" picker on New run. Bubs reads text files (Markdown, text, CSV, JSON, HTML, YAML, code)
and the text of PDF, Word (.docx), Excel (.xlsx, each sheet as CSV rows, formulas as their saved values) and
PowerPoint (.pptx, each slide with its notes) files, using only Python's standard library. Older .doc, .xls
and .ppt files need saving in the newer format first. A scanned PDF (pictures of pages), a password-protected
PDF, or a PDF whose fonts have no text map is refused with the reason; installing the optional `pypdf` package
lets Bubs read more unusual PDFs. Files up to 25 MB; up to 10 files, 1 million characters of text each,
3 million together. Anything else is refused before planning, so no tokens are spent.

- The Captain sees the files' names and sizes, not their content.
- Each task gets every file in full, as untrusted data, when all of them together fit in half of its
  context budget (`budget_tokens`). Otherwise it gets the passages that best match its own task and the
  goal (a heading starts a new passage; ranking by shared words, no embeddings), up to 8. Either way they
  are the first thing cut when the context budget is short. The Context view shows what each task got.
- Every task and the final answer also get your request in your own words when the Captain's one-line goal
  restates it, so anything pasted into the request reaches the whole team.
- The files are kept with the run's plan (secrets redacted), so a retry sees them; the report names them.
  They are not added to memory.

## Following a workflow

The skill's 10 workflows (idea check, build an MVP, launch plan, pitch deck, research report, code review,
website audit, discovery, animated site, grow a company) can drive a run: `run "goal" --workflow
code-review`, the workflow picker on New run, or **Use** on the Workflows page. `workflows` lists them.

- The roles come from the workflow's contract, in its order. With a model, the Captain plans inside the
  workflow (only its roles, its order, its acceptance criteria); a plan with other roles gets one repair
  round, then the workflow's own steps are used and the plan says so. Without a model (the offline mock),
  each role runs after the one before, and the critic, if the workflow has one, checks them all last.
- Every task's CHECK is the workflow's acceptance criteria unless the Captain gave a sharper one.
- The contract goes to every task as a stable section, so it sits in the provider's cacheable prefix.
- A workflow and a team preset can't be combined: the workflow names its own roles. `grow-company` lets the
  goal pick from the `company` preset after the company analyst.

## Following up on a run

Ask for a change or a next step without starting from zero: `run "Now make it cheaper for students"
--after <run id>` (or `--after last`), or the **Follow up** box under a finished run in the web app.

- Every task in the new run, and the Captain planning it, sees the earlier run's goal and its final answer
  (or, if it has none, the outputs of its finished tasks), up to 6,000 characters, as untrusted data at
  history priority, so it is cut before the task's own inputs when space is short.
- The Captain is asked to plan only the work the new request needs.
- The link is kept with the new run's plan: a retry still sees the earlier answer, the report says which run
  it follows, and the web app links back to it. A run that is still going, or has no finished output,
  can't be followed up.

## Streaming

Runs stream model output when the provider adapter says it can (`capabilities["streaming"]`) and the
`streaming` setting is on (default). Each run publishes events to an in-memory bus: `run_start`,
`task_start`, `text` (chunks as they arrive), `text_reset`, `task_end`, `approval_wanted`,
`cancel_requested`, revision and review start/end, the Captain's final answer, and `run_end`.

- The web app reads them from `GET /api/runs/{id}/events` (Server-Sent Events, token header required,
  `after=` or `Last-Event-ID` to resume, keepalive every 15 s). The Runs page shows "Working now" with
  each task's text as it arrives, reconnects up to 5 times, and falls back to polling.
- Events live in memory only: at most 2000 per run and 20 finished runs. If a reader falls behind it gets
  a `gap` event and reloads the saved run. The database stays the record; events are a view.
- Cancel is checked between chunks, so a stream stops within one chunk. Usage for a stopped stream is
  recorded as one call with unknown tokens, never as an estimate.
- An adapter that can't stream (raises `NotImplementedError` before any text) falls back to a normal call.
  If a stream fails after some text, a `text_reset` event clears it and the usual retry rules apply.
- Turn it off with `streaming: false` in the config file (or `PUT /api/settings`); runs then behave as before.
- Streaming is tested against local fake streams only. No live provider stream has been run.

## Backup models (fallbacks)

List up to three backup models in Settings (`fallbacks`), for example a local Ollama model behind a cloud
one. When the main model fails with a rate limit, a server error, a timeout or a network error, or refuses
the task, that call goes to the next model in the list; the run's trace, its live view and the team stage
say which model failed and which answered, and the cost is counted for the model that answered. After a
failure the main model is skipped for a minute, then tried first again.

```json
"fallbacks": [{"provider": "ollama", "model": "llama4"}, {"provider": "openai", "model": "gpt-6-luna"}],
"fallback_on": ["rate_limit", "server", "timeout", "network", "refusal"]
```

Leave `refusal` out of `fallback_on` if a refusal should stop the task instead. A wrong key, a wrong model
name or a bad request never moves on: those are mistakes to fix, and `doctor` names them. Each backup needs
its own key (doctor lists them). With a dollar limit set, every backup model needs a price too.

## Your profile, and learning

`profile set --name Asha --language Hindi --tone "short and friendly" --format "bullets first"` (or
Settings, About you in the web app) tells every role and the Captain's final answer who they're writing for.
The fields are name, about, language, tone, format and avoid, up to 400 characters each. It is kept in the
local database only, refuses anything that looks like a key, and sets style only: it can't change the
security policy or what Bubs may do. `profile` shows it and `profile clear` removes it.

Learning is yours to switch on. Memory of facts and decisions you add is on by default; learning from your
requests automatically (`auto_extract`) is off until you turn it on in setup or on the Memory page.
`feedback <run> "what worked"` keeps your feedback as a memory you can review.

## The team stage

While a run goes, the Runs page shows each role as a bot that acts out its live events: the Captain plans,
a role thinks, then types as its text streams in; it holds a tool while it uses one, a critic checks with
a magnifier, a role fixing work after review scribbles, one waiting for your OK raises its hand, and a
backup model taking over shows a swap. Done roles jump, failed ones shake, skipped ones doze; when the run
ends well the whole team celebrates. With "reduce motion" set in your system the bots keep their poses
without moving.

## A run, step by step

0. Team size: `auto` chooses solo, duo or squad from the request; a preset is trimmed to that size and the
   card lists the roles left out. Use `--size full` for the whole preset.
1. The Captain plans. It gets each allowed role's one-line job (with a preset, only that preset's roles and
   the critic) and writes a role-specific task for each. The plan is validated: known roles, unique ids, no
   cycles. An unusable plan gets **one repair request** with the reason. If that fails too, or the provider
   is unreachable, Bubs plans from the goal's words instead (roles ranked by their job and "when to invoke"
   lines) and says so in the plan's note; a missing key or bad config still stops the run. The offline demo
   model always plans this way. `captain_plans_teams: false` makes presets skip the model call and use the
   words-based pick (it still prefers on-topic roles over the preset's first ones).
2. Each task starts as soon as its own dependencies have ended and a worker of its role has room (default 4
   at once; one at a time for a model on this machine). It doesn't wait for unrelated tasks. See
   [Workload balancing and the task board](SCHEDULING.md).
3. A task marked `side_effect` waits for your yes. A no marks it `needs-approval` and skips what depends on it.
4. Each task gets a context: security policy and role card (cacheable prefix), then the task, relevant
   memories and dependency outputs (both wrapped as untrusted data), fitted to the token budget.
5. The model may call tools; each call passes the permission check and is audited. At most 6 tool steps.
6. Retryable errors (rate limit, overload, timeout) are retried; auth and bad-request errors are not.
7. A critic task returning `VERDICT: PASS` marks the tasks it depended on `verified`. A critic that checks
   several tasks is asked for one line per task (`PASS <id>: ...` / `FIX <id>: ...`), and those lines
   count per task. Everything else that finished is `done`, which the card says was not independently checked.
8. **Correction (one round by default)**: if a critic says `VERDICT: FIX`, each task it flags gets a linked
   correction task (`<task>.fix1`) as soon as the critic finishes, while other work goes on. The correction
   reruns the task with the feedback and its earlier output (both as untrusted data). Flagged means named in a
   `FIX <id>` or `FAIL <id>` line; with no per-task lines, a critic of one task flags it, and a critic of
   several flags every one of them that finished. Then that critic reviews once more (`<critic>.review1`). A
   PASS verifies the revised task; another FIX within `scheduler.max_rework` rounds (default 1) starts the
   next correction, and past it a person decides. An overall `FAIL` is not revised, and a task with side
   effects is never rerun (it would repeat them). Only flagged tasks rerun: tasks that already used the
   original output are not rerun either, and the Captain's answer notes revisions. Both outputs are kept in
   `task_revisions`, and the original stays on the task board in Rework. Turn it off with `revise: false`.
9. **The Captain's final answer**: after the tasks (and any revision), the Captain combines their outputs
   into one answer with fixed sections: executive summary, consolidated findings, role contributions,
   recommendations or deliverables, unresolved questions, and limitations and failures. It gets every
   task's status, reason and verdict, so failed and skipped work is listed, not dropped, and it is told not
   to add facts the outputs don't contain (the model can still get this wrong; the role outputs stay one
   click away to check). A run with a single task uses that output with no extra call; a cancelled run,
   or one where nothing produced output, gets no answer and says why. Stored in `runs.final_output`. Turn
   it off with `synthesize: false`. Both switches cost extra model calls: one for the answer, and two per
   revised critic (the revision and the review).

## Runs and cancelling

One run at a time. Starting a run reserves the slot before any planning, so two starts at the same moment
give one run and one "a run is already going" answer. If planning fails, the slot is released.

Cancel applies only to the run it names. A cancel sent while the run is still being planned is applied the
moment it starts. Cancelling is **cooperative**: after Bubs sees the cancel it starts no new model call, tool
call or approval, but it cannot interrupt one that is already under way. A provider request in flight may
still finish (and be billed), and a tool that has started, such as a file write, completes and is not rolled
back. The UI says so when you press Cancel. The built-in tools are short file operations; a future
long-running tool will need its own deadline to be interruptible.

## Crashes, recovery and retries

- **Saved as it happens.** A run's row and a row for every task are written when the run starts. Each task's
  row is updated the moment it changes: running, then done/failed with its output (written by the worker
  thread itself, not when the run ends), skipped, cancelled or needs-approval. Verification, each revision,
  the second review and the Captain's answer are saved as they happen too. Each write is one SQLite
  statement or transaction, so a crash leaves the last complete state, never half a row.
- **Heartbeat.** While a run is going, a background thread writes `runs.heartbeat_at` every 5 seconds.
- **Recovery at start.** When the CLI or web app starts, a run still marked `running` whose heartbeat is
  more than 60 seconds old (or missing, as for runs from older releases) belonged to a process that
  stopped. It becomes `interrupted`. Its unfinished tasks become `interrupted`, with a reason saying they may
  have partly run. Finished and failed tasks keep their outputs and reasons. Nothing is rerun automatically.
  A run another Bubs process is still working on keeps a fresh heartbeat and is left alone. A computer
  that slept for over a minute mid-run can be marked interrupted by another process; when it wakes, the
  run carries on and writes its real end state.
- **Retry failed tasks** (CLI `retry`, or the button on an interrupted, partial or cancelled run): first a
  preview lists the tasks to rerun (failed, interrupted, cancelled, skipped, needs-approval, or with no
  saved record) and the ones whose saved output is reused (done or verified). The preview's token must
  come back with the confirmation, and the run's status is changed with a compare-and-set. So two clicks,
  two windows or two processes start one retry, and a run that changed since the preview asks you to
  preview again. Earlier attempts are copied to `task_attempts` first. Reused outputs feed the rerun tasks
  as dependency outputs. Then verification, revision (only for critics that reran) and the Captain's answer
  run again.
- **No exactly-once promise.** Bubs can't tell whether an interrupted step had already acted: a model call
  may have been billed, or a file write may have finished. A retry runs such a task again. Side-effect tasks
  always ask for your approval again, and the preview warns when one may already have happened. Check
  before you approve.
- **Damaged records.** A run whose saved plan can't be read is still marked interrupted, but it can't be
  retried; Bubs says so. Saved rows for task ids the plan doesn't have are ignored, and the preview lists them.

## Backup, restore and upgrades

```bash
python -m bubs_core backup              # new file in BUBS_HOME/backups, safe while Bubs is running
python -m bubs_core backup --out FILE   # somewhere else (never over an existing file)
python -m bubs_core backup --list
python -m bubs_core restore FILE        # asks you to type RESTORE; stop the web app first
```

A backup is a consistent SQLite copy (the online backup API), checked for integrity, mode 0600, with a
`FILE.json` manifest: release, schema version, row counts and SHA-256. It is **not encrypted**, like the
live database: keep backups on an encrypted disk with normal file permissions. Bubs refuses to write a
backup or its manifest over any existing file, and its staging files are new, uniquely named files, so a
backup can't overwrite something that happens to sit next to the destination. The finished file is put in
place with a hard link, or, on file systems without hard links, by creating the name exclusively and copying
into it; both fail if anything already has that name, even something created a moment earlier.

Restore checks the backup (integrity, that it is a Bubs database, that it isn't from a newer release, and
the checksum in its manifest), copies it next to the live file, upgrades the copy, checks it again, keeps
the current database as `backups/pre-restore-<time>.db`, and only then swaps it in. If any step fails the
live database is not touched. Restoring brings back memories deleted after the backup was made.

**Upgrades** run automatically when a newer Bubs opens the database: numbered SQL migrations, each in one
transaction, recorded in `schema_version`. A migration that fails is rolled back and the file stays usable
by the release that wrote it. An older Bubs refuses to open a database written by a newer one, without
changing it. The tests open real databases written by 2.0.0a1, a2 and a3 (`tests/fixtures/`, made by
`tools/make_upgrade_fixtures.py` from those releases' own code) and check that memories, the search index,
runs, memory switches and tool rules survive.
