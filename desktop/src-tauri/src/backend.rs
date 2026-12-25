//! The connection to a Bubs backend, kept by Rust so the page never holds the API token and no
//! cross-origin request is needed.
//!
//! Two backends answer the same squad shape:
//! - the plugin's corner-widget server, `bubs.py serve` (GET /status.json, no token), polled;
//! - the Bubs app, `bubs-app serve` (GET /api/squad with the X-Bubs-Token header, read from the app's
//!   api-token file). While a run is going, its server-sent events (/api/runs/<id>/events) are
//!   followed as well, so a task starting or ending shows at once and running output streams in.
//!
//! Only loopback addresses are accepted: both backends bind 127.0.0.1, and the token must never be sent
//! anywhere else. The token goes in a header only, never in an address, a log line or an event.

use futures_util::StreamExt;
use serde::Serialize;
use serde_json::{json, Value};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager};
use tokio::sync::Notify;

use crate::AppState;

#[derive(Clone, Debug, Serialize, Default)]
pub struct ConnStatus {
    /// connecting | online | offline | error
    pub state: String,
    /// plugin | app, once known
    pub kind: String,
    pub url: String,
    pub message: String,
    pub version: String,
    /// Unix seconds of the last good answer.
    pub last_ok: Option<u64>,
    pub retry_in_ms: Option<u64>,
    /// Whether live run events (SSE) are being followed right now.
    pub live: bool,
}

#[derive(Default)]
pub struct Shared {
    pub restart: Notify,
    pub kick: Notify,
    pub generation: AtomicU64,
    pub status: Mutex<ConnStatus>,
    pub last: Mutex<Option<Value>>,
    pub sse_run: Mutex<Option<String>>,
}

impl Shared {
    /// Drop the current connection and start again (settings changed, or "Restart connection").
    pub fn restart_now(&self) {
        self.generation.fetch_add(1, Ordering::SeqCst);
        self.restart.notify_one();
    }
}

fn now() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

/// A loopback http:// base address, without a trailing slash. Anything else is refused with a reason.
pub fn base_url(raw: &str) -> Result<String, String> {
    let u = url::Url::parse(raw.trim()).map_err(|_| "The backend address isn't a valid URL.".to_string())?;
    if u.scheme() != "http" {
        return Err("Use an http:// address: both Bubs backends serve plain HTTP on this computer.".into());
    }
    if !u.username().is_empty() || u.password().is_some() {
        return Err("Leave user names and passwords out of the backend address.".into());
    }
    match u.host() {
        Some(url::Host::Domain(d)) if d.eq_ignore_ascii_case("localhost") => {}
        Some(url::Host::Ipv4(ip)) if ip.is_loopback() => {}
        Some(url::Host::Ipv6(ip)) if ip.is_loopback() => {}
        _ => return Err("Bubs only connects to this computer (localhost or 127.0.0.1), so the API token never leaves it.".into()),
    }
    if u.query().is_some() || u.fragment().is_some() {
        return Err("Leave the query and # part out of the backend address.".into());
    }
    Ok(u.as_str().trim_end_matches('/').to_string())
}

pub fn token_path(setting: &str) -> std::path::PathBuf {
    if !setting.trim().is_empty() {
        let s = setting.trim();
        if let Some(rest) = s.strip_prefix("~/") {
            if let Some(h) = std::env::var_os("HOME") {
                return std::path::PathBuf::from(h).join(rest);
            }
        }
        return s.into();
    }
    if let Some(h) = std::env::var_os("BUBS_HOME").filter(|v| !v.is_empty()) {
        return std::path::PathBuf::from(h).join("api-token");
    }
    let home = std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE")).unwrap_or_default();
    std::path::PathBuf::from(home).join(".bubs").join("api-token")
}

