//! The floating window: mascot (collapsed) and squad panel (expanded), where it sits, and how it keeps
//! inside the screen. All placement is done in physical pixels of the monitor the window is on, with
//! sizes worked out from that monitor's own scale factor, so it lands right on mixed-DPI setups.
//!
//! - Expanding grows the panel away from the nearest screen edges (a mascot at the bottom right opens
//!   up and to the left), and collapsing puts the mascot back in the matching corner of the panel.
//! - A window dropped within SNAP px of an edge snaps to a small margin from it.
//! - Every placement is clamped into the monitor's work area (panels and docks excluded).
//! - The mascot's spot is saved with the monitor's name; on a monitor that's gone, the default corner
//!   of the primary monitor is used instead.

use serde::Serialize;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter, Manager, Monitor, PhysicalPosition, PhysicalSize, WebviewWindow};

use crate::settings::SavedPos;
use crate::AppState;

pub const MARGIN: f64 = 12.0; // logical px kept between the window and a screen edge
pub const SNAP: f64 = 28.0; // logical px: closer than this to an edge snaps to MARGIN

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}

impl Rect {
    fn cx(&self) -> i32 { self.x + self.w / 2 }
    fn cy(&self) -> i32 { self.y + self.h / 2 }
    fn contains(&self, x: i32, y: i32) -> bool {
        x >= self.x && y >= self.y && x < self.x + self.w && y < self.y + self.h
    }
}

/// Which way the panel opens: the side of the screen the mascot is on.
#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
pub struct Anchor {
    pub right: bool,
    pub bottom: bool,
}

pub fn anchor_for(r: Rect, area: Rect) -> Anchor {
    Anchor { right: r.cx() > area.cx(), bottom: r.cy() > area.cy() }
}

pub fn clamp(mut r: Rect, area: Rect, margin: i32) -> Rect {
    let w = r.w.min(area.w - 2 * margin).max(1);
    let h = r.h.min(area.h - 2 * margin).max(1);
    r.w = w;
    r.h = h;
    r.x = r.x.clamp(area.x + margin, (area.x + area.w - margin - w).max(area.x + margin));
    r.y = r.y.clamp(area.y + margin, (area.y + area.h - margin - h).max(area.y + margin));
    r
}

pub fn snap(mut r: Rect, area: Rect, threshold: i32, margin: i32) -> Rect {
    if (r.x - area.x).abs() < threshold { r.x = area.x + margin; }
    if (area.x + area.w - (r.x + r.w)).abs() < threshold { r.x = area.x + area.w - margin - r.w; }
    if (r.y - area.y).abs() < threshold { r.y = area.y + margin; }
    if (area.y + area.h - (r.y + r.h)).abs() < threshold { r.y = area.y + area.h - margin - r.h; }
    clamp(r, area, margin)
}

/// The panel for a mascot at `m`: the mascot's outer corner stays put and the panel grows inward.
pub fn expand_from(m: Rect, w: i32, h: i32, area: Rect, margin: i32) -> (Rect, Anchor) {
    let a = anchor_for(m, area);
    let x = if a.right { m.x + m.w - w } else { m.x };
    let y = if a.bottom { m.y + m.h - h } else { m.y };
    (clamp(Rect { x, y, w, h }, area, margin), a)
}

/// The mascot for a panel at `p`: in the panel's corner nearest the screen edges.
pub fn collapse_from(p: Rect, size: i32, area: Rect, margin: i32) -> Rect {
    let a = anchor_for(p, area);
    let x = if a.right { p.x + p.w - size } else { p.x };
    let y = if a.bottom { p.y + p.h - size } else { p.y };
    clamp(Rect { x, y, w: size, h: size }, area, margin)
}

pub fn default_spot(corner: &str, size: i32, area: Rect, margin: i32) -> Rect {
    let right = corner.ends_with("right");
    let bottom = corner.starts_with("bottom");
    let x = if right { area.x + area.w - margin - size } else { area.x + margin };
    let y = if bottom { area.y + area.h - margin - size } else { area.y + margin };
    Rect { x, y, w: size, h: size }
}

