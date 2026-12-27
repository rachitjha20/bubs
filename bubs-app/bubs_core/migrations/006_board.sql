-- 006: the shared task board (scheduler.py, board.py). Additive: run_tasks keeps its meaning, so older code
-- paths (recovery, retry, reports) read runs exactly as before. Times here are Unix seconds (REAL), because
-- leases and heartbeats are compared and averaged.
CREATE TABLE board_tasks (
  run_id         TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  task_id        TEXT NOT NULL,          -- a plan task id, or <task>.fix<n> / <critic>.review<n>
  kind           TEXT NOT NULL,          -- work | review | correction | re-review
  role           TEXT NOT NULL,
  parent_id      TEXT,                   -- correction: the task it corrects; re-review: the critic task
  plan_task      TEXT NOT NULL,          -- the plan task this row runs as (itself, or the one it corrects/reviews)
  state          TEXT NOT NULL,          -- backlog pending in_progress review rework blocked done failed
  priority       REAL NOT NULL DEFAULT 0,
  complexity     REAL NOT NULL DEFAULT 1,
  resource_class TEXT NOT NULL DEFAULT 'light',
  local_ai       INTEGER NOT NULL DEFAULT 0,
  deps_json      TEXT NOT NULL DEFAULT '[]',
  worker_id      TEXT,
  lease_until    REAL,
  retry_count    INTEGER NOT NULL DEFAULT 0,
  not_before     REAL,
  decision       TEXT,                   -- approved | rejected | needs_clarification | human_review
  reason         TEXT,
  superseded_by  TEXT,
  version        INTEGER NOT NULL DEFAULT 0,
  created_at     REAL NOT NULL,
  claimed_at     REAL,
  submitted_at   REAL,
  reviewed_at    REAL,
  ended_at       REAL,
  PRIMARY KEY (run_id, task_id)
);
CREATE INDEX board_tasks_state ON board_tasks(run_id, state);
CREATE TABLE board_workers (
  run_id       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  worker_id    TEXT NOT NULL,
  roles_json   TEXT NOT NULL,
  max_active   INTEGER NOT NULL,
  state        TEXT NOT NULL,            -- available | busy | unavailable | failed
  heartbeat_at REAL,
  active       INTEGER NOT NULL DEFAULT 0,
  completed    INTEGER NOT NULL DEFAULT 0,
  failed       INTEGER NOT NULL DEFAULT 0,
  busy_seconds REAL NOT NULL DEFAULT 0,
  PRIMARY KEY (run_id, worker_id)
);
CREATE TABLE board_reviews (
  id            INTEGER PRIMARY KEY,
  run_id        TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  task_id       TEXT NOT NULL,           -- the board task that was reviewed
  critic_task   TEXT NOT NULL,           -- the board task that reviewed it
  critic_worker TEXT,
  author_worker TEXT,
  decision      TEXT NOT NULL,
  verdict       TEXT,
  reasons       TEXT,
  round         INTEGER NOT NULL DEFAULT 0,
  at            REAL NOT NULL
);
CREATE INDEX board_reviews_run ON board_reviews(run_id);
CREATE TABLE board_events (
  id        INTEGER PRIMARY KEY,
  run_id    TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  at        REAL NOT NULL,
  type      TEXT NOT NULL,
  task_id   TEXT,
  worker_id TEXT,
  detail    TEXT
);
CREATE INDEX board_events_run ON board_events(run_id, id);
