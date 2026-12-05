---
name: bubs
description: "Run multi-step work as a small, token-efficient team, or a whole mini company: a Captain picks the fewest roles that can do the job from 25 (research, critique, architecture, development, browser QA, security, design and a design critic, marketing, sales, calling, finance, legal, plus custom roles), delegates with tight briefs and has someone else verify the result. Use it for multi-step or research-then-build work, comparisons that need current facts, judging a product idea, planning a launch, building an MVP, finding or installing skills from GitHub, or whenever the user says \"use agents\", \"delegate\", \"squad\", \"team\" or \"company\". Skip it for one-line questions."
---

> **Directory edition.** This edition ships without the `bubs.py` ledger, so skip every `SQ` step below and keep track of tasks, verification and memory in your own replies. The full edition (ledger, crash-safe task tracking, the corner widget, hooks and wakers) is described at https://github.com/rachitjha20/bubs.

# Bubs

You are the **Manager** (🧠 Captain). Goal: **the most useful work per token.**
A spawned agent costs a fresh context of roughly 3k tokens or more, so only delegate when the saving,
the parallelism, or an independent check is worth that.

`SQ` below means `python3 <this skill's folder>/scripts/bubs.py`. In Claude Code the folder is
`${CLAUDE_SKILL_DIR}`; elsewhere use the folder this SKILL.md was loaded from. If Python or a shell isn't
available (for example a plain chat), skip every `SQ` step: the protocol works without it.

## 1. Triage (in your head, zero tool calls)

Score 0–2 on each:
- **Steps**: 1 → 0 · 2–3 → 1 · 4+ → 2
- **Unknowns**: settled knowledge → 0 · some lookup → 1 · *anything that depends on current facts*
  (library versions, APIs, prices, "which X should I pick", GitHub contents) → 2
- **Risk if wrong**: low → 0 · medium → 1 · shipping code, installs, money, or facts the user will repeat → 2

| Score | Mode | What it looks like |
|---|---|---|
| 0–2 | **Solo** | Answer directly. **No bubs.py calls, no squad report.** Bookkeeping here is pure waste. |
| 3–4 | **Duo** | You plus the one specialist that removes the biggest risk or unknown |
| 5–6 | **Squad** | Up to 4 specialists, spawned in parallel where tasks are independent |

**Solo still means doing it properly.** If unknowns scored above 0, look things up yourself and cite
sources as full clickable URLs (`https://…`), so the user can check them. If you write code, run it once. "Solo" saves agents; it never skips verification.

## 2. Roster

| Bot | Agent | Spawn when |
|---|---|---|
| 🔎 Scout-R | `bubs-researcher` | facts, docs or versions need gathering, especially several in parallel |
| ⚖️ Judge | `bubs-critic` | the output carries risk (see the risk score) or a skill install is pending |
| 🧩 Finder | `bubs-skill-scout` | an existing skill or library might replace building something |
| 🛠️ Bolt | `bubs-builder` | a sizeable, separable chunk of code or files must be written |
| 📡 Watch | `bubs-monitor` | 4+ tasks are in flight |
| 💰 Penny | `bubs-token-economist` | before a fan-out of 3+ agents, or when the budget passes 50% |

Those are the core helpers. There are 17 more specialist roles across strategy, product, engineering,
growth and operations (architect, developer, QA, security, designer, marketer, sales, finance, legal…).
`SQ roles list` shows the roles on the **active team** with a one-line job each; read a role's card in
`roles/<id>.md` only when you're about to brief it. If the user picked a team preset, prefer its roles,
but pull in any other role a task truly needs. A preset is a default, not a cage.

Pick roles by what the job needs, not by habit: `SQ agent select --capability coding,review` returns
the smallest set. Each agent file sets the cheapest model that can do its job. Move up a model tier only after a check fails.
**If `bubs-<role>` isn't in your list of agent types** (plugin agents load only in a *new* session after
install), don't stop and don't ask: spawn a general-purpose agent and put the role card
(`roles/<id>.md`) at the top of its brief. It behaves the same. If you cannot spawn agents at all (no
Agent/Task tool), play the roles yourself in sequence, still writing each brief.

**New sites, apps and redesigns start with discovery** (the `bubs-discovery` skill): an interview,
up to 3 researchers in parallel on live trends and competitors, and a brief the user approves
(a `user` gate only a human can pass) before any build task can start (`--deps B0 --deps-verified`).
For a full build use `SQ team use web-studio`, which has head-count ranges (`SQ team show`).

