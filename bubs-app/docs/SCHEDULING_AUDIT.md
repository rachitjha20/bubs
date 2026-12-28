# Audit: how the Bubs app hands out work (before workload balancing)

Audited: `main` at 2357f73 (app 2.0.0b19), 27 Dec 2026. Read the code in `bubs-app/bubs_core/` and
`bubs-app/bubs_app/`, ran the app's test suite (600 tests OK, 6 skipped, 146 s, Python 3.13 with FastAPI)
and used the report of a real run (the cafe-system request on 2.0.0b19, 27 Dec) as evidence.

"Bubs V2" here means the Bubs app (`bubs-app/`, version 2.x). It is the only part with an orchestrator,
saved runs and a dashboard. The portable skill (`bubs-v2/`) supplies the role cards the app reads and has
no scheduler of its own; the Claude plugin's subagents are scheduled by Claude Code, not by Bubs.

## 1. Current architecture

```
 user goal ──> Bubs (app.py) ──> Orchestrator.plan()      Captain model call -> plan JSON
                                   │                      {tasks: id, role, task, deps, check, side_effect}
                                   ▼
                     planning.validate()  roles known, ids unique, deps known, no cycles
                                   ▼
                     Orchestrator.run()   one run at a time per orchestrator (run_lock)
                                   ▼
             _execute_inner: for wave in planning.waves(plan):       <── the scheduler today
                 for task in wave: skip/cancel/limit/approval checks, mark running
                 submit all to ThreadPoolExecutor(parallel)          (parallel = 4 by default)
                 wait for EVERY task of the wave (one deadline for the wave)
                                   ▼
             _verify()            critic PASS -> the tasks it checked become "verified"
             _revision_round()    critic FIX -> rerun flagged tasks once, one at a time, then one re-review
             _synthesis()         Captain's final answer
                                   ▼
          SQLite: runs, run_tasks, task_attempts, task_revisions, trace, usage      EventBus (memory) -> SSE -> web UI
```

| Concern | Where | What it does now |
| --- | --- | --- |
| Worker creation and lifecycle | `orchestrator._execute_inner` | A thread pool per run. A "worker" is a pool thread; it has no name, no history and no heartbeat of its own. |
| Specialist roles | `catalog.py`, role cards in `bubs-v2/` and custom roles | Each card has an id, a team and a model size (small, medium, large). `config.group_of` maps a role to a kind of task for `team_ai`. |
| Task creation and assignment | Captain plan, `planning.validate` | The Captain assigns every task to exactly one role. The role is the capability; nothing else decides who runs a task. |
| Scheduling and execution | `planning.waves`, `_execute_inner` | Topological levels ("waves"). A wave starts only when the whole previous wave has ended. |
| Agent communication | Dependency outputs | A task sees its dependencies' outputs as untrusted text in its prompt (`sections`). Roles never message each other. |
| Shared state and memory | `db.py`, `memory.py` | One SQLite database (WAL). Task rows are saved as each task changes state. Memory goes into prompts as untrusted context. |
| Concurrency controls | `run_lock`, `state_lock`, `save_lock`, `abandon_lock` | One run per orchestrator. A task's end is decided once under `save_lock`. Abandoned calls can't start tools. |
| Failure handling and retries | `_run_task`, `recovery.py` | `task_retries` (1) immediate retries for transient provider errors. A run heartbeat every 5 s; at start-up a run silent for 60 s is marked interrupted. A retry reruns unfinished tasks after a previewed token (compare-and-set). |
| Critic | plan task with role `critic` | Depends on the tasks it checks. `VERDICT: PASS/FIX/FAIL` and per-task lines decide "verified". |
| UI and monitoring | `bubs_app/static/index.html`, `server.py` | Runs page with the team stage, live text over SSE, task table, revisions, trace and usage. No board view, no per-worker view. |
| Security | `security.py`, `tools.py`, approvals | Secrets redacted before saving; outputs, memory and documents are wrapped as untrusted; side-effect tasks and risky tools ask the user; tool calls are audited. |

## 2. How tasks are distributed today

1. The plan fixes task -> role. There is exactly one possible "worker type" per task.
2. Tasks are grouped by dependency depth. All tasks of a wave are marked `running` and submitted together.
3. The pool runs at most `parallel` of them at once; the rest wait inside the pool's queue.
4. The orchestrator waits for the entire wave, then starts the next one.
5. Critic review, the FIX revision and the re-review all happen after the last wave, one revision at a time.

## 3. Bottlenecks and faults found

