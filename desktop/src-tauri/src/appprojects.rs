//! Projects (app 2.0.0b30): chats grouped under one name, with one folder, the permissions picked when the
//! project was set up, and knowledge every chat in it shares. Everything here goes to Desktop's own
//! engine; the page sends only checked fields and gets back slim answers.

use crate::backend::{app_base, clip, client, describe, read_token};
use crate::settings::Settings;
use serde_json::{json, Map, Value};
use std::time::Duration;

pub fn check_project_id(raw: &str) -> Result<String, String> {
    if raw.len() == 12 && raw.chars().all(|c| c.is_ascii_hexdigit()) {
        Ok(raw.to_string())
    } else {
        Err("That isn't a project Bubs knows.".into())
    }
}

/// The fields the page may set on a project. Anything else is dropped here; the app checks them again.
pub fn check_project(body: &Value) -> Result<Value, String> {
    let Some(o) = body.as_object() else { return Err("A project needs a name.".into()) };
    let mut out = Map::new();
    if let Some(n) = o.get("name") {
        let n = n.as_str().map(|s| s.split_whitespace().collect::<Vec<_>>().join(" ")).unwrap_or_default();
        if n.is_empty() || n.chars().count() > 80 {
            return Err("Give the project a name (up to 80 letters).".into());
        }
        out.insert("name".into(), json!(n));
    }
    if let Some(c) = o.get("color") {
        let c = c.as_str().unwrap_or("");
        if !(c.len() == 7 && c.starts_with('#') && c[1..].chars().all(|x| x.is_ascii_hexdigit())) {
            return Err("That colour isn't one Bubs can use.".into());
        }
        out.insert("color".into(), json!(c));
    }
    if let Some(f) = o.get("folder") {
        match f.as_str().filter(|s| !s.is_empty()) {
            Some(f) => { out.insert("folder".into(), json!(crate::backend::check_folder(f)?)); }
            None => { out.insert("folder".into(), Value::Null); }
        }
    }
    if let Some(p) = o.get("permissions") {
        let Some(p) = p.as_object() else { return Err("The project's permissions didn't come through.".into()) };
        let mut perms = Map::new();
        for (k, v) in p {
            match (k.as_str(), v) {
                ("save_files" | "run_check", Value::Bool(_)) => { perms.insert(k.clone(), v.clone()); }
                ("run_check_ask", Value::String(s)) if ["never", "run", "each"].contains(&s.as_str()) => {
                    perms.insert(k.clone(), v.clone());
                }
                _ => return Err(format!("Bubs doesn't know the permission {}.", clip(k, 40))),
            }
        }
        out.insert("permissions".into(), Value::Object(perms));
    }
    Ok(Value::Object(out))
}

pub fn check_knowledge(body: &Value) -> Result<Value, String> {
    let kind = body["kind"].as_str().unwrap_or("");
    if !["note", "message", "file"].contains(&kind) {
        return Err("Bubs can keep a note, a message or a file.".into());
    }
    let text = body["body"].as_str().unwrap_or("");
    if text.trim().is_empty() {
        return Err("There's nothing to keep: the text is empty.".into());
    }
    if text.len() > 200_000 {
        return Err("That's too long to keep. Keep a shorter part.".into());
    }
    let mut out = json!({"kind": kind, "body": text});
    for k in ["title", "source"] {
        if let Some(s) = body[k].as_str().filter(|s| !s.trim().is_empty()) {
            out[k] = json!(clip(s, 200));
        }
    }
    Ok(out)
}

fn explain(code: u16, v: &Option<Value>) -> String {
    let d = v.as_ref().and_then(|v| v.get("detail")).and_then(Value::as_str).map(|d| clip(d, 300));
    match (code, d) {
        (401, _) => "The Bubs app refused the API token. Check the token file in Settings.".into(),
        (_, Some(d)) => format!("{}{}.", d[..1].to_uppercase(), d[1..].trim_end_matches('.')),
        (c, None) => format!("The Bubs app couldn't do that (error {c})."),
    }
}

/// One call to the engine. `path` is always built in this file from checked parts.
pub async fn call(s: &Settings, method: &str, path: &str, body: Option<Value>, secs: u64) -> Result<Value, String> {
    let base = app_base(s)?;
    let token = read_token(&s.token_file)?;
    let c = client(Some(Duration::from_secs(secs)));
    let url = format!("{base}{path}");
    let rq = match method {
        "GET" => c.get(&url),
        "POST" => c.post(&url),
        "PATCH" => c.patch(&url),
        "DELETE" => c.delete(&url),
        _ => return Err("unknown method".into()),
    };
    let mut rq = rq.header("accept", "application/json").header("x-bubs-token", &token);
    if let Some(b) = body {
        rq = rq.json(&b);
    }
    let r = rq.send().await.map_err(|e| describe(&e))?;
    let code = r.status().as_u16();
    let v = r.json::<Value>().await.ok();
    if (200..300).contains(&code) {
        Ok(v.unwrap_or(Value::Null))
    } else {
        Err(explain(code, &v))
    }
}

pub fn slim_project(p: &Value) -> Value {
    let perms = &p["permissions"];
    json!({
        "id": p["id"].as_str().unwrap_or(""),
        "name": clip(p["name"].as_str().unwrap_or("Project"), 80),
        "color": p["color"].as_str().unwrap_or("#3E8E7E"),
        "folder": p["folder"].as_str(),
        "permissions": {
            "save_files": perms["save_files"].as_bool().unwrap_or(false),
            "run_check": perms["run_check"].as_bool().unwrap_or(false),
            "run_check_ask": perms["run_check_ask"].as_str().unwrap_or("run"),
        },
        "items": p["items"].as_u64().unwrap_or(0),
        "updated_at": p["updated_at"].as_str().unwrap_or(""),
    })
}