fn read_token(setting: &str) -> Result<String, String> {
    let p = token_path(setting);
    let t = std::fs::read_to_string(&p).map_err(|_| {
        format!("Couldn't read the Bubs app's API token at {}. Start the app once with `bubs-app serve`, or set the token file in Settings.", p.display())
    })?;
    let t = t.trim().to_string();
    if t.len() < 24 || !t.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
        return Err(format!("The API token file at {} doesn't hold a Bubs token.", p.display()));
    }
    Ok(t)
}

enum End {
    Restart,
    Failed(String),
}

fn set_status(app: &AppHandle, sh: &Shared, f: impl FnOnce(&mut ConnStatus)) {
    let snap = {
        let mut st = sh.status.lock().unwrap();
        f(&mut st);
        st.clone()
    };
    let _ = app.emit("bubs://connection", snap);
}

fn client(timeout: Option<Duration>) -> reqwest::Client {
    let mut b = reqwest::Client::builder().no_proxy().connect_timeout(Duration::from_secs(3))
        .user_agent(concat!("bubs-desktop/", env!("CARGO_PKG_VERSION")));
    if let Some(t) = timeout {
        b = b.timeout(t);
    }
    b.build().expect("http client")
}

/// Describe a failed request without echoing anything private (no headers, no token).
fn describe(e: &reqwest::Error) -> String {
    if e.is_connect() {
        "Nothing is answering at that address. Start Bubs (`bubs.py serve` or `bubs-app serve`).".into()
    } else if e.is_timeout() {
        "The backend took too long to answer.".into()
    } else if e.is_decode() {
        "The backend answered with something that isn't Bubs data.".into()
    } else {
        "The connection to the backend failed.".into()
    }
}

async fn get_json(c: &reqwest::Client, url: &str, token: Option<&str>) -> Result<(u16, Option<Value>), String> {
    let mut rq = c.get(url).header("accept", "application/json");
    if let Some(t) = token {
        rq = rq.header("x-bubs-token", t);
    }
    let r = rq.send().await.map_err(|e| describe(&e))?;
    let code = r.status().as_u16();
    if !r.status().is_success() {
        return Ok((code, None));
    }
    let v = r.json::<Value>().await.map_err(|e| describe(&e))?;
    Ok((code, Some(v)))
}

/// Which backend is at `base`: the app answers /health with its version; the plugin serves /status.json.
async fn detect(c: &reqwest::Client, base: &str) -> Result<(String, String), String> {
    if let Ok((200, Some(v))) = get_json(c, &format!("{base}/health"), None).await {
        if v.get("ok").is_some() && v.get("version").is_some() {
            return Ok(("app".into(), v["version"].as_str().unwrap_or("").to_string()));
        }
    }
    match get_json(c, &format!("{base}/status.json"), None).await? {
        (200, Some(v)) if v.get("agents").is_some() => Ok(("plugin".into(), String::new())),
        _ => Err("Something answers at that address, but it isn't a Bubs backend.".into()),
    }
}

// ------------------------------------------------------------------ giving the team work
//
// The page can ask for exactly two writes, both to the Bubs app on this computer: start a run with a
// goal, and stop the run that is going. Rust builds each request itself (the page never sends a URL,
// headers or a run plan), adds the token, and turns every answer into a plain sentence.

pub const GOAL_MAX: usize = 4000;

/// The request as typed, trimmed, with control characters other than newlines and tabs removed.
pub fn check_goal(raw: &str) -> Result<String, String> {
    let g: String = raw.chars().filter(|c| !c.is_control() || *c == '\n' || *c == '\t').collect();
    let g = g.trim().to_string();
    if g.is_empty() {
        return Err("Type what you'd like the team to do.".into());
    }
    if g.chars().count() > GOAL_MAX {
        return Err(format!("That request is too long. Keep it under {GOAL_MAX} characters, or attach the details in the Bubs app."));
    }
    Ok(g)
}

/// A run id as the app makes them: short, letters and digits only.
pub fn check_run_id(raw: &str) -> Result<String, String> {
    if raw.is_empty() || raw.len() > 64 || !raw.chars().all(|c| c.is_ascii_alphanumeric()) {
        return Err("That isn't a run Bubs knows.".into());
    }
    Ok(raw.to_string())
}

