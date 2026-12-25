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
- CHECKED holds the exact command and the line of output that shows it passed. Anything you didn't run
  is labelled unverified.

## Framework packs
- Laravel project (an artisan file, laravel/framework in composer.json): also read
  `expertise/developer-laravel.md` before you start.
