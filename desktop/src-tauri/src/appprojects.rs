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
    if let Some(t) = o.get("tech") {
        // The answer to "which technology?" (app 2.0.0b33): null forgets it, so the next build asks again.
        let v = if t.is_null() { Value::Null } else { check_tech(t)? };
        out.insert("tech".into(), v);
    }
    Ok(Value::Object(out))
}

/// Ids the technology question offers (app 2.0.0b33), plus "auto" (You choose) and "other" (typed).
pub const TECH_IDS: &[&str] = &["node-sqlite", "nextjs-postgres", "django", "fastapi", "laravel", "react-vite", "static", "auto", "other"];

/// An answer to the technology question: {"choice", "text"?, "learn"?, "remember"?}. The app checks it again.
/// Looks the same card offers (app 2.0.0b35).
pub const STYLE_IDS: &[&str] = &["custom", "material", "apple", "astryx"];
/// Where a built app keeps its data (app 2.0.0b46): SQLite (the default) or PostgreSQL, and Redis as an optional cache.
pub const DB_IDS: &[&str] = &["sqlite", "postgres"];
pub const CACHE_IDS: &[&str] = &["none", "redis"];

pub fn check_tech(t: &Value) -> Result<Value, String> {
    let choice = t["choice"].as_str().or_else(|| t["id"].as_str()).unwrap_or("");
    if !TECH_IDS.contains(&choice) {
        return Err("Pick one of the technologies Bubs offers, or type another.".into());
    }
    let mut out = json!({"choice": choice});
    if choice == "other" {
        let text = t["text"].as_str().or_else(|| t["label"].as_str()).unwrap_or("").split_whitespace().collect::<Vec<_>>().join(" ");
        if text.is_empty() || text.chars().count() > 120 {
            return Err("Type the technology to use (up to 120 letters), for example SvelteKit + SQLite.".into());
        }
        out["text"] = json!(text);
    }
    for k in ["learn", "remember"] {
        if let Some(b) = t[k].as_bool() {
            out[k] = json!(b);
        }
    }
    // The look (app 2.0.0b35), asked on the same card and kept with the technology.
    if let Some(s) = t["style"].as_str() {
        if !STYLE_IDS.contains(&s) {
            return Err("Pick one of the looks Bubs offers.".into());
        }
        out["style"] = json!(s);
    }
    if let Some(d) = t["db"].as_str() {
        if !DB_IDS.contains(&d) {
            return Err("Pick SQLite or PostgreSQL for the data.".into());
        }
        out["db"] = json!(d);
    }
    if let Some(c) = t["cache"].as_str() {
        if !CACHE_IDS.contains(&c) {
            return Err("Pick no cache or Redis.".into());
        }
        out["cache"] = json!(c);
    }
    // Payments, email and WhatsApp (app 2.0.0b54), asked on the same card too.
    if !t["services"].is_null() {
        out["services"] = check_services(&t["services"])?;
    }
    Ok(out)
}

/// The services parts and the ids each offers (app 2.0.0b54). The app checks them again.
pub const SERVICE_IDS: &[(&str, &[&str])] = &[
    ("payments", &["none", "razorpay", "stripe", "both"]),
    ("email", &["none", "resend", "smtp"]),
    ("whatsapp", &["none", "link", "cloud"]),
];

pub fn check_services(v: &Value) -> Result<Value, String> {
    let Some(o) = v.as_object() else { return Err("Pick the app's services from the choices Bubs offers.".into()) };
    let mut out = Map::new();
    for (k, val) in o {
        let Some((_, ids)) = SERVICE_IDS.iter().find(|(p, _)| p == k) else {
            return Err("Pick the app's services from the choices Bubs offers.".into());
        };
        let id = val.as_str().unwrap_or("");
        if !ids.contains(&id) {
            return Err("Pick the app's services from the choices Bubs offers.".into());
        }
        out.insert(k.clone(), json!(id));
    }
    Ok(Value::Object(out))
}

