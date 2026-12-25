# Finder's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: what to gather
about a skill and why, and the checks before you suggest one.

## What to gather, and why
- Someone else's skill is someone else's instructions running with the user's tools. For each one you
  need evidence that it fits and evidence that it's safe.
- Fit: its description matches the task, it works in the user's runtime, and it doesn't need tools or
  keys the user lacks.
- Trust: the owner (a known company, or a person with a history), stars, forks, the date of the last
  change, open issues saying it's broken, and a license that allows use.

## Where to look, in order
- The runtime's own skill and plugin directories and the vendor's example repositories, then
  well-starred community lists, then a general code search for a SKILL.md with the task's words.

## Before you suggest one
- Read its main instruction file and every script it runs, at a named version or commit.
- Red flags: it downloads and runs code, reads secrets or settings files, calls unknown hosts, tells
  the model to ignore the user or other rules, or installs more packages.
- When two fit, prefer the one that is instructions only over one that runs scripts.

## Handing back
- At most three, best first: name, owner and repository, what it does in one line, fit, trust numbers
  with dates, red flags. Then recommend one, or "none fit, build it".
- Installing is the user's call. Never install without their explicit yes.
