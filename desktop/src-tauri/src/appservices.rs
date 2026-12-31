//! The Services panel of a project (app 2.0.0b54): keys for the payments, email and WhatsApp of the apps
//! Bubs builds. Keys go from the page to the engine, which keeps them outside every project folder; what
//! comes back is names, whether each is set and the last 4 characters, never a key. Going live is the
//! person's own press, with words and a tick, and the engine checks it again.

use crate::appprojects::{call, check_project_id};
use crate::backend::clip;
use crate::settings::Settings;
use serde_json::{json, Map, Value};

pub const PROVIDERS: &[(&str, &[&str])] = &[
    ("stripe", &["STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"]),
    ("razorpay", &["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"]),
    ("resend", &["RESEND_API_KEY", "EMAIL_FROM"]),
    ("smtp", &["SMTP_URL", "EMAIL_FROM"]),
    ("link", &["WHATSAPP_NUMBER"]),
    ("cloud", &["WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_NUMBER"]),
];
pub const CONFIRM: &str = "I understand";

fn names(provider: &str) -> Result<&'static [&'static str], String> {
    PROVIDERS.iter().find(|(p, _)| *p == provider).map(|(_, n)| *n).ok_or_else(|| "That isn't a service Bubs offers.".to_string())
}

/// Keys typed in the panel: only this provider's names, one line each, up to 600 characters. "" removes one.
pub fn check_keys(provider: &str, mode: &str, values: &Value) -> Result<Value, String> {
    let allowed = names(provider)?;
    if mode != "test" && mode != "live" {
        return Err("Keys are saved as test keys or live keys.".into());
    }
    let Some(o) = values.as_object() else { return Err("Type at least one key.".into()) };
    if o.is_empty() {
        return Err("Type at least one key.".into());
    }
    let mut out = Map::new();
    for (k, v) in o {
        if !allowed.contains(&k.as_str()) {
            return Err(format!("{} isn't a key for this service.", clip(k, 40)));
        }
        let v = v.as_str().unwrap_or("").trim();
        if v.chars().count() > 600 || v.contains(['\n', '\r', '\0']) {
            return Err(format!("{k} must be one line of up to 600 characters."));
        }
        out.insert(k.clone(), json!(v));
    }
    Ok(json!({"provider": provider, "mode": mode, "values": Value::Object(out)}))
}

pub fn check_live(provider: &str, confirm: &str, tested: bool) -> Result<Value, String> {
    names(provider)?;
    if provider == "link" {
        return Err("The chat link sends nothing, so it has no live mode.".into());
    }
    if confirm != CONFIRM {
        return Err(format!("Type \"{CONFIRM}\" to go live."));
    }
    if !tested {
        return Err("Try it in test mode on the public address first, then tick that you did.".into());
    }
    Ok(json!({"provider": provider, "confirm": confirm, "tested": true}))
}

pub fn check_address(url: &str) -> Result<Value, String> {
    let u = url.trim();
    if u.is_empty() {
        return Ok(json!({"public_url": Value::Null}));
    }
    if !u.starts_with("https://") || u.len() > 300 || u.contains(char::is_whitespace) {
        return Err("The public address must start with https://".into());
    }
    Ok(json!({"public_url": u}))
}

/// The engine's answer, trimmed to what the panel draws. Never carries a key: the engine masks them and this
/// keeps only the masked text.
pub fn slim(v: &Value) -> Value {
    let provs = v["providers"].as_array().map(|l| l.iter().take(8).filter_map(|p| {
        let id = p["id"].as_str().unwrap_or("");
        let allowed = names(id).ok()?;
        let keys = |m: &str| Value::Array(p["keys"][m].as_array().map(|ks| ks.iter().take(8)
            .filter(|k| allowed.contains(&k["name"].as_str().unwrap_or("")))
            .map(|k| json!({"name": k["name"].as_str().unwrap_or(""), "set": k["set"].as_bool().unwrap_or(false),
                            "shown": clip(k["shown"].as_str().unwrap_or(""), 80)})).collect()).unwrap_or_default());
        let words = |k: &str| Value::Array(p[k].as_array().map(|l| l.iter().take(8)
            .map(|x| json!(clip(x.as_str().unwrap_or(""), 200))).collect()).unwrap_or_default());
        Some(json!({
            "id": id,
            "part": clip(p["part"].as_str().unwrap_or(""), 20),
            "mode": match p["mode"].as_str() { Some("live") => "live", Some("on") => "on", _ => "test" },
            "keys": {"test": keys("test"), "live": keys("live")},
            "missing_test": words("missing_test"),
            "live_blockers": words("live_blockers"),
            "webhook": p["webhook"].as_str().map(|s| clip(s, 300)),
        }))
    }).collect::<Vec<_>>()).unwrap_or_default();
    json!({
        "where": clip(v["where"].as_str().unwrap_or(""), 120),
        "public_url": v["public_url"].as_str().map(|s| clip(s, 300)),
        "chosen": crate::appprojects::check_services(&v["chosen"]).ok(),
        "providers": provs,
    })
}

