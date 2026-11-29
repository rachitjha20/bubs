# Agent OS: audit and plan

Audited at commit `7c258bb` (Milestone 5). Tests: 95/95 pass. Code: `bubs.py` 1,171 lines, `bubs_kernel.py`
504 lines, Python standard library only, no services. The brief this answers was received only up to
§8.4, so the governance, adapter and evaluation sections are not planned here.

## 1. The constraint that shapes everything

Bubs runs no AI sessions. The host does: Claude Code, Codex, Gemini CLI, or a chat app. So Bubs can
own the **records** of agents (who should exist, doing what, with which briefing and memory) but not
the sessions themselves. Every lifecycle change therefore records which of two things happened:

- **logical**: Bubs changed its record. Always possible.
- **actual**: a host mechanism really started, resumed or ended a session, and it reported back.

Real wake mechanisms, checked on Claude Code 2.1.332:

| Mechanism | What it does | Status here |
|---|---|---|
| Claude Code hooks | run on events inside a session that is already open, and can add context to it | exists; Bubs uses 4 hook events |
| `claude -p --resume <session-id>` | resumes a dormant session headlessly, so it can act and then exit | the flags exist; not used by Bubs yet; spends tokens, so opt-in |
| Codex and Gemini CLI headless modes | similar, in principle | unverified |
| Claude.ai, ChatGPT | none; a chat can't be woken | events wait until the user next opens the chat |

## 2. What exists, compared with the brief

| Brief area | What exists today | Gap |
|---|---|---|
| Captain (§5.1) | `SKILL.md` protocol: triage, plan, brief, verify | no Captain state or lifecycle record; it's always "whoever is reading SKILL.md" |
| Agent registry (§5.2) | 23 role cards, plus user and project roles; `roster()`; per-agent display state (idle, working, …) | no capabilities, platforms, resource needs, history, or sessions separate from roles |
| Reliability kernel (§5.3) | **complete**: lifecycle, journal, leases, idempotency, retries, deadlines, recovery, migration, locking (M1–M3) | none for tasks; agent sessions aren't tracked yet |
| Verification | **complete** (M5) | none |
| Agent lifecycle manager (§6) | none | everything: states, reuse, limits, idle shutdown, checkpoints |
| Resource limits (§6.4) | token budget plus tighten and finish-solo modes | concurrency, idle, duration and context limits |
| Project identity (§7.1) | the state directory is `./.bubs` under whatever the current directory is | no project id; relocation isn't detected |
| Project memory (§7.2–7.6) | none (the journal is history, not memory) | all three memory levels, provenance, versions, staleness |
| Startup briefing (§7.3) | the hand-written brief format in `SKILL.md` §4 | generated, compact, versioned briefings |
| Events and dispatcher (§8) | `events.jsonl` with 30-odd event types; nothing wakes or acknowledges | event registry with priorities, wake requests, delivery, acknowledgement |

**Reliability risks carried into this work:** the journal grows without limit; `recover` runs only
when called; `state.json` is rewritten whole on every change (fine at today's sizes, but memory must
not go into it).

## 3. Design decisions (please confirm)

1. **One authority for state.** Agent sessions and the Captain's lifecycle live in the existing
   kernel-managed `state.json` (new keys `agent_sessions` and `captain`), with validated transitions,
   journaled exactly like tasks. No second state store.
2. **Memory is separate and append-only.** It lives in `.bubs/memory/*.jsonl`, one file per scope
   (`project`, `captain`, `agent-<id>`). Records are never edited: a correction or a stale-mark
   appends a new record that points to the old one, so history is preserved by construction.
   Reads build the current view. Written under the same lock. No SQLite, until queries need more
   than "load this scope".
3. **Project identity** goes in `.bubs/project.json`: a random id created once, plus the git root
   commit (stable across clones and moves) and the remote URL when present. A moved project keeps
   its id; a different project with the same folder name gets a new one.
4. **No daemon is required.** `bubs.py dispatch` is one-shot: it reads the events, creates and
   deduplicates wake requests, delivers them through whatever waker is configured, and records
   acknowledgements. Hooks call it, and so can `cron` or the user. A long-running dispatcher is optional.
5. **Wakers are opt-in and honest.** `none` (default: queue only), `claude-hook` (put the events in
   front of an open Claude Code session), `claude-headless` (`claude -p --resume`, with a token
   budget and a cap on how often it wakes). Every wake record says `queued`, `delivered` or `failed`,
   never more than really happened.

## 4. Milestones, in order, each with acceptance criteria

All tests are deterministic and offline. `claude -p` is replaced by a fake executable in tests; one
optional live test runs only with `BUBS_LIVE=1`.

