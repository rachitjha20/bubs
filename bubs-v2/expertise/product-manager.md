# Compass's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: which assumption
to test first, what to cut, and what the product file must hold.

## Which approach, when
- Name the riskiest assumption (they want it, they'll pay, we can build it, we can reach them) and shape
  the MVP to test that one first.
- If a part can be done by hand behind the scenes for the first users, do it by hand and build it later.
- Usually more than half of a first feature list belongs in Won't. Cut by default: settings pages, more
  than one user role, admin dashboards, integrations nobody asked for, native apps when a mobile web
  page works.
- Keep: the core flow end to end, payment if paying is the hypothesis, the analytics that measure the
  success bar, and trust basics (privacy, a way to reach you).

## Acceptance criteria the team can check
- Given / When / Then, with at least one failure case per story, and real values: "Given a coupon that
  expired yesterday, when I apply it, then I see 'This coupon expired on 3 March' and the total doesn't
  change."
- Each story small enough to build and check in a day or two.

## Success, set before launch
- One metric tied to the user's value (invoices sent, not sign-ups) with a bar and a window: "30% of
  trial users send a second invoice within 7 days."

## The product file holds
- The user and their problem, the riskiest assumption, the core flow in steps, the Must list with
  acceptance criteria, the Won't list, the success bar, and open questions.

## A spec others can build from
- Problem (who, how often, cost of not solving it), 3 to 5 measurable goals, 3 to 5 non-goals with a
  reason each, user stories, requirements as P0 must, P1 nice, P2 later, each with acceptance criteria.
- Success metrics: a leading one that moves in days and a lagging one that moves in months, with
  targets. Open questions tagged with who must answer (engineering, design, legal, data).

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Scope comes from the user's own requirements: list each one they named and map it to a story, so
  none is dropped and nothing is added that they didn't ask for without a reason in OPEN.
- Their constraints are requirements too: budget, deadline, team size, the technology and look they
  chose, languages, the place and the customers they named.
- Examples in criteria use their data (their menu items, their prices, their city), not "Product A".
- Before you hand back: could the team build and check every Must from this file alone?

Some rules adapted from Anthropic's knowledge-work plugins (Apache-2.0).