fn slim_services_part(q: &Value) -> Value {
    let parts = q["parts"].as_array().map(|l| l.iter().take(3).filter_map(|p| {
        let pid = p["id"].as_str().unwrap_or("");
        let (_, ids) = SERVICE_IDS.iter().find(|(k, _)| *k == pid)?;
        Some(json!({
            "id": pid,
            "label": clip(p["label"].as_str().unwrap_or(""), 40),
            "options": Value::Array(p["options"].as_array().map(|os| os.iter().take(6)
                .filter(|o| ids.contains(&o["id"].as_str().unwrap_or("")))
                .map(|o| json!({
                    "id": o["id"].as_str().unwrap_or(""),
                    "label": clip(o["label"].as_str().unwrap_or(""), 60),
                    "why": clip(o["why"].as_str().unwrap_or(""), 200),
                    "recommended": o["recommended"].as_bool().unwrap_or(false),
                })).collect()).unwrap_or_default()),
        }))
    }).collect::<Vec<_>>()).unwrap_or_default();
    if parts.is_empty() {
        return Value::Null;
    }
    json!({"question": clip(q["question"].as_str().unwrap_or("Which services should the app use?"), 200),
           "note": clip(q["note"].as_str().unwrap_or(""), 300),
           "parts": parts})
}

/// The question the app asks before a build, trimmed to what the page draws.
pub fn slim_ask(q: &Value) -> Value {
    let opt = |o: &Value| json!({
        "id": clip(o["id"].as_str().unwrap_or(""), 40),
        "label": clip(o["label"].as_str().unwrap_or(""), 120),
        "why": clip(o["why"].as_str().unwrap_or(""), 300),
        "runs": o["runs"].as_bool().unwrap_or(false),
        "recommended": o["recommended"].as_bool().unwrap_or(false),
        "learn": o["learn"].as_bool().unwrap_or(false),
    });
    let list = |k: &str| Value::Array(q[k].as_array().map(|l| l.iter().take(10).map(opt).collect()).unwrap_or_default());
    json!({
        "kind": if q["kind"].as_str() == Some("learn") { "learn" } else { "tech" },
        "question": clip(q["question"].as_str().unwrap_or("Which technology should the team build this with?"), 300),
        "options": list("options"),
        "more": list("more"),
        "can_learn": q["can_learn"].as_bool().unwrap_or(false),
        "learn_note": clip(q["learn_note"].as_str().unwrap_or(""), 400),
        "tech": opt(&q["tech"]),
        "answer": check_tech(&q["answer"]).unwrap_or(Value::Null),
        "style_question": clip(q["style_question"].as_str().unwrap_or("And which look?"), 200),
        "styles": Value::Array(q["styles"].as_array().map(|l| l.iter().take(8)
            .filter(|s| STYLE_IDS.contains(&s["id"].as_str().unwrap_or("")))
            .map(|s| json!({
                "id": s["id"].as_str().unwrap_or(""),
                "label": clip(s["label"].as_str().unwrap_or(""), 80),
                "why": clip(s["why"].as_str().unwrap_or(""), 200),
                "recommended": s["recommended"].as_bool().unwrap_or(false),
            })).collect()).unwrap_or_default()),
        "services": slim_services_part(&q["services"]),
        "data": slim_data(&q["data"]),
    })
}

/// The data part of the card (app 2.0.0b46): databases and caches, only the ids Bubs knows.
fn slim_data(d: &Value) -> Value {
    if !d.is_object() {
        return Value::Null;
    }
    let pick = |k: &str, ids: &[&str]| Value::Array(d[k].as_array().map(|l| l.iter().take(6)
        .filter(|o| ids.contains(&o["id"].as_str().unwrap_or("")))
        .map(|o| json!({
            "id": o["id"].as_str().unwrap_or(""),
            "label": clip(o["label"].as_str().unwrap_or(""), 80),
            "why": clip(o["why"].as_str().unwrap_or(""), 200),
            "test_note": clip(o["test_note"].as_str().unwrap_or(""), 300),
            "recommended": o["recommended"].as_bool().unwrap_or(false),
        })).collect()).unwrap_or_default());
    json!({
        "question": clip(d["question"].as_str().unwrap_or("Where does it keep its data?"), 200),
        "databases": pick("databases", DB_IDS),
        "caches": pick("caches", CACHE_IDS),
        "no_data_for": Value::Array(d["no_data_for"].as_array().map(|l| l.iter().take(10)
            .filter_map(|v| v.as_str().filter(|v| TECH_IDS.contains(v)).map(|v| json!(v))).collect()).unwrap_or_default()),
    })
}

