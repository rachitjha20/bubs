# Bubs V2 changelog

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
