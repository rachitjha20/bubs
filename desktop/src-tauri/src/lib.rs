//! Bubs Desktop: the Bubs squad as a floating, always-on-top desktop companion.
//!
//! Rust owns everything native (window placement, tray, global shortcut, launch at login, settings)
//! and the connection to the Bubs backend (`backend.rs`). The page in `../src` only draws what it is
//! sent and asks for changes through the commands below. It never sees the API token.

pub mod appjobs;
pub mod appprojects;
pub mod appservices;
pub mod appsetup;
pub mod backend;
pub mod browsertest;
pub mod changes;
pub mod race;
pub mod pictures;
pub mod display;
pub mod engine;
pub mod files;
pub mod memory;
pub mod projects;
pub mod publish;
pub mod github;
pub mod settings;
pub mod skillfind;
pub mod snaphome;
pub mod tray;
pub mod voice;
pub mod window;

use serde_json::{json, Value};
use std::sync::{Arc, Mutex};
use tauri::{AppHandle, Emitter, Manager, RunEvent, WindowEvent};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt as _};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};

use settings::Settings;

pub struct AppState {
    pub settings: Mutex<Settings>,
    pub win: window::WinState,
    pub backend: Arc<backend::Shared>,
    pub display: Mutex<display::DisplayInfo>,
    pub backend_choice: String,
    pub shortcut: Mutex<Result<String, String>>,
    pub tray: Mutex<Option<tray::TrayItems>>,
}

pub fn persist(app: &AppHandle) {
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    if let Err(e) = settings::save(&s) {
        eprintln!("bubs-desktop: couldn't save settings: {e}");
    }
}

/// Show Bubs the way an explicit request should: visible, clickable, opened.
pub fn show(app: &AppHandle) {
    {
        let st = app.state::<AppState>();
        st.settings.lock().unwrap().click_through = false;
    }
    window::set_mode(app, "expanded");
    tray::sync(app);
}

pub fn toggle(app: &AppHandle) {
    let mode = app.state::<AppState>().settings.lock().unwrap().mode.clone();
    let visible = app.get_webview_window("main").and_then(|w| w.is_visible().ok()).unwrap_or(false);
    if mode == "expanded" && visible {
        window::set_mode(app, "collapsed");
    } else {
        show(app);
    }
}

pub fn quit(app: &AppHandle) {
    persist(app);
    engine::stop();
    app.exit(0);
}

/// The full window: chats at the side, the conversation in the middle, the team on the right.
pub fn open_window(app: &AppHandle) {
    let mode = app.state::<AppState>().settings.lock().unwrap().mode.clone();
    if mode == "expanded" || mode == "peek" {
        window::set_mode(app, "collapsed"); // the window shows the same chat; Pip's panel steps aside
    }
    if let Some(w) = app.get_webview_window("app") {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
    }
}

/// Pip mode: the full window goes away and Pip keeps watch in the corner.
pub fn pip_mode(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("app") {
        let _ = w.hide();
    }
    let mode = app.state::<AppState>().settings.lock().unwrap().mode.clone();
    if mode == "hidden" {
        window::set_mode(app, "collapsed");
    }
}

fn register_shortcut(app: &AppHandle, accel: &str) -> Result<String, String> {
    let gs = app.global_shortcut();
    let sc: Shortcut = accel.parse().map_err(|_| format!("\"{accel}\" isn't a shortcut Bubs understands (try Ctrl+Alt+B)."))?;
    gs.register(sc).map_err(|e| {
        let _ = e;
        format!("Couldn't register {accel}: another app may already use it, or this desktop doesn't allow global shortcuts.")
    })?;
    Ok(accel.to_string())
}

fn refresh_display(app: &AppHandle) {
    let st = app.state::<AppState>();
    let composited = composited(app);
    let sc = st.shortcut.lock().unwrap().clone();
    let tray_ok = st.tray.lock().unwrap().is_some();
    let info = display::describe(&st.backend_choice, composited, &sc, tray_ok);
    *st.display.lock().unwrap() = info.clone();
    let _ = app.emit("bubs://display", info);
}

#[cfg(target_os = "linux")]
fn composited(app: &AppHandle) -> Option<bool> {
    use gtk::prelude::WidgetExt;
    let w = app.get_webview_window("main")?;
    let g = w.gtk_window().ok()?;
    g.screen().map(|s| s.is_composited())
}

#[cfg(not(target_os = "linux"))]
fn composited(_app: &AppHandle) -> Option<bool> {
    Some(true)
}

