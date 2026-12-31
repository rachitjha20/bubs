//! The browser test and Finish this (Bubs app 2.0.0b36). The app opens what a build made in a browser on this
//! computer and keeps screenshots; Desktop only shows them. Screenshots come back as data: URLs (the page's
//! CSP allows images from data: and nothing else outside the app), so the page never holds the app's token.

use crate::appprojects::call;
use crate::backend::{app_base, clip, client, describe, read_token};
use crate::settings::Settings;
use serde_json::{json, Value};
use std::time::Duration;

const MAX_SHOT: usize = 4 * 1024 * 1024;

/// A run id as the app makes them: 12 hex characters. Anything else never reaches a URL.
pub fn check_run_id(raw: &str) -> Result<String, String> {
    if raw.len() == 12 && raw.chars().all(|c| c.is_ascii_hexdigit()) {
        Ok(raw.to_string())
    } else {
        Err("That isn't a run Bubs knows.".into())
    }
}

/// A screenshot's name as the app makes them: "01-some-words.png".
pub fn check_shot(raw: &str) -> bool {
    let Some(stem) = raw.strip_suffix(".png") else { return false };
    let b = stem.as_bytes();
    stem.len() >= 2 && stem.len() <= 43 && b[0].is_ascii_digit() && b[1].is_ascii_digit()
        && stem[2..].chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
}

fn texts(v: &Value, n: usize, len: usize) -> Value {
    Value::Array(v.as_array().map(|l| l.iter().take(n).map(|x| json!(clip(x.as_str().unwrap_or(""), len)))
        .collect()).unwrap_or_default())
}

/// The report, cut to what the chat shows. None when the run has no browser test.
pub fn slim(rep: &Value) -> Value {
    let journeys: Vec<Value> = rep["journeys"].as_array().map(|l| l.iter().take(8).map(|j| {
        let bad = j["steps"].as_array().and_then(|s| s.iter().find(|x| x["ok"] == json!(false)));
        json!({
            "name": clip(j["name"].as_str().unwrap_or(""), 80),
            "ok": j["ok"].as_bool().unwrap_or(false),
            // passed, failed or unsure (Bubs' test couldn't find its way); older reports have only ok
            "result": match j["result"].as_str() {
                Some(r @ ("passed" | "failed" | "unsure")) => r,
                _ => if j["ok"].as_bool().unwrap_or(false) { "passed" } else { "failed" },
            },
            "screen": if j["screen"] == "desktop" { "desktop" } else { "phone" },
            "shot": j["shot"].as_str().filter(|s| check_shot(s)),
            "failed_at": bad.map(|b| clip(b["step"].as_str().unwrap_or(""), 120)),
            "why": bad.map(|b| clip(b["detail"].as_str().unwrap_or(""), 300)),
        })
    }).collect()).unwrap_or_default();
    let pages: Vec<Value> = rep["pages"].as_array().map(|l| l.iter().take(8).map(|p| json!({
        "path": clip(p["path"].as_str().unwrap_or("/"), 120),
        "title": clip(p["title"].as_str().unwrap_or(""), 80),
        "phone_shot": p["phone_shot"].as_str().filter(|s| check_shot(s)),
        "desktop_shot": p["desktop_shot"].as_str().filter(|s| check_shot(s)),
        "problems": texts(&p["problems"], 10, 300),
    })).collect()).unwrap_or_default();
    json!({
        "ran": rep["ran"].as_bool().unwrap_or(false),
        "ok": rep["ok"].as_bool().unwrap_or(false),
        "browser": clip(rep["browser"].as_str().unwrap_or(""), 40),
        "detail": clip(rep["detail"].as_str().unwrap_or(""), 400),
        "passed": rep["passed"].as_u64().unwrap_or(0),
        "journeys_note": clip(rep["journeys_note"].as_str().unwrap_or(""), 300),
        "journeys": journeys,
        "pages": pages,
        "problems": texts(&rep["problems"], 20, 300),
        "notes": texts(&rep["notes"], 10, 300),
        "unsure": texts(&rep["unsure"], 8, 300),
    })
}

pub fn slim_gaps(pre: &Value) -> Value {
    json!({
        "gaps": Value::Array(pre["gaps"].as_array().map(|l| l.iter().take(25).map(|g| json!({
            "kind": clip(g["kind"].as_str().unwrap_or(""), 20),
            "what": clip(g["what"].as_str().unwrap_or(""), 200),
            "detail": clip(g["detail"].as_str().unwrap_or(""), 400),
        })).collect()).unwrap_or_default()),
    })
}

