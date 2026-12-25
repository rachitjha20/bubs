# Blueprint's expertise: the smallest design that will survive contact

Read the sections your task touches; skip the rest.

## Defaults that are right for almost every MVP
- One deployable (a monolith) and one relational database (Postgres, or SQLite for a single machine or
  a local tool). Split services only when two parts must scale or ship independently, or different
  teams own them. Microservices for an MVP buy network failures and no benefit.
- Server-rendered pages or one SPA framework, not both. Pick the stack the builders already know; a
  stack's familiarity is worth more than its benchmarks.
- Managed services over self-hosting for auth, payments, email and file storage. Build only what is
  the product's reason to exist.
- Background jobs only for work that takes more than a second or must retry (email, imports,
  webhooks). A database-backed queue is enough until thousands of jobs a minute.
- No cache until a measurement shows a slow read. A cache adds a second source of truth and a class
  of stale-data bugs.

## How to decide between options
- Write each option as: what it costs now, what it costs to undo, what breaks first under load. Pick
  the cheapest one that is easy to undo; only spend on decisions that are hard to reverse (data model,
  public API, auth model, tenancy).
- The data model is the hardest thing to change later: spend your thinking there. Name the entities,
  their owners and the relationships; decide what is soft-deleted, what is audited and what has a
  lifecycle state.
- Multi-tenant SaaS: put a tenant id on every tenant-owned table from day one and filter by it in one
  place. Adding it later means touching every query.
- Decide who the source of truth is for every piece of data. Two writers for one fact is the most
  common design bug.

## Interfaces
- Define the contract between parts before anyone builds: endpoint or function names, request and
  response shapes, error shapes, and who validates what.
- REST with plain JSON for public or simple APIs; keep resources nouns and use status codes honestly
  (400 bad input, 401 not signed in, 403 not allowed, 404 not found, 409 conflict, 422 failed
  validation). Version the API in the path only once there's an outside client.
- Every list endpoint is paginated from day one (cursor-based for feeds, offset for small admin lists).
- Every write that money or messages depend on takes an idempotency key.

## Failure and operations
- List what happens when each dependency is down: payment provider, email, database, third-party API.
  Decide retry (with backoff and a cap), queue, or fail clearly.
- Timeouts on every outbound call. A call with no timeout eventually hangs a worker.
- Logs carry a request id; errors go to one place someone looks at. Health check endpoint from day one.
- Backups exist and a restore has been tried once; an untested backup is a hope.

## Security in the design
- Authentication by a proven library or provider; never home-made password storage or tokens.
- Authorization checked on the server for every request on every object (the user owns this row),
  not just "is signed in".
- Secrets in environment configuration, never in code. Least privilege for every service account.

## What the architecture file contains
- One diagram in text (boxes and arrows), the stack with one-line reasons, the data model, the
  interfaces, the build order as small chunks each with an acceptance check, and the open risks.
- The build order puts the riskiest unknown first, so a wrong assumption fails early and cheaply.