/// Change settings from the page, the tray or a second launch. Applies what changed, saves, tells the page.
pub fn apply_patch(app: &AppHandle, patch: Value) -> Result<Settings, String> {
    let st = app.state::<AppState>();
    let old = st.settings.lock().unwrap().clone();
    let mut merged = serde_json::to_value(&old).map_err(|e| e.to_string())?;
    let Value::Object(p) = patch else { return Err("settings must be an object".into()) };
    for (k, v) in p {
        if merged.get(&k).is_none() || matches!(k.as_str(), "position" | "mode" | "project") {
            continue; // unknown keys and window state aren't the page's to set; projects go through select_project
        }
        merged[k] = v;
    }
    let new: Settings = serde_json::from_value::<Settings>(merged).map_err(|_| "a setting has the wrong type".to_string())?.sanitized();
    if new.backend_url != old.backend_url {
        backend::base_url(&new.backend_url)?;
    }
    if new.shortcut != old.shortcut {
        let r = register_shortcut(app, &new.shortcut);
        if let Err(e) = r {
            return Err(e);
        }
        if let Ok(oldsc) = old.shortcut.parse::<Shortcut>() {
            let _ = app.global_shortcut().unregister(oldsc);
        }
        *st.shortcut.lock().unwrap() = Ok(new.shortcut.clone());
    }
    if new.launch_on_startup != old.launch_on_startup {
        let al = app.autolaunch();
        let r = if new.launch_on_startup { al.enable() } else { al.disable() };
        r.map_err(|_| "Couldn't change launch at login on this system.".to_string())?;
    }
    *st.settings.lock().unwrap() = new.clone();
    let win = app.get_webview_window("main");
    if new.always_on_top != old.always_on_top {
        if let Some(w) = &win {
            let _ = w.set_always_on_top(new.always_on_top);
        }
    }
    if new.click_through != old.click_through && new.mode == "collapsed" {
        if let Some(w) = &win {
            let _ = w.set_ignore_cursor_events(new.click_through);
        }
    }
    if new.widget_size != old.widget_size {
        // the expanded size follows the new preset; a size the user dragged to is kept otherwise
        st.settings.lock().unwrap().expanded_w = None;
        st.settings.lock().unwrap().expanded_h = None;
        let mode = new.mode.clone();
        window::set_mode(app, &mode);
    }
    if new.backend_url != old.backend_url || new.backend_kind != old.backend_kind
        || new.token_file != old.token_file || new.poll_ms != old.poll_ms {
        st.backend.restart_now();
    }
    if new.shortcut != old.shortcut {
        refresh_display(app);
    }
    persist(app);
    tray::sync(app);
    let current = st.settings.lock().unwrap().clone();
    let _ = app.emit("bubs://settings", current.clone());
    Ok(current)
}

// ------------------------------------------------------------------ commands for the page
#[tauri::command]
fn snapshot(app: AppHandle) -> Value {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    let anchor = *st.win.anchor.lock().unwrap();
    let conn = st.backend.status.lock().unwrap().clone();
    let last = st.backend.last.lock().unwrap().clone();
    let display = st.display.lock().unwrap().clone();
    json!({
        "settings": s, "mode": s.mode, "anchor": anchor, "connection": conn, "squad": last, "display": display,
        "projects": st.backend.projects.lock().unwrap().clone(),
        "app_setup": st.backend.app_setup.lock().unwrap().clone(),
        "app_online": st.backend.app_online.load(std::sync::atomic::Ordering::SeqCst),
        "engine": engine::to_json(&engine::info()),
        "version": env!("CARGO_PKG_VERSION"),
        "token_file_default": backend::token_path("").display().to_string(),
        "settings_file": settings::path().display().to_string(),
        "bubs_home": appsetup::bubs_home().display().to_string(),
    })
}

#[tauri::command]
fn set_mode(app: AppHandle, mode: String) {
    window::set_mode(&app, &mode);
}

#[tauri::command]
fn update_settings(app: AppHandle, patch: Value) -> Result<Settings, String> {
    apply_patch(&app, patch)
}

#[tauri::command]
fn restart_connection(app: AppHandle) {
    app.state::<AppState>().backend.restart_now();
}

#[tauri::command]
fn start_drag(window: tauri::WebviewWindow) {
    let _ = window.start_dragging();
}

#[tauri::command]
fn start_resize(window: tauri::WebviewWindow, corner: String) {
    use tauri_runtime::ResizeDirection as D;
    let d = match corner.as_str() {
        "nw" => D::NorthWest,
        "ne" => D::NorthEast,
        "sw" => D::SouthWest,
        _ => D::SouthEast,
    };
    let _ = window.as_ref().window().start_resize_dragging(d);
}

/// Give the team a request (the Bubs app only). The page sends only the words; Rust does the rest.
#[tauri::command]
async fn start_run(app: AppHandle, goal: String, after: Option<String>, folder: Option<String>,
                   place: Option<backend::RunPlace>) -> Result<Value, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    backend::start_run_in(&st.backend, &s, &goal, after.as_deref(), folder.as_deref(), &place.unwrap_or_default()).await
}

fn cfg(app: &AppHandle) -> settings::Settings {
    app.state::<AppState>().settings.lock().unwrap().clone()
}

/// Projects: chats that share a folder, permissions and knowledge (Bubs app 2.0.0b30).
#[tauri::command]
async fn app_projects(app: AppHandle) -> Result<Value, String> {
    appprojects::list(&cfg(&app)).await
}

#[tauri::command]
async fn app_project(app: AppHandle, id: String) -> Result<Value, String> {
    appprojects::get(&cfg(&app), &id).await
}

#[tauri::command]
async fn save_project(app: AppHandle, id: Option<String>, project: Value) -> Result<Value, String> {
    appprojects::save(&cfg(&app), id.as_deref(), &project).await
}

#[tauri::command]
async fn delete_project(app: AppHandle, id: String) -> Result<(), String> {
    appprojects::delete(&cfg(&app), &id).await
}

/// Scheduled jobs (app 2.0.0b63): requests Bubs starts on its own at set times, inside their own cost limits.
#[tauri::command]
async fn jobs_list(app: AppHandle) -> Result<Value, String> {
    appjobs::list(&cfg(&app)).await
}

#[tauri::command]
async fn job_get(app: AppHandle, id: String) -> Result<Value, String> {
    appjobs::get(&cfg(&app), &id).await
}

#[tauri::command]
async fn job_save(app: AppHandle, id: Option<String>, job: Value) -> Result<Value, String> {
    appjobs::save(&cfg(&app), id.as_deref(), &job).await
}

