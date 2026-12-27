# Running Bubs V2 on the OpenAI API

Two ways, from least to most code.

## A. Upload the skill and call it from the Responses API

1. Upload `bubs-v2-skill.zip` (one top-level folder) with the Skills endpoint (`POST /v1/skills`). The
   docs allow a zip of up to 50 MB and 500 files.
2. Attach it to a hosted shell environment in a Responses API call (a `skill_reference` with the skill's
   id and version), and add the built-in tools you want (web search, file search, image generation).
3. The model then runs the Captain inside one context: roles are `simulated`, as in ChatGPT, unless
   your own code starts more calls.

OpenAI's docs warn that skills can enable prompt-injection-driven data exfiltration and recommend
treating skills as untrusted and requiring approval for write or high-impact actions. Bubs' security
policy matches that.

## B. The Bubs runner (independent roles)

`openai-api/bubs_runner.py` is a small Python script (standard library only, no packages to install).
It makes each role a **separate** Responses API call that sees only its brief and role card, so roles
are genuinely `independent`, and it can run independent tasks at the same time (`parallel`).

```
export OPENAI_API_KEY=…          # set it in your shell or secrets store; never paste it into a chat
export BUBS_MODEL=…              # a model your account can use; the runner won't guess one
python3 openai-api/bubs_runner.py plan "Is a WhatsApp invoice reminder bot for small shops a good idea?"
python3 openai-api/bubs_runner.py run plan.json --parallel 3
```

- `plan` asks the Captain (one call) for a JSON plan with tasks, roles, dependencies and checks.
- `run` executes tasks in dependency order (a task starts once its dependencies are **done**; only the
  critic's PASS, on the first VERDICT line of its reply, marks the tasks it reviewed **verified**), one call per task, running at most N independent tasks
  at once. Each call gets the role card, the security policy and the brief.
- **Approval:** the runner gives the models no tools that act on the world. If a task's plan marks it
  `side_effect: true`, or leaves the flag out, the runner stops and asks you on the terminal before
  continuing, and records your answer. Only an explicit `false` skips the question.
- **Honest report:** the runner writes `run.json` with each task's status, the model's text, and the
  `usage` numbers the API returned. The Bubs Card shows token figures only from those numbers, labelled
  "from API usage".
- **Strict plans:** the runner checks every field's type, the task count, unique ids, known roles,
  dependency counts, unknown, duplicate and self dependencies, and cycles (found without recursion) before
  any call. A bad plan stops with a `bubs:` error, never a traceback. A reply holding two plans is refused
  instead of guessed.
- **Saved as it goes:** the run state is written after every task, atomically, so `--resume run.json`
  picks up after a crash or Ctrl-C. Finished tasks are reused. A side-effect task that may have started is
  marked `unresolved` and never rerun by itself; you decide what happened. Each task has a stable
  idempotency key in the state, so a resumed run can tell its tasks apart.
- **No overwriting:** `--out` refuses an existing file unless you pass `--force`.
- **Errors:** timeouts, dropped connections, cut-off responses, 429 (honouring Retry-After) and 5xx are
  retried at most twice with bounded backoff (30 s ceiling); other errors fail that task at once. Error
  text is cut to 300 characters and secrets are redacted from errors and the saved state. Requests send
  `store: false`.
- Web search is enabled for a task when the plan marks it `needs_web` (the Captain sets it from the
  role's contract), using the Responses API web search tool. Set the model with `BUBS_MODEL` (no default is guessed: the runner refuses to start without it).

### Limits

| Limit | Default |
|---|---|
| Tasks per plan | 128 |
| Dependencies per task | 32 |
| Task id | 64 characters (letters, digits, `.`, `_`, `-`) |
| Task description | 8,000 characters |
| Parallel workers (`--parallel`) | 1 to 8 |
| Each dependency's output passed on | 6,000 characters (60,000 per brief) |
| API response body | 4 MB; one task's output kept: 100,000 characters |
| Retries per call | 2, backoff at most 30 s |
| Run time (`--max-minutes`) | none unless you set it; then no new task starts after it |

They live in `LIMITS` at the top of the script; change them there.

**Costs:** every task is one paid API call (plus web search calls where `needs_web` is set), and the
plan is one more. The runner shows only the usage the API returned; it doesn't price it. Live calls
happen only when you run it with your own key.

**Status:** written and tested offline against a fake API by the Bubs repository's unit tests (test_bubs_v2.py, test_v2_hardening.py). It has **not**
been run against the live OpenAI API from this repository.

## C. The Agents SDK (your own code)

If you prefer OpenAI's Agents SDK, map each role card to an agent's instructions, use handoffs or
agents-as-tools for the Captain, guardrails for the security policy, and human-in-the-loop for the
approvals table. The SDK is a separate install; Bubs doesn't require it.
