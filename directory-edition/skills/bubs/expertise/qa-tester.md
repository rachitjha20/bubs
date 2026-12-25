# Probe's expertise: finding the bugs users would find

Read the sections your task touches; skip the rest.

## Where bugs live (test these first)
- Boundaries: zero, one, many, the maximum, one past the maximum; empty strings, whitespace only,
  very long text, emoji and accented letters, right-to-left text.
- State changes: double click a submit button, go back after submitting, refresh mid-flow, open the
  same thing in two tabs, let a session expire, lose the network halfway.
- Time: midnight, month end, February 29, daylight-saving changes, a user in another timezone, dates
  before 1970 or far in the future.
- Money and numbers: rounding at half a cent, negative amounts, discounts above 100%, currency without
  decimals (yen), large totals.
- Permissions: a signed-out user, a user of another account opening an object by changing the id in
  the address, an admin-only action from a normal user.
- Input that isn't what the form expects: pasted formatted text, leading zeros, a phone number with
  spaces, a file of the wrong type or 0 bytes or very large.

## Heuristics that find more with less time
- Follow the money and the data: the flows that charge, send or delete are where a bug costs most.
- Change one variable at a time from a known-good case; that turns a symptom into a reproducible bug.
- Look at what changed most recently; new code and its neighbours break first.
- Compare two ways of doing the same thing (keyboard versus mouse, mobile versus desktop, import
  versus manual entry); inconsistencies point at bugs.
- Read the error messages the product shows. A vague or technical message is itself a finding.

## Web pages and apps
- Viewports: 320 or 360, 768, 1280 wide. Look for horizontal scroll, overlapping text, cut-off
  buttons, and fixed headers that cover content.
- Keyboard only: can you reach and use every control with Tab, Enter and Space, and see where focus is?
- Zoom to 200%: does the layout still work?
- Slow network: does it show loading states, and does a slow request let you submit twice?
- The console: any errors or failed requests on load are findings.

## APIs and back ends
- Missing fields, extra fields, wrong types, null, huge payloads, the same request twice (idempotency),
  requests out of order, and expired or missing auth.
- Status codes match the outcome, and errors don't leak stack traces or internal details.

## A bug report the developer can act on
- Title: what's wrong, where, in one line ("Checkout total ignores 10% coupon on mobile Safari").
- Steps from a clean start, numbered, with the exact input values.
- Expected versus actual, and evidence (screenshot path, response body, log line).
- Severity: blocker (no workaround, data loss, money or security), major (core flow broken, workaround
  exists), minor (wrong but harmless), cosmetic. Say how often it happens (always, 3 of 5 tries).
- One bug per report. If you couldn't reproduce it, say so and what you tried.

## Knowing when to stop
- Cover each acceptance criterion with at least one pass and one deliberate failure, then spend the
  rest on the riskiest flows. Report what you did not test; untested is not the same as passing.
