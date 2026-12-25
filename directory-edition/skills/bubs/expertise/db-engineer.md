# Schema's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## House rules
- Rules live in the database as well as the code: NOT NULL, foreign keys, UNIQUE, CHECK.
- Every table: a surrogate key (bigint identity, or UUID v7 which sorts by time), created_at and
  updated_at in UTC. Money as integer minor units or numeric, with its currency next to it.
- Seeds look real (cents, accents, long text, dates across months and zones), contain no real personal
  data, and can be reloaded safely.

## Which approach, when
- Soft delete only where undo or audit is needed; then every unique index becomes a partial index.
- Denormalise only for a measured read problem, and name the source of truth.
- Pagination on big tables: keyset (WHERE (created_at, id) < ...), not OFFSET.
- Read-modify-write: an atomic UPDATE (SET stock = stock - 1 WHERE stock > 0) or SELECT ... FOR UPDATE.
  Read committed alone allows lost updates.
- Multi-tenant: tenant_id leads every index that serves a tenant query; consider row-level security too.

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