/// Why a write can't be sent to whatever backend is connected now, if it can't.
pub fn write_blocked(st: &ConnStatus) -> Option<String> {
    if st.kind == "plugin" {
        return Some("The Bubs plugin's team works inside Claude, so it takes requests there, not here. Ask Claude with /bubs, and the job shows up in this chat as the team works.".into());
    }
    if st.kind != "app" || st.state != "online" {
        return Some("Bubs isn't connected to the Bubs app right now, so there's nobody to hand this to. Start it with `bubs-app serve`.".into());
    }
    None
}

/// The app's `detail` text, if it is a short plain sentence worth showing.
fn detail_of(v: &Option<Value>) -> Option<String> {
    let d = v.as_ref()?.get("detail")?.as_str()?.trim().to_string();
    if d.is_empty() { None } else { Some(clip(&d, 300)) }
}

async fn post_json(base: &str, path: &str, token: &str, body: Value, timeout: Duration) -> Result<(u16, Option<Value>), String> {
    let r = client(Some(timeout)).post(format!("{base}{path}")).header("accept", "application/json")
        .header("x-bubs-token", token).json(&body).send().await.map_err(|e| describe(&e))?;
    let code = r.status().as_u16();
    Ok((code, r.json::<Value>().await.ok()))
}

pub fn explain_start(code: u16, v: &Option<Value>) -> Result<String, String> {
    match code {
        200 => v.as_ref().and_then(|v| v.get("id")).and_then(Value::as_str).map(str::to_string)
            .ok_or_else(|| "The Bubs app said yes but didn't say which run it started.".into()),
        409 => Err("The team is already on a run. Wait for it to finish, or stop it first.".into()),
        401 => Err("The Bubs app refused the API token. Check the token file in Settings.".into()),
        400 | 422 => Err(detail_of(v).map(|d| format!("The Bubs app couldn't plan that: {d}"))
            .unwrap_or_else(|| "The Bubs app couldn't plan that request.".into())),
        _ => Err(format!("The Bubs app couldn't start the run (error {code}){}.",
            detail_of(v).map(|d| format!(": {d}")).unwrap_or_default())),
    }
}

/// Hand a request to the Captain. Returns the new run's id. Planning happens before the app answers,
/// and may call the model, so this can take a while.
pub async fn start_run(sh: &Shared, s: &crate::settings::Settings, goal: &str) -> Result<String, String> {
    let goal = check_goal(goal)?;
    if let Some(why) = write_blocked(&sh.status.lock().unwrap().clone()) {
        return Err(why);
    }
    let base = base_url(&s.backend_url)?;
    let token = read_token(&s.token_file)?;
    let (code, v) = post_json(&base, "/api/runs", &token, json!({"goal": goal}), Duration::from_secs(300)).await?;
    let id = explain_start(code, &v)?;
    sh.kick.notify_one();
    Ok(id)
}

pub async fn stop_run(sh: &Shared, s: &crate::settings::Settings, run_id: &str) -> Result<String, String> {
    let rid = check_run_id(run_id)?;
    if let Some(why) = write_blocked(&sh.status.lock().unwrap().clone()) {
        return Err(why);
    }
    let base = base_url(&s.backend_url)?;
    let token = read_token(&s.token_file)?;
    let (code, v) = post_json(&base, &format!("/api/runs/{rid}/cancel"), &token, json!({}), Duration::from_secs(15)).await?;
    sh.kick.notify_one();
    match code {
        200 => Ok(v.as_ref().and_then(|v| v.get("note")).and_then(Value::as_str)
            .unwrap_or("Stopping. Nothing new will start.").to_string()),
        409 => Err("That run isn't going any more.".into()),
        401 => Err("The Bubs app refused the API token. Check the token file in Settings.".into()),
        _ => Err(format!("The Bubs app couldn't stop the run (error {code}).")),
    }
}