#[tauri::command]
async fn job_delete(app: AppHandle, id: String) -> Result<(), String> {
    appjobs::delete(&cfg(&app), &id).await
}

#[tauri::command]
async fn job_run(app: AppHandle, id: String) -> Result<Value, String> {
    appjobs::run_now(&cfg(&app), &id).await
}

#[tauri::command]
async fn jobs_pause(app: AppHandle, paused: bool) -> Result<Value, String> {
    appjobs::pause_all(&cfg(&app), paused).await
}

#[tauri::command]
async fn add_knowledge(app: AppHandle, id: String, item: Value) -> Result<Value, String> {
    appprojects::add_knowledge(&cfg(&app), &id, &item).await
}

/// A project's Services panel (app 2.0.0b54): keys go in, only masked text comes back.
#[tauri::command]
async fn services_view(app: AppHandle, id: String) -> Result<Value, String> {
    appservices::view(&cfg(&app), &id).await
}

#[tauri::command]
async fn services_keys(app: AppHandle, id: String, provider: String, mode: String, values: Value) -> Result<Value, String> {
    appservices::save_keys(&cfg(&app), &id, &provider, &mode, &values).await
}

#[tauri::command]
async fn services_live(app: AppHandle, id: String, provider: String, confirm: String, tested: bool) -> Result<Value, String> {
    appservices::go_live(&cfg(&app), &id, &provider, &confirm, tested).await
}

#[tauri::command]
async fn services_test(app: AppHandle, id: String, provider: String) -> Result<Value, String> {
    appservices::back_to_test(&cfg(&app), &id, &provider).await
}

#[tauri::command]
async fn services_address(app: AppHandle, id: String, url: String) -> Result<Value, String> {
    appservices::set_address(&cfg(&app), &id, &url).await
}

/// The technologies the question offers, for a project's settings (app 2.0.0b33).
#[tauri::command]
async fn tech_list(app: AppHandle) -> Result<Value, String> {
    appprojects::tech_list(&cfg(&app)).await
}

/// The browser test of a run and its gaps for Finish this (Bubs app 2.0.0b36).
#[tauri::command]
async fn browser_report(app: AppHandle, run_id: String) -> Result<Value, String> {
    browsertest::report(&cfg(&app), &run_id).await
}

#[tauri::command]
async fn browser_shot(app: AppHandle, run_id: String, name: String) -> Result<String, String> {
    browsertest::shot(&cfg(&app), &run_id, &name).await
}

/// Pictures with a request and pointing at a page (Bubs app 2.0.0b49).
#[tauri::command]
async fn picture_support(app: AppHandle) -> Result<Value, String> {
    pictures::support(&cfg(&app)).await
}

#[tauri::command]
async fn picture_estimate(app: AppHandle, sizes: Value) -> Result<Value, String> {
    pictures::estimate(&cfg(&app), &sizes).await
}

#[tauri::command]
async fn point_snapshot(app: AppHandle, address: String, run_id: Option<String>, width: u32, height: u32) -> Result<Value, String> {
    pictures::snapshot(&cfg(&app), &address, run_id.as_deref(), width, height).await
}

#[tauri::command]
async fn point_where(app: AppHandle, info: Value, run_id: Option<String>) -> Result<Value, String> {
    pictures::where_is(&cfg(&app), &info, run_id.as_deref()).await
}

#[tauri::command]
async fn run_pictures(app: AppHandle, run_id: String) -> Result<Value, String> {
    pictures::list(&cfg(&app), &run_id).await
}

#[tauri::command]
async fn run_picture(app: AppHandle, run_id: String, name: String) -> Result<String, String> {
    pictures::picture(&cfg(&app), &run_id, &name).await
}

#[tauri::command]
async fn finish_run(app: AppHandle, run_id: String) -> Result<Value, String> {
    browsertest::finish(&cfg(&app), &run_id).await
}

/// What a run changed in its folder, one file's diff, and undo / redo (Bubs app 2.0.0b40).
#[tauri::command]
async fn run_changes(app: AppHandle, run_id: String) -> Result<Value, String> {
    changes::view(&cfg(&app), &run_id).await
}

#[tauri::command]
async fn change_diff(app: AppHandle, run_id: String, path: String) -> Result<Value, String> {
    changes::diff(&cfg(&app), &run_id, &path).await
}

#[tauri::command]
async fn undo_run(app: AppHandle, run_id: String, paths: Option<Vec<String>>, anyway: Option<bool>) -> Result<Value, String> {
    changes::undo(&cfg(&app), &run_id, paths, anyway.unwrap_or(false)).await
}

#[tauri::command]
async fn redo_run(app: AppHandle, run_id: String) -> Result<Value, String> {
    changes::redo(&cfg(&app), &run_id).await
}

/// Two AIs race on one request (Bubs app 2.0.0b59): the race card, the pick, stop and deleting the copies.
#[tauri::command]
async fn race_view(app: AppHandle, race_id: String) -> Result<Value, String> {
    race::view(&cfg(&app), &race_id).await
}

#[tauri::command]
async fn race_pick(app: AppHandle, race_id: String, side: String) -> Result<Value, String> {
    race::pick(&cfg(&app), &race_id, &side).await
}

#[tauri::command]
async fn race_stop(app: AppHandle, race_id: String) -> Result<Value, String> {
    race::stop(&cfg(&app), &race_id).await
}

#[tauri::command]
async fn race_delete_copies(app: AppHandle, race_id: String) -> Result<Value, String> {
    race::delete_copies(&cfg(&app), &race_id).await
}

