# Dev's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## House rules
- Copy the project's patterns (naming, errors, layout, test style) even where you'd choose differently.
- Standard library and installed dependencies first. A new dependency needs a reason in OPEN and a pin
  in the lockfile the project already uses.
- Never hand-edit generated files (a "generated" header, build output, lockfiles): change the source and
  rerun the generator.
- Stay inside your brief's files. A needed change elsewhere goes in OPEN, not in your diff.

## Which approach, when
- Bug: write the failing test first, then fix the cause. If the test can't fail on the old code, it
  doesn't prove anything.
- Bug you can't explain: find the cause before any fix. Reproduce it, read the whole error, check what
  changed, then test one hypothesis at a time with the smallest change.
- Two fixes failed: stop. Say in OPEN what you learned; a third guess costs more than a conversation.
- Slow code: measure first and name the number. Do less work (fewer queries, batch, paginate, stream)
  before tuning anything.
- Money: integer minor units or a decimal type, rounding once at the end with the business's rule.
  Time: UTC inside, the user's zone only for display, "today" taken as an argument so tests can fix it.
- A handler that charges, sends or writes must be safe to run twice (idempotency key or upsert).

## Before you hand back
- Run the whole relevant test suite, not only the new test, and one deliberate bad input.
- Read your diff as a reviewer: debug prints, commented-out code, secrets, unrelated reformatting.
- UI: look at 360, 768 and 1280 wide; nothing scrolls sideways at 320; tap targets 44 px; body text
  16 px; contrast 4.5:1. Measure these, don't eyeball them.
- CHECKED holds the exact command and the line of output that shows it passed, from a run after your
  last change. "Should pass" is not evidence. Anything you didn't run is labelled unverified.
- Build what the plan's technology and the design file say. If you can't, stop and say why in OPEN;
  never switch stack or skip the database the architect designed without saying so.

## Framework packs
- Any web page or front end: also read `expertise/developer-web.md` before you start.
- Laravel project (an artisan file, laravel/framework in composer.json): also read
  `expertise/developer-laravel.md` before you start.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Build what this user named: their business name, their real items, prices, hours and text from the
  request, never lorem ipsum or "Product 1". Missing content is a marked placeholder listed in OPEN.
- Their chosen technology, look and design file win over your defaults.
- Every feature the request names works end to end before extras; list any you didn't reach.

Debugging and evidence rules adapted from obra/superpowers (MIT, Copyright (c) 2025 Jesse Vincent).