fn area_of(m: &Monitor) -> Rect {
    let wa = m.work_area();
    let (pos, size) = (wa.position, wa.size);
    if size.width > 0 && size.height > 0 {
        Rect { x: pos.x, y: pos.y, w: size.width as i32, h: size.height as i32 }
    } else {
        Rect { x: m.position().x, y: m.position().y, w: m.size().width as i32, h: m.size().height as i32 }
    }
}

fn monitor_name(m: &Monitor) -> String {
    m.name().cloned().unwrap_or_default()
}

/// The monitor holding the point, else the nearest one, else the primary.
fn monitor_at(win: &WebviewWindow, x: i32, y: i32) -> Option<Monitor> {
    let all = win.available_monitors().unwrap_or_default();
    if let Some(m) = all.iter().find(|m| {
        let r = Rect { x: m.position().x, y: m.position().y, w: m.size().width as i32, h: m.size().height as i32 };
        r.contains(x, y)
    }) {
        return Some(m.clone());
    }
    let nearest = all.iter().min_by_key(|m| {
        let r = area_of(m);
        let dx = (r.cx() - x) as i64;
        let dy = (r.cy() - y) as i64;
        dx * dx + dy * dy
    });
    nearest.cloned().or_else(|| win.primary_monitor().ok().flatten())
}

fn outer_rect(win: &WebviewWindow) -> Option<Rect> {
    let p = win.outer_position().ok()?;
    let s = win.outer_size().ok()?;
    Some(Rect { x: p.x, y: p.y, w: s.width as i32, h: s.height as i32 })
}

fn px(logical: f64, scale: f64) -> i32 {
    (logical * scale).round() as i32
}

#[derive(Default)]
pub struct WinState {
    /// Moves made by Bubs itself until this instant aren't treated as the user dragging.
    pub own_move_until: std::sync::Mutex<Option<Instant>>,
    pub move_gen: AtomicU64,
    pub resize_gen: AtomicU64,
    pub anchor: std::sync::Mutex<Option<Anchor>>,
}

fn mark_own_move(app: &AppHandle) {
    let st = app.state::<AppState>();
    *st.win.own_move_until.lock().unwrap() = Some(Instant::now() + Duration::from_millis(450));
}

fn own_move(app: &AppHandle) -> bool {
    let st = app.state::<AppState>();
    let until = *st.win.own_move_until.lock().unwrap();
    until.is_some_and(|t| Instant::now() < t)
}

/// Where the mascot should be: the saved spot if its monitor is still here, else the default corner.
fn mascot_rect(app: &AppHandle, win: &WebviewWindow) -> (Rect, Rect, f64) {
    let s = app.state::<AppState>().settings.lock().unwrap().clone();
    if let Some(SavedPos { x, y, monitor }) = s.position.clone() {
        if let Some(m) = monitor_at(win, x, y) {
            let fits = monitor.is_empty() || monitor_name(&m) == monitor;
            let area = area_of(&m);
            if fits && area.contains(x, y) {
                let size = px(s.mascot_size(), m.scale_factor());
                let margin = px(MARGIN, m.scale_factor());
                return (clamp(Rect { x, y, w: size, h: size }, area, margin), area, m.scale_factor());
            }
        }
    }
    let m = win.primary_monitor().ok().flatten().or_else(|| win.current_monitor().ok().flatten());
    let (area, scale) = m.as_ref().map(|m| (area_of(m), m.scale_factor()))
        .unwrap_or((Rect { x: 0, y: 0, w: 1280, h: 800 }, 1.0));
    let size = px(s.mascot_size(), scale);
    (default_spot(&s.default_position, size, area, px(MARGIN, scale)), area, scale)
}

