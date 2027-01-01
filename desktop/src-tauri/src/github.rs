//! GitHub projects (Bubs app, planned 2.0.0b59): open a repository from the person's own GitHub account as a
//! project, let the team change it, then send the changes back as a pull request. The app does the clone, the
//! review, the security check, the commit, the push of a bubs/ branch and the pull request; Desktop shows the
//! review card and sends the person's own press of Send.
//!
//! The GitHub token goes from the Settings box to the app once, when the person presses Save. The app keeps
//! it in the OS keyring or its private keys file and never sends it back; nothing here logs or keeps it.

use crate::appprojects::{call, check_project_id};
use crate::backend::clip;
use serde_json::{json, Value};

const MAX_FILES: usize = 400;

/// A token as pasted: one line, no spaces, not too long. Checked again by the app.
pub fn check_token(raw: &str) -> Result<String, String> {
    let t = raw.trim();
    if t.is_empty() || t.len() > 400 || t.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err("That doesn't look like a GitHub token (one line, no spaces).".into());
    }
    Ok(t.to_string())
}

/// owner/name or a github.com address, as typed. The app parses it again and asks GitHub.
pub fn check_repo(raw: &str) -> Result<String, String> {
    let t = raw.trim();
    if t.is_empty() || t.len() > 300 || t.chars().any(|c| c.is_whitespace() || c.is_control()) || !t.contains('/') {
        return Err("Give the repository as owner/name, such as octocat/hello-world, or its GitHub address.".into());
    }
    Ok(t.to_string())
}

fn percent(s: &str) -> String {
    s.bytes().map(|b| match b {
        b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' | b'/' => (b as char).to_string(),
        _ => format!("%{b:02X}"),
    }).collect()
}

/// The review as the card shows it: the file list cut to what fits.
pub fn slim_review(v: &Value) -> Value {
    let mut out = v.clone();
    if let Some(files) = v["files"].as_array() {
        out["files"] = json!(files.iter().take(MAX_FILES).map(|f| json!({
            "path": clip(f["path"].as_str().unwrap_or(""), 300), "status": f["status"],
            "added": f["added"], "removed": f["removed"]})).collect::<Vec<_>>());
        out["more_files"] = json!(files.len().saturating_sub(MAX_FILES));
    }
    if let Some(left) = v["left_out"].as_array() {
        out["left_out"] = json!(left.iter().take(200).map(|f| json!({
            "path": clip(f["path"].as_str().unwrap_or(""), 300), "why": clip(f["why"].as_str().unwrap_or(""), 80)})).collect::<Vec<_>>());
    }
    out
}

/// What the person confirmed on the card, passed on as is: the app checks every part against a fresh review
/// (same files, same branch, title and text, each open security finding named, a real press).
pub fn press_body(raw: &Value) -> Result<Value, String> {
    let o = raw.as_object().ok_or("Nothing to send.")?;
    if o.get("confirm") != Some(&Value::Bool(true)) {
        return Err("Sending needs your own press of Send.".into());
    }
    let keep = ["confirm", "digest", "title", "body", "branch", "send_anyway"];
    Ok(Value::Object(o.iter().filter(|(k, _)| keep.contains(&k.as_str())).map(|(k, v)| (k.clone(), v.clone())).collect()))
}

pub async fn account(s: &crate::settings::Settings) -> Result<Value, String> {
    call(s, "GET", "/api/github", None, 20).await
}

pub async fn save_token(s: &crate::settings::Settings, token: &str) -> Result<Value, String> {
    let token = check_token(token)?;
    let v = call(s, "POST", "/api/github/token", Some(json!({"token": token})), 60).await?;
    drop(token);
    Ok(json!({"account": v["account"], "token": v["token"]}))
}

pub async fn forget_token(s: &crate::settings::Settings) -> Result<Value, String> {
    call(s, "DELETE", "/api/github/token", None, 15).await
}

