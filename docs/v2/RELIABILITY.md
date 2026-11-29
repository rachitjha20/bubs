# Reliability kernel

Implemented in `skills/bubs/scripts/bubs_kernel.py` (standard library only) and used by `bubs.py`.
Tests: `tests/test_v2_reliability.py`.

## What Bubs can and can't guarantee

Bubs doesn't run agents. The host (Claude Code, Codex, …) does. So the kernel guarantees the
integrity of **Bubs' own records**: the ledger can't be corrupted, can't double-count, can't lose an
interrupted task, and can't let a task skip its lifecycle. It can't make an agent finish, and it can't
know whether an interrupted agent already changed something. That's why tasks with side effects go
to a human after an interruption instead of being retried automatically.

## Task lifecycle

```
PENDING ─▶ READY ─▶ RUNNING ─▶ SUCCEEDED
   │         │        │ ├──▶ RETRY_WAIT ─▶ READY (next attempt) │ FAILED
   │         │        │ ├──▶ NEEDS_APPROVAL ─▶ READY │ SUCCEEDED │ FAILED   (human reconciles)
   ▼         ▼        │ └──▶ BLOCKED ─▶ READY │ FAILED
 BLOCKED   BLOCKED    ▼
 FAILED    FAILED   FAILED          any non-terminal state ─▶ CANCELLED
```

- Transitions are checked centrally (`K.TRANSITIONS`). An illegal move is refused (exit code 2) and
  recorded as `transition_rejected` in the journal.
- `SUCCEEDED`, `FAILED` and `CANCELLED` are terminal.
- The V1 `status` field (`todo`, `done`, `error`, plus `running` and `cancelled`) is kept in sync, so
  the widget, `report` and V1 readers keep working.
- Each task records: `id`, `session_id`, `parent`, `agent`, `priority`, `created`, `started_at`,
  `updated_at`, `completed_at`, `attempts`, `max_attempts`, `deadline`, `lease_expires_at`,
  `idempotency_key`, `deps`, `input_ref`, `output_ref`, `side_effects`, `verification`, `failure`,
  and `cost` (tokens split into measured and estimated).