pub async fn tech_list(s: &Settings) -> Result<Value, String> {
    let v = call(s, "GET", "/api/tech", None, 10).await?;
    Ok(Value::Array(v.as_array().map(|l| l.iter().take(20).map(|o| json!({
        "id": clip(o["id"].as_str().unwrap_or(""), 40),
        "label": clip(o["label"].as_str().unwrap_or(""), 120),
        "why": clip(o["why"].as_str().unwrap_or(""), 300),
    })).collect()).unwrap_or_default()))
}

pub fn check_skill_id(raw: &str) -> Result<String, String> {
    check_project_id(raw).map_err(|_| "That isn't a skill Bubs learned.".into())
}

fn slim_skill(k: &Value) -> Value {
    json!({
        "id": k["id"].as_str().unwrap_or(""),
        "label": clip(k["label"].as_str().unwrap_or(""), 120),
        "status": if k["status"].as_str() == Some("kept") { "kept" } else { "pending" },
        "sources": Value::Array(k["sources"].as_array().map(|l| l.iter().take(20)
            .filter_map(|u| u.as_str().filter(|u| u.starts_with("https://") || u.starts_with("http://")).map(|u| json!(clip(u, 300)))).collect()).unwrap_or_default()),
        "created_at": k["created_at"].as_str().unwrap_or(""),
        "run_id": k["run_id"].as_str().filter(|r| r.len() <= 64 && r.chars().all(|c| c.is_ascii_alphanumeric())),
        "chars": k["chars"].as_u64().or_else(|| k["body"].as_str().map(|b| b.chars().count() as u64)).unwrap_or(0),
        "body": k["body"].as_str().map(|b| clip(b, 20_000)),
    })
}

/// Skills Bubs learned from the web (app 2.0.0b33). Pending ones are used again only once kept.
pub async fn learned_skills(s: &Settings) -> Result<Value, String> {
    let v = call(s, "GET", "/api/skills/learned", None, 10).await?;
    Ok(Value::Array(v.as_array().map(|l| l.iter().take(100).map(slim_skill).collect()).unwrap_or_default()))
}

pub async fn learned_skill(s: &Settings, id: &str) -> Result<Value, String> {
    let id = check_skill_id(id)?;
    Ok(slim_skill(&call(s, "GET", &format!("/api/skills/learned/{id}"), None, 10).await?))
}

pub async fn keep_skill(s: &Settings, id: &str, keep: bool) -> Result<(), String> {
    let id = check_skill_id(id)?;
    if keep {
        call(s, "POST", &format!("/api/skills/learned/{id}/keep"), Some(json!({})), 10).await?;
    } else {
        call(s, "DELETE", &format!("/api/skills/learned/{id}"), None, 10).await?;
    }
    Ok(())
}

// ---------------------------------------------------------------- the Skills page (app 2.0.0b45)
// What the app sends is checked and trimmed here like everything else from it: names, words and ids only.

/// A pack or role id from the page or the app: `own:` and lower-case words with dashes.
pub fn check_pack_id(raw: &str) -> Result<String, String> {
    if let Some(slug) = raw.strip_prefix("inst:") {
        // An installed skill (Find more skills): its folder name, which may start with a digit.
        return crate::skillfind::check_slug(slug).map(|_| raw.to_string()).map_err(|_| "That isn't a skill Bubs knows.".into());
    }
    let body = raw.strip_prefix("own:").unwrap_or(raw);
    let ok = !body.is_empty() && body.len() <= 90 && body.starts_with(|c: char| c.is_ascii_lowercase())
        && body.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
    if ok { Ok(raw.to_string()) } else { Err("That isn't a skill Bubs knows.".into()) }
}

fn slim_pack(k: &Value) -> Option<Value> {
    let id = check_pack_id(k["id"].as_str().unwrap_or("")).ok()?;
    let kind = k["kind"].as_str().filter(|x| ["core", "topic", "own", "installed"].contains(x))?;
    Some(json!({
        "id": id, "kind": kind,
        "title": clip(k["title"].as_str().unwrap_or(""), 80),
        "words": Value::Array(k["words"].as_array().map(|w| w.iter().take(40).filter_map(Value::as_str).map(|w| json!(clip(w, 30)))
            .collect()).unwrap_or_default()),
        "summary": clip(k["summary"].as_str().unwrap_or(""), 300),
        "credit": clip(k["credit"].as_str().unwrap_or(""), 300),
        "chars": k["chars"].as_u64().unwrap_or(0),
        "off": k["off"].as_bool().unwrap_or(false),
        "slug": k["slug"].as_str().map(|x| clip(x, 48)),
    }))
}

