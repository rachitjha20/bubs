//! Every Bubs plugin project on this computer, read straight from disk.
//!
//! The plugin (1.5.7 and later) notes each folder where a real Bubs job ran in `~/.bubs/projects.json`.
//! Each entry points at that project's `.bubs` folder, whose `state.json` the plugin replaces atomically
//! on every change. Bubs Desktop reads those files itself, so it needs no `bubs.py serve`, no port and
//! no setup per project, and two or three projects can run at once without getting in each other's way.
//!
//! Nothing here writes, runs or sends anything. Every file read is capped in size, only `state.json` and
//! `roster.json` inside a folder named `.bubs` (or V1's `.squad`) are read, and a list entry that points
//! anywhere else is skipped. Text from those files is data for the page, which shows it as text.

use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub const REGISTRY_MAX_BYTES: u64 = 1 << 20;
pub const STATE_MAX_BYTES: u64 = 16 << 20;
pub const ROSTER_MAX_BYTES: u64 = 256 << 10;
pub const MAX_PROJECTS: usize = 64;
/// An agent shown as busy whose state hasn't changed for this long is treated as stale, not running:
/// a session that was closed mid-job leaves its last state behind.
pub const STALE_MS: u64 = 30 * 60 * 1000;
/// Same default as the plugin's DEFAULT_BUDGET.
const DEFAULT_BUDGET: f64 = 400_000.0;

#[derive(Clone, Debug, PartialEq)]
pub struct Entry {
    pub id: String,
    pub name: String,
    pub root: PathBuf,
    pub state_dir: PathBuf,
}

pub fn home() -> PathBuf {
    PathBuf::from(std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE")).unwrap_or_default())
}

/// `~/.bubs/projects.json`, next to the plugin's config.json.
pub fn registry_path() -> PathBuf {
    home().join(".bubs").join("projects.json")
}

pub fn now_ms() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
}

fn read_capped(p: &Path, max: u64) -> Option<(Vec<u8>, u64)> {
    let meta = std::fs::metadata(p).ok()?;
    if !meta.is_file() || meta.len() > max {
        return None;
    }
    let mtime = meta.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_millis() as u64).unwrap_or(0);
    let bytes = std::fs::read(p).ok()?;
    if bytes.len() as u64 > max {
        return None;
    }
    Some((bytes, mtime))
}

fn valid_id(id: &str) -> bool {
    !id.is_empty() && id.len() <= 32 && id.chars().all(|c| c.is_ascii_hexdigit())
}

/// A project id the page may pick: a plugin project's id, "app" or "serve". Empty = automatic.
pub fn valid_choice(id: &str) -> bool {
    id.is_empty() || id == "app" || id == "serve" || valid_id(id)
}

/// One registry entry, or None if it doesn't point at a project's `.bubs` folder.
pub fn entry_from(v: &Value) -> Option<Entry> {
    let id = v.get("id")?.as_str()?.to_ascii_lowercase();
    let state_dir = PathBuf::from(v.get("state_dir")?.as_str()?);
    if !valid_id(&id) || !state_dir.is_absolute() {
        return None;
    }
    if state_dir.components().any(|c| matches!(c, std::path::Component::ParentDir)) {
        return None;
    }
    let leaf = state_dir.file_name()?.to_str()?;
    if leaf != ".bubs" && leaf != ".squad" {
        return None;
    }
    let root = state_dir.parent()?.to_path_buf();
    if root == home() {
        return None; // ~/.bubs holds global settings; it is never a project
    }
    let name = root.file_name().and_then(|n| n.to_str()).unwrap_or("project");
    Some(Entry { id, name: clip(name, 80), root, state_dir })
}

/// The registry's projects, most recently seen first, without duplicates. Missing or broken file = none.
pub fn read_registry(path: &Path) -> Vec<Entry> {
    let Some((bytes, _)) = read_capped(path, REGISTRY_MAX_BYTES) else { return Vec::new() };
    let Ok(v) = serde_json::from_slice::<Value>(&bytes) else { return Vec::new() };
    let mut items: Vec<(&Value, f64)> = v.get("projects").and_then(Value::as_array).into_iter().flatten()
        .map(|e| (e, e.get("last_seen").and_then(Value::as_f64).unwrap_or(0.0))).collect();
    items.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));
    let mut out: Vec<Entry> = Vec::new();
    for (e, _) in items {
        if let Some(en) = entry_from(e) {
            if !out.iter().any(|o| o.id == en.id || o.state_dir == en.state_dir) {
                out.push(en);
            }
        }
        if out.len() >= MAX_PROJECTS {
            break;
        }
    }
    out
}

