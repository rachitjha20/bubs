//! The connection to a Bubs backend, kept by Rust so the page never holds the API token and no
//! cross-origin request is needed.
//!
//! Every Bubs plugin project on this computer is read from its own files (`projects.rs`), so several can
//! run at once and none needs a server. The address in Settings adds one more source:
//! - an old plugin corner-widget server, `bubs.py serve` (GET /status.json, no token), polled;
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
    /// The last project list sent to the page (see projects.rs).
    pub projects: Mutex<Value>,
    /// Whether the Bubs app answered at the address in Settings on the last poll. The message box
    /// works whenever it did, whichever project the panel shows.
    pub app_online: std::sync::atomic::AtomicBool,
    /// What the Bubs app said about its AI model, asked once each time it comes online (see app_setup).
    pub app_setup: Mutex<Value>,
    /// The Bubs app, when Bubs Desktop started it (appsetup.rs), so Stop can end it.
    pub child: Mutex<Option<std::process::Child>>,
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
/// Where calls to the Bubs app go: Desktop's own engine, or the address in Settings when engine = external.
pub fn app_base(s: &crate::settings::Settings) -> Result<String, String> {
    if s.engine == "builtin" { crate::engine::url() } else { base_url(&s.backend_url) }
}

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

/// Whether a token file holds what looks like an AI provider's key (OpenAI, Anthropic, DeepSeek and
/// OpenRouter keys start with sk-, Google's with AIza, Groq's with gsk_, xAI's with xai-). The token
/// file is the Bubs app's own password, which the app makes by itself; an AI key there is a mistake and
/// is never sent anywhere, not even to the app.
pub fn looks_like_provider_key(t: &str) -> bool {
    let t = t.trim();
    ["sk-", "AIza", "gsk_", "xai-"].iter().any(|p| t.starts_with(p))
}

pub const KEY_IN_TOKEN_FILE: &str = "The Bubs app's token file holds what looks like an AI key. That file is the app's own password, which it makes by itself, so the key doesn't go there and Bubs Desktop won't send it. Move the key out: run `bubs-app key set <provider>` in a terminal (or put a NAME=value line in service.env next to the token file), delete the token file, and start the app again so it makes a new one.";

pub(crate) fn read_token(setting: &str) -> Result<String, String> {
    let p = token_path(setting);
    let t = std::fs::read_to_string(&p).map_err(|_| {
        if crate::engine::info().state == "off" {
            format!("Couldn't read the Bubs app's API token at {}. Start the app once with `bubs-app serve`, or set the token file in Settings.", p.display())
        } else {
            // Desktop's own engine writes this file when it starts; nobody should need a terminal for it.
            format!("Bubs' engine hasn't written its token at {} yet. Wait a few seconds; if this stays, quit Bubs from the tray and open it again.", p.display())
        }
    })?;
    let t = t.trim().to_string();
    if looks_like_provider_key(&t) {
        return Err(KEY_IN_TOKEN_FILE.replace("the token file", &format!("the token file ({})", p.display())));
    }
    if t.len() < 24 || !t.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
        return Err(format!("The API token file at {} doesn't hold a Bubs token.", p.display()));
    }
    remember_person(&p);
    Ok(t)
}

/// The person key (app 2.0.0b54), next to the token file. The token lets a program read Bubs and start or
/// stop runs; what only the person may do (approvals, settings, Publish, Go live, installing skills) also
/// needs this key. Desktop is the person's own window, so it sends it with every change.
static PERSON: std::sync::Mutex<Option<String>> = std::sync::Mutex::new(None);

fn person_key_ok(k: &str) -> bool {
    k.len() >= 32 && !looks_like_provider_key(k) && k.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
}

fn remember_person(token_file: &std::path::Path) {
    let k = std::fs::read_to_string(token_file.with_file_name("person-key")).ok().map(|k| k.trim().to_string());
    if let Ok(mut g) = PERSON.lock() {
        *g = k.filter(|k| person_key_ok(k));
    }
}

/// The person key to send in X-Bubs-Person, or "" when the app has none (an older app: it ignores it).
pub(crate) fn person() -> String {
    PERSON.lock().ok().and_then(|g| g.clone()).unwrap_or_default()
}

enum End {
    Restart,
}

fn set_status(app: &AppHandle, sh: &Shared, f: impl FnOnce(&mut ConnStatus)) {
    let snap = {
        let mut st = sh.status.lock().unwrap();
        f(&mut st);
        st.clone()
    };
    let _ = app.emit("bubs://connection", snap);
}

pub(crate) fn client(timeout: Option<Duration>) -> reqwest::Client {
    let mut b = reqwest::Client::builder().no_proxy().connect_timeout(Duration::from_secs(3))
        .user_agent(concat!("bubs-desktop/", env!("CARGO_PKG_VERSION")));
    if let Some(t) = timeout {
        b = b.timeout(t);
    }
    b.build().expect("http client")
}

/// Describe a failed request without echoing anything private (no headers, no token).
pub(crate) fn describe(e: &reqwest::Error) -> String {
    if e.is_connect() {
        "Nothing is answering at that address. Start the Bubs app with `bubs-app serve`.".into()
    } else if e.is_timeout() {
        "The backend took too long to answer.".into()
    } else if e.is_decode() {
        "The backend answered with something that isn't Bubs data.".into()
    } else {
        "The connection to the backend failed.".into()
    }
}