pub fn spawn(app: AppHandle, sh: Arc<Shared>) {
    tauri::async_runtime::spawn(async move {
        let mut backoff = 1000u64;
        loop {
            let ended = session(&app, &sh).await;
            match ended {
                End::Restart => {
                    backoff = 1000;
                    continue;
                }
                End::Failed(msg) => {
                    let wait = backoff;
                    set_status(&app, &sh, |s| {
                        s.state = if s.last_ok.is_some() { "offline".into() } else { "error".into() };
                        s.message = msg;
                        s.retry_in_ms = Some(wait);
                        s.live = false;
                    });
                    tokio::select! {
                        _ = tokio::time::sleep(Duration::from_millis(wait)) => {}
                        _ = sh.restart.notified() => { backoff = 1000; continue; }
                    }
                    backoff = (backoff * 2).min(15_000);
                }
            }
        }
    });
}

async fn session(app: &AppHandle, sh: &Arc<Shared>) -> End {
    let gen = sh.generation.load(Ordering::SeqCst);
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    let base = match base_url(&s.backend_url) {
        Ok(b) => b,
        Err(e) => {
            set_status(app, sh, |st| { st.url = s.backend_url.clone(); st.kind.clear(); });
            return End::Failed(e);
        }
    };
    set_status(app, sh, |st| {
        st.state = "connecting".into();
        st.url = base.clone();
        st.retry_in_ms = None;
        st.message = "Connecting…".into();
    });
    let c = client(Some(Duration::from_secs(5)));
    let (kind, version) = match s.backend_kind.as_str() {
        "plugin" => ("plugin".to_string(), String::new()),
        "app" => ("app".to_string(), String::new()),
        _ => match detect(&c, &base).await {
            Ok(k) => k,
            Err(e) => return End::Failed(e),
        },
    };
    let (path, token) = if kind == "app" {
        match read_token(&s.token_file) {
            Ok(t) => ("/api/squad", Some(t)),
            Err(e) => return End::Failed(e),
        }
    } else {
        ("/status.json", None)
    };
    let url = format!("{base}{path}");
    let (mut detail, mut detail_sig) = (Value::Null, String::new());
    loop {
        if sh.generation.load(Ordering::SeqCst) != gen {
            return End::Restart;
        }
        match get_json(&c, &url, token.as_deref()).await {
            Ok((200, Some(mut v))) => {
                let running = v.pointer("/run/status").and_then(Value::as_str) == Some("running");
                let run_id = v.pointer("/run/id").and_then(Value::as_str).map(str::to_string);
                if let (Some(rid), Some(tok)) = (run_id.as_ref(), token.as_ref()) {
                    // The agents' own words for the chat: each finished task's output and the Captain's final
                    // answer, from GET /api/runs/<id>. Fetched again only when a task or the run changes.
                    let sig = run_signature(&v);
                    if detail_sig != sig {
                        if let Ok((200, Some(run))) = get_json(&c, &format!("{base}/api/runs/{rid}"), Some(tok)).await {
                            detail = run_detail(&run);
                            detail_sig = sig;
                        }
                    }
                    if let Value::Object(ref mut m) = v {
                        m.insert("detail".into(), detail.clone());
                    }
                }
                *sh.last.lock().unwrap() = Some(json!({"kind": kind, "data": v.clone()}));
                let _ = app.emit("bubs://squad", json!({"kind": kind, "data": v}));
                let live = sh.sse_run.lock().unwrap().is_some();
                set_status(app, sh, |st| {
                    st.state = "online".into();
                    st.kind = kind.clone();
                    st.version = version.clone();
                    st.message = String::new();
                    st.last_ok = Some(now());
                    st.retry_in_ms = None;
                    st.live = live;
                });
                if let (true, Some(rid), Some(tok)) = (running && kind == "app", run_id, token.as_ref()) {
                    follow_run(app, sh, gen, &base, &rid, tok);
                }
            }
            Ok((401, _)) => return End::Failed("The Bubs app refused the API token. Check the token file in Settings; `bubs-app token` prints the current one's place.".into()),
            Ok((403, _)) => return End::Failed("The backend refused the request (it only answers on localhost).".into()),
            Ok((404, _)) if kind == "app" => return End::Failed("This Bubs app has no squad view. Update it to 2.0.0b4 or later.".into()),
            Ok((code, _)) => return End::Failed(format!("The backend answered with HTTP {code}.")),
            Err(e) => return End::Failed(e),
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_millis(s.poll_ms)) => {}
            _ = sh.kick.notified() => {}
            _ = sh.restart.notified() => return End::Restart,
        }
    }
}