fn clip(s: &str, max: usize) -> String {
    if s.chars().count() <= max {
        return s.to_string();
    }
    let mut out: String = s.chars().take(max).collect();
    out.push('…');
    out
}

fn secs_to_ms(v: Option<&Value>) -> Option<u64> {
    let f = v?.as_f64()?;
    if !f.is_finite() || f <= 0.0 {
        return None;
    }
    Some(if f > 1e12 { f as u64 } else { (f * 1000.0) as u64 })
}

/// A plugin state.json, checked enough to be drawn: an object with an `agents` object.
pub fn parse_state(bytes: &[u8]) -> Option<Value> {
    let v = serde_json::from_slice::<Value>(bytes).ok()?;
    if !v.get("agents").map(Value::is_object).unwrap_or(false) {
        return None;
    }
    Some(v)
}

fn tasks(st: &Value) -> &[Value] {
    st.get("tasks").and_then(Value::as_array).map(Vec::as_slice).unwrap_or(&[])
}

fn task_done(t: &Value) -> bool {
    t.get("status").and_then(Value::as_str) == Some("done") || t.get("state").and_then(Value::as_str) == Some("SUCCEEDED")
}

fn task_terminal(t: &Value) -> bool {
    matches!(t.get("state").and_then(Value::as_str), Some("SUCCEEDED" | "FAILED" | "CANCELLED"))
        || matches!(t.get("status").and_then(Value::as_str), Some("done" | "failed"))
}

/// The plugin's own metrics(), worked out the same way from state.json.
pub fn metrics(st: &Value) -> Value {
    let used: f64 = st["agents"].as_object().map(|m| m.values().filter_map(|a| a.get("tokens").and_then(Value::as_f64)).sum()).unwrap_or(0.0);
    let ts = tasks(st);
    let done = ts.iter().filter(|t| task_done(t)).count();
    let budget = st.get("budget").and_then(Value::as_f64).filter(|b| *b > 0.0).unwrap_or(DEFAULT_BUDGET);
    let eff = if used > 0.0 { ((done as f64) / (used / 10000.0) * 100.0).round() / 100.0 } else { 0.0 };
    let pct = (1000.0 * used / budget).round() / 10.0;
    let mode = if pct >= 85.0 { "finish-solo" } else if pct >= 50.0 { "tighten" } else { "continue" };
    json!({"tokens_used": used as u64, "budget": budget as u64, "budget_pct": pct, "tasks_done": done,
           "tasks_total": ts.len(), "efficiency": eff, "mode": mode})
}

fn agent_states(st: &Value) -> Vec<(String, String, u64)> {
    st["agents"].as_object().map(|m| m.iter().map(|(k, a)| (
        k.clone(),
        a.get("state").and_then(Value::as_str).unwrap_or("idle").to_string(),
        secs_to_ms(a.get("updated")).unwrap_or(0),
    )).collect()).unwrap_or_default()
}

/// running | needs_you | finished | idle, plus how many agents are busy and when it ended.
pub fn project_state(st: &Value, now: u64) -> (&'static str, usize, Option<u64>) {
    let agents = agent_states(st);
    let fresh = |u: u64| u > 0 && now.saturating_sub(u) < STALE_MS;
    let working = agents.iter().filter(|(_, s, u)| (s == "working" || s == "thinking") && fresh(*u)).count();
    let ts = tasks(st);
    let waiting = ts.iter().any(|t| matches!(t.get("state").and_then(Value::as_str), Some("NEEDS_APPROVAL" | "BLOCKED")))
        || agents.iter().any(|(_, s, u)| s == "error" && fresh(*u));
    let ended = || {
        let task_end = ts.iter().filter_map(|t| secs_to_ms(t.get("completed_at"))).max();
        let lead = agents.iter().find(|(k, _, _)| k == "manager").map(|(_, _, u)| *u).filter(|u| *u > 0);
        lead.max(task_end)
    };
    if waiting {
        return ("needs_you", working, None);
    }
    if working > 0 {
        return ("running", working, None);
    }
    let lead_done = agents.iter().any(|(k, s, _)| k == "manager" && s == "done");
    if lead_done || (!ts.is_empty() && ts.iter().all(task_terminal)) {
        return ("finished", 0, ended());
    }
    ("idle", 0, None)
}

