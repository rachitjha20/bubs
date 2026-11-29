# Events, the Captain cycle and the dispatcher (milestone A4)

Implemented in `skills/bubs/scripts/bubs_events.py` (registry and dispatcher) and `bubs_kernel.py`
(Captain states, journal cursor). Tests: `tests/test_a4_events.py`.

## The idea

Neither the Captain nor the specialists need to stay alive. Work produces **events**. A one-shot
**dispatcher** turns the events that need a decision into a **wake request**. The Captain wakes for
that one batch, decides, dispatches, checkpoints, acknowledges, and goes back to sleep.

**A4 records and delivers wake requests. It never starts an AI session.** Delivery in A4 is:

| waker | effect | status recorded |
|---|---|---|
| `none` (default) | nothing leaves Bubs; the request waits in `bubs.py wake list` | `queued` |
| `outbox` | writes `<state dir>/wake-outbox/<id>.json`, which any host or script can poll | `delivered` |

Real host wakers (`claude-hook`, `claude-headless`) were added in A5: see [WAKERS.md](WAKERS.md).

## Events

The durable event store is the existing journal, `events.jsonl`. There is no second log.

```bash
bubs.py event emit AGENT_TASK_COMPLETED --task T1 --summary "API done"
bubs.py event emit CUSTOM_DEPLOY_FINISHED --summary "v1.2 live"      # host-specific signals
```

| Type | Priority | Wakes the Captain |
|---|---|---|
| USER_REQUIREMENT_RECEIVED | high | yes |
| AGENT_SPAWN_REQUESTED | normal | yes |
| AGENT_INITIALIZED, AGENT_TASK_STARTED, AGENT_PROGRESS_UPDATED | low | **never** |
| AGENT_TASK_COMPLETED, AGENT_TASK_FAILED, AGENT_BLOCKED | high | yes |
| APPROVAL_REQUIRED | critical | yes |
| VERIFICATION_REQUESTED | normal | yes |
| `CUSTOM_*` | normal | yes |
| kernel events `task_failed`, `approval_requested`, `verification_escalated`, `state_recovered` | high or critical | yes |
| kernel events `verification_failed`, `agent_over_limit` | normal | yes |
| kernel events `task_succeeded`, `verification_passed`, `agent_completed` | low | never |

Only UPPERCASE registered types (and `CUSTOM_*`) can be emitted. Kernel event types are written by
the kernel itself. Config `wake_threshold` (default `normal`) is the lowest priority that wakes;
**critical always wakes**, whatever the threshold.

## Dispatcher

```bash
bubs.py dispatch [--waker none|outbox]      # one-shot; safe to run from a hook, cron or by hand
bubs.py wake list [--all] | wake show W-… | wake ack W-…
```

1. Under the state lock, read the journal from the saved byte offset (complete lines only).
2. For each new event that wakes: add it to the **one open wake request** (create it if there is
   none). Raise the request's priority to the highest it contains, and record a short redacted
   summary of each event.
3. Save, so the request is durable before any delivery is attempted.
4. Deliver outside the lock, then record `delivered`, `queued` or `failed` with the result.

**Guarantees (each tested):**
- **Each event is batched at most once**, even with 6 parallel dispatchers, a re-run after a crash,
  or a journal that was replaced (the saved offset is past its end). Seen ids are remembered.
- **Delivery is at least once.** If the process dies before delivery, the same request is delivered
  on the next run. If it dies after delivery but before recording it, the same request (same id,
  same outbox file) is delivered again. The Captain acknowledges by id, so a repeat causes no
  repeated work.
- **Failed deliveries are retried** on later runs, even with no new events, up to 5 attempts.
  Then the request is left `failed` (visible in `wake list`), and new events open a new request.
- **No loops:** the dispatcher's own journal events never wake anyone.
- **A torn journal line** (crash mid-write) never becomes an event and never swallows the next one.

## Captain cycle

```bash
bubs.py captain wake [--request W-…]   # DORMANT|SLEEPING|FAILED → WAKING → INITIALIZING → REVIEWING
bubs.py captain decide | dispatch      # REVIEWING ⇄ DECIDING ⇄ DISPATCHING
bubs.py captain sleep --ack --note "…" # → CHECKPOINTING (note into captain memory) → SLEEPING; acks the request
bubs.py captain fail --reason "…"      # the request stays unacknowledged and is offered again
bubs.py captain status
```

`wake` picks the most urgent unacknowledged request (priority first, then oldest) and prints its
event summary: exactly what the Captain should review. Transitions are validated
(`K.CAPTAIN_TRANSITIONS`); illegal ones are refused and journaled.

## Completion reports

```bash
bubs.py agent report developer-1 --task T1 --status done --summary "API done" \
  --evidence "pytest: 12 passed" --files api.py,tests/test_api.py --tests "12 passed"
bubs.py agent report developer-1 --task T1 --status failed --summary "DB unreachable" --retry
```

- The report is stored on the task (`reports`). Files and test results go into the agent's memory,
  marked unverified.
- `done` completes the task through the normal lifecycle, as **unverified**. `failed` fails it,
  with `--retry` if attempts remain.
- The report emits AGENT_TASK_COMPLETED or AGENT_TASK_FAILED, which wakes the Captain, and the agent
  session goes IDLE.
- **A report never verifies anything.** Verification still needs `task verify` by someone else
  (Milestone 5).

## Limits

- With `waker: claude-hook`, the Claude Code hooks run the dispatcher. Otherwise run
  `bubs.py dispatch --watch 60` ([WAKERS.md](WAKERS.md)).
- The outbox is a delivery, not a wake-up: something must read it.
