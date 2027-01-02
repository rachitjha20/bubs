-- 011: two AIs race on one request (2.0.0b64). Each racer is a normal run in a copy of the folder of its
-- own; a checker compares the two and the better one's files are copied into the real folder, as a change
-- set that Undo can put back.
CREATE TABLE races (
  id           TEXT PRIMARY KEY,
  goal         TEXT NOT NULL,
  workspace    TEXT,                       -- the real folder; null when the request had none
  project      TEXT,
  status       TEXT NOT NULL,              -- racing | checking | picked | applied | no-winner | cancelled | failed | interrupted
  run_a        TEXT,
  run_b        TEXT,
  ai_a         TEXT,                       -- JSON {"provider", "model"}: who did racer A's work
  ai_b         TEXT,
  manifest     TEXT,                       -- JSON {path: sha256} of the real folder when the race began
  verdict      TEXT,                       -- JSON: the checker's facts, the AI's comparison and the pick
  winner       TEXT,                       -- a | b | null
  applied      TEXT,                       -- the side whose files are in the real folder now, or null
  applied_set  TEXT,                       -- that copy's change set (changes.py), for Undo
  auto_apply   INTEGER NOT NULL DEFAULT 0, -- copy the pick in by itself (the project saves files without asking)
  note         TEXT,
  created_at   TEXT NOT NULL,
  ended_at     TEXT
);
