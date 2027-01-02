//! Two AIs race on one request (Bubs app 2.0.0b64). The app does the race: each racer works in its own copy of
//! the folder, a checker picks, and only the pick is copied into the person's folder (Undo takes it back).
//! Desktop only shows the race card and sends the person's presses.

use crate::appprojects::call;
use crate::backend::clip;
use crate::browsertest::check_run_id;
use serde_json::{json, Value};

/// A race id as the app makes them: 12 hex characters.
pub fn check_race_id(raw: &str) -> Result<String, String> {
    if raw.len() == 12 && raw.chars().all(|c| c.is_ascii_hexdigit()) {
        Ok(raw.to_string())
    } else {
        Err("That isn't a race Bubs knows.".into())
    }
}

fn side(raw: &str) -> Result<&'static str, String> {
    match raw {
        "a" => Ok("a"),
        "b" => Ok("b"),
        _ => Err("Pick racer A or B.".into()),
    }
}

fn word(v: &Value, allowed: &[&str], or: &str) -> String {
    let s = v.as_str().unwrap_or(or);
    if allowed.contains(&s) { s.to_string() } else { or.to_string() }
}

fn run_id(v: &Value) -> Value {
    v.as_str().and_then(|r| check_run_id(r).ok()).map(Value::from).unwrap_or(Value::Null)
}

fn racer(r: &Value) -> Value {
    let bt = &r["browser_test"];
    json!({
        "run": run_id(&r["run"]),
        "provider": clip(r["ai"]["provider"].as_str().unwrap_or(""), 40),
        "model": clip(r["ai"]["model"].as_str().unwrap_or(""), 80),
        "status": word(&r["status"], &["ok", "partial", "failed", "cancelled", "running", "waiting", "starting", "interrupted"], "starting"),
        "cost_usd": r["cost_usd"].as_f64(),
        "files": r["files"].as_u64().unwrap_or(0),
        "browser_test": if bt.is_object() { json!({"ok": bt["ok"].as_bool().unwrap_or(false), "problems": bt["problems"].as_u64().unwrap_or(0)}) } else { Value::Null },
        "security_fixes_open": r["security_fixes_open"].as_u64().unwrap_or(0),
        "checker_score": r["checker_score"].as_f64(),
        "missing": r["missing"].as_array().map(|l| l.iter().take(8).map(|m| json!(clip(m.as_str().unwrap_or(""), 200))).collect::<Vec<_>>()).unwrap_or_default(),
        "copy_kept": r["copy_kept"].as_bool().unwrap_or(false),
    })
}

/// The race, cut to what the card shows.
pub fn slim(v: &Value) -> Value {
    let pick = |k: &str| v[k].as_str().and_then(|s| side(s).ok()).map(Value::from).unwrap_or(Value::Null);
    json!({
        "id": v["id"].as_str().and_then(|r| check_race_id(r).ok()).unwrap_or_default(),
        "status": word(&v["status"], &["racing", "checking", "picked", "applied", "no-winner", "cancelled", "failed", "interrupted"], "racing"),
        "done": v["done"].as_bool().unwrap_or(false) && v["running"].is_null(),
        "a": racer(&v["racers"]["a"]),
        "b": racer(&v["racers"]["b"]),
        "winner": pick("winner"),
        "applied": pick("applied"),
        "applied_set": run_id(&v["applied_set"]),
        "by": word(&v["by"], &["facts", "checker", "cost"], ""),
        "why": clip(v["why"].as_str().unwrap_or(""), 1200),
        "ai_error": v["ai_error"].as_str().map(|e| clip(e, 200)),
        "has_folder": v["workspace"].is_string(),
        "cost_usd": v["cost_usd"].as_f64().unwrap_or(0.0),
        "checker_cost_usd": v["checker_cost_usd"].as_f64().unwrap_or(0.0),
    })
}

pub async fn view(s: &crate::settings::Settings, race: &str) -> Result<Value, String> {
    let race = check_race_id(race)?;
    Ok(slim(&call(s, "GET", &format!("/api/races/{race}"), None, 15).await?))
}

/// Copy one racer's work into the folder (the other one's is undone first, if it was in).
pub async fn pick(s: &crate::settings::Settings, race: &str, which: &str) -> Result<Value, String> {
    let race = check_race_id(race)?;
    let which = side(which)?;
    let v = call(s, "POST", &format!("/api/races/{race}/pick"), Some(json!({"side": which})), 120).await?;
    let skipped: Vec<Value> = v["skipped"].as_array().map(|l| l.iter().take(20).map(|x| json!({
        "path": clip(x["path"].as_str().unwrap_or(""), 300),
        "why": clip(x["why"].as_str().unwrap_or(""), 200),
    })).collect()).unwrap_or_default();
    Ok(json!({"copied": v["copied"].as_array().map(|l| l.len()).unwrap_or(0), "skipped": skipped, "race": slim(&v["race"])}))
}

pub async fn stop(s: &crate::settings::Settings, race: &str) -> Result<Value, String> {
    let race = check_race_id(race)?;
    call(s, "POST", &format!("/api/races/{race}/cancel"), Some(json!({})), 15).await?;
    Ok(Value::Null)
}

pub async fn delete_copies(s: &crate::settings::Settings, race: &str) -> Result<Value, String> {
    let race = check_race_id(race)?;
    call(s, "DELETE", &format!("/api/races/{race}/copies"), None, 60).await?;
    Ok(Value::Null)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ids_and_sides_are_checked() {
        assert!(check_race_id("0123456789ab").is_ok());
        for bad in ["", "../x", "0123456789abc", "0123456789az"] {
            assert!(check_race_id(bad).is_err());
        }
        assert!(side("c").is_err());
        assert_eq!(side("b").unwrap(), "b");
    }

    #[test]
    fn slim_keeps_only_known_words_and_ids() {
        let v = json!({"id": "0123456789ab", "status": "<b>", "done": true, "running": null, "winner": "b", "applied": "x",
                       "applied_set": "../../etc", "by": "checker", "why": "B handles the empty cart",
                       "workspace": "/home/me/shop", "cost_usd": 0.5,
                       "racers": {"a": {"run": "aaaaaaaaaaaa", "ai": {"provider": "anthropic", "model": "m"}, "status": "ok",
                                        "files": 3, "browser_test": {"ok": true, "problems": 0}, "missing": ["x"], "copy_kept": true},
                                  "b": {"run": "not a run", "status": "zap"}}});
        let s = slim(&v);
        assert_eq!(s["status"], "racing");
        assert_eq!(s["winner"], "b");
        assert_eq!(s["applied"], Value::Null);
        assert_eq!(s["applied_set"], Value::Null);
        assert_eq!(s["a"]["run"], "aaaaaaaaaaaa");
        assert_eq!(s["b"]["run"], Value::Null);
        assert_eq!(s["b"]["status"], "starting");
        assert_eq!(s["a"]["browser_test"]["ok"], true);
        assert_eq!(s["has_folder"], true);
        assert_eq!(s["done"], true);
    }
}
