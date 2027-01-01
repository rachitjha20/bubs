# Bubs architecture

> How Bubs is built, from the source code of the current public release (v2.0.0b54). Module names refer to files in https://github.com/rachitjha20/bubs. Last checked: 31 December 2026.

## Overview

```
                 You
                  |
             the Captain  ------ triage: answer directly, or form a team?
                  |
      plan (tasks, roles, dependencies)
                  |
   +--------------+--------------+
 role A         role B         role C     (up to 4 at once; each gets a ~150-token brief)
   |              |              |
   +------> results to the Captain <------+
                  |
     a different role checks each result (critic, QA, security, design critic)
                  |
  pass -> verified      fail -> one correction round -> a person decides
                  |
        final answer + ledger / memory
```

The same role cards and rules power every edition. What changes is who runs the roles.

## Editions

| Edition | Who runs the roles | Parallel | Memory |
|---|---|---|---|
| Claude Code plugin | Claude Code subagents (`bubs-<role>`), plus hooks, a status line and a widget | Yes | `.bubs/` ledger |
| Portable skill (Bubs V2), ChatGPT edition, Agent Skills tools, Gemini | The assistant plays each role in turn in one conversation | No | In the conversation or project files |
| Bubs app (engine) | The engine calls your AI service once per role task | Yes | SQLite with full-text search |
| Bubs Desktop | The same engine, inside a Tauri 2 app | Yes | Same as the app |

## The engine (`bubs-app/bubs_core`)

Written with the Python standard library; the local web API uses FastAPI.

| Module | Job |
|---|---|
| `catalog` | Loads roles, workflows, team presets and the security policy from the skill package (reads, never copies) |
| `capabilities` | What the host can really do, and the execution mode |
| `planning` | Parses and validates the Captain's plan, asked for in a fixed structured shape |
| `orchestrator` | Run lifecycle, retries with backoff, timeouts, cancel, tool loop, verification, the final answer |
| `dispatch` | Event-driven dispatcher: starts each task when its dependencies, a worker and the limits allow; handles critic decisions and linked correction tasks |
| `board` | Shared task board: Kanban states, atomic claims, leases, reviews and events |
| `scheduler` | Workers, task complexity and priority, workload score, resource limits |
| `context` | Token estimates, de-duplication, summaries, ranking and the per-task budget |
| `memory` | Extraction, de-duplication, retrieval and lifecycle of lasting memory |
| `providers` | One adapter per AI service behind a shared interface |
| `usage` | Ledger of every call, labelled actual, estimated or unknown |
| `tools` | Tool registry, permission levels, approvals, audit trail, workspace sandbox |
| `security` | Redaction of secrets and wrapping of untrusted outside text |
| `server` (`bubs_app`) | Local JSON API, approval bridge, localhost-only guard |

## Scheduling

Each task gets a priority (plan priority, how many tasks wait on it, how long it has been ready, whether it is a correction, deadline). Each eligible worker gets a workload score (lower wins):

```
load(w)    = active complexity + 0.5 x reserved complexity + failure rate
             + 0.5 x slowness versus its role + 0.5 x utilisation
score(w,t) = load(w) + (1 - capability match of w for t's role)
```

A worker never takes a task of a role it does not play. Defaults: 4 tasks at once, 2 per worker, 1 local-model task at a time, 1 correction round. A task whose lease runs out fails unless retries are turned on. Details: `bubs-app/docs/SCHEDULING.md`.

## Bubs Desktop (`desktop/`)

A Tauri 2 app (Rust shell, web front end) that starts the engine on `localhost`. The native side holds the engine's token and sends it; the page never sees it. Files, Preview and the code editor can't reach the engine, your keys or files outside the chat's folder. A small always-on-top window shows Pip, the Captain, and opens into the team chat.

## What is not in the architecture

- No Bubs server, account, telemetry or cloud sync.
- No agent-to-agent chat: roles report to the Captain, not to each other.
- No automatic hand-off of a failed task to another agent; after the correction round, a person decides.

More: `bubs-app/docs/ARCHITECTURE.md` in the repository.