/// Put it online (Bubs app 2.0.0b54): hosting accounts, the review card and the person's own press.
#[tauri::command]
async fn hosting_list(app: AppHandle) -> Result<Value, String> {
    publish::hosting(&cfg(&app)).await
}

/// The one call that carries a hosting token from the page: passed to the app once, never sent back.
#[tauri::command]
async fn hosting_save(app: AppHandle, host: String, token: String, account_id: Option<String>) -> Result<Value, String> {
    publish::save_token(&cfg(&app), &host, &token, account_id).await
}

#[tauri::command]
async fn hosting_forget(app: AppHandle, host: String) -> Result<Value, String> {
    publish::forget_token(&cfg(&app), &host).await
}

#[tauri::command]
async fn hosting_get_flyctl(app: AppHandle) -> Result<Value, String> {
    publish::get_flyctl(&cfg(&app)).await
}

#[tauri::command]
async fn publish_state(app: AppHandle, project: String) -> Result<Value, String> {
    publish::state(&cfg(&app), &project).await
}

#[tauri::command]
async fn publish_review(app: AppHandle, project: String, opts: Value) -> Result<Value, String> {
    publish::review(&cfg(&app), &project, opts).await
}

#[tauri::command]
async fn publish_go(app: AppHandle, project: String, press: Value) -> Result<Value, String> {
    publish::publish(&cfg(&app), &project, press).await
}

#[tauri::command]
async fn publish_offline(app: AppHandle, project: String) -> Result<Value, String> {
    publish::offline(&cfg(&app), &project).await
}

#[tauri::command]
async fn publish_delete(app: AppHandle, project: String, confirm_name: String) -> Result<Value, String> {
    publish::delete(&cfg(&app), &project, &confirm_name).await
}

/// GitHub projects (Bubs app, planned 2.0.0b60): the account, opening a repository, the review card and the
/// person's own press of Send. The token goes to the app once, when the person presses Save.
#[tauri::command]
async fn github_account(app: AppHandle) -> Result<Value, String> {
    github::account(&cfg(&app)).await
}

#[tauri::command]
async fn github_save(app: AppHandle, token: String) -> Result<Value, String> {
    github::save_token(&cfg(&app), &token).await
}

#[tauri::command]
async fn github_forget(app: AppHandle) -> Result<Value, String> {
    github::forget_token(&cfg(&app)).await
}

#[tauri::command]
async fn github_repo(app: AppHandle, repo: String) -> Result<Value, String> {
    github::repo(&cfg(&app), &repo).await
}

#[tauri::command]
async fn github_open(app: AppHandle, repo: String, parent: String, project: Value) -> Result<Value, String> {
    github::open(&cfg(&app), &repo, &parent, project).await
}

#[tauri::command]
async fn github_state(app: AppHandle, project: String, refresh: bool) -> Result<Value, String> {
    github::state(&cfg(&app), &project, refresh).await
}

#[tauri::command]
async fn github_link(app: AppHandle, project: String) -> Result<Value, String> {
    github::link(&cfg(&app), &project).await
}

#[tauri::command]
async fn github_review(app: AppHandle, project: String, opts: Value) -> Result<Value, String> {
    github::review(&cfg(&app), &project, opts).await
}

#[tauri::command]
async fn github_diff(app: AppHandle, project: String, path: String) -> Result<Value, String> {
    github::diff(&cfg(&app), &project, &path).await
}

#[tauri::command]
async fn github_send(app: AppHandle, project: String, press: Value) -> Result<Value, String> {
    github::send(&cfg(&app), &project, press).await
}

#[tauri::command]
async fn github_latest(app: AppHandle, project: String) -> Result<Value, String> {
    github::latest(&cfg(&app), &project).await
}

/// Skills Bubs learned from web pages: listed, read, kept or removed by the person.
#[tauri::command]
async fn learned_skills(app: AppHandle) -> Result<Value, String> {
    appprojects::learned_skills(&cfg(&app)).await
}

#[tauri::command]
async fn learned_skill(app: AppHandle, id: String) -> Result<Value, String> {
    appprojects::learned_skill(&cfg(&app), &id).await
}

#[tauri::command]
async fn keep_skill(app: AppHandle, id: String, keep: bool) -> Result<(), String> {
    appprojects::keep_skill(&cfg(&app), &id, keep).await
}

/// The Skills page (app 2.0.0b45): every teammate's skills, which ones the given runs used, your own.
#[tauri::command]
async fn skills_page(app: AppHandle, runs: Option<Vec<String>>) -> Result<Value, String> {
    appprojects::skills_page(&cfg(&app), &runs.unwrap_or_default()).await
}

#[tauri::command]
async fn skill_pack(app: AppHandle, id: String) -> Result<Value, String> {
    appprojects::skill_pack(&cfg(&app), &id).await
}

#[tauri::command]
async fn skill_off(app: AppHandle, id: String, off: bool) -> Result<(), String> {
    appprojects::skill_off(&cfg(&app), &id, off).await
}

#[tauri::command]
async fn own_skill_save(app: AppHandle, role: String, title: String, text: String, slug: Option<String>) -> Result<Value, String> {
    appprojects::own_skill_save(&cfg(&app), &role, &title, &text, slug.as_deref()).await
}

#[tauri::command]
async fn own_skill_delete(app: AppHandle, role: String, slug: String) -> Result<(), String> {
    appprojects::own_skill_delete(&cfg(&app), &role, &slug).await
}

/// Memory that asks first (app 2.0.0b43): offers under finished requests, and what's kept, in Settings.
#[tauri::command]
async fn memory_offers(app: AppHandle) -> Result<Value, String> {
    memory::offers(&cfg(&app)).await
}

