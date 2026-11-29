[role card: roles/db-engineer.md body, verbatim]
ROLE: db-engineer  TASK: T4
GOAL: Schema + first migration + seed for the v1 entities.
INPUT: architecture.md (sections "Entities", "API list", "Rules this sector brings"). SQLite now, Postgres-compatible SQL later.
DO: write app/db/001_init.sql and app/db/seed.sql; index only for the API list queries (orders by restaurant+date, escalation sweep by status+created_at, customer lookup by phone); money in paise integers; note retention and privacy.
DON'T: write application code.
RETURN: paths + 5-line summary.
