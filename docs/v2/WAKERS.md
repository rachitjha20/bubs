# Wakers: how a sleeping Captain actually wakes (milestone A5)

Implemented in `skills/bubs/scripts/bubs_events.py` (delivery) and the `hook` / `dispatch` commands
in `bubs.py`. Tests: `tests/test_a5_wakers.py`, using a fake `claude` executable
(`tests/fake_claude.py`).

A waker decides what happens to a wake request ([EVENTS.md](EVENTS.md)). Choose one with
`bubs.py setup --waker <name>`. The default is `none`.

| waker | what really happens | costs | delivered means |
|---|---|---|---|
| `none` | nothing leaves Bubs | nothing | never: it stays `queued` |
| `outbox` | writes `.bubs/wake-outbox/<id>.json` | nothing | the file was written |
| `claude-hook` | your **open** Claude Code session receives the request as hook context | no extra model calls | Claude Code was handed the text |
| `claude-headless` | runs `claude -p [--resume <captain session>]` in the background | **tokens**, capped | the run finished without error |

## claude-hook

The Bubs hooks (installed by the plugin or `install.sh`) run on **SessionStart**,
**UserPromptSubmit**, **PostToolUse(Agent)** and **Stop**. With `waker: claude-hook`, each of those
also runs the dispatcher. If a wake request is pending, the hook prints:

```json
{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "Bubs wake request W-… (high, 1 event(s)):\n- AGENT_TASK_COMPLETED T1: API done\nAs the Captain: run `…bubs.py captain wake --request W-…`, …"}}
```

Claude Code adds `additionalContext` to what the model sees. That's the documented hook output for
those events.

- **Once per request:** a delivered request isn't offered again until `wake_redeliver_after`
  (default 600 s) has passed without an acknowledgement, and then at most 5 times in total.
  Acknowledged requests are never offered again.
- **Stop (opt-in, `wake_on_stop: true`):** for a **high or critical** request, the Stop hook
  returns `{"decision": "block", "reason": …}`, which keeps the session going to handle it. It never
  does this when Claude Code reports `stop_hook_active: true`, so it can't loop, and it never does it
  for lower-priority requests.
- Hooks still always exit 0, wait at most 2 s for the lock, and each has a 10 s `timeout` in the
  plugin manifest.

## claude-headless (opt-in; spends tokens)

`bubs.py dispatch` (or `dispatch --watch 60`) runs:

```
claude -p "<wake text>" --output-format json --max-budget-usd 0.5 \
       --allowedTools "Read,Grep,Glob,Bash(python3 /path/to/bubs.py captain *),Bash(python3 /path/to/bubs.py task *),…" \
       --permission-prompts none \
       [--resume <captain session>] [--max-turns N]
```

- It runs in the project folder with `BUBS_DIR` set, so the woken Captain uses the same ledger.
- **First wake** starts a new session and stores its `session_id` as the Captain's `host_session`.
  **Later wakes** use `--resume` with it, so the Captain keeps its conversation.
- **Caps (config):**

  | Key | Default | Notes |
  |---|---|---|
  | `headless_max_budget_usd` | 0.5 | Claude Code's own client-side estimate, so it can overshoot |
  | `headless_timeout` | 600 s | the run is killed and the wake marked failed |
  | `headless_max_wakes_per_hour` | 2 | further requests wait for a later dispatch |
  | `headless_max_turns` | 0 (off) | `--max-turns` isn't listed by every Claude Code version, so it's only passed if you set it |
  | `headless_allowed_tools` | Read, Grep, Glob and *this* `bubs.py`'s ledger commands only (`captain`, `task`, `event`, `events`, `report`, `brief`, `cost`, `finding`, `agent`, `dispatch`, `wake`, `recover`, `set`) | `--permission-prompts none` denies anything else instead of waiting for a human, so an unattended run can't run saved checks, install skills, change settings or approve memory notes |

- **Result:** exit code, a JSON result, `is_error`, the session id, provider-reported token usage
  and cost are recorded on the wake request and in the journal (`tokens_source: provider`).
  Crashes, errors, non-JSON output, a missing CLI and timeouts are all recorded as `failed` and
  retried on later dispatches (5 attempts at most).
- If the woken Captain acknowledges the request during its run, it stays `acked`.

## What has been verified, and how

| Claim | Evidence |
|---|---|
| Hook output shape, Stop `decision: block`, `stop_hook_active` | official hooks docs, checked when this was built; tests assert the exact JSON |
| `claude -p` flags used | present in `claude --help` of Claude Code 2.1.332 (`--max-turns` is not, hence off by default) |
| Delivery, resume, caps, failure handling, rate limit, ack | tests against `tests/fake_claude.py` |
| A real headless wake against the real CLI | **not run here**: it spends tokens. Run `BUBS_LIVE=1 python3 -m unittest discover -s tests -k Live` to try it on your account |
| Claude Code acting on the injected context in a live session | **not run here**, for the same reason |

## Running the dispatcher

Nothing runs `dispatch` on a timer by itself. For `claude-hook`, the hooks do it whenever you use
Claude Code. For the other wakers, run `bubs.py dispatch --watch 60` in a terminal, or from cron.
It's a small Python loop that holds no model session.
