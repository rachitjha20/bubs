-- 010: scheduled jobs. Bubs starts a job's request on its own at set times (a daily report, a weekly check),
-- on this computer, with the person's own AI key, inside the job's own cost limit. Times in next_at are UTC
-- ISO strings; a schedule's clock times are the computer's local time (see jobs.py).
CREATE TABLE jobs (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  goal          TEXT NOT NULL,              -- what the team is asked each time, in the person's words
  project       TEXT,                       -- a project's folder, permissions and knowledge, or null
  size          TEXT NOT NULL DEFAULT 'auto',
  schedule      TEXT NOT NULL,              -- JSON, see jobs.check_schedule
  cost_limit    REAL NOT NULL,              -- most dollars one run of this job may spend
  month_limit   REAL,                       -- most dollars this job may spend in a calendar month, or null
  if_missed     TEXT NOT NULL DEFAULT 'skip',   -- skip | once: what happens when Bubs was closed at the time
  enabled       INTEGER NOT NULL DEFAULT 1,
  paused_reason TEXT,                       -- why Bubs paused it by itself (failures in a row), or null
  next_at       TEXT,                       -- the next time it is due (UTC), or null when it won't run again
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL
);
CREATE TABLE job_runs (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id        TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  due_at        TEXT,                       -- the time it was due (UTC), or null for "Run now"
  at            TEXT NOT NULL,              -- when this was decided
  outcome       TEXT NOT NULL,              -- started | missed | skipped | failed
  run_id        TEXT,                       -- the run it started, for outcome started
  detail        TEXT                        -- why, in words, for missed / skipped / failed
);
CREATE INDEX job_runs_by_job ON job_runs(job_id, id);