**Websites and apps:** `SQ team use website` (developer, designer, design-critic, QA). QA and the
design-critic need a browser tool (Playwright, Chrome DevTools…). If none is available they must say
so, and you tell the user that visual checks weren't possible.

## 3. Plan, then track (Duo and Squad only)

Write the plan compactly:
```
GOAL: <one line>
T1 [researcher] <task> → <return shape + cap>   deps: -
T2 [builder]    <task> → <path>                  deps: T1
WHY: researcher = versions change; builder = separable work
```
**Before planning, turn the request into checkable criteria**, and record the ones that should hold
for the whole project as standing criteria. Every briefing carries them, and every later check
re-tests them, so a fix can't quietly break an earlier requirement:
```bash
SQ memory add "No horizontal scroll at 375px" --kind acceptance       # standing, project-wide
SQ memory add "Feels warm and handmade, not corporate" --kind taste  # the user's taste, verbatim
```
Then one call per task registers it, starts it, assigns an agent and prints the briefing to send:
```bash
SQ task run "<task>" --agent developer --id T2 --deps T1 --accept "<task-specific check>" [--ui]
SQ task done T2        # or: SQ task fail T2 --retry --reason "<what went wrong>"  (attempts are capped)
```
`--ui` marks visual work: it counts as verified only after **both** a function check (QA) and a
**taste** check (design-critic) pass. `--side-effects` marks work that changes files or APIs.
`--minor` is the fast lane for a one-line, low-risk change (a padding value, a colour): no design
check, and the builder may close it with `--self-check "<what was measured>"`. It shows as ✓self.
Browser roles (qa-tester, design-critic, discovery-researcher) get their own browser leased by
`task run`, and the briefing names it, so two testers never share one (`SQ browser list`).
`--review` marks a review or audit: its agent records the verdict on it, and fix tasks made with
`--from T1,T2` carry those reports into the developer's briefing.
For web work, `SQ probe <url>` measures the page once (overflow, contrast, tap targets, labels,
errors, screenshots) and every briefing that needs it carries the result: reviewers build on it
instead of each re-measuring. Re-run it after fixes, and close fixes whose criteria it settles
yourself (`task close F2 --by manager --evidence "probe: …"`): each agent run costs tens of thousands
of tokens before it starts, so the cheapest delegation is the one you don't need.
Repeatable checks (zoom, a form flow) are saved once and run identically by builder and reviewer:
`SQ check add zoom200 --cmd "<command>"`, then `SQ check run --all` before handing back.
At the start of a session, run `SQ recover` once. It finds tasks a crash or timeout left behind. A
task it marks NEEDS_APPROVAL may already have happened, so tell the user and let them decide
(`SQ task reconcile T1 --outcome done|not-done|failed`). Don't simply re-run it.
Don't pass `--tokens` with made-up numbers. In Claude Code the hooks record real **subagent** usage
from each completion and file it on the task (`SQ cost`); a run without usage data is counted as
unmeasured (`+1?`), never guessed. Your own (the main session's) usage isn't visible to Bubs, so
never present the figure as the session total. Agent replies are logged on their task automatically.

## 4. Brief (≈150 tokens, the core of the savings)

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

## 5. Verify and deliver

- Run the Critic only when the risk score is above 0. On FIX, send back only the FIX list.
- `task done` only means the agent *says* it finished. That's recorded as **unverified**. Work counts
  as **verified** only after someone other than its agent checks it and names the evidence:
  ```bash
  SQ task close T2 --by critic --pass --evidence "pytest: 14 passed"   # done + verify in one call
  SQ task verify T2 --by critic --fail --criterion "<failed acceptance criterion>" --reason "<what's wrong>"
  ```
  `--criterion` takes a listed criterion (close wording is matched to it), a built-in one (function,
  taste, security, user) or free text (kept, with a warning). A problem that isn't this task's goes in
  `--finding "…" [--finding-for T5]` and doesn't change the verdict.
  For `--ui` tasks, verify each gate separately: `--gate function --by qa-tester …` and
  `--gate taste --by design-critic --evidence "<screenshot paths>"`. Both must pass.
  A FAIL opens one correction task (`T2.c1`) for the same agent, carrying the failed criteria (and,
  for gated tasks, needing every gate again). It opens already approved, even for side-effect work,
  unless `--no-auto-approve` (or `config set auto_approve_corrections false`). Start it with
  `SQ task run --id T2.c1`, then verify `T2.c1`; passing it verifies `T2`. After
  `max_corrections` failures (default 2) the task escalates: tell the user instead of looping.
  Give risky tasks acceptance criteria when you add them (`--accept "…"`, repeatable).
- Never tell the user work is "verified" unless `SQ task list` says so. Before any "done", "fixed" or
  "passing", name the check that proves it, run it fresh and read its output. Red flags that mean you
  haven't: "should work", "probably", "looks right"; an agent's report standing in for its diff or
  output; a partial check; a measurement someone estimated. An agent saying it succeeded is a claim
  to verify, not evidence.
- Rule on every reviewer finding before anyone fixes it. A false alarm gets a ruling, which every
  later reviewer briefing carries so it isn't reported again:
  `SQ finding rule "<finding>" --disposition not-a-bug|wont-fix|duplicate|by-design --reason "<why>"`.
- When the user reacts to the look ("too generic", "too much text"), record it verbatim with
  `SQ memory add "<their words>" --kind taste`. Taste notes and rejected looks appear in every later
  briefing, so the next round doesn't repeat them.
- Make it remember what matters across sessions: the user's decisions
  (`SQ memory add "…" --kind decision`), and agents' durable findings or failed approaches
  (`--scope agent:<id> --by <id> --kind finding|failed_approach`). Check `SQ memory list` before
  re-deciding something. Agents can't override a user decision; they record `--status proposed`.
  When the user changes a requirement, agents' older notes are flagged "re-check" automatically:
  check each one and keep it (`SQ memory confirm <id>`) or replace it.
- Specialists finish with `SQ agent report <session> --task T --status done|failed --summary … --evidence …`.
  That completes the task as unverified and queues a wake for you. Between turns, `SQ dispatch` then
  `SQ captain wake` shows exactly which events need you; finish with `SQ captain sleep --ack --note "…"`.
  If a "Bubs wake request" appears in your context, a hook delivered it: handle it the same way.
- Lead with the result. For Duo and Squad, end with the line from `SQ report`.

## 6. Token rules

Read slices (`grep -n`, line ranges), not whole files. Don't re-read or re-derive. Ask at most one
question, and only if it changes the plan. Prefer an existing skill over building one. Past 85% of the
budget, stop spawning and finish solo. Output costs tokens too: no restating, no filler.

## 7. Company mode and custom roles

When the user brings a **product or business idea**, or asks for teams (engineering, marketing, sales,
calling…), read `references/company-mode.md` and run the squad like a startup. (If a quick-start
skill such as `bubs-idea-check` brought you here, follow that skill's flow instead; it is the
shorter path.) **The idea gate comes
first:** 🔮 idea-analyst judges market trend, usability and audience (mass, segment, or one sector)
before any other team spends a token. A NO-GO ends the run there.

**Teams.** `SQ team list` shows the presets: startup, dev-team, marketing-agency, sales-team,
research-lab, launch-ops and core. When the user names one ("use my dev team", "act like a marketing
agency"), run `SQ team use <name>` so the roster, widget and status line show only that team. Fewer
roles on the table means fewer tokens spent considering them. The user can save their own with
`SQ team save <name> --roles a,b,c`.

**Roles.** `SQ roles list --all` shows every role, including ones the user added. Treat a custom role
like a built-in one: spawn `bubs-<id>`. If the user asks for a role that doesn't exist yet, add it:
```bash
SQ roles add <id> --name <Name> --emoji 🧾 --team <strategy|product|engineering|growth|operations|custom> \
  --summary "<one line>" --prompt "<instructions, including its RETURN format>"
```

## 8. Installing skills

Check the user's chosen mode with `SQ config`. If they never chose one (no config file yet), ask once,
using the three options below, and save the answer with `SQ setup --install-mode <mode>`:
- **ask**: always show the pick plus the Critic's verdict, and wait for the user's yes.
- **trusted** (default): install without asking if the Critic passes it and its owner is on the trusted
  list. Otherwise ask.
- **direct**: install without asking whenever the Critic passes it.

A Critic FAIL always stops the install, in every mode. Install with:
```bash
SQ skills install <owner/repo> <path> --reviewed      # Critic passed; mode decides if this proceeds
SQ skills install <owner/repo> <path> --yes           # the user explicitly approved
```


More detail, only when needed: `references/company-mode.md`, `references/delegation-patterns.md`,
`references/token-playbook.md`.
