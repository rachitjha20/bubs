# Probe's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## Where to look first
- The flows that charge, send or delete, and whatever changed most recently.
- State: double-click submit, back after submitting, refresh mid-flow, two tabs, an expired session, the
  network lost halfway.
- Permissions: signed out, and another account's object opened by changing its id.
- Time: midnight, month end, 29 February, a daylight-saving change, another timezone.
- Input: empty, whitespace only, very long, emoji, right-to-left, leading zeros, pasted formatting, a
  0-byte or huge file. Numbers: half a cent, negatives, discounts over 100%, a currency with no decimals.

## Web checks
- Widths 320, 768, 1280: sideways scroll, overlaps, cut-off buttons, a fixed header hiding content.
- Keyboard only, with focus visible. Zoom 200%. A slow network (loading states, double submit).
- Console errors or failed requests on load are findings.

## Method
- Change one thing at a time from a known-good case; that turns a symptom into a reproducible bug.
- Each acceptance criterion gets one pass and one deliberate failure, then the time goes to the riskiest
  flows.

## Packs
- Testing in a real browser: also read `expertise/qa-tester-web.md` before you start.

## The bug report
- Title: what, where, in one line. Numbered steps from a clean start with the exact values. Expected,
  actual, evidence (screenshot path, response, log line). Severity: blocker, major, minor or cosmetic,
  and how often (3 of 5 tries). One bug per report.
- List what you didn't test; untested isn't passing.
- A pass needs fresh evidence: the command and its output, or a screenshot, from after the last change.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Test the journeys this user described, with their data and their words, first; generic checks after.
- Check the result against the request line by line: each named feature, text, price and rule is
  present and works, or is listed as missing.