/// Whether a state holds a Bubs job worth listing: a goal, a task or an agent that did something.
pub fn has_work(st: &Value) -> bool {
    let goal = st.get("goal").and_then(Value::as_str).map(|g| !g.trim().is_empty()).unwrap_or(false);
    goal || !tasks(st).is_empty() || agent_states(st).iter().any(|(k, s, _)| k != "manager" && s != "idle")
}

fn approvals(st: &Value) -> usize {
    tasks(st).iter().filter(|t| t.get("state").and_then(Value::as_str) == Some("NEEDS_APPROVAL")).count()
}

/// One line of the project list, in the shape the page draws.
pub fn summary(e: &Entry, st: &Value, mtime: u64, now: u64) -> Value {
    let (state, working, ended) = project_state(st, now);
    let m = metrics(st);
    let updated = agent_states(st).iter().map(|(_, _, u)| *u).max().unwrap_or(0).max(mtime);
    json!({
        "id": e.id, "name": e.name, "path": e.root.display().to_string(), "kind": "plugin",
        "goal": clip(st.get("goal").and_then(Value::as_str).unwrap_or("").trim(), 300),
        "state": state, "working": working,
        "tasks_done": m["tasks_done"], "tasks_total": m["tasks_total"],
        "pending_approvals": approvals(st), "ended_at": ended, "updated_at": updated,
    })
}

/// The project's squad in the same shape as `bubs.py serve`'s /status.json, so the page draws it as before.
pub fn status(st: &Value, roster: Option<Value>) -> Value {
    let last = |key: &str, n: usize| -> Value {
        let a = st.get(key).and_then(Value::as_array).cloned().unwrap_or_default();
        Value::Array(a[a.len().saturating_sub(n)..].to_vec())
    };
    let mut out = Map::new();
    out.insert("goal".into(), st.get("goal").cloned().unwrap_or(Value::String(String::new())));
    out.insert("metrics".into(), metrics(st));
    out.insert("agents".into(), st["agents"].clone());
    out.insert("tasks".into(), last("tasks", 12));
    out.insert("events".into(), last("events", 8));
    if let Some(r) = roster {
        out.insert("roster".into(), r);
    }
    Value::Object(out)
}

/// The roster the plugin saved for this project (names, colours, teams), if it is there and sane.
pub fn read_roster(state_dir: &Path) -> Option<Value> {
    let (bytes, _) = read_capped(&state_dir.join("roster.json"), ROSTER_MAX_BYTES)?;
    let v = serde_json::from_slice::<Value>(&bytes).ok()?;
    let m = v.as_object()?;
    let mut out = Map::new();
    for (k, r) in m.iter().take(200) {
        let Some(r) = r.as_object() else { continue };
        let mut one = Map::new();
        for f in ["name", "emoji", "color", "team", "summary"] {
            if let Some(s) = r.get(f).and_then(Value::as_str) {
                one.insert(f.into(), Value::String(clip(s, if f == "summary" { 200 } else { 40 })));
            }
        }
        out.insert(clip(k, 40), Value::Object(one));
    }
    Some(Value::Object(out))
}

/// Remembers each state.json's last read so an unchanged file isn't parsed again every second.
#[derive(Default)]
pub struct Scanner {
    cache: HashMap<PathBuf, (u64, u64, Value)>,
}

pub struct Found {
    pub entry: Entry,
    pub state: Value,
    pub summary: Value,
}

impl Scanner {
    fn load(&mut self, e: &Entry) -> Option<(Value, u64)> {
        let p = e.state_dir.join("state.json");
        let meta = std::fs::metadata(&p).ok()?;
        let mtime = meta.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_millis() as u64).unwrap_or(0);
        if let Some((m, len, v)) = self.cache.get(&p) {
            if *m == mtime && *len == meta.len() {
                return Some((v.clone(), mtime));
            }
        }
        let (bytes, mtime) = read_capped(&p, STATE_MAX_BYTES)?;
        let v = parse_state(&bytes)?;
        self.cache.insert(p, (mtime, bytes.len() as u64, v.clone()));
        Some((v, mtime))
    }

    /// Every listed project that still has a readable state with real work in it, newest first.
    pub fn scan(&mut self, registry: &Path) -> Vec<Found> {
        let now = now_ms();
        let mut out: Vec<Found> = read_registry(registry).into_iter().filter_map(|e| {
            let (st, mtime) = self.load(&e)?;
            if !has_work(&st) {
                return None;
            }
            let summary = summary(&e, &st, mtime, now);
            Some(Found { entry: e, state: st, summary })
        }).collect();
        let keep: Vec<PathBuf> = out.iter().map(|f| f.entry.state_dir.join("state.json")).collect();
        self.cache.retain(|k, _| keep.contains(k));
        out.sort_by(|a, b| rank(&b.summary).cmp(&rank(&a.summary)));
        out
    }
}

