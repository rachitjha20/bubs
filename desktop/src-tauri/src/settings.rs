//! Preferences and window state, kept in one JSON file in the user's config folder
//! (`$XDG_CONFIG_HOME/dev.bubs.desktop/settings.json` on Linux). Written atomically: a temporary file
//! made with create-new in the same folder, then renamed over the old one. Unknown or missing fields
//! fall back to their defaults, so an older or newer file never stops Bubs from starting.

use serde::{Deserialize, Serialize};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

pub const IDENTIFIER: &str = "dev.bubs.desktop";

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct SavedPos {
    /// Physical pixels, the window's outer top-left corner in collapsed (mascot) form.
    pub x: i32,
    pub y: i32,
    /// The monitor it was on, so a position on a monitor that has since been unplugged isn't used.
    pub monitor: String,
}

impl Default for SavedPos {
    fn default() -> Self {
        Self { x: 0, y: 0, monitor: String::new() }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct Settings {
    /// builtin = Desktop runs its own Bubs engine (the default; no web app needed). external = use the
    /// Bubs app or widget server at `backend_url`, as Desktop 0.7 and older did.
    pub engine: String,
    /// window | pip: what Desktop opens with. The full window, or only Pip in the corner.
    pub start_in: String,
    pub backend_url: String,
    /// auto | plugin | app
    pub backend_kind: String,
    /// The Bubs app's API token file. Empty = $BUBS_HOME/api-token, else ~/.bubs/api-token.
    pub token_file: String,
    pub poll_ms: u64,
    pub launch_on_startup: bool,
    pub always_on_top: bool,
    /// Lets clicks pass through the collapsed mascot. Never saved as on: see `for_disk`.
    pub click_through: bool,
    /// bottom-right | bottom-left | top-right | top-left
    pub default_position: String,
    /// system | light | dark
    pub theme: String,
    /// compact | regular | large
    pub widget_size: String,
    /// full | reduced | off
    pub animations: String,
    pub shortcut: String,
    /// auto | x11 | wayland. auto runs through XWayland on a Wayland session, because native Wayland
    /// windows can't place themselves, stay on top or take a global shortcut.
    pub display_backend: String,
    /// collapsed | expanded | hidden, as it was when Bubs last closed.
    pub mode: String,
    pub position: Option<SavedPos>,
    /// Logical size of the expanded panel after the user resized it.
    pub expanded_w: Option<f64>,
    pub expanded_h: Option<f64>,
    /// The project the panel follows: an id from the project list, or empty to follow whichever was
    /// active last.
    pub project: String,
    /// The first-start setup (provider, key, model) was finished or skipped, so it doesn't open again.
    pub welcomed: bool,
    /// The folder picked last for a chat's files, where the folder dialog opens next time.
    pub last_folder: String,
    /// Ask before every file the team saves, even a new one in the chat's own folder. Off by default:
    /// picking the folder is the yes for new files there (replacing or deleting a file still asks).
    pub ask_before_saving: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            engine: "builtin".into(),
            start_in: "window".into(),
            backend_url: "http://127.0.0.1:8765".into(),
            backend_kind: "auto".into(),
            token_file: String::new(),
            poll_ms: 1000,
            launch_on_startup: false,
            always_on_top: true,
            click_through: false,
            default_position: "bottom-right".into(),
            theme: "system".into(),
            widget_size: "regular".into(),
            animations: "full".into(),
            shortcut: "Ctrl+Alt+B".into(),
            display_backend: "auto".into(),
            mode: "collapsed".into(),
            position: None,
            expanded_w: None,
            expanded_h: None,
            project: String::new(),
            welcomed: false,
            last_folder: String::new(),
            ask_before_saving: false,
        }
    }
}

fn pick<'a>(v: &'a str, allowed: &[&'a str], default: &'a str) -> String {
    if allowed.contains(&v) { v.to_string() } else { default.to_string() }
}

impl Settings {
    /// Every value inside its allowed set or range, so a hand-edited file can't break the window.
    pub fn sanitized(mut self) -> Self {
        let d = Settings::default();
        self.engine = pick(&self.engine, &["builtin", "external"], "builtin");
        self.start_in = pick(&self.start_in, &["window", "pip"], "window");
        self.backend_kind = pick(&self.backend_kind, &["auto", "plugin", "app"], "auto");
        self.default_position = pick(&self.default_position,
            &["bottom-right", "bottom-left", "top-right", "top-left"], "bottom-right");
        self.theme = pick(&self.theme, &["system", "light", "dark"], "system");
        self.widget_size = pick(&self.widget_size, &["compact", "regular", "large"], "regular");
        self.animations = pick(&self.animations, &["full", "reduced", "off"], "full");
        self.display_backend = pick(&self.display_backend, &["auto", "x11", "wayland"], "auto");
        self.mode = pick(&self.mode, &["collapsed", "expanded", "hidden", "peek"], "collapsed");
        self.poll_ms = self.poll_ms.clamp(250, 10_000);
        if crate::backend::check_folder(&self.last_folder).is_err() {
            self.last_folder.clear();
        }
        if !crate::projects::valid_choice(&self.project) {
            self.project.clear();
        }
        if self.backend_url.trim().is_empty() {
            self.backend_url = d.backend_url;
        }
        if self.shortcut.trim().is_empty() {
            self.shortcut = d.shortcut;
        }
        self.expanded_w = self.expanded_w.filter(|w| w.is_finite()).map(|w| w.clamp(320.0, 640.0));
        self.expanded_h = self.expanded_h.filter(|h| h.is_finite()).map(|h| h.clamp(420.0, 960.0));
        self
    }

