---
name: bubs-website-audit
description: "Audit and polish an existing website or web app: QA and design review in parallel, a ruling on every finding, fixes, and re-checks that measure instead of guessing. Use when someone says audit my site, review my website, polish this page, why does it look off, check it on mobile, or run QA and a design review, even for a site Bubs didn't build."
---

# Website audit loop

Read the `bubs` skill's SKILL.md first (in the `bubs` folder next to this skill's folder). It holds the
protocol this skill runs on: triage, tight briefs, token rules, and how to work when you can't spawn
agents. Role cards are in that folder's `roles/`. Keep brief notes on task state when 2 or more roles
run; a single-role run needs none.

Roles: 🧪 qa-tester and 🪞 design-critic in parallel, 💻 developer for fixes, from the `website` team.
For a single small page, one reviewer can take both gates (QA with a taste pass at the end): one agent
run instead of two.

1. **Set the scene once.** The page address, the viewports (375 and 1440 px at least), and the brief
   or taste notes if there are any. Write down the project-wide checks as standing criteria. Any check
   that must be done *the same way every time* (zoom, a form flow) gets written down once, as exact
   steps, and every later check repeats those steps. Then measure the page once with a browser tool:
   sideways overflow, contrast, tap targets, labels, console errors and screenshots, at 375 px with
   touch and at 1440 px. Every reviewer's brief carries the result, so nobody spends turns rebuilding
   it. With no browser tool, the reviewers measure by hand and say so.
2. **Review in parallel, one browser each.** Spawn the QA review and the design review in the same
   turn. Each reviewer gives its verdict on its own task. Two agents must never drive the same browser
   session.
3. **Rule on every finding before anyone fixes anything.** For each one: is it real? Check it against
   the QA role's known exceptions. A false alarm gets a ruling with its reason, and every later
   reviewer brief carries the rulings so it isn't reported again.
4. **Fix the real ones.** Brief 💻 developer with the reviewers' reports for the findings it fixes.
   A one-line, low-risk change (a padding value, a colour) can skip the design check if the developer
   names the measurement that proves it. Visual changes need both checks again. A fix that builds on
   another fix waits until that one is re-checked, not just finished. The developer repeats the saved
   checks before handing back.
5. **Re-check, cheapest first.** Every agent run costs tens of thousands of tokens before it does
   anything, so don't spawn one for what a measurement settles. Measure the page again yourself: a
   fix whose criteria are all mechanical (overflow, contrast, tap size, labels, a saved check) is
   closed by you, independently of its builder, with the measurement as evidence. Spawn reviewers
   only for what needs eyes or hands (flows, forms, taste). A failure opens one correction for the same
   agent. A problem that belongs to another task (an older page, a later fix) isn't this task's
   failure: pass this task and note the problem for the other one.
6. **Report.** What was fixed, what was ruled not a bug and why, before and after screenshots, and the
   rough cost in agent runs.

Stop after 2 fix rounds on the same finding and ask the user. Repeating a loop costs more than a
conversation.
