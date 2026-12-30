//! Memory that asks first (app 2.0.0b44). At the end of a request the engine may offer a few things from
//! the person's own words to remember; nothing is kept until they say yes on the card. Kept memories are
//! listed in Settings, where they can be edited, moved between one project and every chat, or forgotten.
//! The page sends only checked fields; the engine checks everything again (secrets, personal details).

use crate::appprojects::call;
use crate::backend::clip;
use crate::settings::Settings;
use serde_json::{json, Map, Value};

const MAX_CHARS: usize = 300;

fn check_run(raw: &str) -> Result<String, String> {
    if raw.len() == 12 && raw.chars().all(|c| c.is_ascii_hexdigit()) {
        Ok(raw.to_string())
    } else {
        Err("That isn't a request Bubs knows.".into())
    }
}

/// "global" (every chat) or "project:<12 hex>".
fn check_scope(raw: &str) -> Result<String, String> {
    if raw == "global" {
        return Ok(raw.into());
    }
    match raw.strip_prefix("project:") {
        Some(id) if id.len() == 12 && id.chars().all(|c| c.is_ascii_hexdigit()) => Ok(raw.into()),
        _ => Err("A memory is for every chat or for one project.".into()),
    }
}

fn check_text(raw: &Value) -> Result<String, String> {
    let t = raw.as_str().map(|s| s.split_whitespace().collect::<Vec<_>>().join(" ")).unwrap_or_default();
    if t.is_empty() {
        return Err("Say what Bubs should remember.".into());
    }
    if t.chars().count() > MAX_CHARS {
        return Err(format!("Keep a memory to one sentence (up to {MAX_CHARS} letters)."));
    }
    Ok(t)
}

fn check_id(v: &Value) -> Result<u64, String> {
    v.as_u64().filter(|n| *n > 0 && *n < 1 << 53).ok_or_else(|| "That memory isn't one Bubs knows.".into())
}

fn slim(m: &Value) -> Value {
    let scope = m["scope"].as_str().unwrap_or("global");
    json!({
        "id": m["id"].as_u64().unwrap_or(0),
        "category": clip(m["category"].as_str().unwrap_or("fact"), 20),
        "content": clip(m["content"].as_str().unwrap_or(""), MAX_CHARS + 1),
        "scope": if check_scope(scope).is_ok() { scope } else { "global" },
        "run": m["run"].as_str().filter(|r| check_run(r).is_ok()),
        "created_at": clip(m["created_at"].as_str().unwrap_or(""), 40),
        "used": m["used"].as_u64().unwrap_or(0),
    })
}

fn slim_list(v: &Value, key: &str) -> Value {
    Value::Array(v[key].as_array().map(|l| l.iter().take(500).map(slim).collect()).unwrap_or_default())
}

/// The answer the card sends, checked: {"keep": [{"id", "content"?, "scope"?}], "drop": [id], "add": [{"content", "scope"?}]}.
pub fn check_answer(run: Option<&str>, body: &Value) -> Result<Value, String> {
    let mut out = Map::new();
    if let Some(r) = run {
        out.insert("run".into(), json!(check_run(r)?));
    }
    let mut keep = vec![];
    for k in body["keep"].as_array().into_iter().flatten().take(20) {
        let mut o = Map::new();
        o.insert("id".into(), json!(check_id(&k["id"])?));
        if !k["content"].is_null() {
            o.insert("content".into(), json!(check_text(&k["content"])?));
        }
        if let Some(sc) = k["scope"].as_str() {
            o.insert("scope".into(), json!(check_scope(sc)?));
        }
        keep.push(Value::Object(o));
    }
    let drop = body["drop"].as_array().into_iter().flatten().take(20).map(check_id).collect::<Result<Vec<_>, _>>()?;
    let mut add = vec![];
    for a in body["add"].as_array().into_iter().flatten().take(5) {
        let mut o = Map::new();
        o.insert("content".into(), json!(check_text(&a["content"])?));
        if let Some(sc) = a["scope"].as_str() {
            o.insert("scope".into(), json!(check_scope(sc)?));
        }
        add.push(Value::Object(o));
    }
    out.insert("keep".into(), json!(keep));
    out.insert("drop".into(), json!(drop));
    out.insert("add".into(), json!(add));
    Ok(Value::Object(out))
}