#[tauri::command]
async fn answer_memory(app: AppHandle, run: Option<String>, answer: Value) -> Result<Value, String> {
    memory::answer(&cfg(&app), run.as_deref(), &answer).await
}

#[tauri::command]
async fn memory_kept(app: AppHandle) -> Result<Value, String> {
    memory::kept(&cfg(&app)).await
}

#[tauri::command]
async fn edit_memory(app: AppHandle, id: u64, content: Option<Value>, scope: Option<String>) -> Result<Value, String> {
    memory::edit(&cfg(&app), id, content, scope).await
}

#[tauri::command]
async fn forget_memory(app: AppHandle, id: u64) -> Result<(), String> {
    memory::forget(&cfg(&app), id).await
}

#[tauri::command]
async fn memory_setting(app: AppHandle, what: String, on: bool) -> Result<Value, String> {
    memory::set(&cfg(&app), &what, on).await
}

/// Find more skills: the free search, the review before install, install, removal, suggestions, and the
/// AI search that runs only with the person's yes to the cost shown.
#[tauri::command]
async fn skill_find(app: AppHandle, q: String) -> Result<Value, String> {
    skillfind::find(&cfg(&app), &q).await
}

#[tauri::command]
async fn skill_find_ai_cost(app: AppHandle) -> Result<Value, String> {
    skillfind::ai_cost(&cfg(&app)).await
}

#[tauri::command]
async fn skill_find_ai(app: AppHandle, q: String, yes: bool) -> Result<Value, String> {
    skillfind::find_ai(&cfg(&app), &q, yes).await
}

#[tauri::command]
async fn skill_review(app: AppHandle, repo: String, path: Option<String>, q: Option<String>) -> Result<Value, String> {
    skillfind::review(&cfg(&app), &repo, path.as_deref().unwrap_or(""), q.as_deref().unwrap_or("")).await
}

#[tauri::command]
async fn skill_install(app: AppHandle, repo: String, path: Option<String>, sha: String, scope: String, project: Option<String>) -> Result<Value, String> {
    skillfind::install(&cfg(&app), &repo, path.as_deref().unwrap_or(""), &sha, &scope, project.as_deref()).await
}

#[tauri::command]
async fn skill_uninstall(app: AppHandle, slug: String, project: Option<String>) -> Result<(), String> {
    skillfind::uninstall(&cfg(&app), &slug, project.as_deref()).await
}

#[tauri::command]
async fn skill_suggest(app: AppHandle, goal: String, project: Option<String>) -> Result<Value, String> {
    skillfind::suggest(&cfg(&app), &goal, project.as_deref()).await
}

#[tauri::command]
async fn remove_knowledge(app: AppHandle, id: String, kid: String) -> Result<(), String> {
    appprojects::remove_knowledge(&cfg(&app), &id, &kid).await
}

/// Voice input. The microphone is on only between voice_start and voice_stop (or voice_cancel).
#[tauri::command]
async fn voice_status(app: AppHandle) -> Result<Value, String> {
    appprojects::voice_status(&cfg(&app)).await
}

#[tauri::command]
async fn voice_model(app: AppHandle) -> Result<Value, String> {
    appprojects::voice_model(&cfg(&app)).await
}

#[tauri::command]
async fn voice_start() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(voice::start).await.map_err(|_| "The microphone didn't start.".to_string())?
}

#[tauri::command]
async fn voice_stop(app: AppHandle) -> Result<String, String> {
    appprojects::voice_finish(&cfg(&app)).await
}

#[tauri::command]
async fn voice_cancel() {
    let _ = tauri::async_runtime::spawn_blocking(voice::cancel).await;
}

/// Ask which folder a chat works in, with the system's own folder dialog. The page gets back only the
/// path that was picked (or nothing, if the dialog was closed); it never reads the disk itself.
#[tauri::command]
async fn pick_folder(app: AppHandle, start: Option<String>) -> Result<Option<String>, String> {
    use tauri_plugin_dialog::DialogExt;
    // In a snap, start in the person's own home folder, not the snap's private one (see snaphome.rs).
    let start = start.map(|p| snaphome::current_revision(&p)).filter(|p| std::path::Path::new(p).is_dir())
        .map(std::path::PathBuf::from)
        .or_else(snaphome::user_home);
    let picked = tauri::async_runtime::spawn_blocking(move || {
        let mut d = app.dialog().file().set_title("Where should the team save its files?");
        if let Some(p) = start {
            d = d.set_directory(p);
        }
        d.blocking_pick_folder()
    }).await.map_err(|_| "The folder window closed unexpectedly. Try again.".to_string())?;
    Ok(picked.and_then(|p| p.into_path().ok()).map(|p| p.display().to_string()))
}

/// The models one provider's key can use, read from the provider (no tokens spent), for the model menu.
#[tauri::command]
async fn provider_models(app: AppHandle, provider: String) -> Result<Value, String> {
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    appsetup::provider_models(&s, &provider).await
}

/// The Bubs app's runs, newest first, for the chat list (the page groups them into chats).
#[tauri::command]
async fn list_runs(app: AppHandle) -> Result<Value, String> {
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    backend::list_runs(&s).await
}

/// Earlier runs of one chat: each request and the Captain's answer.
#[tauri::command]
async fn chat_turns(app: AppHandle, ids: Vec<String>) -> Result<Value, String> {
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    backend::chat_turns(&s, &ids).await
}