pub fn slim_knowledge(list: &Value) -> Value {
    Value::Array(list.as_array().map(|l| l.iter().take(60).map(|k| json!({
        "id": k["id"].as_str().unwrap_or(""),
        "kind": k["kind"].as_str().unwrap_or("note"),
        "title": clip(k["title"].as_str().unwrap_or(""), 120),
        "preview": clip(k["body"].as_str().unwrap_or(""), 400),
        "chars": k["body"].as_str().map(|b| b.chars().count()).unwrap_or(0),
        "source": k["source"].as_str(),
        "created_at": k["created_at"].as_str().unwrap_or(""),
    })).collect()).unwrap_or_default())
}

pub async fn list(s: &Settings) -> Result<Value, String> {
    let v = call(s, "GET", "/api/projects", None, 15).await?;
    Ok(Value::Array(v.as_array().map(|l| l.iter().map(slim_project).collect()).unwrap_or_default()))
}

pub async fn get(s: &Settings, id: &str) -> Result<Value, String> {
    let id = check_project_id(id)?;
    let v = call(s, "GET", &format!("/api/projects/{id}"), None, 15).await?;
    let mut out = slim_project(&v);
    out["knowledge"] = slim_knowledge(&v["knowledge"]);
    Ok(out)
}

pub async fn save(s: &Settings, id: Option<&str>, body: &Value) -> Result<Value, String> {
    let body = check_project(body)?;
    let v = match id.filter(|i| !i.is_empty()) {
        Some(id) => call(s, "PATCH", &format!("/api/projects/{}", check_project_id(id)?), Some(body), 15).await?,
        None => {
            if body.get("name").is_none() {
                return Err("Give the project a name.".into());
            }
            call(s, "POST", "/api/projects", Some(body), 15).await?
        }
    };
    Ok(slim_project(&v))
}

pub async fn delete(s: &Settings, id: &str) -> Result<(), String> {
    call(s, "DELETE", &format!("/api/projects/{}", check_project_id(id)?), None, 15).await.map(|_| ())
}

pub async fn add_knowledge(s: &Settings, id: &str, body: &Value) -> Result<Value, String> {
    let id = check_project_id(id)?;
    call(s, "POST", &format!("/api/projects/{id}/knowledge"), Some(check_knowledge(body)?), 15).await
}

pub async fn remove_knowledge(s: &Settings, id: &str, kid: &str) -> Result<(), String> {
    let id = check_project_id(id)?;
    let kid = check_project_id(kid)?;
    call(s, "DELETE", &format!("/api/projects/{id}/knowledge/{kid}"), None, 15).await.map(|_| ())
}

// ------------------------------------------------------------------ voice

pub async fn voice_status(s: &Settings) -> Result<Value, String> {
    Ok(crate::voice::slim_status(&call(s, "GET", "/api/voice", None, 10).await?))
}

pub async fn voice_model(s: &Settings) -> Result<Value, String> {
    Ok(crate::voice::slim_status(&call(s, "POST", "/api/voice/model", Some(json!({})), 15).await?))
}

/// Stop the mic and turn what was said into text. The audio goes only to Desktop's own engine.
pub async fn voice_finish(s: &Settings) -> Result<String, String> {
    let Some(wav) = tauri::async_runtime::spawn_blocking(crate::voice::stop).await.map_err(|_| "The recording stopped unexpectedly.".to_string())?? else {
        return Ok(String::new());
    };
    let v = call(s, "POST", "/api/transcribe", Some(json!({"audio": crate::voice::base64(&wav)})), 180).await?;
    Ok(clip(v["text"].as_str().unwrap_or("").trim(), 20_000))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn project_ids() {
        assert!(check_project_id("0123456789ab").is_ok());
        for bad in ["", "../projects", "0123456789abc", "0123456789aG"] {
            assert!(check_project_id(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn project_fields_are_checked() {
        let ok = check_project(&json!({"name": "  Cafe   site ", "color": "#3E8E7E", "folder": "",
            "permissions": {"save_files": true, "run_check_ask": "never"}, "extra": 1})).unwrap();
        assert_eq!(ok["name"], "Cafe site");
        assert!(ok["folder"].is_null());
        assert!(ok.get("extra").is_none());
        for bad in [json!({"name": ""}), json!({"color": "red"}), json!({"folder": "relative"}),
                    json!({"permissions": {"delete_files": true}}), json!({"permissions": {"run_check_ask": "always"}}), json!([])] {
            assert!(check_project(&bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn knowledge_is_checked() {
        assert!(check_knowledge(&json!({"kind": "note", "body": "Closed Mondays"})).is_ok());
        assert!(check_knowledge(&json!({"kind": "secret", "body": "x"})).is_err());
        assert!(check_knowledge(&json!({"kind": "note", "body": "  "})).is_err());
    }

    #[test]
    fn slim_answers() {
        let p = slim_project(&json!({"id": "0123456789ab", "name": "Cafe", "permissions": {"save_files": true}, "items": 2}));
        assert_eq!(p["permissions"]["run_check_ask"], "run");
        assert_eq!(p["items"], 2);
        let k = slim_knowledge(&json!([{"id": "a", "kind": "note", "title": "T", "body": "x".repeat(1000)}]));
        assert_eq!(k[0]["chars"], 1000);
        assert!(k[0]["preview"].as_str().unwrap().chars().count() <= 401);
        assert_eq!(explain(400, &Some(json!({"detail": "no such project"}))), "No such project.");
    }
}