fn place(app: &AppHandle, win: &WebviewWindow, r: Rect) {
    mark_own_move(app);
    let _ = win.set_size(PhysicalSize::new(r.w as u32, r.h as u32));
    let _ = win.set_position(PhysicalPosition::new(r.x, r.y));
}

#[derive(Clone, Serialize)]
pub struct ModeInfo {
    pub mode: String,
    pub anchor: Option<Anchor>,
}

/// The mascot with a note beside it ("peek"), in logical px: the note's width and the window's least height.
pub const PEEK_W: f64 = 330.0;
pub const PEEK_H: f64 = 170.0;

/// Show the window as `mode` (collapsed | expanded | hidden), placed and sized for it.
pub fn set_mode(app: &AppHandle, mode: &str) {
    let Some(win) = app.get_webview_window("main") else { return };
    let st = app.state::<AppState>();
    let mode = if mode == "reset" {
        // Back to the default corner: forget the saved spot, and place from scratch.
        let mut g = st.settings.lock().unwrap();
        g.position = None;
        g.mode = "reset".into();
        "collapsed"
    } else {
        mode
    };
    let prev = st.settings.lock().unwrap().mode.clone();
    let s = st.settings.lock().unwrap().clone();
    match mode {
        "hidden" => {
            remember_spot(app, &win);
            let _ = win.hide();
        }
        "expanded" => {
            // Start from where the mascot is (or would be), so the panel opens next to it.
            let (m, area, scale) = if (prev == "collapsed" || prev == "peek") && win.is_visible().unwrap_or(false) {
                let r = outer_rect(&win).unwrap_or(mascot_rect(app, &win).0);
                let mon = monitor_at(&win, r.cx(), r.cy());
                let (area, scale) = mon.map(|m| (area_of(&m), m.scale_factor())).unwrap_or((r, 1.0));
                let size = px(s.mascot_size(), scale);
                let m = if prev == "peek" { collapse_from(r, size, area, px(MARGIN, scale)) } else { Rect { w: size, h: size, ..r } };
                (m, area, scale)
            } else {
                mascot_rect(app, &win)
            };
            let (w, h) = s.panel_size();
            let (r, a) = expand_from(m, px(w, scale), px(h, scale), area, px(MARGIN, scale));
            *st.win.anchor.lock().unwrap() = Some(a);
            let _ = win.set_ignore_cursor_events(false);
            // GTK ignores resize requests on a non-resizable window, so the window stays resizable
            // and size limits do the work: the panel can be resized between them.
            let _ = win.set_resizable(true);
            let _ = win.set_min_size(Some(tauri::LogicalSize::new(320.0, 420.0)));
            let _ = win.set_max_size(Some(tauri::LogicalSize::new(640.0, 960.0)));
            place(app, &win, r);
            let _ = win.show();
            let _ = win.set_focus();
        }
        "peek" => {
            // The mascot stays where it is; the window widens away from the screen edges for the note.
            let (m, area, scale) = if (prev == "collapsed" || prev == "peek") && win.is_visible().unwrap_or(false) {
                let r = outer_rect(&win).unwrap_or(mascot_rect(app, &win).0);
                let mon = monitor_at(&win, r.cx(), r.cy());
                let (area, scale) = mon.map(|m| (area_of(&m), m.scale_factor())).unwrap_or((r, 1.0));
                let size = px(s.mascot_size(), scale);
                let m = if prev == "peek" { collapse_from(r, size, area, px(MARGIN, scale)) } else { Rect { w: size, h: size, ..r } };
                (m, area, scale)
            } else {
                mascot_rect(app, &win)
            };
            let w = m.w + px(PEEK_W, scale);
            let h = m.h.max(px(PEEK_H, scale));
            let (r, a) = expand_from(m, w, h, area, px(MARGIN, scale));
            *st.win.anchor.lock().unwrap() = Some(a);
            let l = tauri::LogicalSize::new(r.w as f64 / scale, r.h as f64 / scale);
            let _ = win.set_resizable(true);
            let _ = win.set_min_size(Some(l));
            let _ = win.set_max_size(Some(l));
            place(app, &win, r);
            let _ = win.show();
            // The note has buttons, so it always takes clicks, and it never takes the focus.
            let _ = win.set_ignore_cursor_events(false);
        }
        _ => {
            let (r, area, scale) = if (prev == "expanded" || prev == "peek") && win.is_visible().unwrap_or(false) {
                let p = outer_rect(&win).unwrap_or(mascot_rect(app, &win).0);
                let mon = monitor_at(&win, p.cx(), p.cy());
                let (area, scale) = mon.map(|m| (area_of(&m), m.scale_factor())).unwrap_or((p, 1.0));
                (collapse_from(p, px(s.mascot_size(), scale), area, px(MARGIN, scale)), area, scale)
            } else {
                mascot_rect(app, &win)
            };
            let _ = area;
            *st.win.anchor.lock().unwrap() = None;
            // Pinned to the mascot's size by equal min and max limits (see above).
            let l = tauri::LogicalSize::new(r.w as f64 / scale, r.h as f64 / scale);
            let _ = win.set_resizable(true);
            let _ = win.set_min_size(Some(l));
            let _ = win.set_max_size(Some(l));
            place(app, &win, r);
            let _ = win.show();
            let _ = win.set_ignore_cursor_events(s.click_through);
        }
    }
    let real = if mode == "expanded" || mode == "hidden" || mode == "peek" { mode } else { "collapsed" };
    {
        let mut g = st.settings.lock().unwrap();
        g.mode = real.to_string();
    }
    if real != "hidden" {
        // Save the spot once the window manager has placed it.
        let app2 = app.clone();
        tauri::async_runtime::spawn(async move {
            tokio::time::sleep(Duration::from_millis(500)).await;
            if let Some(w) = app2.get_webview_window("main") {
                remember_spot(&app2, &w);
            }
            crate::persist(&app2);
        });
    } else {
        crate::persist(app);
    }
    let anchor = *st.win.anchor.lock().unwrap();
    let _ = app.emit("bubs://mode", ModeInfo { mode: real.to_string(), anchor });
    crate::tray::sync(app);
}