// ------------------------------------------------------------------ setting the Bubs app up
#[tauri::command]
fn start_app(app: AppHandle) -> Result<String, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    appsetup::start_app(&st.backend, &s)
}

#[tauri::command]
async fn stop_app(app: AppHandle) -> Result<String, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    appsetup::stop_app(&st.backend, &s).await
}

#[tauri::command]
async fn app_config(app: AppHandle) -> Result<Value, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    let mut v = if st.backend.app_online.load(std::sync::atomic::Ordering::SeqCst) {
        appsetup::app_config(&s).await?
    } else {
        json!({"providers": [], "provider": "", "model": "", "run_cost_limit": 0})
    };
    v["online"] = json!(st.backend.app_online.load(std::sync::atomic::Ordering::SeqCst));
    v["installed"] = json!(appsetup::find_app_command().is_some());
    v["keys_file"] = json!(appsetup::env_file().display().to_string());
    v["engine"] = json!(s.engine);
    v["engine_info"] = engine::to_json(&engine::info());
    if s.engine != "builtin" {
        let auto = tauri::async_runtime::spawn_blocking(appsetup::autostart_state).await.unwrap_or(Value::Null);
        v["autostart"] = auto;
    }
    Ok(v)
}

#[tauri::command]
async fn set_app_config(app: AppHandle, patch: Value) -> Result<Value, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    appsetup::set_app_config(&st.backend, &s, &patch).await
}

/// The one call that carries a secret from the page: saved by Rust, never sent back.
#[tauri::command]
async fn save_key(app: AppHandle, provider: String, key: String) -> Result<String, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    appsetup::save_key(&st.backend, &s, &provider, &key).await
}

/// Which stock photo keys are set: true/false per service, never a key.
#[tauri::command]
fn photo_keys() -> serde_json::Value {
    appsetup::photo_keys()
}

#[tauri::command]
async fn set_app_autostart(app: AppHandle, on: bool) -> Result<String, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    appsetup::set_autostart(&st.backend, &s, on).await
}

#[tauri::command]
async fn stop_run(app: AppHandle, run_id: String) -> Result<String, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    backend::stop_run(&st.backend, &s, &run_id).await
}

/// What waits for a yes in the Bubs app (id, kind, summary, asked_at only).
#[tauri::command]
async fn list_approvals(app: AppHandle) -> Result<Value, String> {
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    backend::approvals(&s).await
}

/// Answer one approval in the Bubs app: allow it once, or skip it.
#[tauri::command]
async fn answer_approval(app: AppHandle, id: String, allow: bool, for_run: Option<bool>) -> Result<(), String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    backend::answer_approval(&st.backend, &s, &id, allow, for_run.unwrap_or(false)).await
}

/// A teammate is waiting for a yes: make it hard to miss. The taskbar marks the window, and when the window
/// isn't in front, the computer shows a notification with what is asked. In the b30 cafe run Bubs Desktop
/// was collapsed, nobody saw the request, and it waited the full ten minutes.
#[tauri::command]
fn need_attention(app: AppHandle, window: tauri::WebviewWindow, title: Option<String>, body: Option<String>) {
    use tauri_plugin_notification::NotificationExt;
    if window.is_focused().unwrap_or(false) && window.is_visible().unwrap_or(false) {
        return;
    }
    let _ = window.request_user_attention(Some(tauri::UserAttentionType::Critical));
    let title: String = title.unwrap_or_else(|| "Bubs is waiting for your OK".into()).chars().take(80).collect();
    let body: String = body.unwrap_or_default().chars().take(200).collect();
    let _ = app.notification().builder().title(title).body(body).show();
}

/// Open the Bubs app's page in the browser. The address is built here from the saved backend
/// address, which only ever points at this computer.
#[tauri::command]
fn open_app_page(app: AppHandle) -> Result<(), String> {
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    let url = backend::app_page(&s)?;
    #[cfg(target_os = "linux")]
    let r = std::process::Command::new("xdg-open").arg(&url).spawn();
    #[cfg(target_os = "macos")]
    let r = std::process::Command::new("open").arg(&url).spawn();
    #[cfg(target_os = "windows")]
    let r = std::process::Command::new("explorer").arg(&url).spawn();
    r.map(|_| ()).map_err(|_| format!("Couldn't open the browser. The Bubs app is at {url}"))
}

/// Every Bubs project found on this computer, as last sent in `bubs://projects`.
#[tauri::command]
fn list_projects(app: AppHandle) -> Value {
    app.state::<AppState>().backend.projects.lock().unwrap().clone()
}

/// Follow one project in the panel, or `null` to follow whichever was active last. Saved for next time.
#[tauri::command]
fn select_project(app: AppHandle, id: Option<String>) -> Result<(), String> {
    let id = id.unwrap_or_default();
    if !projects::valid_choice(&id) {
        return Err("That isn't a project Bubs knows.".into());
    }
    let st = app.state::<AppState>();
    st.settings.lock().unwrap().project = id;
    persist(&app);
    st.backend.restart_now(); // stops following the old project's live run, if any
    Ok(())
}

