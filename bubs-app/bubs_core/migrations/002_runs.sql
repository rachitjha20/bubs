-- 002: runs, tasks, provider usage, tool audit.
CREATE TABLE runs (
  id         TEXT PRIMARY KEY,
  goal       TEXT NOT NULL,
  provider   TEXT,
  model      TEXT,
  status     TEXT NOT NULL,
  started_at TEXT NOT NULL,
  ended_at   TEXT,
  plan_json  TEXT NOT NULL
);
CREATE TABLE run_tasks (
  run_id    TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  task_id   TEXT NOT NULL,
  role      TEXT NOT NULL,
  status    TEXT NOT NULL,
  attempts  INTEGER NOT NULL DEFAULT 0,
  output    TEXT,
  reason    TEXT,
  verified_by TEXT,
  started_at TEXT,
  ended_at  TEXT,
  PRIMARY KEY (run_id, task_id)
);
-- One row per provider call. kind = actual (from the provider's response) | estimated | unknown.
CREATE TABLE usage (
  id            INTEGER PRIMARY KEY,
  run_id        TEXT,
  task_id       TEXT,
  provider      TEXT NOT NULL,
  model         TEXT,
  kind          TEXT NOT NULL CHECK (kind IN ('actual','estimated','unknown')),
  input_tokens  INTEGER,
  output_tokens INTEGER,
  cache_read_tokens  INTEGER,
  cache_write_tokens INTEGER,
  latency_ms    INTEGER,
  at            TEXT NOT NULL
);
CREATE TABLE audit (
  id      INTEGER PRIMARY KEY,
  at      TEXT NOT NULL,
  actor   TEXT NOT NULL,
  action  TEXT NOT NULL,
  target  TEXT,
  decision TEXT,
  detail  TEXT
);
CREATE TABLE trace (
  id     INTEGER PRIMARY KEY,
  run_id TEXT NOT NULL,
  at     TEXT NOT NULL,
  event  TEXT NOT NULL,
  detail TEXT
);
