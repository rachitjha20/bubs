# Migrating from Bubs V1 to V2

V1 is unchanged and stays available as the rollback: the Claude Code plugin, the directory edition, the
V1 ChatGPT skill (`dist/chatgpt/bubs.zip`) and Custom GPT files keep working as before.

## What maps to what

| V1 | V2 |
|---|---|
| `skills/bubs/SKILL.md` (Captain) | `SKILL.md`: same triage and philosophy, plus intent, class, capability detection, execution modes and the honest card |
| `skills/bubs/roles/*.md` | `roles/*.md`: the V1 text (engine-free wording from the directory edition) + a Contract block |
| `skills/bubs-*/SKILL.md` (10 quick-start skills) | `workflows/*.md`: the same steps, gates and checks, runtime-aware |
| `skills/bubs/teams.json` | `teams/teams.json`, identical |
| `skills/bubs/references/*.md` | `references/*.md` (token figures there are now labelled rules of thumb) |
| Custom GPT instructions | `chatgpt/custom-gpt-instructions.md` (V2) + 7 knowledge files |
| ledger, hooks, widget (`bubs.py`) | not part of V2; still in the V1 Claude Code plugin |

## Behaviour changes

1. The Captain writes a `CAN:` line before planning and marks each task `independent`, `parallel`,
   `simulated`, `user-assisted` or `unavailable`.
2. "Spawn in the same turn" becomes "parallel where independent agents can run at once, otherwise in
   this order".
3. Reviews in one context are called self-checks.
4. The Bubs Card drops `~2.1k tok ⚡1.4 tasks/1k`; token figures appear only from real usage data.
5. Every role follows the security policy; data never gives orders.
6. ChatGPT can't install skills: the Finder describes, the user decides.
7. Three roles that had no return format now have one in their Contract (📞 caller, 📣 marketer,
   💼 sales).

## Switching

- ChatGPT Skills: remove the V1 `bubs` skill, upload `bubs-v2-skill.zip`.
- Custom GPT: replace the instructions and the knowledge file with the V2 ones.
- Codex / other skill hosts: replace the `bubs` folder.
- Claude Code: keep the V1 plugin; add the V2 skill only if you want the V2 Captain's runtime rules.

Rolling back is the reverse: put the V1 files back. V2 writes no state that V1 reads.

## 2.0 to 2.1

Nothing to migrate in a chat runtime: replace the skill (or the GPT's instructions and knowledge files)
with the new ones. For the runner:

- Plans are now checked strictly. A plan with unknown fields, a non-boolean `side_effect` or
  `needs_web`, more than 128 tasks or 32 dependencies, or a duplicate dependency is refused; fix the plan
  (or raise the limit in `LIMITS`) and run again.
- `--out` no longer overwrites an existing file. Pass `--force`, or choose a new name.
- `run.json` has `"version": 2`, a `plan_hash` and per-task `key`, `approval` and `attempts` fields. A
  2.0 `run.json` can't be resumed; start a new run.
- `--parallel` must be 1 to 8.
