# Workload balancing and the task board

Since app 2.0.0b21. The audit that led to it is in [SCHEDULING_AUDIT.md](SCHEDULING_AUDIT.md).

Bubs runs a plan's tasks on a shared task board. A task starts as soon as its own dependencies have ended, a
worker that can do its role has room, and the resource limits allow it. It no longer waits for unrelated
tasks. Work a role finishes waits in **Review** until a separate critic approves it; only then is it **Done**.
A rejected task stays on the board as it was, and a linked correction task carries the fix through the same
scheduling.

## Architecture

```
                         plan (Captain or workflow): tasks with role, deps, optional priority/deadline/complexity
                                                     │
 Orchestrator.run / retry ──> Dispatcher (dispatch.py) ─────────────────────────────────────────────────────┐
                                │   on every board event, or every scheduling_interval:                    │
                                │   1. collect: approvals answered, jobs that ended                        │
                                │   2. expire: per-task deadlines (leases), cancel                          │
                                │   3. schedule: ready tasks by priority -> eligible worker by score        │
                                │        -> Governor limits -> Board.claim (atomic) -> start thread         │
                                ▼                                                                           │
   scheduler.py  (pure)         board.py (SQLite)                              worker thread per task        │
   ─ settings/validate          ─ board_tasks   state, owner, lease, version   ─ Orchestrator._work /        │
   ─ build_workers              ─ board_workers load, heartbeat, history          _run_task (unchanged:      │
   ─ complexity, priority       ─ board_reviews every critic decision             prompt, model, tools,      │
   ─ load, score, choose        ─ board_events  task.* / worker.*                 guards, usage)             │
   ─ Governor (limits,          ─ Notifier      filtered pub/sub  ◄──── task.completed ───────────────────────┘
     telemetry)                 └─> EventBus (memory) ─> SSE ─> web app: Task board, Home totals
                                                     │
                     run_tasks / task_revisions / trace / usage (unchanged meaning; read by recovery, reports)
```

Files:

| File | What it is |
| --- | --- |
| `bubs_core/board.py` | New. The board: states, allowed transitions, atomic claims, leases, reviews, events, Notifier, summary. |
| `bubs_core/scheduler.py` | New. Settings and their validation, workers, complexity, priority, workload score, Governor (resource limits). |
| `bubs_core/dispatch.py` | New. The event-driven dispatcher that replaced the wave loop and the after-the-fact revision round. |
| `bubs_core/migrations/006_board.sql` | New. `board_tasks`, `board_workers`, `board_reviews`, `board_events`. Additive. |
| `bubs_core/orchestrator.py` | Changed. Uses the dispatcher; task-retry backoff; review-round wording; board heartbeat; `_revision_round` removed. |
| `bubs_core/recovery.py` | Changed. A run found stopped at start-up also releases its board: held tasks fail with a lease reason, workers become unavailable. |
| `bubs_core/db.py` | Changed. `tx(immediate=True)` (BEGIN IMMEDIATE) for claims and moves. |
| `bubs_core/config.py`, `bubs_core/app.py` | Changed. The `scheduler` setting, validated, passed to the orchestrator, changeable while the app runs. |
| `bubs_app/server.py` | Changed. `GET /api/runs/{id}/board`, `GET /api/board`, and `board` in `GET /api/runs/{id}`. |
| `bubs_app/static/index.html` | Changed. Task board on a run's page (Kanban, workers, critic decisions, assignment history); totals on Home. |
| `tests/test_app_board.py` | New. 48 tests (functional, concurrency, transitions, resources, scoring, backoff, API). |

## Workers

A worker is a named slot that plays one or more role cards. The plan already says which role does each task;
a worker never takes a task of a role it doesn't list.

- By default each role in the plan gets `ceil(max_concurrent / max_active_per_worker)` workers named
  `<role>-1`, `<role>-2`, ..., each taking up to `max_active_per_worker` tasks at once. With the defaults
  (`parallel` 4, 2 per worker) that is two workers per role, so a role can still run four tasks at once, as
  before.
