//! What this desktop session can do for a floating window, found out at start, and shown in Settings so
//! nothing is quietly pretended. The main fact is X11 against Wayland:
//!
//! - On X11 a window can place itself, stay above others, skip the taskbar and grab a global shortcut;
//!   transparency needs a compositing manager (every mainstream desktop runs one).
//! - Native Wayland windows can do none of the first four: the compositor decides. So on a Wayland
//!   session Bubs runs through XWayland by default (GDK_BACKEND=x11), which GNOME, KDE and most
//!   others provide, and where those features work again. The user can turn that off in Settings
//!   (display backend: wayland), and then Settings lists what stops working.

use serde::Serialize;

#[derive(Clone, Debug, Serialize, Default)]
pub struct Feature {
    pub name: String,
    /// ok | limited | unavailable | unknown
    pub status: String,
    pub note: String,
}

#[derive(Clone, Debug, Serialize, Default)]
pub struct DisplayInfo {
    /// x11 | wayland | unknown (from XDG_SESSION_TYPE / WAYLAND_DISPLAY / DISPLAY)
    pub session: String,
    /// What Bubs' window uses: x11 (directly or through XWayland) | wayland | default
    pub backend: String,
    pub desktop: String,
    pub xwayland: bool,
    pub composited: Option<bool>,
    pub features: Vec<Feature>,
}

fn env(k: &str) -> String {
    std::env::var(k).unwrap_or_default()
}

pub fn session_type() -> String {
    let t = env("XDG_SESSION_TYPE").to_lowercase();
    if t == "wayland" || t == "x11" {
        return t;
    }
    if !env("WAYLAND_DISPLAY").is_empty() {
        "wayland".into()
    } else if !env("DISPLAY").is_empty() {
        "x11".into()
    } else {
        "unknown".into()
    }
}

/// Decide the GTK backend before GTK starts. Returns what was chosen.
pub fn choose_backend(pref: &str) -> String {
    if !cfg!(target_os = "linux") {
        return "default".into();
    }
    let given = env("GDK_BACKEND");
    if !given.is_empty() {
        return given; // the user's own environment wins
    }
    let session = session_type();
    let want_x11 = match pref {
        "x11" => true,
        "wayland" => false,
        _ => session == "wayland" && !env("DISPLAY").is_empty(), // XWayland is there
    };
    if want_x11 && session == "wayland" {
        // SAFETY: called from main before any thread is started.
        unsafe { std::env::set_var("GDK_BACKEND", "x11") };
        return "x11".into();
    }
    if session == "wayland" { "wayland".into() } else if session == "x11" { "x11".into() } else { "default".into() }
}

pub fn describe(backend: &str, composited: Option<bool>, shortcut: &Result<String, String>, tray_ok: bool) -> DisplayInfo {
    let session = session_type();
    let xwayland = session == "wayland" && backend.starts_with("x11");
    let native_wayland = session == "wayland" && !xwayland;
    let f = |name: &str, status: &str, note: &str| Feature { name: name.into(), status: status.into(), note: note.into() };
    let mut features = vec![];
    features.push(match composited {
        Some(true) => f("Transparency", "ok", "A compositor is running, so the space around the mascot is see-through."),
        Some(false) => f("Transparency", "unavailable", "No compositor is running, so the window can't be see-through. Bubs draws a solid rounded panel instead. Start your desktop's compositor (or picom) to fix it."),
        None => f("Transparency", "unknown", "Couldn't ask the desktop whether it composites windows."),
    });
    if native_wayland {
        features.push(f("Always on top", "unavailable", "Native Wayland lets the compositor decide stacking. Set Display backend to Auto to run through XWayland, or use your compositor's own 'always on top' rule."));
        features.push(f("Saved position", "unavailable", "Native Wayland windows can't place themselves; the compositor picks where Bubs opens."));
        features.push(f("Skip taskbar", "limited", "Depends on the compositor under native Wayland."));
    } else {
        features.push(f("Always on top", "ok", if xwayland { "Through XWayland. Your compositor honours it for X11 windows (GNOME, KDE and most others do)." } else { "X11 window manager hint (_NET_WM_STATE_ABOVE)." }));
        features.push(f("Saved position", "ok", "Placed on the monitor it was on, kept inside the work area."));
        features.push(f("Skip taskbar", "ok", "The floating window has no taskbar entry."));
    }
    features.push(match shortcut {
        Ok(s) if native_wayland => f("Global shortcut", "limited", &format!("{s} is registered, but under native Wayland it only works while an X11 window has focus. Bind a desktop shortcut to `bubs-desktop --toggle` instead.")),
        Ok(s) => f("Global shortcut", "ok", &format!("{s} toggles Bubs from any app.")),
        Err(e) => f("Global shortcut", "unavailable", &format!("{e} Running `bubs-desktop --toggle` (for example from a desktop shortcut) does the same.")),
    });
    features.push(if tray_ok {
        f("Tray icon", "ok", "Shown where your desktop has a tray. GNOME needs the AppIndicator extension; without one, run bubs-desktop again to bring Bubs back.")
    } else {
        f("Tray icon", "unavailable", "Couldn't create a tray icon. Running bubs-desktop again brings Bubs back.")
    });
    features.push(f("Multiple monitors", if native_wayland { "limited" } else { "ok" }, "Bubs remembers which monitor it was on and falls back to the primary one if that's gone."));
    DisplayInfo {
        session,
        backend: backend.into(),
        desktop: env("XDG_CURRENT_DESKTOP"),
        xwayland,
        composited,
        features,
    }
}