/// What changes when the chat needs the run's details again: the run, its status, and each task's status.
pub fn run_signature(v: &Value) -> String {
    let mut sig = format!("{}|{}", v.pointer("/run/id").and_then(Value::as_str).unwrap_or(""),
                          v.pointer("/run/status").and_then(Value::as_str).unwrap_or(""));
    for t in v.get("tasks").and_then(Value::as_array).into_iter().flatten() {
        sig.push_str(&format!("|{}:{}", t.get("id").and_then(Value::as_str).unwrap_or(""),
                              t.get("status").and_then(Value::as_str).unwrap_or("")));
    }
    sig
}

fn clip(s: &str, max: usize) -> String {
    if s.chars().count() <= max {
        return s.to_string();
    }
    let mut out: String = s.chars().take(max).collect();
    out.push('…');
    out
}

/// The parts of GET /api/runs/<id> the chat shows: each task's output (capped) and the final answer.
pub fn run_detail(run: &Value) -> Value {
    let mut outputs = serde_json::Map::new();
    for t in run.get("tasks").and_then(Value::as_array).into_iter().flatten() {
        if let (Some(id), Some(out)) = (t.get("task_id").and_then(Value::as_str), t.get("output").and_then(Value::as_str)) {
            if !out.trim().is_empty() {
                outputs.insert(id.to_string(), Value::String(clip(out.trim(), 2000)));
            }
        }
    }
    json!({
        "outputs": outputs,
        "final_output": run.get("final_output").and_then(Value::as_str).map(|s| clip(s.trim(), 4000)),
        "final_status": run.get("final_status").cloned().unwrap_or(Value::Null),
        "final_reason": run.get("final_reason").cloned().unwrap_or(Value::Null),
    })
}

/// Follow one run's server-sent events until it ends or the connection is restarted. At most one at a
/// time; a dropped stream is picked up again by the next poll, from the last event id seen.
fn follow_run(app: &AppHandle, sh: &Arc<Shared>, gen: u64, base: &str, run_id: &str, token: &str) {
    {
        let mut cur = sh.sse_run.lock().unwrap();
        if cur.is_some() {
            return;
        }
        *cur = Some(run_id.to_string());
    }
    let (app, sh, url, run_id, token) =
        (app.clone(), sh.clone(), format!("{base}/api/runs/{run_id}/events"), run_id.to_string(), token.to_string());
    tauri::async_runtime::spawn(async move {
        let last = Arc::new(AtomicU64::new(0));
        let r = stream_events(&app, &sh, gen, &url, &token, &run_id, &last).await;
        *sh.sse_run.lock().unwrap() = None;
        if let Err(msg) = r {
            let _ = app.emit("bubs://activity", json!({"type": "stream_note", "run_id": run_id, "note": msg}));
        }
        sh.kick.notify_one();
    });
}

