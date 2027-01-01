//! Scheduled jobs (Bubs app 2.0.0b63): the Jobs page's calls to the engine. A job is a request the Bubs app
//! starts on its own at set times, inside its own cost limit, while Bubs is open. The engine keeps and checks
//! them (bubs_core/jobs.py); this file only passes checked ids and fields through, and trims what comes back.

use crate::appprojects::{call, check_project_id};
use crate::backend::clip;
use crate::settings::Settings;
use serde_json::{json, Map, Value};

pub fn check_job_id(raw: &str) -> Result<String, String> {
    if raw.len() == 12 && raw.chars().all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase()) {
        Ok(raw.to_string())
    } else {
        Err("That isn't a job Bubs knows.".into())
    }
}

fn slim_history(h: &Value) -> Value {
    json!({
        "due_at": h["due_at"].as_str().map(|x| clip(x, 40)),
        "at": clip(h["at"].as_str().unwrap_or(""), 40),
        "outcome": clip(h["outcome"].as_str().unwrap_or(""), 20),
        "run_id": h["run_id"].as_str().map(|x| clip(x, 64)),
        "run_status": h["run_status"].as_str().map(|x| clip(x, 20)),
        "detail": h["detail"].as_str().map(|x| clip(x, 500)),
    })
}

fn slim_schedule(s: &Value) -> Value {
    let mut out = Map::new();
    for k in ["kind", "at", "on"] {
        if let Some(v) = s[k].as_str() {
            out.insert(k.into(), json!(clip(v, 20)));
        }
    }
    if let Some(n) = s["every"].as_u64() {
        out.insert("every".into(), json!(n.min(24)));
    }
    if let Some(d) = s["days"].as_array() {
        out.insert("days".into(), Value::Array(d.iter().filter_map(Value::as_u64).filter(|x| *x <= 6).map(Value::from).collect()));
    }
    Value::Object(out)
}

pub fn slim_job(j: &Value) -> Value {
    json!({
        "id": j["id"].as_str().unwrap_or(""),
        "name": clip(j["name"].as_str().unwrap_or("Job"), 80),
        "goal": clip(j["goal"].as_str().unwrap_or(""), 4000),
        "project": j["project"].as_str(),
        "size": clip(j["size"].as_str().unwrap_or("auto"), 10),
        "schedule": slim_schedule(&j["schedule"]),
        "when": clip(j["when"].as_str().unwrap_or(""), 120),
        "cost_limit": j["cost_limit"].as_f64().unwrap_or(0.0),
        "month_limit": j["month_limit"].as_f64(),
        "month_spent": j["month_spent"].as_f64().unwrap_or(0.0),
        "if_missed": clip(j["if_missed"].as_str().unwrap_or("skip"), 10),
        "enabled": j["enabled"].as_bool().unwrap_or(false),
        "paused_reason": j["paused_reason"].as_str().map(|x| clip(x, 300)),
        "next_at": j["next_at"].as_str().map(|x| clip(x, 40)),
        "history": Value::Array(j["history"].as_array().map(|l| l.iter().take(60).map(slim_history).collect()).unwrap_or_default()),
    })
}

fn slim_page(v: &Value) -> Value {
    json!({
        "jobs": Value::Array(v["jobs"].as_array().map(|l| l.iter().take(40).map(slim_job).collect()).unwrap_or_default()),
        "paused": v["paused"].as_bool().unwrap_or(false),
        "local_only": v["local_only"].as_bool().unwrap_or(false),
        "max_cost": v["max_cost"].as_f64().unwrap_or(50.0),
        "upcoming": Value::Array(v["upcoming"].as_array().map(|l| l.iter().take(40).map(|u| json!({
            "id": u["id"].as_str().unwrap_or(""), "name": clip(u["name"].as_str().unwrap_or(""), 80),
            "at": clip(u["at"].as_str().unwrap_or(""), 40)})).collect()).unwrap_or_default()),
    })
}

/// The fields a job may be saved with, in the shapes the engine accepts; anything else is left out.
pub fn job_body(j: &Value) -> Result<Value, String> {
    let mut out = Map::new();
    for k in ["name", "goal", "size", "if_missed"] {
        if let Some(v) = j[k].as_str() {
            out.insert(k.into(), json!(clip(v, if k == "goal" { 4000 } else { 80 })));
        }
    }
    if let Some(p) = j["project"].as_str() {
        out.insert("project".into(), if p.is_empty() { Value::Null } else { json!(check_project_id(p)?) });
    } else if j["project"].is_null() && j.get("project").is_some() {
        out.insert("project".into(), Value::Null);
    }
    if j["schedule"].is_object() {
        out.insert("schedule".into(), slim_schedule(&j["schedule"]));
    }
    for k in ["cost_limit", "month_limit"] {
        if let Some(n) = j[k].as_f64() {
            out.insert(k.into(), json!(n));
        } else if j.get(k).map(Value::is_null).unwrap_or(false) {
            out.insert(k.into(), Value::Null);
        }
    }
    if let Some(b) = j["enabled"].as_bool() {
        out.insert("enabled".into(), json!(b));
    }
    Ok(Value::Object(out))
}

pub async fn list(s: &Settings) -> Result<Value, String> {
    Ok(slim_page(&call(s, "GET", "/api/jobs", None, 15).await?))
}

pub async fn get(s: &Settings, id: &str) -> Result<Value, String> {
    let id = check_job_id(id)?;
    Ok(slim_job(&call(s, "GET", &format!("/api/jobs/{id}"), None, 15).await?))
}

pub async fn save(s: &Settings, id: Option<&str>, job: &Value) -> Result<Value, String> {
    let body = job_body(job)?;
    let v = match id {
        Some(id) => call(s, "PUT", &format!("/api/jobs/{}", check_job_id(id)?), Some(body), 15).await?,
        None => call(s, "POST", "/api/jobs", Some(body), 15).await?,
    };
    Ok(slim_job(&v))
}

pub async fn delete(s: &Settings, id: &str) -> Result<(), String> {
    call(s, "DELETE", &format!("/api/jobs/{}", check_job_id(id)?), None, 15).await.map(|_| ())
}

/// "Run now": planning may call the AI first, so this waits longer than a plain call.
pub async fn run_now(s: &Settings, id: &str) -> Result<Value, String> {
    let v = call(s, "POST", &format!("/api/jobs/{}/run", check_job_id(id)?), None, 300).await?;
    Ok(json!({"id": clip(v["id"].as_str().unwrap_or(""), 64)}))
}

pub async fn pause_all(s: &Settings, paused: bool) -> Result<Value, String> {
    Ok(slim_page(&call(s, "PUT", "/api/jobs-paused", Some(json!({"paused": paused})), 15).await?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ids_are_checked() {
        assert!(check_job_id("0123456789ab").is_ok());
        assert!(check_job_id("../../etc").is_err());
        assert!(check_job_id("0123456789AB").is_err());
        assert!(check_job_id("0123456789abc").is_err());
    }

    #[test]
    fn body_keeps_only_known_fields() {
        let b = job_body(&json!({"goal": "Report", "cost_limit": 0.5, "month_limit": null, "evil": 1,
                                 "schedule": {"kind": "weekly", "days": [0, 9, 3], "at": "08:00", "x": "y"}})).unwrap();
        assert_eq!(b, json!({"goal": "Report", "cost_limit": 0.5, "month_limit": null,
                             "schedule": {"kind": "weekly", "days": [0, 3], "at": "08:00"}}));
        assert!(job_body(&json!({"project": "../x"})).is_err());
        assert_eq!(job_body(&json!({"project": ""})).unwrap(), json!({"project": null}));
    }
}
