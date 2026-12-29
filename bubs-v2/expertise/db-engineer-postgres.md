# Schema's Postgres pack

Read this only when the database is Postgres (including Supabase, Neon, RDS). Load words: postgres,
postgresql, supabase, neon.
Checked in December 2026; trust the project's Postgres version and the official docs over this.

## Connections (the first thing to fall over)
- Every connection costs megabytes of server memory. Put a pooler (PgBouncer, Supavisor or the
  platform's) between the app and the database; serverless code always goes through one.
- Transaction pooling breaks session features (session SET, advisory locks held across statements,
  named prepared statements on older poolers): use session mode or avoid them.
- Set idle_in_transaction_session_timeout (about 30 s) and a statement_timeout per role, so a stuck
  client can't hold locks for hours.

## Keys, types and constraints
- bigint generated always as identity for most keys. UUIDs only when ids are made outside the database
  or must not be guessable; then UUID v7 (time-ordered), not v4, which scatters inserts across the index.
- CHECK constraints for rules a row must obey, foreign keys with an index on the child column.
- JSONB for truly variable attributes only; filter it with a GIN index or an expression index on the key.

## Queries and indexes
- Find slow ones with pg_stat_statements; read plans with EXPLAIN (ANALYZE, BUFFERS) on realistic data.
- B-tree by default; GIN for JSONB, arrays and full-text search; BRIN for huge append-only time tables.
- INCLUDE columns you only select to get index-only scans; partial indexes for hot subsets
  (WHERE status = 'pending').
- Autovacuum on; big tables may need lower scale factors. ANALYZE after a bulk load.
- Partition only very large tables (tens of millions of rows and a time or tenant key that queries use).

## Row-level security (Supabase and multi-tenant apps)
- Enable RLS on every table the client can reach; a table without policies then returns nothing, which
  is the safe failure.
- Wrap per-request functions in a subquery, as in using ((select auth.uid()) = user_id), so they run
  once, not per row, and index the column the policy filters on.
- SECURITY DEFINER helpers bypass RLS: keep them in a schema the API doesn't expose, check the caller
  inside, and revoke EXECUTE from everyone else.
- Test policies as each role (anonymous, owner, another user), not only as the admin.

## Locks
- One consistent lock order across code paths prevents most deadlocks. Advisory locks for "only one
  worker does this" jobs. lock_timeout on every migration.

Adapted from Supabase's Postgres best practices skill (MIT licence, Copyright (c) 2026 Supabase):
condensed and reworded.