**A1. Project identity and project memory**: **done**. See [MEMORY.md](MEMORY.md);
`tests/test_a1_memory.py` (23 tests); full suite 118/118.
- `bubs.py project` shows the id. The id survives moving the folder (tested by copying the tree),
  and two folders with the same name get different ids.
- `memory add --scope project|captain|agent:<id> --kind fact|decision|assumption|finding|… --source …`,
  `memory list`, `memory supersede`, `memory stale`. Every record has id, project id, agent id,
  timestamp, source, status (confirmed, assumption, user_decision, proposed, verified, unverified,
  superseded, stale) and version.
- A user decision can't be superseded by an agent record (tested).
- Secrets are redacted. Memory written in project A is never visible from project B (tested).
- 20 parallel writers lose nothing (tested).

**A2. Agent registry and lifecycle manager**: **done**. See [AGENT_LIFECYCLE.md](AGENT_LIFECYCLE.md);
`tests/test_a2_agents.py` (26 tests); full suite 144/144.
- Role cards gain optional `capabilities:`. Built-in roles get them; old cards still load.
- `agent spawn --role R --task T` creates a logical session (10 states, transitions validated and
  journaled). It reuses a compatible READY/IDLE session, and refuses a duplicate for the same task.
- Limits come from config, with conservative defaults: `max_concurrent_agents` 4,
  `max_agents_per_capability` 2, `agent_idle_timeout` 15 min, `agent_max_runtime` 60 min.
  Exceeding a limit is refused with a reason (tested).
- `agent checkpoint` writes progress to agent memory. `recover` moves idle-expired sessions through
  CHECKPOINTING → SHUTTING_DOWN → DORMANT and **never drops the assignment**: the task goes back to
  RETRY_WAIT or NEEDS_APPROVAL by the M3 rules (tested).
- Every lifecycle event records `logical` or `actual`.
- `agent select --capability X …` picks the smallest set of roles covering the capabilities (tested
  on fixed cases: a calculation picks none, a single file picks one developer, a full app picks
  architect + developer + reviewer).

**A3. Startup briefings**: **done**. See [BRIEFINGS.md](BRIEFINGS.md); `tests/test_a3_briefing.py`
(14 tests); full suite 158/158.
- `bubs.py brief <task>` produces the 16 sections of §7.3 from the kernel and memory. It includes
  only records relevant to that task, agent and its dependencies, never the whole conversation.
- It has a size budget, by default 1,500 tokens, estimated: the oldest relevant items are dropped
  first, and user decisions are never dropped (tested).
- Each briefing records the context versions it used.

**A4. Events, the Captain lifecycle, and the dispatcher**: **done**. See [EVENTS.md](EVENTS.md);
`tests/test_a4_events.py` (22 tests); full suite 180/180.
- An event registry with priority and whether each event wakes the Captain: all §8.4 types, plus
  the existing ones. Progress events never wake; critical ones always do (tested).
- Captain states (§8.1) are recorded in `state.json`, with validated transitions.
- `dispatch` batches pending events into one wake request per project, deduplicates them, and
  records acknowledgement. It's safe to interrupt: re-running after a kill delivers each event once
  (tested with a fake waker and process kills).
- `agent report T --status done --evidence …` emits `AGENT_TASK_COMPLETED`, which completes the
  task as **unverified** and queues a wake. It never verifies (tested).

**A5. Real wakers (opt-in)**: **done** against a fake `claude`; the live run is not executed here.
See [WAKERS.md](WAKERS.md); `tests/test_a5_wakers.py` (19 tests + 1 live, skipped by default);
full suite 199/199.
- `claude-hook`: the Stop, PostToolUse and SubagentStop hooks put a short summary of pending
  events into the open session as additional context.
- `claude-headless`: runs `claude -p --resume <captain session> "<wake brief>"` under a cap on
  wakes per hour and a token cap. The result is recorded as delivered or failed, with the exit code.
- Tested with a fake `claude` executable. A live test runs only when you enable it. Off by default.

**A6. Versions and invalidation**: **done**. See [MEMORY.md](MEMORY.md#versions-and-invalidation-milestone-a6);
`tests/test_a6_invalidation.py` (14 tests); full suite 213/213.
- Requirements, architecture, project memory, the task graph and agent memory are versioned.
  Changing one (for example `memory add --kind requirement`) marks dependent agent records stale,
  never deletes them, and the next briefing says what changed (tested).

The rest of the brief (§8.4 onward: governance, adapters, evaluation and so on) comes after A6,
once I have it.