pub async fn repo(s: &crate::settings::Settings, repo: &str) -> Result<Value, String> {
    call(s, "POST", "/api/github/repo", Some(json!({"repo": check_repo(repo)?})), 30).await
}

pub async fn open(s: &crate::settings::Settings, repo: &str, parent: &str, project: Value) -> Result<Value, String> {
    let mut body = json!({"repo": check_repo(repo)?, "parent": clip(parent, 1024)});
    for k in ["name", "color", "permissions"] {
        if let Some(v) = project.get(k) {
            body[k] = v.clone();
        }
    }
    call(s, "POST", "/api/github/open", Some(body), 900).await
}

pub async fn state(s: &crate::settings::Settings, project: &str, refresh: bool) -> Result<Value, String> {
    let p = check_project_id(project)?;
    call(s, "GET", &format!("/api/projects/{p}/github?refresh={refresh}"), None, 30).await
}

pub async fn link(s: &crate::settings::Settings, project: &str) -> Result<Value, String> {
    let p = check_project_id(project)?;
    call(s, "POST", &format!("/api/projects/{p}/github/link"), Some(json!({})), 30).await
}

pub async fn review(s: &crate::settings::Settings, project: &str, opts: Value) -> Result<Value, String> {
    let p = check_project_id(project)?;
    let mut body = json!({});
    for k in ["title", "body", "branch"] {
        if let Some(v) = opts.get(k).filter(|v| v.is_string()) {
            body[k] = json!(clip(v.as_str().unwrap_or(""), 20_000));
        }
    }
    Ok(slim_review(&call(s, "POST", &format!("/api/projects/{p}/github/review"), Some(body), 120).await?))
}

pub async fn diff(s: &crate::settings::Settings, project: &str, path: &str) -> Result<Value, String> {
    let p = check_project_id(project)?;
    call(s, "GET", &format!("/api/projects/{p}/github/diff?path={}", percent(&clip(path, 1000))), None, 30).await
}

pub async fn send(s: &crate::settings::Settings, project: &str, press: Value) -> Result<Value, String> {
    let p = check_project_id(project)?;
    let body = press_body(&press)?;
    call(s, "POST", &format!("/api/projects/{p}/github/send"), Some(body), 900).await
}

pub async fn latest(s: &crate::settings::Settings, project: &str) -> Result<Value, String> {
    let p = check_project_id(project)?;
    call(s, "POST", &format!("/api/projects/{p}/github/latest"), Some(json!({"confirm": true})), 600).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_and_repos_are_checked() {
        assert!(check_token("two words").is_err());
        assert!(check_token("").is_err());
        assert_eq!(check_token("  github_pat_abc  ").unwrap(), "github_pat_abc");
        assert_eq!(check_repo(" octo/shop ").unwrap(), "octo/shop");
        assert!(check_repo("shop").is_err());
        assert!(check_repo("octo/shop; rm -rf").is_err());
    }

    #[test]
    fn a_press_must_be_a_press_and_keeps_only_known_parts() {
        assert!(press_body(&json!({"digest": "x"})).is_err());
        assert!(press_body(&json!({"confirm": "yes"})).is_err());
        let b = press_body(&json!({"confirm": true, "digest": "d", "force": true, "send_anyway": ["f1"]})).unwrap();
        assert_eq!(b["digest"], "d");
        assert!(b.get("force").is_none());
        assert_eq!(b["send_anyway"][0], "f1");
    }

    #[test]
    fn paths_are_encoded_and_lists_cut() {
        assert_eq!(percent("a b/c&d.js"), "a%20b/c%26d.js");
        let files: Vec<Value> = (0..450).map(|i| json!({"path": format!("f{i}.js"), "status": "added", "added": 1})).collect();
        let v = slim_review(&json!({"files": files, "left_out": [{"path": ".env", "why": "secret file"}]}));
        assert_eq!(v["files"].as_array().unwrap().len(), MAX_FILES);
        assert_eq!(v["more_files"], 50);
        assert_eq!(v["files"][0]["added"], 1);
    }
}