/// Sort key: projects that need you, then running ones, then by latest activity.
pub fn rank(s: &Value) -> (u8, u64) {
    let pri = match s.get("state").and_then(Value::as_str) {
        Some("needs_you") => 3,
        Some("running") => 2,
        _ => 1,
    };
    (pri, s.get("updated_at").and_then(Value::as_u64).unwrap_or(0))
}

/// Which project the panel follows: the chosen one while it is listed, else the top of the list.
pub fn pick<'a>(chosen: &str, ids: &'a [String]) -> Option<&'a String> {
    if !chosen.is_empty() {
        if let Some(id) = ids.iter().find(|i| i.as_str() == chosen) {
            return Some(id);
        }
    }
    ids.first()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A full path on this system: as given, or on drive C: on Windows.
    fn a(p: &str) -> String {
        if cfg!(windows) { format!("C:{p}") } else { p.to_string() }
    }

    fn tmp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("bubs-projects-test-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn only_bubs_folders_are_accepted() {
        let ok = json!({"id": "ab12", "state_dir": a("/work/shop/.bubs")});
        let e = entry_from(&ok).unwrap();
        assert_eq!(e.name, "shop");
        assert_eq!(e.root, PathBuf::from(a("/work/shop")));
        for bad in [
            json!({"id": "ab12", "state_dir": "relative/.bubs"}),
            json!({"id": "ab12", "state_dir": a("/etc")}),
            json!({"id": "ab12", "state_dir": a("/work/shop/.bubs/../../etc/.bubs")}),
            json!({"id": "../x", "state_dir": a("/work/shop/.bubs")}),
            json!({"id": "", "state_dir": a("/work/shop/.bubs")}),
            json!({"state_dir": a("/work/shop/.bubs")}),
            json!({"id": "ab12", "state_dir": home().join(".bubs").display().to_string()}),
        ] {
            assert!(entry_from(&bad).is_none(), "{bad}");
        }
    }

    #[test]
    fn registry_is_read_newest_first_without_duplicates() {
        let d = tmp("reg");
        let p = d.join("projects.json");
        std::fs::write(&p, json!({"version": 1, "projects": [
            {"id": "aa", "state_dir": a("/w/old/.bubs"), "last_seen": 10},
            {"id": "bb", "state_dir": a("/w/new/.bubs"), "last_seen": 30},
            {"id": "cc", "state_dir": a("/w/new/.bubs"), "last_seen": 20},
            {"id": "dd", "state_dir": a("/etc/passwd"), "last_seen": 40},
        ]}).to_string()).unwrap();
        let ids: Vec<String> = read_registry(&p).into_iter().map(|e| e.id).collect();
        assert_eq!(ids, vec!["bb", "aa"]);
        std::fs::write(&p, "not json").unwrap();
        assert!(read_registry(&p).is_empty());
        assert!(read_registry(&d.join("missing.json")).is_empty());
    }

    #[test]
    fn states_follow_the_work() {
        let now = 2_000_000_000_000u64;
        let s = |v: Value| project_state(&v, now).0;
        let fresh = (now / 1000 - 60) as f64;
        let old = (now / 1000 - 7200) as f64;
        assert_eq!(s(json!({"agents": {"manager": {"state": "thinking", "updated": fresh}}})), "running");
        assert_eq!(s(json!({"agents": {"manager": {"state": "thinking", "updated": old}}})), "idle");
        assert_eq!(s(json!({"agents": {"manager": {"state": "done", "updated": fresh}}})), "finished");
        assert_eq!(s(json!({"agents": {"manager": {"state": "working", "updated": fresh}},
                             "tasks": [{"id": "T1", "state": "NEEDS_APPROVAL"}]})), "needs_you");
        assert_eq!(s(json!({"agents": {"manager": {"state": "idle", "updated": fresh}},
                             "tasks": [{"id": "T1", "state": "SUCCEEDED", "status": "done", "completed_at": fresh}]})), "finished");
        let (_, _, ended) = project_state(&json!({"agents": {"manager": {"state": "done", "updated": fresh}}}), now);
        assert_eq!(ended, Some((fresh * 1000.0) as u64));
    }

    #[test]
    fn metrics_match_the_plugin() {
        let st = json!({"budget": 400000, "agents": {"manager": {"tokens": 1000}, "builder": {"tokens": 19000}},
                        "tasks": [{"status": "done"}, {"status": "todo"}]});
        let m = metrics(&st);
        assert_eq!(m["tokens_used"], 20000);
        assert_eq!(m["tasks_done"], 1);
        assert_eq!(m["tasks_total"], 2);
        assert_eq!(m["budget_pct"], 5.0);
        assert_eq!(m["efficiency"], 0.5);
        assert_eq!(m["mode"], "continue");
    }

    #[test]
    fn empty_sessions_are_not_listed() {
        assert!(!has_work(&json!({"goal": "", "agents": {"manager": {"state": "thinking"}}, "tasks": []})));
        assert!(has_work(&json!({"goal": "Launch the bakery", "agents": {}, "tasks": []})));
        assert!(has_work(&json!({"goal": "", "agents": {"builder": {"state": "working"}}, "tasks": []})));
    }

    #[test]
    fn scan_reads_each_project_and_ranks_them() {
        let d = tmp("scan");
        let now_s = now_ms() as f64 / 1000.0;
        let mk = |name: &str, st: Value| {
            let sd = d.join(name).join(".bubs");
            std::fs::create_dir_all(&sd).unwrap();
            std::fs::write(sd.join("state.json"), st.to_string()).unwrap();
            sd
        };
        let a = mk("bakery", json!({"goal": "Bakery launch", "agents": {"manager": {"state": "done", "updated": now_s - 50.0}}}));
        let b = mk("shop", json!({"goal": "Shop site", "agents": {"manager": {"state": "working", "updated": now_s - 5.0}}}));
        let c = mk("empty", json!({"goal": "", "agents": {"manager": {"state": "idle"}}}));
        let bad = d.join("broken").join(".bubs");
        std::fs::create_dir_all(&bad).unwrap();
        std::fs::write(bad.join("state.json"), "{").unwrap();
        std::fs::write(bad.parent().unwrap().join("roster.json"), "{}").unwrap();
        std::fs::write(a.join("roster.json"), json!({"manager": {"name": "Captain", "emoji": "x", "team": "lead"}}).to_string()).unwrap();
        let reg = d.join("projects.json");
        let entry = |id: &str, p: &Path| json!({"id": id, "state_dir": p.display().to_string(), "last_seen": now_s});
        std::fs::write(&reg, json!({"projects": [entry("a1", &a), entry("b2", &b), entry("c3", &c), entry("d4", &bad)]}).to_string()).unwrap();
        let mut sc = Scanner::default();
        let found = sc.scan(&reg);
        let names: Vec<&str> = found.iter().map(|f| f.entry.name.as_str()).collect();
        assert_eq!(names, vec!["shop", "bakery"]);
        assert_eq!(found[0].summary["state"], "running");
        assert_eq!(found[1].summary["state"], "finished");
        assert_eq!(found[1].summary["goal"], "Bakery launch");
        let st = status(&found[1].state, read_roster(&found[1].entry.state_dir));
        assert_eq!(st["roster"]["manager"]["name"], "Captain");
        assert_eq!(st["metrics"]["tasks_total"], 0);
        // a second scan of unchanged files comes from the cache and gives the same answer
        assert_eq!(sc.scan(&reg).len(), 2);
        // a project whose folder is gone drops off the list
        std::fs::remove_dir_all(d.join("shop")).unwrap();
        assert_eq!(sc.scan(&reg).len(), 1);
    }

    #[test]
    fn oversized_files_are_not_read() {
        let d = tmp("big");
        let p = d.join("state.json");
        std::fs::write(&p, vec![b' '; (STATE_MAX_BYTES + 1) as usize]).unwrap();
        assert!(read_capped(&p, STATE_MAX_BYTES).is_none());
    }

    #[test]
    fn the_chosen_project_is_followed_while_it_is_listed() {
        let ids = vec!["a".to_string(), "b".to_string()];
        assert_eq!(pick("b", &ids).unwrap(), "b");
        assert_eq!(pick("gone", &ids).unwrap(), "a");
        assert_eq!(pick("", &ids).unwrap(), "a");
        assert!(pick("", &[]).is_none());
    }
}
