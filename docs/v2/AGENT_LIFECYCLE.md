# Agent registry and lifecycle (milestone A2)

Implemented in `skills/bubs/scripts/bubs_agents.py` (policy) and `bubs_kernel.py` (states and
transitions), with state stored in the kernel's `state.json` under `agent_sessions`.
Tests: `tests/test_a2_agents.py`.

## Roles and sessions

- A **role** (`roles/<id>.md`) is permanent. It survives everything. Each card can declare
  `capabilities: a, b`, and all 25 built-in roles do. Cards without the line still load; they just
  can't be chosen by capability.
- A **session** is one instance of a role working in this project: `developer-1`, `developer-2`, …
  Its memory lives in its own scope, `agent:<session id>` (see [MEMORY.md](MEMORY.md)), so a
  restored session picks up where it left off.

Session fields: `id`, `role`, `state`, `task`, `last_task`, `created`, `updated`, `idle_since`,
`running_since`, `last_checkpoint`, `spawn_attempts`, `mode`, `host_ref`, `memory_scope`.

## Logical vs actual: what Bubs can honestly claim

Bubs starts no processes and kills none. Every lifecycle event in the journal carries `mode`:

| mode | means | when |
|---|---|---|
| `actual` | the host really started or ended a session, and Bubs saw it | Claude Code hooks: `PreToolUse(Agent)` starts a subagent; `SubagentStart` gives its agent id; `SubagentStop` is the end of each run (background runs and runs resumed with `SendMessage` included), with its final message and transcript; a synchronous `PostToolUse(Agent)` is its return when it ran in the foreground. Or the caller passes `--actual <host ref>` |
| `logical` | Bubs changed its record only | everything else, including `agent shutdown` without `--actual`, whose output says "record only: Bubs doesn't control the host session" |

## States

```
DORMANT ─▶ SPAWNING ─▶ INITIALIZING ─▶ READY ─▶ RUNNING ◀─▶ BLOCKED
   ▲          │              │           │  ▲      │
   │          └──────▶ FAILED ◀──────────┘  │      ▼
   │                     │  └─▶ SPAWNING    └──── IDLE
   │                     ▼   (bounded retry)       │
   └──── SHUTTING_DOWN ◀── CHECKPOINTING ◀─────────┘   (any live state can checkpoint and return)
```
The authoritative table is `K.AGENT_TRANSITIONS`. Illegal moves are refused (exit 2) and journaled
as `agent_transition_rejected`.

## Commands

| Command | Effect |
|---|---|
| `agent select --capability a,b` | smallest set of roles covering the needs: active team first, specialists over the generic core helpers, deterministic |
| `agent spawn --role R [--task T] [--actual REF]` | reuse a free READY/IDLE session of R → restore a DORMANT one → retry a FAILED one (bounded) → create a new one |
| `agent run S` | → RUNNING (needs an assigned task) |
| `agent block S --reason …` | → BLOCKED |
| `agent idle S` | → IDLE, releasing a *finished* task. Refused (exit 3) while its task is still RUNNING |
| `agent checkpoint S --note … [--next …]` | writes the agent's memory, then returns to the state it was in |
| `agent shutdown S [--reason] [--actual REF]` | checkpoint → hand back unfinished work → SHUTTING_DOWN → DORMANT |
| `agent fail S --reason …` | → FAILED, handing back unfinished work |
| `agent list [--all]`, `agent show S` | read-only views (`show` includes the session's journal events) |

## Rules (each covered by a test)

- **No duplicate agents for one assignment.** Spawning for a task that already has an active
  session of that role returns it (`existing`); a different role is refused. 8 parallel spawns for
  one task produce exactly one session.
- **A task's role must match** the session's role, and finished tasks can't be assigned.
- **Assignments are never silently lost.** Shutdown, failure and max-runtime all hand an unfinished
  RUNNING task back through the M3 rules: RETRY_WAIT, or NEEDS_APPROVAL if it has side effects, or
  FAILED if it has no attempts left. A task that isn't running stays where it is, unassigned.
- **Checkpoint before shutdown**, always: the note records any unfinished task.
- **Reuse before create, restore before create.**

## Limits (config; conservative defaults)

| Key | Default | Enforced |
|---|---|---|
| `max_concurrent_agents` | 4 | spawn refuses (exit 3) |
| `max_agents_per_capability` | 2 | spawn refuses if any of the role's capabilities is at the limit |
| `max_agents_per_project` | 12 | creating a new session refuses; restoring a dormant one still works |
| `agent_idle_timeout` | 900 s | `recover` checkpoints and shuts down IDLE sessions |
| `agent_max_runtime` | 3600 s | `recover` fails RUNNING sessions and hands their task back |
| `max_spawn_retries` | 2 | a FAILED session is respawned at most this many times, then a new one is created |

Change one with `bubs.py config set max_concurrent_agents 2`. When a host has *already* started a
subagent (a hook), limits are recorded as `agent_over_limit` rather than refused, because refusing
wouldn't stop the host.

## Not yet (later milestones or not possible)

- `recover` runs only when called. The dispatcher in A4 is the place to run it on events.
- Memory, CPU and context-size thresholds (brief §6.4) aren't measured: Bubs can't see host
  processes. The token budget and tighten/finish-solo modes remain.
- Startup briefings for spawned or restored sessions are A3.
