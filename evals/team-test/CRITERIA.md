# Full-team test: criteria (written before any paid run, 27 December 2026)

Aditya chose "Yes, prepare the team test": find out whether the full Bubs team beats one assistant on large,
multi-step jobs, in quality and cost. Earlier rounds never tested the team: the test agents couldn't start
agents of their own, and every one-agent task was at full marks with or without Bubs (round 5).

## What is compared
- **Solo:** one plain request to the model. The job's prompt with its files pasted in, no system prompt.
- **Team:** the Bubs app (Application Mode) at app 2.0.0b14, the same prompt with the files attached. The
  Captain plans the team (size `auto`), the roles work, a critic checks and can send work back once, and the
  Captain writes the final answer. Fresh app data for every run.
- Same model, same output limit (16,000 tokens a call) in both arms. The team's context budget per task is
  40,000 tokens (the default 12,000 is meant for small requests), and a team run stops at the app's own
  cost limit: $0.15 on Haiku, $2.50 on Sonnet.
- Models: Claude Haiku 5.5 and Claude Sonnet 5.6. 3 runs per job, arm and model: 48 runs. Runs are
  interleaved in a fixed shuffled order.

## Jobs (new, written for this test, graded by script, 10 points each)
Each is a multi-step job where one careless step costs points, so a single pass can miss things a planner,
a specialist and a checker might catch.
- **refund-audit:** 12 invoices against a contract, a delivery log and an inspection log. 12 overcharges of
  7 kinds (rate, price lock, 4% cap, volume discount, rejected units, freight, GST, a duplicate line, late
  credits). Points for items found, no false items, right amounts and the right total.
- **pricing-engine:** write a checkout pricing function from a 9-rule spec (stacking discounts, a coupon
  that can't combine with membership, spreading an order discount with a remainder, GST by category and
  price, split tax). 29 hidden test orders; points for the share priced exactly.
- **launch-schedule:** pick optional tasks and schedule 7 weeks of work for 5 people under capacity,
  leave, dependency, four-eyes, launch and budget rules. 9 rule checks plus how close the plan's value is to
  the best possible (37, found by search).
- **memo-check:** 20 paragraphs of an investor memo against 12 months of metrics. 8 paragraphs are wrong;
  points for finding them and for not flagging right ones.

## What counts
- Per job and model: each arm's 3 scores and mean, tokens and cost per run.
- **The team is better on a job** (for a model) if its mean is at least 1.5 points higher and no team run
  scores below the worst solo run. Solo is better by the same rule reversed. Anything else is "no clear
  difference".
- **The team beats one assistant on big jobs** only if it is better on at least 2 of the 4 jobs on a
  model and worse on none. Said separately for each model, with the cost ratio next to it.
- The team's best single role output is graded too, to tell a final answer that lost the deliverable apart
  from a team that never made it. It does not count towards the verdict: users get the final answer.
- Every run's score is published, whatever the result.

## What this does and doesn't show
- It tests the **app's** team (Application Mode with an API key). The Claude Code plugin's team uses Claude
  Code subagents, other prompts and tools (files, running code), so a result here says little about it
  either way. The plugin needs its own test, run in Claude Code.
- Neither arm can run code or browse. A solo model with tools might do better; so might the plugin.
- 3 runs per cell still leaves noise; a one-point gap means nothing.

## Fixed before this test (app 2.0.0b14)
Preparing the test found that the app's team could not do these jobs at all: the Captain's one-line goal
replaced the user's request for every role, so data pasted into a request reached only the Captain; and
attached files reached each role as at most 8 short passages (about 1,000 tokens). 2.0.0b14 gives every
task and the final answer the user's own request, and files in full when they fit in half the task's
budget. The test runs on 2.0.0b14.

## After the pilot (27 December 2026)
The Haiku pilot ([pilot-2026-12-27](pilot-2026-12-27/README.md)) scored solo 10/10 on all four jobs, so the full
run was not started: these jobs can't show a team win. They stay as a regression check. Harder jobs will be
screened with solo runs first; new criteria for them will be written here before any team run is paid for.
The pilot also found an app bug (code lost its indentation between roles), fixed in app 2.0.0b15.

## The harder set and its screening (written before any run of it, 27 December 2026)
Aditya chose "Build and screen, cap $4". Five new jobs, bigger and with more rules and traps, graded by script
out of 10:
- **bank-reconcile:** 210 ledger entries against 217 bank lines. 21 problems of 4 kinds (uncleared entries,
  bank-only lines, duplicate debits, keyed-wrong amounts), with traps that look like problems: split
  payments, different payments of the same amount, and lines without our reference. A solver in
  `make_files.py` checks that the key follows from the files and the stated rules.
- **refund-audit-xl:** 40 invoices (about 200 lines) over six months, 12 SKUs, tiered discounts that follow
  the billable quantity, credit notes already issued (in full, in part, and one goodwill note that changes
  nothing). 23 claimable items.
- **pricing-engine-xl:** the v3 spec plus three-for-two on books, loyalty points, dollar orders, gift wrap and
  express delivery. 53 hidden test orders.
- **launch-schedule-xl:** 28 tasks, 8 people, 7 weeks, two-person tasks, at most 2 tasks a person a week, two
  four-eyes rules and a budget. The best value, 59, was proved by OR-Tools CP-SAT (`solve_cpsat.py`); the
  schedule alone allows 60 and the budget alone 62.
- **memo-check-xl:** 45 paragraphs of a three-year review against 36 months of metrics; 16 are wrong,
  including growth rates, CAGR, LTV, payback and runway.

**Screening:** solo only, Haiku 5.5 and Sonnet 5.6, 3 runs each (30 runs, expected about $1.40, stopped
before it could pass $4). A job goes on to a team test for a model only if solo's mean on that model is
7 of 10 or less. The team test then gets its own criteria here and its own cost approval.