    /// Click-through always starts off: a restart is a sure way back to a mascot you can click.
    pub fn for_disk(&self) -> Self {
        let mut s = self.clone();
        s.click_through = false;
        s
    }

    /// The mascot's size in logical pixels.
    pub fn mascot_size(&self) -> f64 {
        match self.widget_size.as_str() { "compact" => 64.0, "large" => 80.0, _ => 72.0 }
    }

    /// The expanded panel's logical size: the user's own size, else the preset.
    pub fn panel_size(&self) -> (f64, f64) {
        let (w, h) = match self.widget_size.as_str() {
            "compact" => (340.0, 500.0),
            "large" => (400.0, 650.0),
            _ => (370.0, 580.0),
        };
        (self.expanded_w.unwrap_or(w), self.expanded_h.unwrap_or(h))
    }
}

/// `$XDG_CONFIG_HOME/<identifier>`, the same folder Tauri's app_config_dir uses on Linux. Worked out
/// by hand because the display backend must be chosen from it before Tauri starts.
pub fn config_dir() -> PathBuf {
    #[cfg(target_os = "linux")]
    {
        if let Some(x) = std::env::var_os("XDG_CONFIG_HOME").filter(|v| !v.is_empty()) {
            return PathBuf::from(x).join(IDENTIFIER);
        }
    }
    #[cfg(target_os = "windows")]
    {
        if let Some(x) = std::env::var_os("APPDATA") {
            return PathBuf::from(x).join(IDENTIFIER);
        }
    }
    let home = std::env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from("."));
    #[cfg(target_os = "macos")]
    {
        return home.join("Library/Application Support").join(IDENTIFIER);
    }
    #[allow(unreachable_code)]
    home.join(".config").join(IDENTIFIER)
}

pub fn path() -> PathBuf {
    config_dir().join("settings.json")
}

pub fn load_from(p: &Path) -> Settings {
    match fs::read_to_string(p) {
        Ok(text) => serde_json::from_str::<Settings>(&text).unwrap_or_default().sanitized(),
        Err(_) => Settings::default(),
    }
}

pub fn load() -> Settings {
    load_from(&path())
}

pub fn save_to(p: &Path, s: &Settings) -> std::io::Result<()> {
    let dir = p.parent().unwrap_or(Path::new("."));
    fs::create_dir_all(dir)?;
    let body = serde_json::to_vec_pretty(&s.for_disk()).map_err(std::io::Error::other)?;
    // A fresh, unpredictable name made with create_new: never writes into someone else's file.
    let mut n: u64 = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos() as u64).unwrap_or(0) ^ (std::process::id() as u64) << 32;
    for _ in 0..16 {
        let tmp = dir.join(format!(".settings.{n:x}.tmp"));
        match OpenOptions::new().write(true).create_new(true).open(&tmp) {
            Ok(mut f) => {
                f.write_all(&body)?;
                f.sync_all()?;
                drop(f);
                return fs::rename(&tmp, p).inspect_err(|_| { let _ = fs::remove_file(&tmp); });
            }
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => n = n.wrapping_mul(6364136223846793005).wrapping_add(1),
            Err(e) => return Err(e),
        }
    }
    Err(std::io::Error::other("could not make a temporary settings file"))
}

pub fn save(s: &Settings) -> std::io::Result<()> {
    save_to(&path(), s)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmpdir(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("bubs-desktop-test-{tag}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn round_trip_keeps_preferences_but_never_click_through() {
        let d = tmpdir("rt");
        let p = d.join("settings.json");
        let mut s = Settings::default();
        s.theme = "dark".into();
        s.mode = "expanded".into();
        s.click_through = true;
        s.position = Some(SavedPos { x: 10, y: 20, monitor: "HDMI-1".into() });
        save_to(&p, &s).unwrap();
        let back = load_from(&p);
        assert_eq!(back.theme, "dark");
        assert_eq!(back.mode, "expanded");
        assert_eq!(back.position, s.position);
        assert!(!back.click_through);
        // no temporary files left behind
        assert_eq!(fs::read_dir(&d).unwrap().count(), 1);
    }

    #[test]
    fn bad_values_fall_back() {
        let d = tmpdir("bad");
        let p = d.join("settings.json");
        fs::write(&p, r#"{"theme":"neon","poll_ms":1,"widget_size":"huge","expanded_w":99999,"mystery":true}"#).unwrap();
        let s = load_from(&p);
        assert_eq!(s.theme, "system");
        assert_eq!(s.poll_ms, 250);
        assert_eq!(s.widget_size, "regular");
        assert_eq!(s.expanded_w, Some(640.0));
        fs::write(&p, "not json").unwrap();
        assert_eq!(load_from(&p), Settings::default());
        assert_eq!(load_from(&d.join("missing.json")), Settings::default());
    }

    #[test]
    fn sizes_follow_the_preset() {
        let mut s = Settings::default();
        s.widget_size = "large".into();
        assert_eq!(s.mascot_size(), 80.0);
        assert_eq!(s.panel_size(), (400.0, 650.0));
        s.expanded_w = Some(360.0);
        assert_eq!(s.panel_size().0, 360.0);
    }
}
