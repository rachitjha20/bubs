# Skill Mode

Skill Mode is the `bubs-v2/` folder: `SKILL.md` (the Captain), `roles/` (31 role cards with contracts),
`workflows/` (10), `teams/teams.json` (11 presets), `security/security-policy.md`, and per-runtime notes in
`runtimes/`. No key, no server, no install of code.

## What the host decides, not the model

A model can't install a skill or start a sub-agent by itself; the host runtime does. Bubs's Captain
states what the host can do before it plans (the `CAN:` line) and picks an execution mode per role:

| Mode | Meaning |
|---|---|
| independent | the host started a separate agent for the role |
| parallel | several such agents ran at once |
| simulated | one model played the role in turn; a review is a self-check, not independent |
| user-assisted | the user has to do a step (upload, toggle, run) |
| unavailable | the host can't do it at all |

The Bubs Card at the end reports which mode each role actually ran in, and shows token numbers only if the
host gave them.

## When to move to Application Mode

When you want memory across sessions that you control, the same team on any model including local ones,
a hard token budget, an approval step for every risky tool call, and a record of what each call cost.
