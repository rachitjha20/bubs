//! The tray icon and its menu. On Linux the tray goes through AppIndicator, which shows the menu on
//! any click (it has no separate left-click event), so every action is a menu item.

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager, Wry};

use crate::AppState;

pub struct TrayItems {
    pub on_top: CheckMenuItem<Wry>,
    pub click_through: CheckMenuItem<Wry>,
}

pub fn build(app: &AppHandle) -> tauri::Result<TrayItems> {
    let window = MenuItem::with_id(app, "window", "Open the Bubs window", true, None::<&str>)?;
    let open = MenuItem::with_id(app, "open", "Open Pip's panel", true, None::<&str>)?;
    let collapse = MenuItem::with_id(app, "collapse", "Collapse Bubs", true, None::<&str>)?;
    let squad = MenuItem::with_id(app, "squad", "Show squad", true, None::<&str>)?;
    let settings = MenuItem::with_id(app, "settings", "Settings", true, None::<&str>)?;
    let restart = MenuItem::with_id(app, "restart", "Restart connection", true, None::<&str>)?;
    let hide = MenuItem::with_id(app, "hide", "Hide Bubs", true, None::<&str>)?;
    let (top, ct) = {
        let s = app.state::<AppState>().settings.lock().unwrap().clone();
        (s.always_on_top, s.click_through)
    };
    let on_top = CheckMenuItem::with_id(app, "on_top", "Always on top", true, top, None::<&str>)?;
    let click_through = CheckMenuItem::with_id(app, "click_through", "Click-through mascot", true, ct, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Bubs", true, None::<&str>)?;
    let sep = || PredefinedMenuItem::separator(app);
    let menu = Menu::with_items(app, &[
        &window, &open, &collapse, &squad, &settings, &sep()?, &restart, &hide, &sep()?, &on_top, &click_through, &sep()?, &quit,
    ])?;
    let icon = tauri::image::Image::from_bytes(include_bytes!("../icons/tray.png"))?;
    TrayIconBuilder::with_id("bubs")
        .icon(icon)
        .tooltip("Bubs")
        .menu(&menu)
        .show_menu_on_left_click(true)
        .on_menu_event(|app, ev| handle(app, ev.id.as_ref()))
        .build(app)?;
    Ok(TrayItems { on_top, click_through })
}

pub fn handle(app: &AppHandle, id: &str) {
    match id {
        "window" => crate::open_window(app),
        "open" => crate::show(app),
        "collapse" => crate::window::set_mode(app, "collapsed"),
        "squad" => crate::window::set_mode(app, "expanded"),
        "settings" => {
            crate::window::set_mode(app, "expanded");
            let _ = app.emit("bubs://open", "settings");
        }
        "restart" => app.state::<AppState>().backend.restart_now(),
        "hide" => crate::window::set_mode(app, "hidden"),
        "on_top" => {
            let v = !app.state::<AppState>().settings.lock().unwrap().always_on_top;
            let _ = crate::apply_patch(app, serde_json::json!({"always_on_top": v}));
        }
        "click_through" => {
            let v = !app.state::<AppState>().settings.lock().unwrap().click_through;
            let _ = crate::apply_patch(app, serde_json::json!({"click_through": v}));
        }
        "quit" => crate::quit(app),
        _ => {}
    }
}

/// Bring the check marks in line with the settings.
pub fn sync(app: &AppHandle) {
    let st = app.state::<AppState>();
    let s = st.settings.lock().unwrap().clone();
    let tray = st.tray.lock().unwrap();
    if let Some(t) = tray.as_ref() {
        let _ = t.on_top.set_checked(s.always_on_top);
        let _ = t.click_through.set_checked(s.click_through);
    }
}
