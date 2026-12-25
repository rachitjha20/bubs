---
name: bubs-discovery
description: "Start a new website, app, brand or redesign the right way: an interview with recommended answers, live dated research, and a brief the user approves before anything is built. Use whenever someone wants a new site or app, a redesign, or says \"build me a website for my business\", even if they don't ask for research or questions."
---

# Discovery first


Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run as separate agents; a single-role run, or one where you play every role yourself, needs no bookkeeping.

Roles: 🧭 discovery-researcher (interview + brief) and 🔎 researcher × 1–3 (live research), then the
Captain. Use the `web-studio` team (`SQ team use web-studio`) for a full site. The smaller `website` team has no
discovery roles: add them for this step (a preset is a default, not a cage).

1. **Size it.** A small change to an existing site gets no discovery: go straight to the Captain. A new
   site, a redesign or a new product gets the full flow.
2. **Interview.** Brief 🧭 discovery-researcher. It finds the facts itself first, then asks the user
   only for decisions, in numbered rounds, each question with a recommended answer that "yes"
   accepts. Wait for the answers; don't invent them. If the user can't answer one ("no idea", "you pick"),
   take the recommended answer and mark it `[ASSUMED]` in the brief, so they see it at approval. One or two rounds is usual. Record each taste reaction verbatim:
   `SQ memory add "<their words>" --kind taste` (add `--everywhere` only if they want it remembered
   for future projects).
3. **Research in parallel.** Choose 1–3 independent questions and spawn one 🔎 researcher each, **in the
   same turn**: trends, local competitors, sector conversion. One is enough for a narrow question; never
   more than 3, because extra researchers mostly find the same sources. Each returns ≤8 findings, each
   with a URL and the date checked.
4. **Brief.** 🧭 writes the brief (`brief.md` in the project folder unless the user names another) from `../bubs/references/discovery-brief.md`, tying every trend to the
   user or rejecting it. Record the project-wide acceptance criteria as standing criteria
   (`SQ memory add "…" --kind acceptance`).
   Before showing it to the user, run `SQ brief-check <brief path>`: it fails without at least 2
   screenshots of reference sites and 3 dated sources. If screenshots can't be taken here (no browser), list
   each reference's URL and what to look at, say so in the brief, and tell the user the check was waived.
5. **Approval gate.** Register the brief as a task that only the user can sign off:
   `SQ task add "Discovery brief" --id B0 --agent discovery-researcher --require user`, then
   `SQ task done B0` only once brief-check passes. Show the user the brief. **Only after the user says it's approved, in their own
   words**, record it: `SQ task verify B0 --gate user --by human --pass --evidence "<brief path>"`. If they
   want changes, record `--fail --reason "<their words>"`; that opens the revision as B0.c1.
6. **Hand over.** Every build task now depends on the approved brief:
   `SQ task run "<task>" --agent <role> --deps B0 --deps-verified [--ui]`. They can't start until B0 is
   verified. The Captain sizes each role within the team's ranges (`SQ team show`): start at the low end
   and add agents only for genuinely independent pieces of work.
7. **Gates before done:** function (two testers cross-check each other's areas), taste (design-critic
   against the brief and its references), security for anything with accounts, forms or payments
   (`--require security`), and the user's final approval (`--require user`), with screenshots.

Never skip the interview or the approval to save time. Building the wrong thing well is the costliest
mistake there is.
