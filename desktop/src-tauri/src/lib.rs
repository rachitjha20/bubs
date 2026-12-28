//! Bubs Desktop: the Bubs squad as a floating, always-on-top desktop companion.
//!
//! Rust owns everything native (window placement, tray, global shortcut, launch at login, settings)
//! and the connection to the Bubs backend (`backend.rs`). The page in `../src` only draws what it is
//! sent and asks for changes through the commands below. It never sees the API token.

pub mod appsetup;
pub mod backend;
pub mod display;
pub mod engine;
pub mod projects;
pub mod settings;
pub mod tray;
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
async fn start_run(app: AppHandle, goal: String, after: Option<String>, folder: Option<String>) -> Result<String, String> {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    backend::start_run(&st.backend, &s, &goal, after.as_deref(), folder.as_deref()).await
}

/// Ask which folder a chat works in, with the system's own folder dialog. The page gets back only the
/// path that was picked (or nothing, if the dialog was closed); it never reads the disk itself.
#[tauri::command]
async fn pick_folder(app: AppHandle, start: Option<String>) -> Result<Option<String>, String> {
    use tauri_plugin_dialog::DialogExt;
    let start = start.filter(|p| std::path::Path::new(p).is_dir())
        .map(std::path::PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(std::path::PathBuf::from));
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

/// A teammate is waiting for a yes: make the window hard to miss (the taskbar flashes or marks it).
#[tauri::command]
fn need_attention(window: tauri::WebviewWindow) {
    if !window.is_focused().unwrap_or(false) {
        let _ = window.request_user_attention(Some(tauri::UserAttentionType::Informational));
    }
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
        .invoke_handler(tauri::generate_handler![
            snapshot, set_mode, update_settings, restart_connection, start_drag, start_resize, start_run, stop_run, list_runs, chat_turns, start_app, stop_app, app_config, set_app_config, save_key, set_app_autostart, list_projects, select_project, list_approvals, answer_approval, open_app_page, quit_app, show_window, show_pip, pick_folder, provider_models, need_attention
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