- `scheduler.workers` adds named workers, optionally for several roles: `{"id": "fullstack", "roles":
  ["developer", "designer"], "max_active": 2}`. A role covered by a configured worker gets no automatic ones.
  The first role listed is the worker's main role (match 1.0); others match 0.7.
- Two workers of the same role use the same role card and the same AI. Balancing spreads the load, keeps
  counts per worker and enforces limits; it doesn't make one worker better than another.

## Scheduling algorithm

On every pass (after any board event, or every `scheduling_interval` seconds):

1. **Ready set.** A plan task is ready when every dependency has ended with usable work (`done` or
   `verified`). A critic is ready when all its dependencies have ended and at least one finished. A task with a
   failed, skipped, unapproved or cancelled dependency is skipped (the board shows it as Blocked). Correction
   tasks and second reviews are ready when theirs have ended.
2. **Order.** Ready tasks are sorted by priority (below), then plan order.
3. **Checks before start**, in this order, each at the moment the task would start: the run's token and cost
   limits; for a side-effect task, the user's approval (asked on a thread of its own, one question at a
   time, while the rest of the plan goes on); the Governor's limits; an eligible worker.
4. **Choice.** Among workers that list the role, have room, are not unavailable, and (for a review) did none
   of the work under review, the lowest score wins; ties go to fewer active tasks, then the worker id.
5. **Claim.** `Board.claim` re-checks, in one `BEGIN IMMEDIATE` transaction, that the task is pending and
   unowned, its dependencies are complete, and the worker can take it, then sets owner, lease and version.
   A claim that loses a race returns False and the pass moves on.
6. **Start.** The task runs on its own thread with its own deadline, counted from when it really starts:
   `task_timeout × (task_retries + 1) + min(5, task_timeout) + backoff`. Its board lease is the deadline plus
   `lease_grace_seconds`.

When a task ends, its thread emits `task.completed`; the dispatcher wakes, records the result, frees the
worker (`worker.available`) and runs a pass at once.

## Workload score

For worker *w* and task *t* (lower is better), with the weights in `scheduler.weights`:

```
load(w)    = active   × Σ complexity of w's in-progress tasks
           + reserved × Σ complexity of tasks claimed by w that haven't started
           + failure  × failed / (completed + failed + 2)                 (this run's history, smoothed)
           + slow     × clamp(avg seconds of w / avg seconds of its role − 1, 0, 2)
           + util     × active tasks / max_active
score(w,t) = load(w) + match × (1 − capability match of w for t's role)
```

Complexity is not "one task = 1":

```
complexity(t) = size weight of the role card (small 0.6, medium 1.0, large 1.6)
              × (1 + per_100_words × min(words in the task / 100, 4))
              × 0.8 for a correction, 0.7 for a review
              × the plan's "complexity" (0.1 to 10), if given
```

Task priority (higher first), with `scheduler.priority_weights`:

```
priority(t) = priority × plan priority (low 0, normal 1, high 2, urgent 3, or a number 0–10; default 1)
            + unblocks × number of tasks that wait for t, directly or not
            + age      × minutes t has been ready
            + rework   × 1 for a correction task
            + deadline × min(10, 1 / hours left)    (an ISO "deadline" in the plan; past due = 10)
```

## Resource limits (the Governor)

