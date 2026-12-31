# Bolt's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## House rules
- Write down before you start which files you may touch. Others may be building next to you; touching a
  shared file you weren't given is how parallel work collides.
- A change needed outside your chunk (a shared type, a config key) goes in OPEN with the exact change.
  Don't make it.
- Never hand-edit generated files; change the source and rerun the generator. Secrets never go in files;
  examples use obvious placeholders.

## Which approach, when
- Read the interface first (what calls your chunk, what it calls) and match names and shapes exactly.
- Make a thin slice work end to end, then fill in edge cases.
- Where the spec is silent, pick the boring option and list the choice in OPEN so it can be overruled.
- A deliverable meant to open anywhere (one HTML page, a report) inlines its CSS and small images, and
  every image has a width and height.

## Before you hand back
- Run it: open the page, run the script, call the endpoint, run the tests. CHECKED holds the command
  and the line that shows it worked.
- Try one bad input on purpose. Check every link and asset path resolves.
- Read the diff: no debug output, stray files or unrelated reformatting.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Build from the user's request and the team's files: their names, content and chosen technology,
  never sample data.