async fn stream_events(app: &AppHandle, sh: &Shared, gen: u64, url: &str, token: &str, run_id: &str,
                       last: &AtomicU64) -> Result<(), String> {
    let c = reqwest::Client::builder().no_proxy().connect_timeout(Duration::from_secs(3))
        .read_timeout(Duration::from_secs(45)).build().map_err(|_| "no http client".to_string())?;
    let url = format!("{url}?after={}", last.load(Ordering::SeqCst));
    let r = c.get(&url).header("accept", "text/event-stream").header("x-bubs-token", token).send().await.map_err(|e| describe(&e))?;
    if !r.status().is_success() {
        return Err(format!("live events: HTTP {}", r.status().as_u16()));
    }
    set_status(app, sh, |s| s.live = true);
    let mut body = r.bytes_stream();
    let mut buf: Vec<u8> = Vec::new();
    while let Some(chunk) = body.next().await {
        if sh.generation.load(Ordering::SeqCst) != gen {
            break;
        }
        buf.extend_from_slice(&chunk.map_err(|e| describe(&e))?);
        while let Some(end) = find_block_end(&buf) {
            let block: Vec<u8> = buf.drain(..end).collect();
            let text = String::from_utf8_lossy(&block);
            if let Some((typ, data)) = parse_sse_block(&text) {
                if let Some(id) = data.get("id").and_then(Value::as_u64) {
                    last.fetch_max(id, Ordering::SeqCst);
                }
                let mut ev = data;
                if let Value::Object(ref mut m) = ev {
                    m.entry("type").or_insert(Value::String(typ.clone()));
                    m.insert("run_id".into(), Value::String(run_id.to_string()));
                }
                let _ = app.emit("bubs://activity", ev);
                if typ != "text" {
                    sh.kick.notify_one();
                }
                if typ == "run_end" || typ == "idle" {
                    set_status(app, sh, |s| s.live = false);
                    return Ok(());
                }
            }
        }
    }
    set_status(app, sh, |s| s.live = false);
    Ok(())
}

/// Index just past the blank line that ends the first complete SSE block, if there is one.
fn find_block_end(buf: &[u8]) -> Option<usize> {
    let n = buf.windows(2).position(|w| w == b"\n\n").map(|i| i + 2);
    let r = buf.windows(4).position(|w| w == b"\r\n\r\n").map(|i| i + 4);
    match (n, r) {
        (Some(a), Some(b)) => Some(a.min(b)),
        (a, b) => a.or(b),
    }
}

