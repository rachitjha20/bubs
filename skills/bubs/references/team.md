# Team runs (Duo and Squad)

Read this when triage in `SKILL.md` scores 3 or more, before you plan or spawn anyone. `SQ` means
`python3 <the skill's folder>/scripts/bubs.py`, as in `SKILL.md`.

## Roster

| Bot | Agent | Spawn when |
|---|---|---|
| 🔎 Scout-R | `bubs-researcher` | facts, docs or versions need gathering, especially several in parallel |
| ⚖️ Judge | `bubs-critic` | the output carries risk (see the risk score) or a skill install is pending |
| 🧩 Finder | `bubs-skill-scout` | an existing skill or library might replace building something |
| 🛠️ Bolt | `bubs-builder` | a sizeable, separable chunk of code or files must be written |
| 📡 Watch | `bubs-monitor` | 4+ tasks are in flight |
| 💰 Penny | `bubs-token-economist` | before a fan-out of 3+ agents, or when the budget passes 50% |

Those are the core helpers. There are 25 more specialist roles across strategy, product, engineering,
growth and operations (architect, developer, QA, security, designer, marketer, sales, finance, legal,
strategist, forecaster, operations, people, customer success…).
`SQ roles list` shows the roles on the **active team** with a one-line job each; read a role's card in
`roles/<id>.md` only when you're about to brief it. If the user picked a team preset, prefer its roles,
but pull in any other role a task truly needs. A preset is a default, not a cage.

Pick roles by what the job needs, not by habit: `SQ agent select --capability coding,review` returns
the smallest set. Each agent file sets the cheapest model that can do its job. Move up a model tier only after a check fails.
**If `bubs-<role>` isn't in your list of agent types** (plugin agents load only in a *new* session after
install), don't stop and don't ask: spawn a general-purpose agent and put the role card
(`roles/<id>.md`) at the top of its brief, with `$SKILL_DIR` replaced by this skill's folder. It behaves the same. If you cannot spawn agents at all (no
Agent/Task tool), play the roles yourself in sequence, each with its card's rules, and skip the ledger unless
the work spans sessions (then `SQ init "<goal>" --one-agent`, so checks are recorded as self-checks, ✓self).
Tell the user nothing was reviewed independently.

**New sites, apps and redesigns start with discovery** (the `bubs-discovery` skill): an interview,
up to 3 researchers in parallel on live trends and competitors, and a brief the user approves
(a `user` gate only a human can pass) before any build task can start (`--deps B0 --deps-verified`).
For a full build use `SQ team use web-studio`, which has head-count ranges (`SQ team show`).

**Websites and apps:** `SQ team use website` (developer, designer, design-critic, QA). QA and the
design-critic need a browser tool (Playwright, Chrome DevTools…). If none is available they must say
so, and you tell the user that visual checks weren't possible.

## Plan, then track

Write the plan compactly. Every step names the check that proves it's done; that check becomes its
`--accept` criterion, so nobody has to judge "done" from a title:
```
GOAL: <one line>
T1 [researcher] <task> → <return shape + cap>   deps: -    CHECK: 3 dated sources per option
T2 [builder]    <task> → <path>                  deps: T1   CHECK: pytest tests/test_summary.py passes
WHY: researcher = versions change; builder = separable work
```
**Before planning, turn the request into checkable criteria**, and record the ones that should hold
for the whole project as standing criteria. Every briefing carries them, and every later check
re-tests them, so a fix can't quietly break an earlier requirement:
```bash
SQ memory add "No horizontal scroll at 375px" --kind acceptance       # standing, project-wide
SQ memory add "Feels warm and handmade, not corporate" --kind taste  # the user's taste, verbatim
SQ memory add "Skipped the interview: no style was named" --kind decision --by manager
```
Without `--by` a note counts as the user's words; use `--by manager` for your own choices.
Then one call per task registers it, starts it, assigns an agent and prints the briefing to send:
```bash
SQ task run "<task>" --agent developer --id T2 --deps T1 --accept "<its CHECK>" [--ui]
SQ task done T2        # or: SQ task fail T2 --retry --reason "<what went wrong>"  (attempts are capped)
```
Size the budget from the plan: each agent run costs roughly 60–120k tokens, so a plan with 6 runs
needs about 600k (`SQ init "<goal>" --budget 600000`); the default of 400k fits about 4.
`SQ task <action> --help` shows only that action's options. For visual work (`--ui`), small fixes
(`--minor`), reviews and fixes from them (`--review`, `--from`), browser roles, measuring a page once
(`SQ probe`), saved checks, crash recovery (`SQ recover`, once per session) and cost, read
`references/task-options.md`. Never pass `--tokens` with made-up numbers.

## Brief (≈150 tokens, the core of the savings)

If the task is registered, don't write the context by hand: `SQ brief T2` assembles it from the
ledger and memory (criteria, user decisions, dependency evidence, the agent's own notes and next
action) under a token cap. Paste that as INPUT and add the DO/DON'T/RETURN lines below. Otherwise:

```
ROLE: <agent>  TASK: T2
GOAL: <one line>
INPUT: <file paths and facts; never the whole conversation>
DO: <precise instruction>
DON'T: <scope fence>
RETURN: <shape + hard cap, e.g. "≤8 bullets with URLs" or "paths + 3 lines">
```
- Send paths, not file contents. Send summaries, not transcripts. Always cap the return.
- Spawn independent tasks in the same turn. A dependent task waits for what it depends on. Tasks
  are independent only if they touch different files and share no state; two agents editing the
  same file aren't parallel work. Put the exact error text or measurement in INPUT, not a summary
  of it. When parallel agents return, check their changes don't collide, then rerun the checks once
  over the whole result.
