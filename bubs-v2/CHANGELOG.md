# Bubs V2 changelog

## 2.1.1: runner fixes

Six faults in `openai-api/bubs_runner.py`, reported by an outside test run on 27 December 2026, are fixed:

- **Approval:** a task whose `side_effect` flag is missing now stops for your approval, as the security
  policy says. Only an explicit `false` runs without asking.
- **Redaction:** error messages are redacted before they are shortened, and a private key cut off before
  its last line is redacted too.
- **Resume:** a side-effect task that was still marked running when the runner stopped becomes
  "unresolved" on resume and is not run again.
- **Retry-After:** a value that isn't a finite number falls back to the normal backoff.
- **Plan repair:** a repaired plan no longer fails when the API returns no usage numbers, and a repaired
  plan can be run.

## 2.1.0: ChatGPT compatibility, safety and runner hardening

- **Captain:** an explicit order of authority (platform, developer, user, Captain, roles, workflows,
  then data); a capability is marked only after four checks (present, allowed, inputs, fit) and never
  inferred from a model name, plan or docs; RUNTIME adds custom-gpt, chatgpt-work and gemini-cli; plans
  carry ACCEPT criteria and a RISK per task; ledger states proposed, planned, running, done,
  self-checked, verified, failed, blocked, unavailable; verification claims say what, how, the result
  and what is still unverified; lighter triage (no team for simple questions, search only when needed).
- **Roles:** all 31 kept; each Contract adds "When to invoke" and "Verified when".
- **Workflows:** all 10 kept; each gains a Contract (entry, roles, sequence, dependencies, approval
  gates, acceptance, failure handling, deliverables).
- **Security policy:** authority order, redaction rules for nested data and errors, workspace and
  symlink rules, approvals bound to action and target and never inferred, malformed side-effect flags
  treated as side effects, no history sent to outside providers without a yes, no isolation claims.
- **ChatGPT:** Custom GPT instructions rewritten as a self-sufficient contract (works even when
  knowledge isn't retrieved), a setup guide, Skills vs Knowledge, ChatGPT agent/Work and computer use,
  limits with the date they were checked; ten ChatGPT-specific checks.
- **Gemini CLI:** `runtimes/gemini-cli.md`, a column in the capability matrix and tool mapping; installs
  as an Agent Skill (unverified).
- **Runner:** strict validation with explicit limits (128 tasks, 32 deps, 64-char ids, 8,000-char tasks,
  1–8 workers); cycles found iteratively; JSON extraction that handles fences, prose and braces in
  strings and refuses ambiguous replies; bounded retries for timeouts, resets, 429 (Retry-After) and 5xx;
  size limits on responses and briefs; redaction of errors and saved state; `store: false`; state saved
  after every task with `--resume`, side effects never rerun automatically (`unresolved`); idempotency
  keys; output files never overwritten without `--force`; `--max-minutes`; Ctrl-C saves state.
- **Tests:** the repository's `test_v2_hardening.py` (package, 10,000 malformed plans, chaos
  against a fake API, approvals, resume, redaction). Live API and hosted-runtime tests are not run.

## 2.0.0 (built from V1 1.4.0)

- **Captain:** ten-step protocol (intent, class, 0–6 triage with sharper rules, roles, workflow,
  capability detection, plan, dependency-ordered execution, verification, delivery with limits).
  Execution modes: independent, parallel, simulated, user-assisted, unavailable.
- **Roles:** all 31 kept, names and personalities unchanged; each gains a Contract (inputs, output,
  capabilities and fallback, security limits, untrusted-content rule, handoff). Return formats added for
  caller, marketer and sales.
- **Workflows:** all 10 kept with their steps, approval gates and acceptance checks; "spawn", "same
  turn", "in parallel" and "one browser each" replaced with runtime-aware steps.
- **Security policy:** prompt injection, untrusted files, web content, secrets, destructive commands,
  overwrites and deletes, installs, external actions, personal data, an approvals table; the Judge's
  philosophy kept.
- **Bubs Card:** tasks, status, roles, verified or not, open issues; no fabricated token or efficiency
  figures.
- **Runtimes:** ChatGPT (Skills and Custom GPT), OpenAI API (skill upload, and a standard-library
  runner with one call per role, parallel batches and a terminal approval gate), Claude Code and Codex.
- **Compatibility:** capability matrix, tool mapping, limitations; 10 compatibility cases; regression
  tests in the repository.
