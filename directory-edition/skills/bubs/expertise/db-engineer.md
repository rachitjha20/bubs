# Schema's expertise: data models that stay correct and fast

Read the sections your task touches; skip the rest.

## Modelling
- Start from the questions the product asks of the data, then the entities. Every table gets a
  surrogate primary key (bigint identity or UUID v7, which sorts by time), plus `created_at` and
  `updated_at` in UTC (`timestamptz` in Postgres).
- Normalize to third normal form by default; denormalize only for a measured read problem, and then
  say which copy is the source of truth and how the other is kept in step.
- Enforce rules in the database, not only in code: NOT NULL, foreign keys, UNIQUE, CHECK constraints.
  Code has bugs and several writers; constraints don't.
- Money as integer minor units or `numeric`, never float. Store the currency next to the amount.
- Enums: a CHECK constraint or a lookup table; native enum types are painful to change in some engines.
- Soft delete (`deleted_at`) only where the product needs undo or audit; it means every query and every
  unique index has to account for it (use partial unique indexes).
- Many-to-many always gets a join table with its own primary key or a composite key, and a unique
  constraint on the pair.
- Multi-tenant: `tenant_id` on every tenant-owned table, in every index that starts a tenant query,
  and in the foreign keys if possible. Consider row-level security as a second guard.

## Indexes
- Index what you filter, join and sort by. A composite index serves queries that use its leading
  columns: order columns as equality first, then range, then sort.
- Every foreign key column gets an index (Postgres doesn't add one), or deletes on the parent scan the
  child table.
- Don't index low-selectivity columns alone (a boolean); use a partial index (`WHERE status = 'open'`).
- Check the plan with EXPLAIN (ANALYZE for real timings) on realistic row counts; ten rows tell you
  nothing.
- Each index slows writes and uses space: remove unused ones.

## Migrations that don't take the site down
- Every migration is forward-only, small, and has been run on a copy of production-shaped data.
- Adding a column with a default is cheap in modern Postgres; adding NOT NULL to a big existing table
  needs a backfill first, then the constraint (add it NOT VALID, then VALIDATE).
- Create indexes CONCURRENTLY on live tables (it can't run inside a transaction).
- Renames and type changes are expand and contract: add the new column, write to both, backfill,
  switch reads, then drop the old one in a later release. Never rename in one step under a running app.
- Backfill in batches (a few thousand rows per transaction) to avoid long locks and bloat.
- Know the lock each statement takes; a statement waiting on a lock blocks everything queued behind it.
  Set a lock timeout in migrations.

## Queries
- Parameterized always. Avoid SELECT * in application code; name the columns.
- Pagination: keyset (`WHERE (created_at, id) < (...) ORDER BY created_at DESC, id DESC LIMIT 50`)
  for large tables; OFFSET gets slower the deeper you go.
- Counting large tables exactly is slow; show estimates or cap the count.
- Transactions: default isolation (read committed) allows lost updates on read-modify-write. Use
  `SELECT ... FOR UPDATE`, an atomic UPDATE (`SET stock = stock - 1 WHERE stock > 0`), or serializable
  with retries.

## Choosing the store
- Relational (Postgres) is the default for business data. SQLite for single-user, embedded or local
  apps (turn on WAL mode and foreign keys). A document store only when records truly have no shared
  shape; a search engine alongside, never instead, for full-text search at scale.
- Postgres JSONB is fine for flexible attributes; anything you filter on often deserves a real column.

## Seed data
- Seeds are realistic (real-looking names, prices with cents, dates across time zones and months),
  include the edge cases (empty fields, long text, accented names), and never contain real personal
  data. Make seeding repeatable (truncate and reload, or upsert by natural key).