fn slim_finding(f: &Value) -> Value {
    json!({
        "level": if f["level"] == "fix" { "fix" } else { "note" },
        "kind": clip(f["kind"].as_str().unwrap_or(""), 30),
        "title": clip(f["title"].as_str().unwrap_or(""), 240),
        "file": clip(f["file"].as_str().unwrap_or(""), 160),
        "line": f["line"].as_u64().unwrap_or(0),
        "path": clip(f["path"].as_str().unwrap_or(""), 160),
        "evidence": clip(f["evidence"].as_str().unwrap_or(""), 240),
        "fix": clip(f["fix"].as_str().unwrap_or(""), 300),
        "ours": f["ours"].as_bool().unwrap_or(true),
    })
}

fn findings(v: &Value, n: usize) -> Value {
    Value::Array(v.as_array().map(|l| l.iter().take(n).map(slim_finding).collect()).unwrap_or_default())
}

/// The security check (Bubs app 2.0.0b44), cut to what the chat shows. A check, not a guarantee.
pub fn slim_security(rep: &Value) -> Value {
    let fr = &rep["fix_round"];
    let round = if fr.is_object() {
        json!({
            "ran": fr["ran"].as_bool().unwrap_or(false),
            "found": fr["found"].as_u64().unwrap_or(0),
            "skipped": clip(fr["skipped"].as_str().unwrap_or(""), 200),
        })
    } else {
        Value::Null
    };
    json!({
        "files": rep["files"].as_u64().unwrap_or(0),
        "findings": findings(&rep["findings"], 30),
        "fixed": findings(&rep["fixed"], 30),
        "open": findings(&rep["open"], 12),
        "probes": rep["probes"].as_array().map(|l| l.len()).unwrap_or(0),
        "fix_round": round,
        "caveat": clip(rep["caveat"].as_str().unwrap_or(""), 300),
    })
}

/// The run's browser test, its security check and what Finish this would do, in one call. Missing parts
/// are null.
pub async fn report(s: &Settings, run: &str) -> Result<Value, String> {
    let run = check_run_id(run)?;
    let rep = call(s, "GET", &format!("/api/runs/{run}/browser"), None, 10).await.ok();
    let fin = call(s, "GET", &format!("/api/runs/{run}/finish"), None, 10).await.ok();
    let sec = call(s, "GET", &format!("/api/runs/{run}/security"), None, 10).await.ok();
    Ok(json!({
        "browser": rep.as_ref().map(slim),
        "finish": fin.as_ref().map(slim_gaps),
        "security": sec.as_ref().map(slim_security),
    }))
}

/// One screenshot as a data: URL.
pub async fn shot(s: &Settings, run: &str, name: &str) -> Result<String, String> {
    let run = check_run_id(run)?;
    if !check_shot(name) {
        return Err("That isn't one of Bubs' screenshots.".into());
    }
    let base = app_base(s)?;
    let token = read_token(&s.token_file)?;
    let r = client(Some(Duration::from_secs(15))).get(format!("{base}/api/runs/{run}/browser/{name}"))
        .header("x-bubs-token", &token).send().await.map_err(|e| describe(&e))?;
    if !r.status().is_success() {
        return Err("Bubs couldn't find that screenshot.".into());
    }
    let bytes = r.bytes().await.map_err(|e| describe(&e))?;
    if bytes.len() > MAX_SHOT || !bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        return Err("That screenshot isn't a picture Bubs made.".into());
    }
    Ok(format!("data:image/png;base64,{}", b64(&bytes)))
}

/// Send the team back for only the gaps (a new run in the same folder, project and permissions).
pub async fn finish(s: &Settings, run: &str) -> Result<Value, String> {
    let run = check_run_id(run)?;
    let v = call(s, "POST", &format!("/api/runs/{run}/finish"), Some(json!({})), 60).await?;
    match v["id"].as_str() {
        Some(id) if check_run_id(id).is_ok() => Ok(json!({"id": id, "gaps": v["gaps"].as_u64().unwrap_or(0)})),
        _ => Err("The Bubs app didn't start the run.".into()),
    }
}