pub async fn skills_page(s: &Settings, runs: &[String]) -> Result<Value, String> {
    let ids: Vec<String> = runs.iter().filter(|r| r.len() <= 64 && r.chars().all(|c| c.is_ascii_alphanumeric())).take(20).cloned().collect();
    let v = call(s, "GET", &format!("/api/skills?runs={}", ids.join(",")), None, 10).await?;
    let roles = v["roles"].as_array().map(|l| l.iter().take(80).filter_map(|r| {
        let id = check_pack_id(r["id"].as_str().unwrap_or("")).ok()?;
        Some(json!({
            "id": id,
            "name": clip(r["name"].as_str().unwrap_or(""), 60),
            "team": clip(r["team"].as_str().unwrap_or(""), 30),
            "does": clip(r["does"].as_str().unwrap_or(""), 300),
            "custom": r["custom"].as_bool().unwrap_or(false),
            "packs": Value::Array(r["packs"].as_array().map(|p| p.iter().take(40).filter_map(slim_pack).collect()).unwrap_or_default()),
            "used": Value::Array(r["used"].as_array().map(|u| u.iter().take(40).filter_map(Value::as_str)
                .filter_map(|x| check_pack_id(x).ok()).map(Value::from).collect()).unwrap_or_default()),
        }))
    }).collect::<Vec<_>>()).unwrap_or_default();
    let learned = v["learned"].as_array().map(|l| l.iter().take(100).map(slim_skill).collect::<Vec<_>>()).unwrap_or_default();
    // Skills the person installed from Find more skills: the same slim pack, plus where it came from.
    let installed = v["installed"].as_array().map(|l| l.iter().take(60).filter_map(|k| {
        let mut p = slim_pack(k)?;
        p["repo"] = json!(clip(k["repo"].as_str().unwrap_or(""), 201));
        p["sha"] = json!(clip(k["sha"].as_str().unwrap_or(""), 40));
        p["licence"] = json!(k["licence"].as_str().map(|x| clip(x, 40)));
        p["own_terms"] = json!(k["own_terms"].as_bool().unwrap_or(false));
        p["scope"] = if k["scope"].is_string() { json!("all") } else {
            Value::Array(k["scope"].as_array().map(|a| a.iter().take(50).filter_map(Value::as_str).map(|x| json!(clip(x, 64))).collect()).unwrap_or_default())
        };
        p["used"] = json!(k["used"].as_bool().unwrap_or(false));
        Some(p)
    }).collect::<Vec<_>>()).unwrap_or_default();
    Ok(json!({"roles": roles, "learned": learned, "installed": installed}))
}

pub async fn skill_pack(s: &Settings, id: &str) -> Result<Value, String> {
    let id = check_pack_id(id)?;
    let v = call(s, "GET", &format!("/api/skills/packs/{id}"), None, 10).await?;
    let mut out = slim_pack(&json!({"id": id, "kind": v["kind"], "title": v["title"], "words": v["words"], "credit": v["credit"]}))
        .ok_or("That isn't a skill Bubs knows.")?;
    out["text"] = json!(clip(v["text"].as_str().unwrap_or(""), 20_000));
    out["role"] = json!(check_pack_id(v["role"].as_str().unwrap_or("")).unwrap_or_default());
    Ok(out)
}

pub async fn skill_off(s: &Settings, id: &str, off: bool) -> Result<(), String> {
    let id = check_pack_id(id)?;
    call(s, "PUT", "/api/skills/off", Some(json!({"pack": id, "off": off})), 10).await?;
    Ok(())
}

pub async fn own_skill_save(s: &Settings, role: &str, title: &str, text: &str, slug: Option<&str>) -> Result<Value, String> {
    let role = check_pack_id(role)?;
    if role.starts_with("own:") { return Err("That isn't a teammate Bubs knows.".into()); }
    if title.chars().count() > 80 || text.chars().count() > 4000 {
        return Err("Keep a skill under 4000 characters: it is sent with every task of that teammate.".into());
    }
    let slug = slug.map(check_pack_id).transpose()?;
    let v = call(s, "POST", &format!("/api/skills/own/{role}"), Some(json!({"title": title, "text": text, "slug": slug})), 10).await?;
    Ok(json!({"id": check_pack_id(v["id"].as_str().unwrap_or(""))?}))
}

