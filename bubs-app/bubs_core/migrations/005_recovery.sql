-- 005: crash recovery. A running run writes a heartbeat; a run whose heartbeat stops is found at the next
-- start and marked interrupted. Retries keep every earlier attempt of a task in task_attempts.
ALTER TABLE runs ADD COLUMN heartbeat_at TEXT;
ALTER TABLE runs ADD COLUMN retries INTEGER NOT NULL DEFAULT 0;
CREATE TABLE task_attempts (
  id          INTEGER PRIMARY KEY,
  run_id      TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  task_id     TEXT NOT NULL,
  round       INTEGER NOT NULL,      -- 0 = the first run, 1 = the first retry, ...
  role        TEXT,
  status      TEXT NOT NULL,
  attempts    INTEGER,
  output      TEXT,
  reason      TEXT,
  verified_by TEXT,
  started_at  TEXT,
  ended_at    TEXT,
  archived_at TEXT NOT NULL
);
CREATE INDEX task_attempts_run ON task_attempts(run_id, task_id);