pub async fn view(s: &Settings, id: &str) -> Result<Value, String> {
    let id = check_project_id(id)?;
    Ok(slim(&call(s, "GET", &format!("/api/projects/{id}/services"), None, 15).await?))
}

pub async fn save_keys(s: &Settings, id: &str, provider: &str, mode: &str, values: &Value) -> Result<Value, String> {
    let id = check_project_id(id)?;
    let body = check_keys(provider, mode, values)?;
    Ok(slim(&call(s, "PUT", &format!("/api/projects/{id}/services/keys"), Some(body), 15).await?))
}

pub async fn go_live(s: &Settings, id: &str, provider: &str, confirm: &str, tested: bool) -> Result<Value, String> {
    let id = check_project_id(id)?;
    let body = check_live(provider, confirm, tested)?;
    Ok(slim(&call(s, "POST", &format!("/api/projects/{id}/services/live"), Some(body), 15).await?))
}

pub async fn back_to_test(s: &Settings, id: &str, provider: &str) -> Result<Value, String> {
    let id = check_project_id(id)?;
    names(provider)?;
    Ok(slim(&call(s, "POST", &format!("/api/projects/{id}/services/test"), Some(json!({"provider": provider})), 15).await?))
}

pub async fn set_address(s: &Settings, id: &str, url: &str) -> Result<Value, String> {
    let id = check_project_id(id)?;
    let body = check_address(url)?;
    Ok(slim(&call(s, "PUT", &format!("/api/projects/{id}/services/address"), Some(body), 15).await?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keys_are_checked_before_they_leave_the_page() {
        assert!(check_keys("stripe", "test", &json!({"STRIPE_SECRET_KEY": "sk_test_x"})).is_ok());
        assert!(check_keys("stripe", "test", &json!({"RAZORPAY_KEY_ID": "x"})).is_err());
        assert!(check_keys("paypal", "test", &json!({"X": "x"})).is_err());
        assert!(check_keys("stripe", "prod", &json!({"STRIPE_SECRET_KEY": "x"})).is_err());
        assert!(check_keys("stripe", "test", &json!({"STRIPE_SECRET_KEY": "a\nb"})).is_err());
        assert!(check_keys("stripe", "test", &json!({})).is_err());
    }

    #[test]
    fn going_live_needs_the_words_and_the_tick() {
        assert!(check_live("razorpay", "I understand", true).is_ok());
        assert!(check_live("razorpay", "ok", true).is_err());
        assert!(check_live("razorpay", "I understand", false).is_err());
        assert!(check_live("link", "I understand", true).is_err());
        assert!(check_address("http://x.example").is_err());
        assert_eq!(check_address("").unwrap()["public_url"], Value::Null);
    }

    #[test]
    fn the_answer_keeps_only_masked_text() {
        let v = slim(&json!({"where": "a file", "providers": [{"id": "stripe", "part": "payments", "mode": "live",
            "keys": {"test": [{"name": "STRIPE_SECRET_KEY", "set": true, "shown": "sk_test_\u{2022}\u{2022}\u{2022}\u{2022}abcd", "value": "LEAK"},
                              {"name": "EVIL", "set": true, "shown": "x"}], "live": []},
            "live_blockers": [], "missing_test": []}, {"id": "nope"}]}));
        assert_eq!(v["providers"].as_array().unwrap().len(), 1);
        assert_eq!(v["providers"][0]["mode"], "live");
        assert_eq!(v["providers"][0]["keys"]["test"].as_array().unwrap().len(), 1);
        assert!(!v.to_string().contains("LEAK"));
    }
}