pub async fn own_skill_delete(s: &Settings, role: &str, slug: &str) -> Result<(), String> {
    let role = check_pack_id(role)?;
    let slug = check_pack_id(slug)?;
    call(s, "DELETE", &format!("/api/skills/own/{role}/{slug}"), None, 10).await?;
    Ok(())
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
        "PUT" => c.put(&url),
        "DELETE" => c.delete(&url),
        _ => return Err("unknown method".into()),
    };
    let mut rq = rq.header("accept", "application/json").header("x-bubs-token", &token)
        .header("x-bubs-person", crate::backend::person());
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
        "tech": if p["tech"].is_object() { json!({"id": clip(p["tech"]["id"].as_str().unwrap_or(""), 40),
                                                   "label": clip(p["tech"]["label"].as_str().unwrap_or(""), 120),
                                                   "style": p["tech"]["style"].as_str().filter(|s| STYLE_IDS.contains(s)),
                                                   "services": check_services(&p["tech"]["services"]).ok()}) } else { Value::Null },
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
    fn tech_answers_are_checked() {
        assert_eq!(check_tech(&json!({"choice": "django", "remember": true, "extra": 1})).unwrap(),
                   json!({"choice": "django", "remember": true}));
        assert_eq!(check_tech(&json!({"choice": "other", "text": "  SvelteKit   + SQLite "})).unwrap()["text"], "SvelteKit + SQLite");
        assert_eq!(check_tech(&json!({"choice": "django", "style": "apple"})).unwrap()["style"], "apple");
        assert!(check_tech(&json!({"choice": "django", "style": "neon"})).is_err());
        let d = check_tech(&json!({"choice": "django", "db": "postgres", "cache": "redis"})).unwrap();
        assert_eq!((d["db"].as_str(), d["cache"].as_str()), (Some("postgres"), Some("redis")));
        assert!(check_tech(&json!({"choice": "django", "db": "mongodb"})).is_err());
        assert!(check_tech(&json!({"choice": "django", "cache": "memcached"})).is_err());
        let q = slim_ask(&json!({"kind": "tech", "data": {"databases": [{"id": "postgres", "label": "PostgreSQL", "test_note": "n"}, {"id": "evil"}], "caches": [{"id": "redis", "label": "Redis"}], "no_data_for": ["static", "nope"]}}));
        assert_eq!(q["data"]["databases"].as_array().unwrap().len(), 1);
        assert_eq!(q["data"]["no_data_for"], json!(["static"]));
        let q = slim_ask(&json!({"kind": "tech", "styles": [{"id": "material", "label": "Material", "why": "w", "recommended": true}, {"id": "evil", "label": "x"}]}));
        assert_eq!(q["styles"].as_array().unwrap().len(), 1);
        for bad in [json!({"choice": "cobol"}), json!({"choice": "other", "text": " "}), json!("django"),
                    json!({"choice": "other", "text": "x".repeat(121)})] {
            assert!(check_tech(&bad).is_err(), "{bad}");
        }
        let p = check_project(&json!({"tech": {"id": "auto"}})).unwrap();
        assert_eq!(p["tech"]["choice"], "auto");
        assert!(check_project(&json!({"tech": null})).unwrap()["tech"].is_null());
        let p = slim_project(&json!({"id": "0123456789ab", "name": "Cafe", "permissions": {}, "tech": {"id": "django", "label": "Python + Django + SQLite"}}));
        assert_eq!(p["tech"]["id"], "django");
        let q = slim_ask(&json!({"kind": "learn", "tech": {"id": "other", "label": "SvelteKit"}, "answer": {"choice": "other", "text": "SvelteKit"}}));
        assert_eq!((q["kind"].as_str(), q["answer"]["text"].as_str()), (Some("learn"), Some("SvelteKit")));
        let k = slim_skill(&json!({"id": "0123456789ab", "label": "Hono", "status": "kept", "sources": ["https://hono.dev", "javascript:x"], "body": "# Hono"}));
        assert_eq!(k["sources"], json!(["https://hono.dev"]));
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