/// Save where the mascot is, or would be if the open panel collapsed now.
fn remember_spot(app: &AppHandle, win: &WebviewWindow) {
    let st = app.state::<AppState>();
    let Some(r) = outer_rect(win) else { return };
    if !win.is_visible().unwrap_or(false) {
        return;
    }
    let Some(m) = monitor_at(win, r.cx(), r.cy()) else { return };
    let area = area_of(&m);
    let mut s = st.settings.lock().unwrap();
    let size = px(s.mascot_size(), m.scale_factor());
    let margin = px(MARGIN, m.scale_factor());
    let spot = if s.mode == "expanded" || s.mode == "peek" { collapse_from(r, size, area, margin) } else { clamp(Rect { w: size, h: size, ..r }, area, margin) };
    s.position = Some(SavedPos { x: spot.x, y: spot.y, monitor: monitor_name(&m) });
}

/// The user moved the window: once they stop, snap to a near edge and save the spot.
pub fn on_moved(app: &AppHandle) {
    if own_move(app) {
        return;
    }
    let st = app.state::<AppState>();
    let gen = st.win.move_gen.fetch_add(1, Ordering::SeqCst) + 1;
    let app2 = app.clone();
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(Duration::from_millis(350)).await;
        let st = app2.state::<AppState>();
        if st.win.move_gen.load(Ordering::SeqCst) != gen {
            return; // still moving
        }
        let Some(win) = app2.get_webview_window("main") else { return };
        let Some(r) = outer_rect(&win) else { return };
        if let Some(m) = monitor_at(&win, r.cx(), r.cy()) {
            let area = area_of(&m);
            let sc = m.scale_factor();
            let snapped = snap(r, area, px(SNAP, sc), px(MARGIN, sc));
            if snapped != r {
                place(&app2, &win, Rect { w: r.w, h: r.h, ..snapped });
            }
            let expanded = st.settings.lock().unwrap().mode == "expanded";
            if expanded {
                let a = anchor_for(snapped, area);
                *st.win.anchor.lock().unwrap() = Some(a);
                let _ = app2.emit("bubs://mode", ModeInfo { mode: "expanded".into(), anchor: Some(a) });
            }
        }
        let _ = app2.emit("bubs://moved", ());
        tokio::time::sleep(Duration::from_millis(120)).await;
        remember_spot(&app2, &win);
        crate::persist(&app2);
    });
}

