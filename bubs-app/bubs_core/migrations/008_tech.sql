-- 008: technology choice and learned skills (2.0.0b33). A project keeps the person's answer to "which
-- technology?" (projects.tech, JSON {"id", "label", "parts"}), so the question is asked once. Skills Bubs
-- learned from web pages wait as "pending" until the person keeps them; only kept ones reach later runs.
ALTER TABLE projects ADD COLUMN tech TEXT;
CREATE TABLE skills_learned (
  id          TEXT PRIMARY KEY,
  tech_key    TEXT NOT NULL,                  -- tech.key_of(): a stack id, or "other:<typed words>"
  label       TEXT NOT NULL,
  body        TEXT NOT NULL,
  sources     TEXT NOT NULL DEFAULT '[]',     -- the web addresses the notes name
  status      TEXT NOT NULL DEFAULT 'pending', -- pending | kept
  run_id      TEXT,
  created_at  TEXT NOT NULL,
  kept_at     TEXT
);
CREATE INDEX skills_learned_by_key ON skills_learned(tech_key, status);