- `done` records `verification.status = "unverified"`: an agent saying it finished is not a check.
  See [Independent verification](#independent-verification-milestone-5).

## Commands

| Command | Effect |
|---|---|
| `task add "title" --agent X [--id T1] [--deps T0] [--key K] [--max-attempts 3] [--deadline SECS] [--side-effects]` | create a task; same id/key + same title is a no-op |
| `task start T1 [--lease 1800]` | → RUNNING if dependencies succeeded; otherwise BLOCKED (exit 3) |
| `task heartbeat T1 [--lease N]` | extend the lease of a long-running task |
| `task done T1 [--tokens N --measured]` | → SUCCEEDED (V1-compatible: starts it implicitly if needed) |
| `task fail T1 [--retry] [--category C] [--reason R]` | → RETRY_WAIT if `--retry` and attempts remain, else FAILED |
| `task cancel T1` | → CANCELLED |
| `task reconcile T1 --outcome done\|not-done\|failed` | a human says what really happened to an interrupted task. It sets `verification.reconciled`; it is **not** verification |
| `task verify T1 --by V --pass --evidence REF` / `--fail --reason R [--criterion C]…` | independent verdict (see below) |
| `task approve T1` / `task deny T1` | a human lets a correction that repeats side effects run, or refuses it |
| `task list`, `task show T1` | read-only views (`show` includes the task's journal events) |
| `recover` | handles expired leases and passed deadlines (see below) |
| `events [--task T1] [--limit N]` | the execution journal |

Failure categories: `agent_error`, `invalid_output`, `verification_failed`, `timeout`,
`deadline_exceeded`, `dependency_failed`, `provider_unavailable`, `interrupted_unknown_outcome`,
`retry_exhausted`, `approval_denied`, `budget_exhausted`, `cancelled`.

## Independent verification (Milestone 5)

A task's lifecycle `state` says whether the work *claims* to be finished. Its `verification.status`
says whether someone *else* has checked it, with evidence. They're separate fields on purpose.

```
unverified ──pass──▶ verified                                   (final)
     │
     └──fail──▶ rejected ──▶ correction_pending ──(correction passes)──▶ verified
                                  │      ▲
                                  │      └── correction fails, limit not reached: next correction
                                  └── correction fails at the limit ──▶ rejected + escalated (human decides)
```

**Rules, each enforced in code and covered by tests:**
- Only `SUCCEEDED` tasks can be verified.
- Exactly one of `--pass` or `--fail`.
- `--by` must differ from the task's agent: no self-verification, so the critic can't approve its own
  work. `--by human` is always allowed, and is the only way to close an escalated task.
- `--pass` requires `--evidence`. `--fail` requires `--reason` and/or `--criterion`. If the task has
  acceptance criteria (`task add --accept …`), every `--criterion` must be one of them, word for word.
- Evidence, reasons and criteria are **untrusted text**: control characters are stripped, they're
  capped at 500 characters, secrets are redacted, and they're stored as text. Bubs never opens, reads
  or executes an evidence path.
- Each verdict is appended to `verification.history`, with verifier, time, result, evidence, reason
  and criteria. Earlier attempts are never removed. `verified` is final for agents.
- Repeating the identical verdict is a journaled no-op. A conflicting later verdict is refused.

**Corrections:**
- A FAIL creates **one** linked task, `<root>.c<n>`. It goes to the agent that did the rejected work
  (override with `--assign`), carrying `correction_of`, `corrects`, `parent`, the failed criteria
  as its acceptance criteria, and a `correction_brief` (reason, evidence, verifier).
- The original task, its state and its history are left untouched. Its verification becomes
  `correction_pending`, and agents can't verify it directly while the correction is open.
- Passing the latest correction verifies the original (`via` is recorded in its history).
- **No duplicates:** while a correction for the same original is still open (not finished, or
  finished but unverified), another FAIL doesn't create a second one. Corrections have deterministic
  ids and idempotency keys (`correction:<root>:<n>`), and concurrent FAILs are serialised by the
  state lock (tested with 10 parallel FAILs → exactly one correction).
- **Bounded:** at most `max_corrections` corrections per original (config, default 2; per task
  `task add --max-corrections N`). One more FAIL escalates: `escalated: true`, verification
  `rejected`, a `verification_escalated` event, and no further corrections.
- **No blind repeats of side effects:** if the original was added with `--side-effects`, its
  correction starts in `NEEDS_APPROVAL` and runs only after `task approve`.

## Persistence

- **Atomic writes:** temp file in the same directory → `fsync` → `os.replace` → directory `fsync`.
  Readers see the old file or the complete new one, never a partial one. Tested with a concurrent
  writer and 300 reads, and by killing writers mid-command.
- **Backup:** every save first copies the previous state to `state.json.bak`.
- **Corruption:** a file that doesn't parse, or has the wrong shape, is renamed
  `state.json.corrupt-<time>-<id>` (kept byte for byte), `.bak` is restored if it's valid, and
  `state_recovered` is journaled. Readers (status line, widget, `report`) fall back to `.bak` without
  moving any files.
- **Newer schema:** a `schema_version` newer than this Bubs is refused, never overwritten.
- **Schema versioning:** `schema_version: 2`. `K.migrate()` upgrades V1 additively and repeatably,
  and keeps unknown fields at the top level and inside tasks.
- **Sessions:** `init` archives the previous session to `.bubs/sessions/<session_id>.json`. V1
  deleted it.

## Locking and concurrency

- `.bubs/.lock`, held with `fcntl.flock` (POSIX) or `msvcrt.locking` (Windows), polled
  non-blocking until a timeout (`BUBS_LOCK_TIMEOUT`, default 10 s). The OS releases the lock when
  its holder dies, so there are no stale locks. Tested by SIGKILLing a holder.
- On timeout the CLI exits non-zero, naming the holder's pid.
- **Hooks never break the host:** they use a 2 s timeout, always exit 0, and log failures to
  `.bubs/hook-errors.log`.
- Tested with 20 parallel writers (no lost tasks) and 15 parallel hooks (no lost tokens).

## Idempotency

- `task add` with an existing `--id` or `--key` and the same title and agent returns the existing
  task. With a different title it's refused, not overwritten.
- A repeated `done` on a SUCCEEDED task, or `fail` on a FAILED one, is a journaled no-op, so tokens
  aren't counted twice.
- Hook deliveries are deduplicated by `hook_event_name:tool_use_id` (the last 500 are kept).

## Recovery

`bubs.py recover`:

| Situation | Result |
|---|---|
| deadline passed (any non-terminal state) | FAILED `deadline_exceeded` |
| RUNNING, lease expired, `side_effects` | **NEEDS_APPROVAL** `interrupted_unknown_outcome`: a human checks whether it already happened, then `task reconcile` |
| RUNNING, lease expired, attempts left | RETRY_WAIT `timeout` |
| RUNNING, lease expired, no attempts left | FAILED `retry_exhausted` |

A timeout is never treated as proof that nothing happened. A NEEDS_APPROVAL task can't be started
or marked done until it's reconciled.

## Event journal

`.bubs/events.jsonl`, append-only, one JSON object per line, written under the state lock and
fsynced. Fields: `event_id`, `ts`, `type`, `session_id`, `task_id`, `data`. Types written today:
`session_started`, `session_archived`, `task_created`, `task_duplicate_ignored`, `task_ready`,
`task_started`, `task_succeeded`, `task_failed`, `retry_scheduled`, `approval_requested`,
`task_blocked`, `task_cancelled`, `transition_rejected`, `recovery_performed`, `state_recovered`,
`agent_started`, `agent_completed`, `verification_passed`, `verification_failed`,
`verification_refused`, `verification_duplicate_ignored`, `verification_escalated`,
`correction_created`, `correction_duplicate_ignored`, `approval_granted`, `approval_denied`.
Every value passes through `K.redact()`, which masks API keys, GitHub and Slack tokens, AWS keys,
bearer tokens, `password=`/`token=` pairs and private keys, and truncates text over 500 characters.
A torn last line is skipped on read, and the next append starts on a fresh line, so a torn record can
never swallow the next valid one (bug found and fixed in A1, with a regression test). The journal
isn't rotated yet (see Known limitations). A1 adds the event types `project_created`,
`project_relocated`, `project_forked`, `memory_added`, `memory_superseded` and `memory_marked_stale`.

## Known limitations

- Redaction is pattern-based, so it reduces leaks but can't promise to catch every secret format.
- `recover` only runs when called. Nothing runs it on a timer.
- The journal grows without limit.
- `side_effects` defaults to false and is declared by whoever creates the task. Bubs can't detect
  side effects itself.
- Verification proves **who** checked and **what evidence they named**, not that the evidence is
  true. Bubs doesn't run the cited test or open the cited file. A verifier agent can still be wrong
  or dishonest; independence only rules out an agent grading its own work.
- Agent identity is whatever `--by` says. On hosts without native subagents (one model playing
  every role), "independent" means a different role, not a different model or process.
- `task approve` is a minimal gate for corrections. Risk levels, approval ids and expiry are
  Milestone 8.