| # | Finding | Effect | Evidence |
| --- | --- | --- | --- |
| B1 | **Wave barrier.** A task whose dependencies have finished still waits for every other task of the previous wave. | Idle capacity while a slow unrelated task runs. In a plan `a(fast) -> b`, `c(slow)`, `b` waits for `c`. | `_execute_inner`: `for wave in planning.waves(plan)` then `while pending: wait` |
| B2 | **Queued tasks look running and lose their time.** A wave larger than `parallel` marks every task `running` (with `started_at`) at once, and one deadline covers the wave. A task still in the pool queue can be timed out before it starts. | Wrong state in the UI and the database; spurious "timed out" failures under load. | `results[i]["status"] = "running"` before `pool.submit`; one `deadline` per wave |
| B3 | **An approval wait blocks dispatch.** The approval prompt for a side-effect task runs in the dispatch loop, so no other ready task of the wave is submitted while the user decides (up to 10 minutes in the web app). | Idle workers. | `ok = self.approver(t) is True` inside the wave loop |
| B4 | **Plan order is the only priority.** No task priority, no preference for work that unblocks more work, no deadlines. | Critical-path work can start last when `parallel` is the limit. | `_execute_inner` iterates the wave in plan order |
| B5 | **Corrections are serial and late.** FIX revisions start only after every task has ended and run one at a time; the original output is overwritten in the run's view (kept in `task_revisions`). There is one revision round, not configurable. | Slow; the critic's work can't overlap other work. | `_revision_round` uses `_await` per task |
| B6 | **No per-resource limits.** `parallel` is the only limit. With `team_ai` pointing a kind of task at Ollama or LM Studio, up to `parallel` local inferences can run at once on one machine. | RAM pressure, swapping, slow local models. | `config.parallel`, `team_providers` |
| B7 | **The task-level retry has no backoff.** Provider adapters already retry with backoff (0.5 s doubling, Retry-After honoured), but when those give up, the orchestrator's own `task_retries` retry starts at once. | A rate limit is hit again at once. | `_run_task` loop; `Provider.generate` |
| B8 | **No worker identity or history.** No per-worker load, success rate or duration; the dashboard can't show who is busy or idle. | No observability; no basis for load-aware choice. | no worker records anywhere |
| B9 | **"Done" covers unreviewed work.** `done` means the role finished; `verified` means a critic passed it. The UI shows both as finished. | A user can read unchecked work as complete. | `phaseOf()` in `index.html` |
| B10 | **A critic can be left out when a task fails** (the cafe run: the developer failed, so the critic was skipped and nothing was reviewed). Being fixed in a separate change (app 2.0.0b20); this work must keep that fix. | Nothing checked. | cafe run report, 27 Dec |

## 4. What can be reused

- The plan format, `planning.validate` (cycle and dependency checks) and the role catalog.
- `_work` / `_run_task` / `_call`: one task's execution, tool loop, guards and usage accounting stay as they are.
- `save_lock` + `abandoned`: a task's end is decided exactly once; a late reply can't act.
- SQLite with versioned migrations, `Database.changed()` for compare-and-set and `Database.tx()`.
- The run heartbeat thread and `recovery.recover` / `retry` with preview tokens.
- `EventBus` (bounded, per run, with ids and gap handling) and the SSE endpoint. No message broker is needed: one process schedules one run.
- `security.untrusted`, `security.redact`, the approval and tool audit trail.

## 5. Required changes

1. A persistent task board (new migration) with the eight Kanban states, owner, lease, retry count, parent link and a version for compare-and-set.
2. Named workers per run with capabilities, load, heartbeat and history.
3. Replace waves with an event-driven dispatcher: start each task as soon as its dependencies have ended and a worker and resources are free; per-task deadlines that start when the task really starts.
4. A workload score and a task priority score with configurable weights; atomic claims on the board.
5. Approvals asked off the dispatch loop, one at a time.
6. Critic decisions recorded per task; FIX creates linked correction tasks that go through the scheduler, with a configurable limit and escalation to human review.
7. Resource classes with their own limits, a separate limit for local inference, and an optional memory-pressure gate when the OS reports memory.
8. Backoff on the orchestrator's task retry.
9. Board events (`task.*`, `worker.*`) on the existing bus; a Board view and worker table in the dashboard.

## 6. Limits of the architecture (and what is not changed)

- **The plan fixes the role.** A worker never takes a task of another role unless a worker is configured with that role. "Capability matching" is matching a task's role to workers that list that role.
- **Workers are model-call slots.** Two workers for the same role use the same role card and the same AI; balancing spreads load and limits concurrency, it does not make one worker smarter than another.
- **One process runs one run.** The board is persistent and claims are atomic in SQLite, which also protects against a second process, but Bubs does not run one plan across several machines.
- **Python threads can't be killed.** A hung provider call is abandoned at its deadline (as today); its thread ends when the call returns.
- **Resource telemetry is coarse.** Free memory and load average are read on Linux (`/proc`) and macOS/BSD (`os.getloadavg`); per-task memory isn't measurable, so tasks have configured resource classes, not measured ones.

## 7. Risks

| Risk | Mitigation |
| --- | --- |
| Changing the dispatcher breaks timing-sensitive behaviour (cancel, timeouts, token limits checked before a task starts). | Keep every check at the moment a task starts; keep the existing 600 tests passing; add tests for each scheduling rule. |
| Another change (app 2.0.0b20) edits the same orchestrator. | Build on top of it after it merges; keep its critic fix. |
| New schema on old databases. | Additive migration only (new tables); `run_tasks` keeps its meaning, so old runs, recovery and retries read the same. |
| Correction tasks change call counts and order. | Default limit stays one correction round, as today; the order within a round is now concurrent, recorded in `task_revisions` as before. |
| Board writes add database load. | A handful of small writes per task; WAL; one shared connection behind a lock. |
