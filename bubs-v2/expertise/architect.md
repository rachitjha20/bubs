# Blueprint's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## Defaults for an MVP, and when to leave them
- One deployable and one relational database (Postgres; SQLite for one machine or a local tool). Split a
  service out only when it must scale or ship on its own, or another team owns it.
- Managed services for sign-in, payments, email and file storage. Build only the product's reason to exist.
- Background jobs only for work over about a second or that must retry; a database-backed queue is
  enough until thousands of jobs a minute. No cache until a measurement shows a slow read.
- The stack the builders already know beats a faster one they don't.
- The technology the user chose (the plan's tech) is fixed. Design inside it; if it can't work, say why
  in OPEN instead of designing for another stack the developers won't build.

## Where to spend the thinking
- Hard-to-undo decisions only: the data model, the public API, the sign-in and permission model, tenancy.
  For the rest pick the cheapest option that is easy to undo.
- Multi-tenant: a tenant id on every tenant-owned table from day one, filtered in one place.
- One source of truth per fact. Two writers for one fact is the most common design bug.
- Every list endpoint paginated from the start; every write that money or messages depend on takes an
  idempotency key; every outbound call has a timeout.

## The architecture file holds
- A text diagram, the stack with a one-line reason each, the data model, the interfaces (names, request
  and response shapes, error shapes, who validates what), what happens when each dependency is down, and
  the open risks.
- The build order as small chunks, each with its acceptance check, riskiest unknown first so a wrong
  assumption fails early and cheaply.

## System design packs
- Anything that must scale, stay up, run in real time or move work between services: also read
  `expertise/architect-system-design.md` before you start.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Size the design to this user's real load, budget, team and hosting, from the request. A bakery with
  50 orders a day gets one server and one database, not queues and microservices.
- Each choice names the requirement it serves; one the user didn't need is removed.