// ------------------------------------------------------------------ Files and Preview tabs
/// The team's folder, asked of the app each time the Files tab opens: the folder the chat's last run
/// worked in (app 2.0.0b27 keeps it with the run), else the app's workspace. The page names only a run.
async fn find_root(app: &AppHandle, run: Option<&str>) -> Result<std::path::PathBuf, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    let base = backend::app_base(&s)?;
    let token = backend::read_token(&s.token_file)?;
    let c = backend::client(Some(std::time::Duration::from_secs(6)));
    let (code, v) = backend::get_json(&c, &format!("{base}/api/settings"), Some(&token)).await
        .map_err(|_| "Bubs isn't running yet, so it can't show the team's folder.".to_string())?;
    if code == 401 {
        return Err("The Bubs app refused the API token. Check the token file in Settings.".into());
    }
    let mut ws = v.as_ref().and_then(|v| v.get("workspace")).and_then(Value::as_str).unwrap_or("").to_string();
    if let Some(id) = run {
        let id = backend::check_run_id(id)?;
        if let Ok((200, Some(Value::Array(runs)))) = backend::get_json(&c, &format!("{base}/api/runs"), Some(&token)).await {
            if let Some(w) = runs.iter().find(|r| r.get("id").and_then(Value::as_str) == Some(id.as_str()))
                .and_then(|r| r.get("workspace")).and_then(Value::as_str).filter(|w| !w.is_empty()) {
                ws = w.to_string();
            }
        }
    }
    let fs_state = app.state::<files::FilesState>();
    files::set_root(&fs_state, &ws)
}

#[tauri::command]
async fn files_list(app: AppHandle, run: Option<String>) -> Result<Value, String> {
    let root = find_root(&app, run.as_deref()).await?;
    Ok(tauri::async_runtime::spawn_blocking(move || files::list(&root)).await.map_err(|e| e.to_string())?)
}

#[tauri::command]
async fn files_read(app: AppHandle, path: String) -> Result<Value, String> {
    let root = files::root(&app.state::<files::FilesState>())?;
    tauri::async_runtime::spawn_blocking(move || files::read(&root, &path)).await.map_err(|e| e.to_string())?
}

/// Save a file the person edited. Only files that already exist in the team's folder.
#[tauri::command]
async fn files_save(app: AppHandle, path: String, text: String, seen: u64, force: bool) -> Result<Value, String> {
    let root = files::root(&app.state::<files::FilesState>())?;
    tauri::async_runtime::spawn_blocking(move || files::write(&root, &path, &text, seen, force)).await.map_err(|e| e.to_string())?
}

/// A new empty file or folder in the team's folder (never replaces anything).
#[tauri::command]
async fn files_create(app: AppHandle, path: String, folder: bool) -> Result<Value, String> {
    let root = files::root(&app.state::<files::FilesState>())?;
    tauri::async_runtime::spawn_blocking(move || files::create(&root, &path, folder)).await.map_err(|e| e.to_string())?
}

#[tauri::command]
async fn files_rename(app: AppHandle, path: String, to: String) -> Result<Value, String> {
    let root = files::root(&app.state::<files::FilesState>())?;
    tauri::async_runtime::spawn_blocking(move || files::rename(&root, &path, &to)).await.map_err(|e| e.to_string())?
}

/// Delete a file (a copy is kept in the Bubs home's "deleted" folder first) or an empty folder.
#[tauri::command]
async fn files_delete(app: AppHandle, path: String) -> Result<Value, String> {
    let root = files::root(&app.state::<files::FilesState>())?;
    let keep = appsetup::bubs_home().join("deleted");
    tauri::async_runtime::spawn_blocking(move || files::delete(&root, &path, &keep)).await.map_err(|e| e.to_string())?
}

#[tauri::command]
fn files_open_folder(app: AppHandle) -> Result<(), String> {
    let root = files::root(&app.state::<files::FilesState>())?;
    files::open_folder(&root)
}

/// Where an address opens: the team's files and servers on this computer show in the Preview tab
/// ("files", "local"); any other site opens in a separate preview window ("web") that can't reach Bubs.
#[tauri::command]
fn preview_open(app: AppHandle, url: String) -> Result<Value, String> {
    let (kind, url) = files::preview_kind(&url)?;
    if kind == "web" {
        let u: url::Url = url.parse().map_err(|_| "That isn't a web address.".to_string())?;
        if let Some(w) = app.get_webview_window("preview") {
            w.navigate(u).map_err(|_| "Couldn't open that page.".to_string())?;
            let _ = w.show();
            let _ = w.set_focus();
        } else {
            // No capability names this window, so its pages can't call any Bubs command.
            tauri::WebviewWindowBuilder::new(&app, "preview", tauri::WebviewUrl::External(u))
                .title("Bubs preview").inner_size(1100.0, 760.0).min_inner_size(400.0, 300.0)
                .build().map_err(|_| "Couldn't open the preview window.".to_string())?;
        }
    }
    Ok(json!({"kind": kind, "url": url}))
}

#[tauri::command]
fn quit_app(app: AppHandle) {
    quit(&app);
}

#[tauri::command]
fn show_window(app: AppHandle) {
    open_window(&app);
}

#[tauri::command]
fn show_pip(app: AppHandle) {
    pip_mode(&app);
}

fn handle_args(app: &AppHandle, args: &[String]) {
    if args.iter().any(|a| a == "--toggle") {
        toggle(app);
    } else if args.iter().any(|a| a == "--collapse") {
        window::set_mode(app, "collapsed");
    } else if args.iter().any(|a| a == "--quit") {
        quit(app);
    } else if args.iter().any(|a| a == "--pip") {
        show(app);
    } else {
        open_window(app);
    }
}

