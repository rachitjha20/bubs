-- 009: what each request changed in its folder, so a person can see it and undo it (2.0.0b40).
-- A change set is one run (kind 'run', id = the run id) or one undo (kind 'undo', of_set = the set it undid).
-- Each file or folder a set touched has one row: how it was before the set first touched it and how the set
-- left it. File contents are kept once each in change_blobs, by their SHA-256.
CREATE TABLE change_sets (
  id           TEXT PRIMARY KEY,
  kind         TEXT NOT NULL,              -- run | undo
  of_set       TEXT,                       -- for an undo: the set it undid
  workspace    TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  ended_at     TEXT,
  scan_before  TEXT,                       -- JSON {path: [size, mtime_ns]} when the run started, or null
  scan_after   TEXT                        -- the same when it ended
);
CREATE TABLE file_changes (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  set_id       TEXT NOT NULL REFERENCES change_sets(id) ON DELETE CASCADE,
  path         TEXT NOT NULL,              -- relative to the set's workspace, with forward slashes
  kind         TEXT NOT NULL DEFAULT 'file',   -- file | dir
  before_state TEXT NOT NULL,              -- absent | file | dir | big (a file too large to keep a copy of)
  before_sha   TEXT,
  before_mode  INTEGER,
  after_state  TEXT NOT NULL,
  after_sha    TEXT,
  actor        TEXT,
  first_at     TEXT NOT NULL,
  last_at      TEXT NOT NULL,
  undone_by    TEXT,                       -- the undo set that put this path back, while it stands
  UNIQUE(set_id, path)
);
CREATE INDEX file_changes_by_set ON file_changes(set_id);
CREATE TABLE change_blobs (
  sha          TEXT PRIMARY KEY,
  size         INTEGER NOT NULL,
  data         BLOB NOT NULL
);