/// (event type, data as JSON) for a block with data; None for comments, keepalives and retry lines.
pub fn parse_sse_block(block: &str) -> Option<(String, Value)> {
    let mut typ = String::from("message");
    let mut data = String::new();
    for line in block.lines() {
        let line = line.trim_end_matches('\r');
        if let Some(v) = line.strip_prefix("event:") {
            typ = v.trim().to_string();
        } else if let Some(v) = line.strip_prefix("data:") {
            if !data.is_empty() {
                data.push('\n');
            }
            data.push_str(v.strip_prefix(' ').unwrap_or(v));
        }
    }
    if data.is_empty() {
        return None;
    }
    let v = serde_json::from_str::<Value>(&data).unwrap_or(Value::String(data));
    let v = if v.is_object() { v } else { json!({"value": v}) };
    Some((typ, v))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_loopback_http_is_accepted() {
        assert_eq!(base_url("http://127.0.0.1:8765/").unwrap(), "http://127.0.0.1:8765");
        assert_eq!(base_url("http://localhost:9000").unwrap(), "http://localhost:9000");
        assert!(base_url("http://[::1]:8765").is_ok());
        assert!(base_url("https://127.0.0.1:8765").is_err());
        assert!(base_url("http://example.com:8765").is_err());
        assert!(base_url("http://192.168.1.4:8765").is_err());
        assert!(base_url("http://127.0.0.1.example.com").is_err());
        assert!(base_url("http://user:pw@127.0.0.1:8765").is_err());
        assert!(base_url("http://127.0.0.1:8765/?token=x").is_err());
        assert!(base_url("not a url").is_err());
    }

    #[test]
    fn sse_blocks_parse_like_the_app_sends_them() {
        let (t, v) = parse_sse_block("id: 7\nevent: task_end\ndata: {\"id\": 7, \"task\": \"t1\"}\n").unwrap();
        assert_eq!(t, "task_end");
        assert_eq!(v["task"], "t1");
        assert!(parse_sse_block(": keepalive\n").is_none());
        assert!(parse_sse_block("retry: 2000\n").is_none());
        let (t, v) = parse_sse_block("event: idle\ndata: {}\n").unwrap();
        assert_eq!(t, "idle");
        assert!(v.is_object());
        assert_eq!(find_block_end(b"retry: 2000\n\nid: 1"), Some(13));
        assert_eq!(find_block_end(b"partial"), None);
    }

    #[test]
    fn goals_are_checked_before_anything_is_sent() {
        assert_eq!(check_goal("  Plan a launch\u{7}\n ").unwrap(), "Plan a launch");
        assert!(check_goal(" \n\t ").is_err());
        assert!(check_goal(&"x".repeat(GOAL_MAX + 1)).is_err());
        assert_eq!(check_goal("a\nb").unwrap(), "a\nb");
        assert!(check_run_id("b83207a70d2d").is_ok());
        for bad in ["", "../health", "a/b", "a?x=1", &"a".repeat(65)] {
            assert!(check_run_id(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn only_the_bubs_app_takes_work_from_the_desktop() {
        let mut st = ConnStatus { kind: "plugin".into(), state: "online".into(), ..Default::default() };
        assert!(write_blocked(&st).unwrap().contains("inside Claude"));
        st.kind = "app".into();
        assert!(write_blocked(&st).is_none());
        st.state = "offline".into();
        assert!(write_blocked(&st).is_some());
    }

    #[test]
    fn start_answers_become_sentences() {
        assert_eq!(explain_start(200, &Some(json!({"id": "abc"}))).unwrap(), "abc");
        assert!(explain_start(409, &None).unwrap_err().contains("already on a run"));
        assert!(explain_start(422, &Some(json!({"detail": "goal is empty"}))).unwrap_err().contains("goal is empty"));
        // FastAPI validation errors carry a list, not a sentence: not shown raw.
        assert_eq!(explain_start(422, &Some(json!({"detail": [{"loc": ["body"]}]}))).unwrap_err(),
                   "The Bubs app couldn't plan that request.");
        assert!(explain_start(500, &None).unwrap_err().contains("500"));
    }

    #[test]
    fn run_detail_keeps_outputs_and_the_final_answer() {
        let run = json!({"final_output": "Launch on Diwali.", "final_status": "done",
            "tasks": [{"task_id": "t1", "output": "  Three channels.  "}, {"task_id": "t2", "output": ""}]});
        let d = run_detail(&run);
        assert_eq!(d["outputs"]["t1"], "Three channels.");
        assert!(d["outputs"].get("t2").is_none());
        assert_eq!(d["final_output"], "Launch on Diwali.");
        let long = "x".repeat(5000);
        let d = run_detail(&json!({"tasks": [{"task_id": "t1", "output": long}]}));
        assert_eq!(d["outputs"]["t1"].as_str().unwrap().chars().count(), 2001);
        let a = run_signature(&json!({"run": {"id": "r", "status": "running"}, "tasks": [{"id": "t1", "status": "running"}]}));
        let b = run_signature(&json!({"run": {"id": "r", "status": "running"}, "tasks": [{"id": "t1", "status": "done"}]}));
        assert_ne!(a, b);
    }

    #[test]
    fn token_path_defaults() {
        assert!(token_path("/x/y").ends_with("y"));
        let p = token_path("");
        assert!(p.ends_with("api-token"));
    }

    #[test]
    fn a_bad_token_file_is_refused_without_showing_it() {
        let d = std::env::temp_dir().join(format!("bubs-desktop-tok-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        let p = d.join("api-token");
        std::fs::write(&p, "short\n").unwrap();
        let e = read_token(p.to_str().unwrap()).unwrap_err();
        assert!(!e.contains("short"));
        std::fs::write(&p, "abcdefghijklmnopqrstuvwxyz0123456789_-\n").unwrap();
        assert_eq!(read_token(p.to_str().unwrap()).unwrap(), "abcdefghijklmnopqrstuvwxyz0123456789_-");
    }
}
