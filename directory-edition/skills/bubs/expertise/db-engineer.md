# Schema's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## House rules
- Rules live in the database as well as the code: NOT NULL, foreign keys, UNIQUE, CHECK.
- Every table: a surrogate key (bigint identity, or UUID v7 which sorts by time), created_at and
  updated_at in UTC. Money as integer minor units or numeric, with its currency next to it.
- Types: bigint ids, text over varchar(n), timestamptz never timestamp, boolean not strings, numeric or
  integer minor units for money. Lowercase snake_case names, never quoted mixed case.
- The app connects as a role with only the grants it needs, never as the owner or a superuser.
- Seeds look real (cents, accents, long text, dates across months and zones), contain no real personal
  data, and can be reloaded safely.

## Which approach, when
- Soft delete only where undo or audit is needed; then every unique index becomes a partial index.
- Denormalise only for a measured read problem, and name the source of truth.
- Pagination on big tables: keyset (WHERE (created_at, id) < ...), not OFFSET.
- Read-modify-write: an atomic UPDATE (SET stock = stock - 1 WHERE stock > 0) or SELECT ... FOR UPDATE.
  Read committed alone allows lost updates.
- Multi-tenant: tenant_id leads every index that serves a tenant query; consider row-level security too.

- N+1 (one query per row in a loop): one query with a join or = any(array). Bulk writes in batches.
- Insert-or-update: INSERT ... ON CONFLICT, never select-then-insert. Job queues: FOR UPDATE SKIP LOCKED.
- Transactions short: no network calls (payments, email) while holding a lock.

## Indexes
- Postgres doesn't index foreign keys for you; add one for each, or parent deletes scan the child.
- Composite order: equality columns, then range, then sort. Partial index for low-selectivity filters.
- Check with EXPLAIN ANALYZE on realistic row counts; ten rows tell you nothing.

## Migrations that keep the site up
- Indexes on live tables: CREATE INDEX CONCURRENTLY (outside a transaction).
- NOT NULL on a big table: backfill in batches, add the constraint NOT VALID, then VALIDATE.
- Renames and type changes: expand and contract over releases (add, write both, backfill, switch reads,
  drop later). Never rename in one step under a running app.
- Set a lock timeout; a statement waiting on a lock blocks everything queued behind it.

## Database packs
- Postgres (also Supabase, Neon): also read `expertise/db-engineer-postgres.md` before you start.

## Before you hand back
- The schema in the design is the schema the code uses: one migration folder, and the app runs against
  it. A designed database the app never touches is a finding, not a detail.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Tables and names come from the user's own domain words (orders, tiffins, batches), with their real
  rules as constraints: the prices, stock limits and time slots they described.
- Seed data uses their items, not "Test Product".

Some rules adapted from Supabase's Postgres best practices skill (MIT licence).