pub fn b64(data: &[u8]) -> String {
    const T: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for c in data.chunks(3) {
        let n = (c[0] as u32) << 16 | (*c.get(1).unwrap_or(&0) as u32) << 8 | *c.get(2).unwrap_or(&0) as u32;
        out.push(T[(n >> 18) as usize & 63] as char);
        out.push(T[(n >> 12) as usize & 63] as char);
        out.push(if c.len() > 1 { T[(n >> 6) as usize & 63] as char } else { '=' });
        out.push(if c.len() > 2 { T[n as usize & 63] as char } else { '=' });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_security_check_keeps_its_shape_and_lengths() {
        let long = "x".repeat(2000);
        let rep = json!({"files": 12, "findings": [
            {"level": "fix", "kind": "secret-in-page", "title": long, "file": "public/app.js", "line": 2,
             "evidence": "sk-p… (46 characters)", "fix": "Move it", "ours": true},
            {"level": "weird", "kind": "debug-on", "title": "t", "file": "app.py", "line": 9, "ours": false}],
            "fixed": [], "open": [{"level": "fix", "kind": "open-data", "path": "/api/orders", "title": "GET"}],
            "probes": [{"path": "/admin"}, {"path": "/api/orders"}], "fix_round": {"ran": true, "found": 3},
            "caveat": "This is a check for common mistakes, not a guarantee."});
        let s = slim_security(&rep);
        assert_eq!(s["files"], 12);
        assert_eq!(s["findings"][0]["title"].as_str().unwrap().chars().count() <= 241, true);
        assert_eq!(s["findings"][1]["level"], "note");
        assert_eq!(s["findings"][1]["ours"], false);
        assert_eq!(s["open"][0]["path"], "/api/orders");
        assert_eq!(s["probes"], 2);
        assert_eq!(s["fix_round"]["ran"], true);
        assert!(s["caveat"].as_str().unwrap().contains("not a guarantee"));
        assert!(slim_security(&json!({}))["fix_round"].is_null());
    }

    #[test]
    fn only_the_apps_own_run_ids_and_shot_names_get_through() {
        assert!(check_run_id("0123456789ab").is_ok());
        for bad in ["../etc", "0123456789abc", "0123456789aZ", ""] {
            assert!(check_run_id(bad).is_err(), "{bad}");
        }
        assert!(check_shot("01-home-phone.png"));
        assert!(check_shot("12-customer-orders-chai.png"));
        for bad in ["report.json", "1-x.png", "01-X.png", "01-../a.png", "01-a.png.exe", "01-a b.png"] {
            assert!(!check_shot(bad), "{bad}");
        }
    }

    #[test]
    fn base64_matches_the_standard() {
        assert_eq!(b64(b""), "");
        assert_eq!(b64(b"f"), "Zg==");
        assert_eq!(b64(b"fo"), "Zm8=");
        assert_eq!(b64(b"foobar"), "Zm9vYmFy");
    }

    #[test]
    fn the_report_is_cut_to_what_the_chat_shows() {
        let rep = json!({"ran": true, "browser": "Firefox", "passed": 1, "journeys": [
            {"name": "Pay", "ok": false, "shot": "../x.png", "steps": [{"step": "Tap Pay", "ok": false, "detail": "gone"}]}],
            "pages": [{"path": "/", "phone_shot": "01-home-phone.png", "problems": ["x"]}], "problems": ["a"]});
        let s = slim(&rep);
        assert_eq!(s["journeys"][0]["failed_at"], "Tap Pay");
        assert_eq!(s["journeys"][0]["shot"], Value::Null);
        assert_eq!(s["pages"][0]["phone_shot"], "01-home-phone.png");
        assert_eq!(s["browser"], "Firefox");
        assert_eq!(s["journeys"][0]["result"], "failed");     // an older report: every miss was a failure
    }

    #[test]
    fn a_journey_bubs_couldnt_follow_stays_couldnt_test() {
        let rep = json!({"ran": true, "journeys": [
            {"name": "Book", "ok": false, "result": "unsure", "steps": [{"step": "Tap Book", "ok": false, "detail": "x"}]},
            {"name": "Odd", "ok": false, "result": "<b>", "steps": []}],
            "unsure": ["journey Book couldn't be tested"]});
        let s = slim(&rep);
        assert_eq!(s["journeys"][0]["result"], "unsure");
        assert_eq!(s["journeys"][1]["result"], "failed");
        assert_eq!(s["unsure"][0], "journey Book couldn't be tested");
    }
}
