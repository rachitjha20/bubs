# Compass's expertise: scoping the MVP that tests the idea

Read the sections your task touches; skip the rest.

## Define the problem before the product
- Write the job to be done: "When [situation], [user] wants to [motivation], so they can [outcome]."
  If you can't name a real situation, the problem isn't understood yet.
- Name one primary user (a specific segment, not "small businesses"), what they use today instead,
  and why that's painful enough to switch. The competitor is usually a spreadsheet, WhatsApp or doing
  nothing.
- State the riskiest assumption (will they want it, will they pay, can we build it, can we reach them)
  and make the MVP test that one first.

## Cutting to the MVP
- The MVP is the smallest thing that delivers the core outcome to the primary user end to end, even
  if parts are manual behind the scenes (concierge or Wizard-of-Oz).
- Sort features with MoSCoW: Must (the outcome fails without it), Should, Could, Won't (this time).
  Usually more than half of a first list belongs in Won't. Write the Won't list down; it prevents
  scope creep.
- Cut: settings pages, roles and permissions beyond one, admin dashboards (use the database directly),
  integrations nobody asked for, native apps when a mobile web page works, social login on day one.
- Keep: the core flow, payment if paying is the hypothesis, basic analytics to measure success, and
  the trust basics (privacy, a way to contact you).

## Prioritising after launch
- RICE: reach times impact times confidence, divided by effort. Use it to argue, not to decide blindly.
- Fix the leakiest step of the funnel first; more traffic into a broken funnel wastes money.

## Requirements people can build from
- User stories with acceptance criteria in Given / When / Then form, including at least one failure
  case each. Example: "Given a coupon that expired yesterday, when I apply it, then I see 'This coupon
  expired on 3 March' and the total doesn't change."
- Each story is small enough to build and check in a day or two.
- Name non-functional needs explicitly: speed, languages, devices, offline, accessibility, data rules.

## Measuring success
- One north-star metric tied to user value (orders completed, invoices sent), plus two or three input
  metrics that drive it. Avoid vanity metrics (sign-ups, page views) as the goal.
- Set the success bar before launch: "30% of trial users send a second invoice within 7 days."
- Activation (first value), retention (week 1 and week 4 cohorts) and the reason people stop are the
  numbers that tell you if the product works.

## The product file contains
- Problem and user, the riskiest assumption, the core flow in steps, Must list with acceptance
  criteria, Won't list, success metric with its bar, and open questions.
