-- 004: the Captain's final answer per run, and critic revision history per task.
ALTER TABLE runs ADD COLUMN final_output TEXT;
ALTER TABLE runs ADD COLUMN final_status TEXT;   -- done | failed | skipped; NULL for runs before 004
ALTER TABLE runs ADD COLUMN final_reason TEXT;
-- One row per revision round (at most one per task per run): the critic's feedback, the output before and
-- after, and what the critic's second review said about it.
CREATE TABLE task_revisions (
  id              INTEGER PRIMARY KEY,
  run_id          TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  task_id         TEXT NOT NULL,
  critic_id       TEXT NOT NULL,
  feedback        TEXT,
  original_output TEXT,
  revised_output  TEXT,
  status          TEXT NOT NULL,   -- revised | failed | not-revised
  reason          TEXT,
  review_verdict  TEXT,            -- PASS | FIX | FAIL | NULL (no second review)
  at              TEXT NOT NULL
);
CREATE INDEX task_revisions_run ON task_revisions(run_id);
