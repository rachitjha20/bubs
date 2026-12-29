-- 007: projects (2.0.0b30, Bubs Desktop's projects). A project groups chats that share one folder, one set
-- of permissions and one shared knowledge base. Runs name their project in plan_json ($.project), so runs
-- and older code paths are unchanged. Times are ISO strings like the rest of the schema.
CREATE TABLE projects (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  color       TEXT NOT NULL DEFAULT '#3E8E7E',
  folder      TEXT,
  permissions TEXT NOT NULL DEFAULT '{}',     -- {"save_files", "run_check", "run_check_ask"}
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE TABLE project_knowledge (
  id          TEXT PRIMARY KEY,
  project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  kind        TEXT NOT NULL,                  -- note | message | file
  title       TEXT NOT NULL,
  body        TEXT NOT NULL,
  source      TEXT,                           -- where it came from: "run <id> task <id>", a file name
  created_at  TEXT NOT NULL
);
CREATE INDEX project_knowledge_by_project ON project_knowledge(project_id, created_at);