pub fn run() {
    let mut s = settings::load();
    s.click_through = false;
    let backend_choice = display::choose_backend(&s.display_backend);
    let autostarted = std::env::args().any(|a| a == "--autostart");

    let state = AppState {
        settings: Mutex::new(s),
        win: window::WinState::default(),
        backend: Arc::new(backend::Shared::default()),
        display: Mutex::new(display::DisplayInfo::default()),
        backend_choice,
        shortcut: Mutex::new(Err("Not registered yet.".into())),
        tray: Mutex::new(None),
    };

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| handle_args(app, &args)))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec!["--autostart"])))
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, _sc, ev| {
                    if ev.state() == ShortcutState::Pressed {
                        toggle(app);
                    }
                })
                .build(),
        )
        .manage(state)
        .manage(files::FilesState::default())
        // The Preview tab's view of the team's built files: bubsfiles://localhost/<path>, from that folder only.
        .register_asynchronous_uri_scheme_protocol("bubsfiles", |ctx, req, responder| {
            // Only the full window's Preview tab is served; pages in the separate preview window are not.
            let root = if ctx.webview_label() == "app" {
                ctx.app_handle().state::<files::FilesState>().root.lock().unwrap().clone()
            } else {
                None
            };
            let path = req.uri().path().to_string();
            tauri::async_runtime::spawn_blocking(move || {
                let (code, mime, body) = files::serve(root.as_deref(), &path);
                let resp = tauri::http::Response::builder().status(code).header("Content-Type", mime)
                    .header("Cache-Control", "no-store").header("X-Content-Type-Options", "nosniff")
                    .body(body).unwrap_or_default();
                responder.respond(resp);
            });
        })
        .invoke_handler(tauri::generate_handler![
            snapshot, set_mode, update_settings, restart_connection, start_drag, start_resize, start_run, stop_run, list_runs, chat_turns, start_app, stop_app, app_config, set_app_config, save_key, photo_keys, set_app_autostart, list_projects, select_project, list_approvals, answer_approval, open_app_page, quit_app, show_window, show_pip, pick_folder, provider_models, need_attention, files_list, files_read, files_save, files_create, files_rename, files_delete, files_open_folder, preview_open,
            app_projects, app_project, save_project, delete_project, jobs_list, job_get, job_save, job_delete, job_run, jobs_pause, add_knowledge, remove_knowledge, tech_list, learned_skills, learned_skill, keep_skill, memory_offers, answer_memory, memory_kept, edit_memory, forget_memory, memory_setting, skills_page, skill_pack, skill_off, own_skill_save, own_skill_delete, skill_find, skill_find_ai_cost, skill_find_ai, skill_review, skill_install, skill_uninstall, skill_suggest, services_view, services_keys, services_live, services_test, services_address,
            browser_report, browser_shot, finish_run, run_changes, change_diff, undo_run, redo_run, race_view, race_pick, race_stop, race_delete_copies, picture_support, picture_estimate, point_snapshot, point_where, run_pictures, run_picture,
            hosting_list, hosting_save, hosting_forget, hosting_get_flyctl, publish_state, publish_review, publish_go, publish_offline, publish_delete,
            github_account, github_save, github_forget, github_repo, github_open, github_state, github_link, github_review, github_diff, github_send, github_latest,
            voice_status, voice_model, voice_start, voice_stop, voice_cancel
        ])
        .setup(move |app| {
            let h = app.handle().clone();
            let st = h.state::<AppState>();
            let s = st.settings.lock().unwrap().clone();
            if let Some(w) = h.get_webview_window("main") {
                let _ = w.set_always_on_top(s.always_on_top);
                let _ = w.set_skip_taskbar(true);
                let _ = w.set_shadow(false);
                let _ = w.set_visible_on_all_workspaces(true);
            }
            *st.shortcut.lock().unwrap() = register_shortcut(&h, &s.shortcut);
            match tray::build(&h) {
                Ok(items) => *st.tray.lock().unwrap() = Some(items),
                Err(e) => eprintln!("bubs-desktop: no tray icon: {e}"),
            }
            // Keep launch-at-login matching the setting (the entry may have been removed by hand).
            let al = h.autolaunch();
            if s.launch_on_startup && !al.is_enabled().unwrap_or(false) {
                let _ = al.enable();
            }
            refresh_display(&h);
            backend::spawn(h.clone(), st.backend.clone());
            engine::spawn(h.clone());
            if s.start_in == "window" && !autostarted {
                open_window(&h);
            }
            let start = match s.mode.as_str() {
                "hidden" if autostarted => "hidden",
                // With the full window open, Pip starts small: both show the same chat.
                "expanded" if s.start_in != "window" || autostarted => "expanded",
                _ => "collapsed",
            };
            window::set_mode(&h, start);
            Ok(())
        })
        .on_window_event(|w, ev| if w.label() == "app" {
            if let WindowEvent::CloseRequested { api, .. } = ev {
                // Closing the full window leaves Pip in the corner; Quit is in the tray and Settings.
                api.prevent_close();
                pip_mode(w.app_handle());
            }
        } else { match ev {
            WindowEvent::Moved(_) => window::on_moved(w.app_handle()),
            WindowEvent::Resized(_) => window::on_resized(w.app_handle()),
            WindowEvent::CloseRequested { api, .. } => {
                // Alt+F4 and the like hide the companion; Quit is in the tray and the panel menu.
                api.prevent_close();
                window::set_mode(w.app_handle(), "hidden");
            }
            WindowEvent::ScaleFactorChanged { .. } => {
                let mode = w.app_handle().state::<AppState>().settings.lock().unwrap().mode.clone();
                window::set_mode(w.app_handle(), &mode);
            }
            _ => {}
        }})
        .build(tauri::generate_context!())
        .expect("error while building Bubs Desktop");

    app.run(|h, ev| {
        match ev {
            RunEvent::ExitRequested { .. } => persist(h),
            RunEvent::Exit => engine::stop(),
            _ => {}
        }
    });
}