/// Offers waiting for an answer, for the cards under finished requests.
pub async fn offers(s: &Settings) -> Result<Value, String> {
    let v = call(s, "GET", "/api/memory-offers", None, 10).await?;
    Ok(slim_list(&v, "offers"))
}

pub async fn answer(s: &Settings, run: Option<&str>, body: &Value) -> Result<Value, String> {
    let v = call(s, "POST", "/api/memory-offers", Some(check_answer(run, body)?), 15).await?;
    let refused: Vec<Value> = v["refused"].as_array().into_iter().flatten().take(10)
        .map(|r| json!(clip(r["why"].as_str().unwrap_or(""), 200))).collect();
    Ok(json!({"kept": v["kept"].as_array().map(|l| l.len()).unwrap_or(0) + v["added"].as_array().map(|l| l.len()).unwrap_or(0),
              "refused": refused}))
}

/// What Bubs remembers and uses, and whether it offers at all.
pub async fn kept(s: &Settings) -> Result<Value, String> {
    let v = call(s, "GET", "/api/memory-kept", None, 10).await?;
    Ok(json!({"memories": slim_list(&v, "memories"), "offers_on": v["offers_on"].as_bool().unwrap_or(true),
              "memory_on": v["memory_on"].as_bool().unwrap_or(true)}))
}

pub async fn edit(s: &Settings, id: u64, content: Option<Value>, scope: Option<String>) -> Result<Value, String> {
    let id = check_id(&json!(id))?;
    let mut body = Map::new();
    if let Some(c) = content {
        body.insert("content".into(), json!(check_text(&c)?));
    }
    if let Some(sc) = scope {
        body.insert("scope".into(), json!(check_scope(&sc)?));
    }
    Ok(slim(&call(s, "PATCH", &format!("/api/memory-kept/{id}"), Some(Value::Object(body)), 10).await?))
}

pub async fn forget(s: &Settings, id: u64) -> Result<(), String> {
    let id = check_id(&json!(id))?;
    call(s, "DELETE", &format!("/api/memory/{id}"), None, 15).await.map(|_| ())
}

/// "offers": ask at the end of a request (or never); "memory": use what's kept at all.
pub async fn set(s: &Settings, what: &str, on: bool) -> Result<Value, String> {
    let key = match what {
        "offers" => "memory_offers",
        "memory" => "memory_enabled",
        _ => return Err("Bubs doesn't know that memory setting.".into()),
    };
    let mut body = Map::new();
    body.insert(key.into(), json!(on));
    call(s, "PUT", "/api/memory-settings", Some(Value::Object(body)), 10).await?;
    kept(s).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn answers_are_checked() {
        let ok = check_answer(Some("abcdef012345"), &json!({"keep": [{"id": 3, "content": "  Use   tabs ", "scope": "global"}],
                                                             "drop": [4], "add": [{"content": "Shop opens at 8"}]})).unwrap();
        assert_eq!(ok["keep"][0]["content"], "Use tabs");
        assert_eq!(ok["drop"], json!([4]));
        assert!(check_answer(Some("../etc"), &json!({})).is_err());
        assert!(check_answer(None, &json!({"keep": [{"id": "1"}]})).is_err());
        assert!(check_answer(None, &json!({"keep": [{"id": 1, "scope": "everywhere"}]})).is_err());
        assert!(check_answer(None, &json!({"add": [{"content": "x".repeat(400)}]})).is_err());
        assert!(check_answer(None, &json!({"add": [{"content": "   "}]})).is_err());
        assert!(check_answer(None, &json!({"drop": [-1]})).is_err());
    }

    #[test]
    fn scopes() {
        assert!(check_scope("global").is_ok());
        assert!(check_scope("project:0123456789ab").is_ok());
        assert!(check_scope("project:../x").is_err());
    }

    #[test]
    fn slim_drops_odd_fields() {
        let m = slim(&json!({"id": 5, "content": "x".repeat(2000), "scope": "weird", "run": "not a run", "secret": 1}));
        assert_eq!(m["scope"], "global");
        assert!(m["run"].is_null());
        assert!(m.get("secret").is_none());
        assert!(m["content"].as_str().unwrap().chars().count() <= MAX_CHARS + 2);
    }
}
