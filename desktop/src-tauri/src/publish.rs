//! Put it online (Bubs app 2.0.0b52 planned): a finished app gets a public address on the person's own
//! hosting account (Cloudflare for static sites, Fly.io for apps with a server). The app does the review, the
//! security check and the deploy; Desktop shows the review card and sends the person's own press.
//!
//! A hosting token goes from the Settings box to the app once, when the person presses Save. The app keeps
//! it in the OS keyring or its private keys file and never sends it back; nothing here logs or keeps it.

use crate::appprojects::{call, check_project_id};
use crate::backend::clip;
use serde_json::{json, Value};

const HOSTS: &[&str] = &["cloudflare", "fly"];
const MAX_FILES: usize = 400;

pub fn check_host(raw: &str) -> Result<&'static str, String> {
    HOSTS.iter().copied().find(|h| *h == raw).ok_or_else(|| "That isn't a host Bubs knows.".to_string())
}

/// A token as pasted: one line, no spaces, not too long. Checked again by the app.
pub fn check_token(raw: &str) -> Result<String, String> {
    let t = raw.trim();
    if t.is_empty() || t.len() > 4000 || t.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err("That doesn't look like a hosting token (one line, no spaces).".into());
    }
    Ok(t.to_string())
}

/// The review as the card shows it: the file list cut to what fits.
pub fn slim_review(v: &Value) -> Value {
    let mut out = v.clone();
    if let Some(files) = v["files"].as_array() {
        out["files"] = json!(files.iter().take(MAX_FILES).map(|f| json!({
            "path": clip(f["path"].as_str().unwrap_or(""), 300), "size": f["size"].as_u64().unwrap_or(0)})).collect::<Vec<_>>());
        out["more_files"] = json!(files.len().saturating_sub(MAX_FILES));
    }
    if let Some(left) = v["left_out"].as_array() {
        out["left_out"] = json!(left.iter().take(200).map(|f| json!({
            "path": clip(f["path"].as_str().unwrap_or(""), 300), "why": clip(f["why"].as_str().unwrap_or(""), 80)})).collect::<Vec<_>>());
    }
    out
}

/// What the person confirmed on the card, passed on as is: the app checks every part against a fresh review
/// (same files, same address, cost ticked, each open security finding named, a real press).
pub fn press_body(raw: &Value) -> Result<Value, String> {
    let o = raw.as_object().ok_or("Nothing to publish.")?;
    if o.get("confirm") != Some(&Value::Bool(true)) {
        return Err("Publishing needs your own press of Publish.".into());
    }
    let keep = ["confirm", "digest", "name", "host", "copy_data", "accept_cost", "secrets", "publish_anyway"];
    Ok(Value::Object(o.iter().filter(|(k, _)| keep.contains(&k.as_str())).map(|(k, v)| (k.clone(), v.clone())).collect()))
}

pub async fn hosting(s: &crate::settings::Settings) -> Result<Value, String> {
    call(s, "GET", "/api/hosting", None, 15).await
}

pub async fn save_token(s: &crate::settings::Settings, host: &str, token: &str, account_id: Option<String>) -> Result<Value, String> {
    let host = check_host(host)?;
    let token = check_token(token)?;
    let mut body = json!({"token": token});
    if let Some(a) = account_id.filter(|a| !a.trim().is_empty()) {
        body["account_id"] = json!(a.trim());
    }
    let v = call(s, "POST", &format!("/api/hosting/{host}/token"), Some(body), 60).await?;
    drop(token);
    Ok(json!({"account": v["account"], "token": v["token"]}))
}

pub async fn forget_token(s: &crate::settings::Settings, host: &str) -> Result<Value, String> {
    let host = check_host(host)?;
    call(s, "DELETE", &format!("/api/hosting/{host}/token"), None, 15).await
}

pub async fn get_flyctl(s: &crate::settings::Settings) -> Result<Value, String> {
    call(s, "POST", "/api/hosting/fly/tool", Some(json!({"confirm": true})), 300).await
}

pub async fn state(s: &crate::settings::Settings, project: &str) -> Result<Value, String> {
    let p = check_project_id(project)?;
    call(s, "GET", &format!("/api/projects/{p}/publish"), None, 15).await
}

pub async fn review(s: &crate::settings::Settings, project: &str, opts: Value) -> Result<Value, String> {
    let p = check_project_id(project)?;
    let mut body = json!({});
    for k in ["name", "host", "copy_data"] {
        if let Some(v) = opts.get(k) {
            body[k] = v.clone();
        }
    }
    Ok(slim_review(&call(s, "POST", &format!("/api/projects/{p}/publish/review"), Some(body), 120).await?))
}

pub async fn publish(s: &crate::settings::Settings, project: &str, press: Value) -> Result<Value, String> {
    let p = check_project_id(project)?;
    let body = press_body(&press)?;
    call(s, "POST", &format!("/api/projects/{p}/publish"), Some(body), 120).await
}

pub async fn offline(s: &crate::settings::Settings, project: &str) -> Result<Value, String> {
    let p = check_project_id(project)?;
    call(s, "POST", &format!("/api/projects/{p}/publish/offline"), Some(json!({"confirm": true})), 120).await
}

pub async fn delete(s: &crate::settings::Settings, project: &str, confirm_name: &str) -> Result<Value, String> {
    let p = check_project_id(project)?;
    call(s, "POST", &format!("/api/projects/{p}/publish/delete"), Some(json!({"confirm_name": clip(confirm_name, 60)})), 120).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hosts_and_tokens_are_checked() {
        assert_eq!(check_host("fly").unwrap(), "fly");
        assert!(check_host("render").is_err());
        assert!(check_token("two words").is_err());
        assert!(check_token("").is_err());
        assert_eq!(check_token("  abc123  ").unwrap(), "abc123");
    }

    #[test]
    fn a_press_must_be_a_press_and_keeps_only_known_parts() {
        assert!(press_body(&json!({"digest": "x"})).is_err());
        assert!(press_body(&json!({"confirm": "yes"})).is_err());
        let b = press_body(&json!({"confirm": true, "digest": "d", "extra": 1, "secrets": {"A": "b"}})).unwrap();
        assert_eq!(b["digest"], "d");
        assert!(b.get("extra").is_none());
        assert_eq!(b["secrets"]["A"], "b");
    }

    #[test]
    fn review_file_list_is_cut() {
        let files: Vec<Value> = (0..500).map(|i| json!({"path": format!("f{i}.html"), "size": 1})).collect();
        let v = slim_review(&json!({"files": files, "left_out": [{"path": ".env", "why": "secret file"}]}));
        assert_eq!(v["files"].as_array().unwrap().len(), MAX_FILES);
        assert_eq!(v["more_files"], 100);
        assert_eq!(v["left_out"][0]["why"], "secret file");
    }
}
