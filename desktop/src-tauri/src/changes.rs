//! What a request changed in its folder, and undo (Bubs app 2.0.0b40). The app keeps the record and does the
//! undo (it puts a file back only if it is still as the run left it); Desktop only shows it and asks.

use crate::appprojects::call;
use crate::backend::clip;
use crate::browsertest::check_run_id;
use serde_json::{json, Value};

const MAX_FILES: usize = 300;
const MAX_DIFF: usize = 200_000;

/// A path as the app recorded it, sent back for one file's diff or undo. The app checks it against its record.
pub fn check_path(raw: &str) -> Result<String, String> {
    if raw.is_empty() || raw.len() > 1024 || raw.contains('\0') {
        return Err("That isn't a file Bubs changed.".into());
    }
    Ok(raw.to_string())
}

fn word(v: &Value, allowed: &[&str], or: &str) -> String {
    let s = v.as_str().unwrap_or(or);
    if allowed.contains(&s) { s.to_string() } else { or.to_string() }
}

fn file(f: &Value) -> Value {
    json!({
        "path": f["path"].as_str().unwrap_or(""),
        "change": word(&f["change"], &["added", "changed", "deleted"], "changed"),
        "now": word(&f["now"], &["as-left", "as-before", "changed-since"], "as-left"),
        "undone": f["undone"].as_bool().unwrap_or(false),
        "text": f["text"].as_bool().unwrap_or(false),
        "added_lines": f["added_lines"].as_u64().unwrap_or(0),
        "removed_lines": f["removed_lines"].as_u64().unwrap_or(0),
        "by": clip(f["by"].as_str().unwrap_or("").split(':').next().unwrap_or(""), 40),
        "can_undo": f["can_undo"].as_bool().unwrap_or(false),
        "why": f["why"].as_str().map(|w| clip(w, 200)),
    })
}

/// The change view, cut to what the chat shows.
pub fn slim(c: &Value) -> Value {
    let files: Vec<Value> = c["files"].as_array().map(|l| l.iter().take(MAX_FILES).map(file).collect()).unwrap_or_default();
    let other: Vec<Value> = c["other"]["files"].as_array().map(|l| l.iter().take(100).map(|f| json!({
        "path": clip(f["path"].as_str().unwrap_or(""), 300),
        "change": word(&f["change"], &["added", "changed", "deleted"], "changed"),
    })).collect()).unwrap_or_default();
    let n = |k: &str| c["counts"][k].as_u64().unwrap_or(0);
    let list = |k: &str| c[k].as_array().map(|l| l.len()).unwrap_or(0);
    json!({
        "state": word(&c["state"], &["none", "changes", "undone", "partly-undone"], "none"),
        "running": c["running"].as_bool().unwrap_or(false),
        "files": files,
        "more_files": c["files"].as_array().map(|l| l.len().saturating_sub(MAX_FILES)).unwrap_or(0),
        "other": other,
        "can_undo": list("can_undo"),
        "changed_since": list("changed_since"),
        "redo": c["redo"].is_string(),
        "counts": {"added": n("added"), "changed": n("changed"), "deleted": n("deleted")},
    })
}

/// What an undo or redo did, in a few words for the card, and the change view after it.
pub fn slim_undo(r: &Value) -> Value {
    let restored = r["restored"].as_array().map(|l| l.len()).unwrap_or(0);
    let removed = r["removed"].as_array().map(|l| l.iter().filter(|p| !p.as_str().unwrap_or("").ends_with('/')).count()).unwrap_or(0);
    let skipped: Vec<Value> = r["skipped"].as_array().map(|l| l.iter().take(20).map(|s| json!({
        "path": clip(s["path"].as_str().unwrap_or(""), 300),
        "why": clip(s["why"].as_str().unwrap_or(""), 200),
    })).collect()).unwrap_or_default();
    json!({"files": restored + removed, "skipped": skipped, "changes": slim(&r["changes"])})
}

fn q(path: &str) -> String {
    url::form_urlencoded::byte_serialize(path.as_bytes()).collect()
}

pub async fn view(s: &crate::settings::Settings, run: &str) -> Result<Value, String> {
    let run = check_run_id(run)?;
    match call(s, "GET", &format!("/api/runs/{run}/changes"), None, 15).await {
        Ok(v) => Ok(slim(&v)),
        Err(_) => Ok(Value::Null),        // an older run, or one with no folder: no card
    }
}

pub async fn diff(s: &crate::settings::Settings, run: &str, path: &str) -> Result<Value, String> {
    let run = check_run_id(run)?;
    let path = check_path(path)?;
    let v = call(s, "GET", &format!("/api/runs/{run}/changes/diff?path={}", q(&path)), None, 15).await?;
    let text = v["diff"].as_str().unwrap_or("");
    Ok(json!({
        "text": v["text"].as_bool().unwrap_or(false),
        "diff": clip(text, MAX_DIFF),
        "cut": v["cut"].as_bool().unwrap_or(false) || text.chars().count() > MAX_DIFF,
        "note": clip(v["note"].as_str().unwrap_or(""), 300),
    }))
}

pub async fn undo(s: &crate::settings::Settings, run: &str, paths: Option<Vec<String>>, anyway: bool) -> Result<Value, String> {
    let run = check_run_id(run)?;
    let mut body = json!({});
    if let Some(p) = paths {
        let p: Vec<String> = p.iter().map(|x| check_path(x)).collect::<Result<_, _>>()?;
        if p.is_empty() || p.len() > 5000 {
            return Err("Pick the files to put back.".into());
        }
        if anyway {
            body["anyway"] = json!(p.clone());
        }
        body["paths"] = json!(p);
    }
    let v = call(s, "POST", &format!("/api/runs/{run}/undo"), Some(body), 60).await?;
    Ok(slim_undo(&v))
}

pub async fn redo(s: &crate::settings::Settings, run: &str) -> Result<Value, String> {
    let run = check_run_id(run)?;
    let v = call(s, "POST", &format!("/api/runs/{run}/redo"), Some(json!({})), 60).await?;
    Ok(slim_undo(&v))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn slim_keeps_only_known_words() {
        let c = json!({"state": "<b>", "files": [{"path": "a.txt", "change": "zap", "now": "as-left", "by": "developer:t2",
                        "added_lines": 2, "can_undo": true}], "counts": {"added": 1}, "can_undo": ["a.txt"],
                       "changed_since": [], "redo": null, "other": {"files": [{"path": "package-lock.json", "change": "added"}]}});
        let s = slim(&c);
        assert_eq!(s["state"], "none");
        assert_eq!(s["files"][0]["change"], "changed");
        assert_eq!(s["files"][0]["by"], "developer");
        assert_eq!(s["can_undo"], 1);
        assert_eq!(s["redo"], false);
        assert_eq!(s["other"][0]["path"], "package-lock.json");
    }

    #[test]
    fn undo_counts_files_not_folders() {
        let r = json!({"restored": ["a"], "removed": ["b", "src/"], "skipped": [{"path": "c", "why": "changed"}], "changes": {}});
        let s = slim_undo(&r);
        assert_eq!(s["files"], 2);
        assert_eq!(s["skipped"][0]["path"], "c");
    }

    #[test]
    fn paths_are_checked_and_encoded() {
        assert!(check_path("").is_err());
        assert!(check_path("a\0b").is_err());
        assert!(check_path(&"x".repeat(2000)).is_err());
        assert_eq!(q("src/a b&c.js"), "src%2Fa+b%26c.js");
    }
}
