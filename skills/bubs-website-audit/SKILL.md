---
name: bubs-website-audit
description: "Audit and polish an existing website or web app: QA and design review in parallel, a ruling on every finding, fixes, and re-checks that measure instead of guessing. Use when someone says audit my site, review my website, polish this page, why does it look off, check it on mobile, or run QA and a design review, even for a site Bubs didn't build."
---

# Website audit loop


Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run as separate agents; a single-role run, or one where you play every role yourself, needs no bookkeeping.

Roles: 🧪 qa-tester and 🪞 design-critic in parallel, 💻 developer for fixes. Use `SQ team use website`.
For a single small page, one reviewer can take both gates (`--agent qa-tester` with a taste pass at
the end): one agent run instead of two.

1. **Set the scene once.** The URL, the viewports (375 and 1440 px at least), and the brief or taste
   notes if there are any. Record project-wide checks as standing criteria
   (`SQ memory add "…" --kind acceptance`). Any check that must be done *the same way every time*
   (zoom, a form flow) becomes a saved check: `SQ check add zoom200 --cmd "<command>"`.
   Then measure the page once: `SQ probe <url>` (add `--serve "npm run dev"` to start the dev server
   for it and stop it after) (overflow, contrast from real pixels, tap targets,
   labels, console errors and screenshots, at 375 px with touch and 1440 px). Every reviewer's briefing
   carries the result, so nobody spends turns rebuilding it. Needs Node and Playwright; without them,
   skip it and the reviewers measure by hand.
2. **Review in parallel, one browser each.** `SQ task run "QA review" --agent qa-tester --review` and
   `SQ task run "Design review" --agent design-critic --review`, in the same turn. `--review` lets each
   reviewer record its verdict on its own task (`SQ task close T1 --by qa-tester --fail …`). Each is
   leased its own browser automatically, and the briefing names the profile folder to use. Two agents
   must never drive the same browser; finishing a task frees its agent and its browser.
3. **Rule on every finding before anyone fixes anything.** For each one: is it real? Check it against the
   QA role's known exceptions. False alarms get a ruling, so they're never reported again:
   `SQ finding rule "<finding>" --disposition not-a-bug --reason "<rule or measurement>"`.
4. **Fix the real ones.** `SQ task run "Fix: <finding>" --agent developer --from T1,T2 [--minor|--ui]`.
   `--from` puts the reviewers' reports into the developer's briefing, so you don't paste them. Use
   `--minor` only for a one-line, low-risk change (a padding value, a colour): it skips the design
   check and needs a self-check that names the measurement. Use `--ui` for visual changes, and
   `--deps F2 --deps-verified` when a fix must build on another fix that has been re-checked, not just
   finished. The developer runs `SQ check run --all` before handing back.
5. **Re-check, cheapest first.** Every agent run costs tens of thousands of tokens before it does
   anything, so don't spawn one for what a measurement settles. Run `SQ probe <url>` and
   `SQ check run --all` yourself: a fix whose criteria are all mechanical (overflow, contrast, tap size,
   labels, a saved check) is closed by you, independently of its builder:
   `SQ task close F2 --by manager --pass --evidence "probe: no overflow, AA ok; check overflow ✓"`.
   Spawn reviewers only for what needs eyes or hands (flows, forms, taste):
   `SQ task run "Re-check F3" --agent qa-tester --review --from F2,F3` (and the same
   for the design critic). The briefing lists the verdict to record on each fix, with the right gate,
   e.g. `SQ task close F3 --gate function --by qa-tester --pass --evidence "<measurement>"`, and the
   re-check finishes itself when all are in. A failure
   opens a correction automatically (`SQ task run --id T3.c1 …` starts it). A problem that belongs to
   another task (an older page, a later fix) isn't this task's failure: pass it and file it with
   `--finding "<what>" --finding-for T5`.
6. **Report.** What was fixed, what was ruled not a bug and why, before and after screenshots, and the
   real cost (`SQ cost`).

Stop after 2 fix rounds on the same finding and ask the user. Repeating a loop costs more than a
conversation.