/// The user resized the open panel: keep that size for next time.
pub fn on_resized(app: &AppHandle) {
    let st = app.state::<AppState>();
    if st.settings.lock().unwrap().mode != "expanded" || own_move(app) {
        return;
    }
    let gen = st.win.resize_gen.fetch_add(1, Ordering::SeqCst) + 1;
    let app2 = app.clone();
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(Duration::from_millis(400)).await;
        let st = app2.state::<AppState>();
        if st.win.resize_gen.load(Ordering::SeqCst) != gen {
            return;
        }
        let Some(win) = app2.get_webview_window("main") else { return };
        let (Ok(size), Ok(scale)) = (win.inner_size(), win.scale_factor()) else { return };
        {
            let mut s = st.settings.lock().unwrap();
            if s.mode != "expanded" {
                return;
            }
            let l = size.to_logical::<f64>(scale);
            s.expanded_w = Some(l.width.round().clamp(320.0, 640.0));
            s.expanded_h = Some(l.height.round().clamp(420.0, 960.0));
        }
        crate::persist(&app2);
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    const AREA: Rect = Rect { x: 0, y: 0, w: 1920, h: 1040 };

    #[test]
    fn expands_away_from_the_nearest_edges() {
        let m = default_spot("bottom-right", 72, AREA, 12);
        assert_eq!(m, Rect { x: 1836, y: 956, w: 72, h: 72 });
        let (p, a) = expand_from(m, 370, 580, AREA, 12);
        assert!(a.right && a.bottom);
        assert_eq!((p.x + p.w, p.y + p.h), (m.x + m.w, m.y + m.h)); // outer corner kept
        let m2 = default_spot("top-left", 72, AREA, 12);
        let (p2, a2) = expand_from(m2, 370, 580, AREA, 12);
        assert!(!a2.right && !a2.bottom);
        assert_eq!((p2.x, p2.y), (m2.x, m2.y));
    }

    #[test]
    fn collapse_returns_the_mascot_to_its_corner() {
        let m = default_spot("bottom-right", 72, AREA, 12);
        let (p, _) = expand_from(m, 370, 580, AREA, 12);
        assert_eq!(collapse_from(p, 72, AREA, 12), m);
    }

    #[test]
    fn always_kept_on_screen_and_snapped() {
        let r = clamp(Rect { x: -500, y: 5000, w: 370, h: 580 }, AREA, 12);
        assert_eq!((r.x, r.y), (12, 1040 - 12 - 580));
        // a panel taller than the screen shrinks to fit
        let r = clamp(Rect { x: 0, y: 0, w: 400, h: 2000 }, AREA, 12);
        assert_eq!(r.h, 1040 - 24);
        let s = snap(Rect { x: 1840, y: 300, w: 72, h: 72 }, AREA, 28, 12);
        assert_eq!(s.x, 1920 - 12 - 72);
        assert_eq!(s.y, 300);
    }

    #[test]
    fn second_monitor_offsets_are_respected() {
        let right = Rect { x: 1920, y: 0, w: 2560, h: 1400 };
        let m = default_spot("bottom-left", 80, right, 12);
        assert_eq!((m.x, m.y), (1932, 1400 - 12 - 80));
        let (p, a) = expand_from(m, 400, 650, right, 12);
        assert!(!a.right && a.bottom);
        assert!(p.x >= right.x);
    }
}