- `max_concurrent` (0 = the app's `parallel`): tasks running at once.
- `class_limits`: tasks at once per resource class. A task is `development` if its role is in the
  engineering team, `file` if the run has attached documents, else `light`; `role_classes` or a task's
  `resource_class` overrides. 0 = no extra limit (the default for all three).
- `class_limits.local_llm` (default **1**): calls at once to an AI on this machine: Ollama, LM Studio, or an
  OpenAI-compatible server on localhost. Cloud calls are not limited by it.
- `min_free_memory_mb`, `max_load_per_cpu` (both off by default): when free memory is below, or the 1-minute
  load per CPU above, only one task runs at a time, so work still moves on. Readings come from `/proc/meminfo`
  and `os.getloadavg()`; where the OS gives none, only the configured limits apply. Nothing is estimated.

## Task lifecycle

| State | Means | Moves to |
| --- | --- | --- |
| Backlog | waiting for its dependencies | Pending, Blocked, Failed |
| Pending | ready; a worker may claim it | In progress, Blocked, Failed, Backlog |
| In progress | owned by one worker, under a lease | Review, Done (reviews only), Failed, Pending, Blocked |
| Review | finished, not approved yet | Done (approved only), Rework, Failed |
| Rework | rejected; a linked correction carries the fix | Review (its correction failed) |
| Blocked | waiting for approval, or stopped by a failed dependency or a limit | Pending, Backlog, Failed |
| Done | independently reviewed and approved (for a review task: the review finished) | (final) |
| Failed | ran and failed, timed out, was cancelled, or Bubs stopped | Pending, Backlog (lease recovery, retry) |

Moving a task to the state it is in changes nothing (so repeated events are harmless); any move not in the
table is refused; a worker can only move a task it owns; work reaches Done only with the decision
`approved`. Every move is a compare-and-set on the row's version.

**Critic decisions.** When a critic finishes, its verdict is applied at once, per task it checked:

| Critic says | Decision | Board |
| --- | --- | --- |
| `PASS` (overall or `PASS <id>:`) | approved | the task moves to Done; `run_tasks` status `verified` |
| `FIX` for the task | rejected | the task moves to Rework, `superseded_by` names the correction `<id>.fix<n>`; the correction (kind `correction`, `parent_id` the original, `retry_count` n, the critic's reasons) goes through normal scheduling; then a second review `<critic>.review<n>` |
| `FAIL`, or `FIX` past `max_rework` | human_review | stays in Review: a person decides |
| no verdict | needs_clarification | stays in Review |

A run ends `ok` only if every task finished and every task a critic checked was approved in the end;
otherwise it is `partial`, and the trace names the unapproved tasks (`not_approved`).

`max_rework` (default 1, as before) bounds the correction rounds per task. Side-effect tasks are never rerun
(they could repeat what they did). Work no critic checks stays in Review with `human_review` and the reason
"no critic in this plan checks it". Each decision is a row in `board_reviews` with the critic's worker and the
author's worker, so it can be audited; the claim refuses a review to any worker that produced the work.

## Events

Board events are stored in `board_events`, delivered in-process through the `Notifier`, and published on the
live event bus as `board` events (so the web app's existing stream carries them). No message broker.

`task.created`, `task.available`, `task.claimed`, `task.started`, `task.completed`, `task.submitted_for_review`,
`task.reviewed`, `task.approved`, `task.rejected`, `task.rework_created`, `task.blocked`, `task.unblocked`,
`task.failed`, `task.requeued`, `worker.available`, `worker.unavailable`, `worker.failed`.

A Notifier subscription with roles and a worker id receives only `task.available` for those roles and events
about that worker's own tasks; one with neither receives the whole run. Queues are bounded and drop the
oldest event rather than block the publisher. The dispatcher subscribes to its run and wakes on each event;
it also re-checks everything every `scheduling_interval`, so a dropped event only delays a pass.

## Reliability

- **Atomic claims:** one transaction (`BEGIN IMMEDIATE`) per claim; tested with 12 threads and with two
  database connections.
- **Deadlines and leases:** each task has its own deadline from when it starts. Past it, the task is
  abandoned (its late reply can't start a tool or change the result, as before), fails with "timed out", its
  worker gets a failure on its record (`worker.failed`) and its slot back.
- **Crashes:** a worker thread that raises is caught; the task fails with the error and the worker goes on.
- **Restart:** at start-up, a run with no heartbeat for 60 s is marked interrupted (as before) and its board is
  released: tasks it held fail with a lease reason, its workers become unavailable. A retry puts the
  unfinished tasks back in the Backlog (their `retry_count` goes up) and reuses finished work. A lease held by
  a worker the dispatcher doesn't know (another process that stopped) is taken back when it expires.
- **Retry backoff:** the orchestrator's task retry now waits `retry_backoff_seconds` (default 1 s), doubling,
  at most 30 s, or the service's Retry-After; a cancel or the deadline ends the wait.
- **Heartbeats:** the run heartbeat (5 s, `heartbeat_seconds`) also stamps the run's workers.

## Configuration reference

All under `"scheduler"` in `config.json` (or `PUT /api/settings`). Every key is optional; `{}` keeps the
defaults, which behave like Bubs did before, except that tasks no longer wait for whole waves and local AI
calls run one at a time.

| Key | Default | Meaning |
| --- | --- | --- |
| `max_concurrent` | 0 | tasks at once; 0 = `parallel` |
| `max_active_per_worker` | 2 | tasks at once per automatic worker (1–32) |
| `workers_per_role` | 0 | automatic workers per role; 0 = enough to cover `max_concurrent` |
| `workers` | [] | named workers `{"id", "roles": [...], "max_active"}`, at most 64 |
| `class_limits` | light 0, file 0, development 0, local_llm 1 | tasks at once per class; 0 = no extra limit |
| `role_classes` | {} | role id → light, file or development |
| `weights` | active 1, reserved 0.5, failure 1, slow 0.5, util 0.5, match 1 | workload score weights |
| `priority_weights` | priority 10, unblocks 1, age 0.1, rework 2, deadline 5 | task priority weights |
| `complexity` | small 0.6, medium 1, large 1.6, per_100_words 0.25, correction 0.8, review 0.7 | complexity estimate |
| `lease_grace_seconds` | 5 | added to a task's deadline to make its lease |
| `retry_backoff_seconds` | 1.0 | first wait before a task retry (0–60) |
| `heartbeat_seconds` | 5 | run and worker heartbeat (1–60) |
| `scheduling_interval` | 0.2 | seconds between passes when no event arrives (0.05–5) |
| `max_rework` | 1 | correction rounds per task before a person decides (0–5) |
| `min_free_memory_mb` | 0 | 0 = off; below it, one task at a time |
| `max_load_per_cpu` | 0 | 0 = off; above it, one task at a time |

Plan tasks may also carry `priority`, `deadline` (ISO 8601), `complexity` (0.1–10) and `resource_class`.
Invalid values are ignored, not trusted.

## Security

- The board API is read-only and behind the app's token like the rest of `/api`. Tasks are created only by
  the orchestrator, from a validated plan or from a critic's decision about a task already in it.
- Transitions are validated (table above); ownership is checked on every worker move; Done needs an approved
  review; a review can't be claimed by a worker that produced the work under review.
- Reasons, review notes and event details are redacted (`security.redact`) and cut to 2,000 characters
  before they are stored. The web page escapes every value it shows.
- Task outputs and critic feedback still reach a role only as untrusted text, and only the outputs of its
  own dependencies (unchanged). Plan fields that steer scheduling (priority, deadline, complexity, resource
  class) are clamped or whitelisted; none can add workers, change limits or skip an approval.
- Memory isolation, approvals for side effects, tool permissions and the audit trail are unchanged.

## Known limitations

- The plan fixes each task's role; balancing chooses among workers of that role and decides *when*, not
  *who* in a broader sense. Without extra configured workers, the choice is between identical slots.
- A hung provider call is abandoned at its deadline; Python can't stop its thread, which ends when the call
  returns (as before).
- Per-task memory and CPU are not measurable; resource classes are configured, not measured.
- One process runs one run. The claim is safe across connections, but Bubs doesn't spread one run over
  several processes or machines.
- A task whose lease expires in a live run fails (as a timeout always did) instead of going back to Pending:
  its old call may still be under way, so running it again at once could do the work twice. A retry of the
  run reruns it.
- The "reserved" term of the load is always zero in this version: a claim starts its thread at once. The
  weight is kept for workers that would queue claimed work.

## Deployment and migration

- Upgrading opens the database and applies migration 006 (four new tables); nothing existing changes. Older
  runs have no board rows; a retry of one creates them from its saved tasks.
- `config.json` needs no change. Add `"scheduler": {...}` only to change a default.
- A database written by 2.0.0b21 refuses to open in an older Bubs (as for every schema change); restore a
  backup made by the older version if you go back.