pub(crate) async fn get_json(c: &reqwest::Client, url: &str, token: Option<&str>) -> Result<(u16, Option<Value>), String> {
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
// The page can ask for three writes, all to the Bubs app on this computer: start a run with a
// goal, stop the run that is going, and answer an approval (allow once or skip). Rust builds each request itself (the page never sends a URL,
// headers or a run plan), adds the token, and turns every answer into a plain sentence.

pub const GOAL_MAX: usize = 4000;

pub const NO_APP: &str = "The Bubs app isn't running, so there's nobody to hand this to. Typing here needs the Bubs app: press Start the Bubs app, or run `bubs-app serve` in a terminal.";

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

/// The folder a chat works in, as picked in the folder dialog: a full path, no control characters. The
/// app checks the rest (that it is a folder, not the whole disk or home folder).
pub fn check_folder(raw: &str) -> Result<String, String> {
    let f = raw.trim();
    let full = std::path::Path::new(f).is_absolute();
    if f.is_empty() || f.len() > 1024 || f.chars().any(|c| c.is_control()) || !full {
        return Err("Pick the folder again: that doesn't look like a folder on this computer.".into());
    }
    Ok(crate::snaphome::current_revision(f))
}

/// A run id as the app makes them: short, letters and digits only.
pub fn check_run_id(raw: &str) -> Result<String, String> {
    if raw.is_empty() || raw.len() > 64 || !raw.chars().all(|c| c.is_ascii_alphanumeric()) {
        return Err("That isn't a run Bubs knows.".into());
    }
    Ok(raw.to_string())
}

/// Why a write can't be sent to whatever backend is connected now, if it can't. While the Bubs app
/// answers, requests go to it even when the panel shows a plugin project.
/// Why a request can't be sent now, if it can't. Desktop's own engine takes every request, whichever
/// project the panel shows; with an external backend the old rules apply.
fn blocked(sh: &Shared, s: &crate::settings::Settings) -> Option<String> {
    let online = sh.app_online.load(Ordering::SeqCst);
    if s.engine == "builtin" {
        return if online { None } else { Some(crate::engine::url().err().unwrap_or_else(|| crate::engine::STARTING.into())) };
    }
    write_blocked(&sh.status.lock().unwrap().clone(), online)
}

pub fn write_blocked(st: &ConnStatus, app_online: bool) -> Option<String> {
    if app_online {
        return None;
    }
    if st.kind == "plugin" {
        return Some("The Bubs plugin's team works inside Claude, so it takes requests there, not here. Ask Claude with /bubs, and the job shows up in this chat as the team works.".into());
    }
    if st.kind != "app" || st.state != "online" {
        return Some(NO_APP.into());
    }
    None
}

/// The app's `detail` text, if it is a short plain sentence worth showing.
fn detail_of(v: &Option<Value>) -> Option<String> {
    let d = v.as_ref()?.get("detail")?.as_str()?.trim().to_string();
    if d.is_empty() { None } else { Some(clip(&d, 300)) }
}

pub(crate) async fn post_json(base: &str, path: &str, token: &str, body: Value, timeout: Duration) -> Result<(u16, Option<Value>), String> {
    let r = client(Some(timeout)).post(format!("{base}{path}")).header("accept", "application/json")
        .header("x-bubs-token", token).header("x-bubs-person", person()).json(&body).send().await.map_err(|e| describe(&e))?;
    let code = r.status().as_u16();
    Ok((code, r.json::<Value>().await.ok()))
}

/// What starting a run gave back (app 2.0.0b33): the run's id, or the question the app asks first
/// (which technology a build uses), as {"id"} or {"ask"}.
pub fn explain_start_or_ask(code: u16, v: &Option<Value>) -> Result<Value, String> {
    if code == 200 {
        if let Some(q) = v.as_ref().and_then(|v| v.get("ask")).filter(|q| q.is_object()) {
            return Ok(json!({"ask": crate::appprojects::slim_ask(q)}));
        }
    }
    explain_start(code, v).map(|id| json!({"id": id}))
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
///
/// `after` continues a chat: the earlier run whose request and answer every task of this one sees
/// (the app's follow-up, POST /api/runs "after"). None starts a new chat.
/// Where a new request belongs (2.0.0b30): its project, and the one teammate's message it replies to.
#[derive(Default, Clone, serde::Deserialize)]
pub struct RunPlace {
    pub project: Option<String>,
    /// The answer to the technology question (app 2.0.0b33), sent again with the same request.
    pub tech: Option<Value>,
    pub reply_run: Option<String>,
    pub reply_task: Option<String>,
    /// Pictures with the request (app 2.0.0b49): pasted screenshots and pointed-at parts of a page.
    pub pictures: Option<Value>,
    /// The person's yes, for this request only, to AI pictures on their OpenAI key (app 2.0.0b51).
    pub ai_pictures: Option<bool>,
    /// Two AIs race on this request (app 2.0.0b59): each in its own copy of the folder, a checker picks.
    pub race: Option<bool>,
}

pub fn check_task_id(raw: &str) -> Result<String, String> {
    if !raw.is_empty() && raw.len() <= 40 && raw.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
        Ok(raw.to_string())
    } else {
        Err("That message isn't one Bubs can reply to.".into())
    }
}

pub async fn start_run(sh: &Shared, s: &crate::settings::Settings, goal: &str, after: Option<&str>, folder: Option<&str>) -> Result<Value, String> {
    start_run_in(sh, s, goal, after, folder, &RunPlace::default()).await
}

pub async fn start_run_in(sh: &Shared, s: &crate::settings::Settings, goal: &str, after: Option<&str>, folder: Option<&str>,
                          place: &RunPlace) -> Result<Value, String> {
    let goal = check_goal(goal)?;
    let after = after.filter(|a| !a.is_empty()).map(check_run_id).transpose()?;
    let folder = folder.filter(|f| !f.is_empty()).map(check_folder).transpose()?;
    let project = place.project.as_deref().filter(|p| !p.is_empty()).map(crate::appprojects::check_project_id).transpose()?;
    let reply = match (place.reply_run.as_deref().filter(|r| !r.is_empty()), place.reply_task.as_deref()) {
        (Some(r), Some(t)) => Some((check_run_id(r)?, check_task_id(t)?)),
        (Some(_), None) => return Err("That message isn't one Bubs can reply to.".into()),
        _ => None,
    };
    if let Some(why) = blocked(sh, s) {
        return Err(why);
    }
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    let mut body = json!({"goal": goal});
    if let Some(a) = &after {
        body["after"] = json!(a);
    }
    if let Some(f) = &folder {
        body["workspace"] = json!(f);
        // The folder was picked for this work: new files there go ahead (app 2.0.0b27). Replacing or
        // deleting a file still asks, and so does anything outside the folder.
        if project.is_none() {
            body["save_files"] = json!(!s.ask_before_saving);
        }
    }
    if let Some(p) = &project {
        // The project's own folder, permissions and knowledge apply unless the chat picked another folder.
        body["project"] = json!(p);
    }
    if let Some((r, t)) = &reply {
        body["reply_to"] = json!({"run": r, "task": t});
    }
    if let Some(t) = place.tech.as_ref().filter(|t| !t.is_null()) {
        body["tech"] = crate::appprojects::check_tech(t)?;
    }
    if let Some(p) = place.pictures.as_ref() {
        let p = crate::pictures::check_pictures(p)?;
        if p.as_array().is_some_and(|l| !l.is_empty()) {
            body["pictures"] = p;
        }
    }
    if place.ai_pictures == Some(true) {
        body["ai_pictures"] = json!(true);
    }
    if place.race == Some(true) {
        body["race"] = json!(true);
    }
    let (code, v) = post_json(&base, "/api/runs", &token, body, Duration::from_secs(300)).await?;
    let mut out = explain_start_or_ask(code, &v)?;
    if let Some(r) = v.as_ref().and_then(|v| v.get("race")).and_then(Value::as_str) {
        out["race"] = json!(crate::race::check_race_id(r)?);
    }
    if out.get("id").is_some() {
        sh.kick.notify_one();
    }
    Ok(out)
}

pub async fn stop_run(sh: &Shared, s: &crate::settings::Settings, run_id: &str) -> Result<String, String> {
    let rid = check_run_id(run_id)?;
    if let Some(why) = blocked(sh, s) {
        return Err(why);
    }
    let base = app_base(&s)?;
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

// ------------------------------------------------------------------ approvals
//
// The Bubs app holds a task or a tool call that needs a yes until someone answers. Bubs Desktop can
// list them and answer one, always from the Bubs app on this computer, whichever project is on screen.
// The plugin's approvals happen inside Claude, so there is nothing to answer for those here.

/// An approval id as the app makes them: 8 hex characters.
pub fn check_approval_id(raw: &str) -> Result<String, String> {
    if raw.is_empty() || raw.len() > 32 || !raw.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err("That isn't an approval Bubs knows.".into());
    }
    Ok(raw.to_string())
}

/// What the Bubs app is asking a yes for, in a shape the page can show: who and what, the folder the team
/// works in, and for a tool call a preview of its arguments (a file's name, its first lines and size), so
/// "Allow once" is never a blind yes. The app already took secrets out of the detail (security.redact);
/// long text is cut here, and only plain strings and numbers go through.
pub fn slim_approvals(v: &Value) -> Value {
    let list = v.as_array().cloned().unwrap_or_default();
    Value::Array(list.iter().filter_map(|a| {
        let id = a.get("id")?.as_str()?;
        check_approval_id(id).ok()?;
        let kind = a.get("kind").and_then(Value::as_str).unwrap_or("task");
        let mut out = json!({
            "id": id,
            "kind": kind,
            "summary": clip(a.get("summary").and_then(Value::as_str).unwrap_or(""), 300),
            "asked_at": a.get("asked_at").and_then(Value::as_f64),
            "folder": a.get("folder").and_then(Value::as_str).map(|f| clip(f, 400)),
            // The app (2.0.0b27) offers "allow file saves for this run" on this one.
            "run_scope": a.get("run_scope").and_then(Value::as_bool).unwrap_or(false),
        });
        if let Some(d) = a.get("detail") {
            out["preview"] = approval_preview(kind, d);
        }
        Some(out)
    }).take(20).collect())
}

pub const PREVIEW_CHARS: usize = 4000;

/// A tool call's arguments, or a task's words, cut to what fits on a card.
pub fn approval_preview(kind: &str, d: &Value) -> Value {
    if kind != "tool" {
        let task = d.get("task").and_then(Value::as_str).unwrap_or("");
        return json!({"task": clip(task.trim(), 1200)});
    }
    let Some(m) = d.as_object() else { return Value::Null };
    let mut args = serde_json::Map::new();
    for (k, v) in m.iter().take(8) {
        let key = clip(k, 40);
        match v {
            Value::String(t) => {
                let chars = t.chars().count();
                if chars > 300 || t.contains('\n') {
                    args.insert(key, json!({"text": clip(t, PREVIEW_CHARS), "chars": chars, "lines": t.lines().count()}));
                } else {
                    args.insert(key, json!(t));
                }
            }
            Value::Number(_) | Value::Bool(_) => { args.insert(key, v.clone()); }
            _ => { args.insert(key, json!(clip(&v.to_string(), 300))); }
        }
    }
    Value::Object(args)
}

/// What waits for a yes in the Bubs app. Empty when the app isn't running.
pub async fn approvals(s: &crate::settings::Settings) -> Result<Value, String> {
    let base = app_base(&s)?;
    let Ok(token) = read_token(&s.token_file) else { return Ok(json!([])) };
    match get_json(&client(Some(Duration::from_secs(4))), &format!("{base}/api/approvals"), Some(&token)).await {
        Ok((200, Some(v))) => Ok(slim_approvals(&v)),
        Ok((401, _)) => Err("The Bubs app refused the API token. Check the token file in Settings.".into()),
        _ => Ok(json!([])),
    }
}

/// `for_run`: yes to this and every later file save in the same run (only where the app offered it).
pub async fn answer_approval(sh: &Shared, s: &crate::settings::Settings, id: &str, allow: bool, for_run: bool) -> Result<(), String> {
    let id = check_approval_id(id)?;
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    let body = if allow && for_run { json!({"allow": true, "scope": "run"}) } else { json!({"allow": allow}) };
    let (code, v) = post_json(&base, &format!("/api/approvals/{id}"), &token, body, Duration::from_secs(10)).await?;
    if code == 400 {
        return Err(detail_of(&v).unwrap_or_else(|| "The Bubs app couldn't take that answer.".into()));
    }
    sh.kick.notify_one();
    match code {
        200 => Ok(()),
        404 => Err("That request isn't waiting any more. It may have timed out or been answered in the Bubs app.".into()),
        401 => Err("The Bubs app refused the API token. Check the token file in Settings.".into()),
        _ => Err(format!("The Bubs app couldn't take the answer (error {code}).")),
    }
}

// ------------------------------------------------------------------ chats
//
// A chat is a run and the follow-ups sent after it. The app records which run each follow-up continues
// (GET /api/runs lists it as `after`, 2.0.0b17), so chats come from the app's own data and the web app
// sees the same history. The page groups the list (chats.js); Rust only fetches and trims it.

/// One line per run, newest first: only what the chat list shows.
pub fn slim_runs(v: &Value) -> Value {
    let list = v.as_array().cloned().unwrap_or_default();
    Value::Array(list.iter().filter_map(|r| {
        let id = check_run_id(r.get("id")?.as_str()?).ok()?;
        let after = r.get("after").and_then(Value::as_str).and_then(|a| check_run_id(a).ok());
        Some(json!({
            "id": id,
            "goal": clip(r.get("goal").and_then(Value::as_str).unwrap_or("").trim(), 400),
            "status": r.get("status").and_then(Value::as_str).unwrap_or(""),
            "started_at": time_ms(r.get("started_at")),
            "ended_at": time_ms(r.get("ended_at")),
            "after": after,
            "folder": r.get("workspace").and_then(Value::as_str).map(|f| clip(f, 400)),
            "project": r.get("project").and_then(Value::as_str).and_then(|p| crate::appprojects::check_project_id(p).ok()),
            "reply_run": r.get("reply_run").and_then(Value::as_str).and_then(|a| check_run_id(a).ok()),
            "reply_task": r.get("reply_task").and_then(Value::as_str).and_then(|t| check_task_id(t).ok()),
            // Two AIs race (app 2.0.0b59): racer B's run is shown in racer A's race card, not as a chat of its own.
            "race": r.get("race").and_then(Value::as_str).and_then(|x| crate::race::check_race_id(x).ok()),
            "race_side": r.get("race_side").and_then(Value::as_str).filter(|x| *x == "a" || *x == "b"),
            "reply_role": r.get("reply_role").and_then(Value::as_str).filter(|x| x.len() <= 60 && x.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')),
        }))
    }).take(100).collect())
}

/// The Bubs app's runs, for the chat list. Empty while the app isn't running.
pub async fn list_runs(s: &crate::settings::Settings) -> Result<Value, String> {
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    match get_json(&client(Some(Duration::from_secs(5))), &format!("{base}/api/runs"), Some(&token)).await {
        Ok((200, Some(v))) => Ok(slim_runs(&v)),
        Ok((401, _)) => Err("The Bubs app refused the API token. Check the token file in Settings.".into()),
        _ => Ok(json!([])),
    }
}

/// An earlier run of a chat, as the chat shows it: your request and the Captain's answer.
pub fn run_turn(run: &Value) -> Value {
    let d = run_detail(run);
    let tasks = run.get("tasks").and_then(Value::as_array).cloned().unwrap_or_default();
    let done = tasks.iter().filter(|t| matches!(t.get("status").and_then(Value::as_str), Some("done" | "verified" | "revised"))).count();
    json!({
        "id": run.get("id").and_then(Value::as_str).unwrap_or(""),
        "goal": clip(run.get("goal").and_then(Value::as_str).unwrap_or("").trim(), GOAL_MAX),
        "status": run.get("status").and_then(Value::as_str).unwrap_or(""),
        "started_at": time_ms(run.get("started_at")),
        "ended_at": time_ms(run.get("ended_at")),
        "final_output": d["final_output"], "final_status": d["final_status"], "final_reason": d["final_reason"],
        "tasks_done": done, "tasks_total": tasks.len(),
        "error": run.get("error").and_then(Value::as_str).map(|e| clip(e, 300)),
    })
}

/// The earlier runs of one chat, in the order asked. At most 30, so an old chat opens quickly.
pub async fn chat_turns(s: &crate::settings::Settings, ids: &[String]) -> Result<Value, String> {
    let ids: Vec<String> = ids.iter().take(30).map(|i| check_run_id(i)).collect::<Result<_, _>>()?;
    let base = app_base(&s)?;
    let token = read_token(&s.token_file)?;
    let c = client(Some(Duration::from_secs(8)));
    let mut out = Vec::new();
    for id in ids {
        match get_json(&c, &format!("{base}/api/runs/{id}"), Some(&token)).await? {
            (200, Some(run)) => out.push(run_turn(&run)),
            (401, _) => return Err("The Bubs app refused the API token. Check the token file in Settings.".into()),
            _ => out.push(json!({"id": id, "missing": true})),
        }
    }
    Ok(Value::Array(out))
}

/// What the Bubs app says about its AI model, trimmed to what the panel shows: provider, model, and
/// where its key comes from (never the key). Asked once each time the app comes online.
pub fn slim_setup(v: &Value) -> Value {
    let key = v.get("key").and_then(Value::as_str).unwrap_or("");
    let provider = v.get("provider").and_then(Value::as_str).unwrap_or("");
    json!({
        "provider": clip(provider, 40),
        "model": clip(v.get("model").and_then(Value::as_str).unwrap_or(""), 80),
        "key_missing": key == "missing",
        "offline": provider == "mock",
    })
}

async fn fetch_setup(base: &str, token: &str) -> Value {
    match get_json(&client(Some(Duration::from_secs(15))), &format!("{base}/api/status"), Some(token)).await {
        Ok((200, Some(v))) => slim_setup(&v),
        _ => Value::Null,
    }
}

/// The Bubs app's own page, for opening in the browser: always on this computer.
pub fn app_page(s: &crate::settings::Settings) -> Result<String, String> {
    Ok(format!("{}/#runs", app_base(&s)?))
}

pub fn spawn(app: AppHandle, sh: Arc<Shared>) {
    tauri::async_runtime::spawn(async move {
        loop {
            // A session ends only to start again with new settings or a new choice of project.
            let End::Restart = session(&app, &sh).await;
        }
    });
}

/// What the address in Settings answered last: the Bubs app, an old `bubs.py serve`, or nothing.
#[derive(Default)]
struct Remote {
    kind: String,
    version: String,
    data: Option<Value>,
    error: Option<String>,
    next_try: u64,
    detail: Value,
    detail_sig: String,
}

/// Ask the address in Settings once. Fills `r` with what it said; never fails the session, because the
/// projects read from disk still work when nothing listens there.
async fn poll_remote(c: &reqwest::Client, base: &str, s: &crate::settings::Settings, r: &mut Remote) {
    if r.kind.is_empty() {
        match s.backend_kind.as_str() {
            "plugin" => r.kind = "plugin".into(),
            "app" => r.kind = "app".into(),
            _ => match detect(c, base).await {
                Ok((k, v)) => {
                    r.kind = k;
                    r.version = v;
                }
                Err(e) => {
                    r.data = None;
                    r.error = Some(e);
                    return;
                }
            },
        }
    }
    let token = if r.kind == "app" {
        match read_token(&s.token_file) {
            Ok(t) => Some(t),
            Err(e) => {
                r.data = None;
                r.error = Some(e);
                return;
            }
        }
    } else {
        None
    };
    let path = if r.kind == "app" { "/api/squad" } else { "/status.json" };
    let fail = |r: &mut Remote, msg: String| {
        r.data = None;
        r.error = Some(msg);
        if s.backend_kind == "auto" {
            r.kind.clear(); // look again next time: the app may have been swapped for the plugin's server
        }
    };
    match get_json(c, &format!("{base}{path}"), token.as_deref()).await {
        Ok((200, Some(mut v))) => {
            if let (Some(rid), Some(tok)) = (v.pointer("/run/id").and_then(Value::as_str).map(str::to_string), token.as_ref()) {
                // The agents' own words for the chat: each finished task's output and the Captain's final
                // answer, from GET /api/runs/<id>. Fetched again only when a task or the run changes.
                let sig = run_signature(&v);
                if r.detail_sig != sig {
                    if let Ok((200, Some(run))) = get_json(c, &format!("{base}/api/runs/{rid}"), Some(tok)).await {
                        r.detail = run_detail(&run);
                        r.detail_sig = sig;
                    }
                }
                if let Value::Object(ref mut m) = v {
                    m.insert("detail".into(), r.detail.clone());
                }
            }
            r.data = Some(v);
            r.error = None;
        }
        Ok((401, _)) => fail(r, "The Bubs app refused the API token. Check the token file in Settings; `bubs-app token` prints the current one's place.".into()),
        Ok((403, _)) => fail(r, "The backend refused the request (it only answers on localhost).".into()),
        Ok((404, _)) if r.kind == "app" => fail(r, "This Bubs app has no squad view. Update it to 2.0.0b4 or later.".into()),
        Ok((code, _)) => fail(r, format!("The backend answered with HTTP {code}.")),
        Err(e) => fail(r, e),
    }
}

/// Milliseconds since the epoch from Unix seconds, milliseconds, or the app's ISO times (UTC).
pub fn time_ms(v: Option<&Value>) -> Option<u64> {
    let v = v?;
    if let Some(f) = v.as_f64() {
        return if f <= 0.0 { None } else if f > 1e12 { Some(f as u64) } else { Some((f * 1000.0) as u64) };
    }
    let s = v.as_str()?.trim();
    let b = s.as_bytes();
    if b.len() < 19 || b[4] != b'-' || b[7] != b'-' || (b[10] != b'T' && b[10] != b' ') {
        return None;
    }
    let n = |a: usize, z: usize| s.get(a..z)?.parse::<i64>().ok();
    let (y, mo, d, h, mi, se) = (n(0, 4)?, n(5, 7)?, n(8, 10)?, n(11, 13)?, n(14, 16)?, n(17, 19)?);
    // days from civil (Howard Hinnant's algorithm)
    let y2 = if mo <= 2 { y - 1 } else { y };
    let era = y2.div_euclid(400);
    let yoe = y2 - era * 400;
    let doy = (153 * (if mo > 2 { mo - 3 } else { mo + 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146097 + doe - 719468;
    let mut secs = days * 86400 + h * 3600 + mi * 60 + se;
    // an explicit offset such as +05:30
    if let Some(pos) = s[19..].find(|c| c == '+' || c == '-').map(|p| p + 19) {
        if let (Some(oh), Some(om)) = (n(pos + 1, pos + 3), n(pos + 4, pos + 6)) {
            let off = oh * 3600 + om * 60;
            secs -= if &s[pos..pos + 1] == "+" { off } else { -off };
        }
    }
    if secs <= 0 { None } else { Some(secs as u64 * 1000) }
}

/// The Bubs app's latest run as one line of the project list.
pub fn app_summary(v: &Value) -> Value {
    let run = v.get("run").cloned().unwrap_or(Value::Null);
    let status = run.get("status").and_then(Value::as_str).unwrap_or("");
    let pending = v.pointer("/attention/pending_approvals").and_then(Value::as_u64).unwrap_or(0);
    let state = if pending > 0 { "needs_you" } else if status == "running" { "running" }
        else if run.is_null() { "idle" } else { "finished" };
    let tasks = v.get("tasks").and_then(Value::as_array).cloned().unwrap_or_default();
    let done = tasks.iter().filter(|t| matches!(t.get("status").and_then(Value::as_str), Some("done" | "succeeded"))).count();
    let working = v.get("agents").and_then(Value::as_object)
        .map(|m| m.values().filter(|a| matches!(a.get("state").and_then(Value::as_str), Some("working" | "thinking"))).count()).unwrap_or(0);
    let ended = if state == "finished" { time_ms(run.get("ended_at")) } else { None };
    let updated = time_ms(run.get("ended_at")).or_else(|| time_ms(run.get("started_at"))).unwrap_or(0);
    json!({"id": "app", "name": "Bubs app", "path": "", "kind": "app",
           "goal": v.get("goal").and_then(Value::as_str).unwrap_or(""), "state": state, "working": working,
           "tasks_done": done, "tasks_total": tasks.len(), "pending_approvals": pending,
           "ended_at": ended, "updated_at": updated})
}

/// An old `bubs.py serve` (plugin 1.5.6 or earlier, which doesn't list its projects) as one line.
pub fn serve_summary(v: &Value, base: &str) -> Value {
    let now = crate::projects::now_ms();
    let (state, working, ended) = crate::projects::project_state(v, now);
    let m = v.get("metrics").cloned().unwrap_or(Value::Null);
    json!({"id": "serve", "name": "Plugin widget server", "path": base, "kind": "plugin",
           "goal": v.get("goal").and_then(Value::as_str).unwrap_or(""), "state": state, "working": working,
           "tasks_done": m.get("tasks_done").cloned().unwrap_or(json!(0)),
           "tasks_total": m.get("tasks_total").cloned().unwrap_or(json!(0)),
           "pending_approvals": 0, "ended_at": ended, "updated_at": now})
}

pub const NOTHING_FOUND: &str = "No Bubs project found yet. Start a job with /bubs in Claude Code (plugin 1.5.7 or later) and it shows up here by itself, from any folder. The Bubs app shows up while `bubs-app serve` is running.";

async fn session(app: &AppHandle, sh: &Arc<Shared>) -> End {
    let gen = sh.generation.load(Ordering::SeqCst);
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    let base = app_base(&s);
    set_status(app, sh, |st| {
        st.state = "connecting".into();
        st.url = base.clone().unwrap_or_else(|_| s.backend_url.clone());
        st.retry_in_ms = None;
        st.message = "Looking for Bubs projects…".into();
    });
    let c = client(Some(Duration::from_secs(5)));
    let registry = crate::projects::registry_path();
    let mut scanner = crate::projects::Scanner::default();
    let mut remote = Remote::default();
    let mut last_list = String::new();
    loop {
        if sh.generation.load(Ordering::SeqCst) != gen {
            return End::Restart;
        }
        // 1. Every plugin project on this computer, from its own files.
        let found = if s.backend_kind == "app" { Vec::new() } else { scanner.scan(&registry) };
        // 2. The address in Settings: the Bubs app, or an old widget server. Tried every 5 s while silent.
        let t = now() * 1000;
        if let Ok(b) = &base {
            if remote.data.is_some() || t >= remote.next_try {
                poll_remote(&c, b, &s, &mut remote).await;
                if remote.data.is_none() {
                    remote.next_try = t + 5000;
                }
            }
        }
        let app_up = remote.kind == "app" && remote.data.is_some();
        if app_up && !sh.app_online.swap(true, Ordering::SeqCst) {
            if let (Ok(b), Ok(tok)) = (&base, read_token(&s.token_file)) {
                let (app2, sh2, b, tok) = (app.clone(), sh.clone(), b.clone(), tok);
                tauri::async_runtime::spawn(async move {
                    // Never null while the app is up: null means it went away.
                    let v = Some(fetch_setup(&b, &tok).await).filter(|v| !v.is_null()).unwrap_or_else(|| json!({}));
                    *sh2.app_setup.lock().unwrap() = v.clone();
                    let _ = app2.emit("bubs://app-setup", v);
                });
            }
        } else if !app_up && sh.app_online.swap(false, Ordering::SeqCst) {
            *sh.app_setup.lock().unwrap() = Value::Null;
            let _ = app.emit("bubs://app-setup", Value::Null);
        }
        // 3. One list. An old widget server is listed only when no project lists itself, since it shows
        //    one of them and Desktop couldn't tell which.
        let mut list: Vec<(Value, String, Value)> = found.iter()
            .map(|f| (f.summary.clone(), "plugin".to_string(), Value::Null)).collect();
        if let Some(v) = &remote.data {
            if remote.kind == "app" {
                list.push((app_summary(v), "app".into(), v.clone()));
            } else if found.is_empty() {
                list.push((serve_summary(v, base.as_deref().unwrap_or("")), "plugin".into(), v.clone()));
            }
        }
        list.sort_by(|a, b| crate::projects::rank(&b.0).cmp(&crate::projects::rank(&a.0)));
        let ids: Vec<String> = list.iter().map(|(sm, _, _)| sm["id"].as_str().unwrap_or("").to_string()).collect();
        let chosen = app.state::<AppState>().settings.lock().unwrap().project.clone();
        let selected = crate::projects::pick(&chosen, &ids).cloned();
        let summaries: Vec<Value> = list.iter().map(|(sm, _, _)| sm.clone()).collect();
        let projects = json!({"selected": selected, "auto": chosen.is_empty() || !ids.contains(&chosen), "projects": summaries});
        let sig = projects.to_string();
        if sig != last_list {
            last_list = sig;
            *sh.projects.lock().unwrap() = projects.clone();
            let _ = app.emit("bubs://projects", projects);
        }
        // 4. The squad of the project the panel follows, in the shape it always had.
        let mut kind = String::new();
        if let Some(id) = &selected {
            let i = ids.iter().position(|x| x == id).unwrap_or(0);
            let (_, k, data) = &list[i];
            kind = k.clone();
            let data = if data.is_null() {
                let f = found.iter().find(|f| &f.entry.id == id).expect("listed project");
                crate::projects::status(&f.state, crate::projects::read_roster(&f.entry.state_dir))
            } else {
                data.clone()
            };
            let msg = json!({"kind": kind, "project": id, "data": data});
            *sh.last.lock().unwrap() = Some(msg.clone());
            let _ = app.emit("bubs://squad", msg);
            if kind == "app" {
                let running = data.pointer("/run/status").and_then(Value::as_str) == Some("running");
                let rid = data.pointer("/run/id").and_then(Value::as_str).map(str::to_string);
                if let (true, Some(rid), Ok(b), Ok(tok)) = (running, rid, &base, read_token(&s.token_file)) {
                    follow_run(app, sh, gen, b, &rid, &tok);
                }
            }
        } else {
            *sh.last.lock().unwrap() = None;
        }
        let live = sh.sse_run.lock().unwrap().is_some();
        let message = if selected.is_some() {
            String::new()
        } else if s.backend_kind == "app" {
            remote.error.clone().or_else(|| base.clone().err()).unwrap_or_default()
        } else {
            NOTHING_FOUND.to_string()
        };
        set_status(app, sh, |st| {
            if selected.is_some() {
                st.state = "online".into();
                st.last_ok = Some(now());
            } else {
                st.state = if st.last_ok.is_some() { "offline".into() } else { "error".into() };
            }
            st.kind = kind.clone();
            st.version = if kind == "app" { remote.version.clone() } else { String::new() };
            st.message = message.clone();
            st.retry_in_ms = None;
            st.live = live;
        });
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

pub(crate) fn clip(s: &str, max: usize) -> String {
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
    #[test]
    fn approval_ids_and_slim_list() {
        assert!(super::check_approval_id("a1b2c3d4").is_ok());
        assert!(super::check_approval_id("../x").is_err());
        assert!(super::check_approval_id("").is_err());
        let v = serde_json::json!([
            {"id": "a1b2c3d4", "kind": "task", "summary": "t5 [marketer] Schedule the posts", "detail": {"secret": "x"}, "asked_at": 1.5},
            {"id": "not/an/id", "kind": "tool", "summary": "x"}
        ]);
        let out = super::slim_approvals(&v);
        assert_eq!(out.as_array().unwrap().len(), 1);
        assert!(out[0].get("detail").is_none());
        assert_eq!(out[0]["summary"], "t5 [marketer] Schedule the posts");
        // A task's preview is only its words, never other fields of the detail.
        assert!(out[0]["preview"].get("secret").is_none());
    }

    #[test]
    fn a_tool_approval_shows_what_it_would_do() {
        let body = "line\n".repeat(2000);
        let v = serde_json::json!([{"id": "a1b2c3d4", "kind": "tool", "summary": "write_file (write)",
            "folder": "/home/me/cafe", "detail": {"path": "menu.md", "content": body, "n": 3, "x": {"deep": [1, 2]}}}]);
        let out = super::slim_approvals(&v);
        let p = &out[0]["preview"];
        assert_eq!(out[0]["folder"], "/home/me/cafe");
        assert_eq!(p["path"], "menu.md");
        assert_eq!(p["content"]["lines"], 2000);
        assert_eq!(p["content"]["chars"], 10000);
        assert!(p["content"]["text"].as_str().unwrap().chars().count() <= super::PREVIEW_CHARS + 1);
        assert_eq!(p["n"], 3);
        assert!(p["x"].is_string());
    }

    #[test]
    fn a_folder_must_be_a_full_path() {
        // A full path on this system: /home/me/cafe, or C:/home/me/cafe on Windows.
        let base = if cfg!(windows) { "C:/home/me" } else { "/home/me" };
        assert_eq!(super::check_folder(&format!(" {base}/cafe ")).unwrap(), format!("{base}/cafe"));
        assert!(super::check_folder("cafe").is_err());
        assert!(super::check_folder("").is_err());
        assert!(super::check_folder(&format!("{base}/\u{7}x")).is_err());
        if cfg!(windows) {
            assert!(super::check_folder("/home/me/cafe").is_err(), "no drive: not a full path on Windows");
        }
    }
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
        assert!(write_blocked(&st, false).unwrap().contains("inside Claude"));
        // While the Bubs app answers, it takes requests even when the panel shows a plugin job.
        assert!(write_blocked(&st, true).is_none());
        st.kind = "app".into();
        assert!(write_blocked(&st, false).is_none());
        st.state = "offline".into();
        assert!(write_blocked(&st, false).unwrap().contains("Start the Bubs app"));
    }

    #[test]
    fn an_ai_key_in_the_token_file_is_never_sent() {
        for k in ["sk-ant-api03-abcdefghijklmnopqrstuvwxyz", "sk-proj-abc", "AIzaSyB", "gsk_123", "xai-1"] {
            assert!(looks_like_provider_key(k), "{k}");
        }
        assert!(!looks_like_provider_key("Qm9vbGVhbiB0b2tlbiBmb3IgYnVicw-_xyzabcdefghij"));
        let dir = std::env::temp_dir().join(format!("bubs-tok-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = dir.join("api-token");
        std::fs::write(&p, "sk-ant-api03-SECRETSECRETSECRETSECRET\n").unwrap();
        let e = read_token(p.to_str().unwrap()).unwrap_err();
        assert!(e.contains("AI key") && !e.contains("SECRET"), "{e}");
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn chat_runs_and_turns_are_trimmed() {
        let runs = json!([{"id": "aaa111", "goal": "  first  ", "status": "done", "started_at": "2026-12-27T10:00:00",
                           "ended_at": "2026-12-27T10:01:00", "after": null, "provider": "x"},
                          {"id": "bbb222", "goal": "second", "status": "running", "started_at": "2026-12-27T10:02:00", "after": "aaa111"},
                          {"id": "../bad", "goal": "x"}, {"id": "ccc333", "goal": "x", "after": "../no"}]);
        let v = slim_runs(&runs);
        assert_eq!(v.as_array().unwrap().len(), 3);
        assert_eq!(v[0]["goal"], "first");
        assert_eq!(v[1]["after"], "aaa111");
        assert!(v[2]["after"].is_null());
        assert!(v[0].get("provider").is_none());
        let t = run_turn(&json!({"id": "aaa111", "goal": "g", "status": "done", "final_output": "answer", "final_status": "done",
                                 "tasks": [{"task_id": "t1", "status": "done", "output": "o"}, {"task_id": "t2", "status": "failed"}]}));
        assert_eq!(t["final_output"], "answer");
        assert_eq!(t["tasks_done"], 1);
        assert_eq!(t["tasks_total"], 2);
        assert!(t.get("outputs").is_none());
    }

    #[test]
    fn setup_says_only_provider_model_and_whether_a_key_is_there() {
        let v = slim_setup(&json!({"provider": "anthropic", "model": "claude-haiku-5-5", "key": "missing", "database": "/x"}));
        assert_eq!(v["key_missing"], true);
        assert_eq!(v["offline"], false);
        assert!(v.get("database").is_none());
        assert_eq!(slim_setup(&json!({"provider": "mock"}))["offline"], true);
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
        assert_eq!(explain_start_or_ask(200, &Some(json!({"id": "abc"}))).unwrap()["id"], "abc");
        let q = explain_start_or_ask(200, &Some(json!({"ask": {"kind": "tech", "question": "Which?", "options": [
            {"id": "node-sqlite", "label": "Node.js + Express + SQLite", "recommended": true, "runs": true, "extra": "x"}],
            "auto": {"id": "auto"}}}))).unwrap();
        assert_eq!(q["ask"]["options"][0]["id"], "node-sqlite");
        assert_eq!(q["ask"]["options"][0]["recommended"], true);
        assert!(q["ask"]["options"][0].get("extra").is_none());
        assert!(explain_start_or_ask(409, &Some(json!({"ask": {}}))).is_err());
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

    #[test]
    fn app_times_become_milliseconds() {
        assert_eq!(time_ms(Some(&json!("1970-01-02T00:00:00+00:00"))), Some(86_400_000));
        assert_eq!(time_ms(Some(&json!("1970-01-02T05:30:00+05:30"))), Some(86_400_000));
        assert_eq!(time_ms(Some(&json!("2026-12-25T11:00:00Z"))), Some(1_798_196_400_000));
        assert_eq!(time_ms(Some(&json!(1_798_196_400.5))), Some(1_798_196_400_500));
        assert_eq!(time_ms(Some(&json!("yesterday"))), None);
        assert_eq!(time_ms(None), None);
    }

    #[test]
    fn the_app_is_one_line_of_the_project_list() {
        let v = json!({"goal": "Plan the launch", "run": {"id": "r1", "status": "running", "started_at": "2026-12-25T11:00:00+00:00", "ended_at": null},
                       "agents": {"manager": {"state": "thinking"}, "researcher": {"state": "working"}, "critic": {"state": "idle"}},
                       "tasks": [{"id": "T1", "status": "done"}, {"id": "T2", "status": "running"}], "attention": {"pending_approvals": 0}});
        let s = app_summary(&v);
        assert_eq!(s["id"], "app");
        assert_eq!(s["state"], "running");
        assert_eq!(s["working"], 2);
        assert_eq!(s["tasks_done"], 1);
        assert_eq!(s["tasks_total"], 2);
        assert_eq!(s["ended_at"], Value::Null);
        let mut done = v.clone();
        done["run"]["status"] = json!("done");
        done["run"]["ended_at"] = json!("2026-12-25T11:00:00+00:00");
        assert_eq!(app_summary(&done)["state"], "finished");
        assert_eq!(app_summary(&done)["ended_at"], 1_798_196_400_000u64);
        done["attention"]["pending_approvals"] = json!(2);
        assert_eq!(app_summary(&done)["state"], "needs_you");
        assert_eq!(app_summary(&json!({"run": null, "agents": {}}))["state"], "idle");
    }
}
#[cfg(test)]
mod person_key_tests {
    use super::*;

    #[test]
    fn person_key_is_read_next_to_the_token_and_checked() {
        let d = std::env::temp_dir().join(format!("bubs-person-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        let tok = d.join("api-token");
        std::fs::write(&tok, "t".repeat(40)).unwrap();
        std::fs::write(d.join("person-key"), "p".repeat(43) + "\n").unwrap();
        remember_person(&tok);
        assert_eq!(person(), "p".repeat(43));
        std::fs::write(d.join("person-key"), "sk-looks-like-an-ai-key-aaaaaaaaaaaaaaaaaa").unwrap();
        remember_person(&tok);
        assert_eq!(person(), "");
        std::fs::remove_file(d.join("person-key")).unwrap();
        remember_person(&tok);
        assert_eq!(person(), "");
        let _ = std::fs::remove_dir_all(&d);
    }
}
