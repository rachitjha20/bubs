# Delegation patterns

> **V2 note:** token figures in this file are planning rules of thumb, not measurements. Never report them as usage. "Spawn" here means start an independent agent, which only some runtimes can do (see `SKILL.md`, section 6); elsewhere the same pattern runs in order, simulated.

Costs assume ~3k tokens of overhead per spawned agent (system prompt + brief + return).

## 1. Solo (0 spawns, ~0 overhead)
Manager does it. Use for anything one tool call or one paragraph can answer.

## 2. Scout → Build (2 spawns, ~6k overhead)
Researcher returns ≤8 bullets of facts → Builder works from those bullets only.
Best for "implement X using library Y I don't know".

## 3. Parallel fan-out (N spawns, ~3k·N overhead, wall-clock ÷ N)
Independent subtasks started together where the runtime runs independent agents; otherwise one after another. Cap N at 4. Merge results yourself.
Best for "compare 3 options", "audit 4 folders".

## 4. Build → Critic loop (2–4 spawns)
Builder output → Critic returns PASS or a FIX list (≤6 items) → Builder fixes only those.
Hard stop after 2 rounds; report remaining issues to the user instead of looping.

## 5. Debate (3 spawns, use rarely)
Two cheap agents argue opposite positions in ≤150 words each; Critic picks.
Only for high-stakes decisions with no clear evidence.

## 6. Skill-first (1 spawn, can save 10k+)
Before building anything generic (PDF parsing, scraping, slides), Skill-Scout searches GitHub.
A vetted existing skill usually beats writing one.

## Escalation ladder
cheap model → cheap model with sharper brief → mid model → strong model → ask the user.
Each step only after the Critic (or a failed check) shows the previous step was not enough.
