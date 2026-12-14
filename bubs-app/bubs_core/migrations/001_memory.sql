-- 001: adaptive memory. Six categories; only 'active' rows are ever retrieved into a prompt.
CREATE TABLE memories (
  id           INTEGER PRIMARY KEY,
  category     TEXT NOT NULL CHECK (category IN ('preference','project','decision','procedure','fact','summary')),
  content      TEXT NOT NULL,
  scope        TEXT NOT NULL DEFAULT 'global',
  status       TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('candidate','active','superseded','expired')),
  importance   REAL NOT NULL DEFAULT 0.5 CHECK (importance BETWEEN 0 AND 1),
  confidence   REAL NOT NULL DEFAULT 0.5 CHECK (confidence BETWEEN 0 AND 1),
  pinned       INTEGER NOT NULL DEFAULT 0,
  seen_count   INTEGER NOT NULL DEFAULT 1,
  use_count    INTEGER NOT NULL DEFAULT 0,
  source       TEXT NOT NULL,            -- user | extraction | import | run:<id>
  source_ref   TEXT,                     -- message id, file, run task...
  content_hash TEXT NOT NULL,
  supersedes   INTEGER REFERENCES memories(id),
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  last_used_at TEXT,
  expires_at   TEXT
);
CREATE INDEX memories_scope_status ON memories(scope, status);
CREATE INDEX memories_hash ON memories(content_hash);

CREATE VIRTUAL TABLE memories_fts USING fts5(content, category, content='memories', content_rowid='id',
                                             tokenize='porter unicode61');
CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
  INSERT INTO memories_fts(rowid, content, category) VALUES (new.id, new.content, new.category);
END;
CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, content, category) VALUES ('delete', old.id, old.content, old.category);
END;
CREATE TRIGGER memories_au AFTER UPDATE OF content, category ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, content, category) VALUES ('delete', old.id, old.content, old.category);
  INSERT INTO memories_fts(rowid, content, category) VALUES (new.id, new.content, new.category);
END;

-- Every lifecycle change, for provenance. Content is not copied here (deleting a memory deletes its text).
CREATE TABLE memory_events (
  id        INTEGER PRIMARY KEY,
  memory_id INTEGER NOT NULL,
  action    TEXT NOT NULL,
  detail    TEXT,
  at        TEXT NOT NULL
);

CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO settings VALUES ('memory_enabled', 'true'), ('auto_extract', 'false'), ('allow_sensitive', 'false'),
  ('retention_days.summary', '90'), ('retention_days.procedure', '0'), ('retention_days.fact', '0'),
  ('retention_days.preference', '0'), ('retention_days.project', '0'), ('retention_days.decision', '0');
