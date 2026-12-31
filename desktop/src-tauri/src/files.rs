//! The Files and Preview tabs: read and save what the team wrote, and show it.
//!
//! Everything here stays inside one folder, the Bubs app's workspace (the folder the team writes in).
//! The page names files only by a path relative to that folder; Rust finds the folder itself, refuses
//! anything that would lead out of it (`..`, absolute paths, links), and never follows a link.
//! The same rules serve the built files to the Preview tab through the `bubsfiles:` address.

use serde_json::{json, Value};
use std::fs;
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::Mutex;
use std::time::UNIX_EPOCH;

/// Largest file the editor opens (bigger ones are almost never hand-edited source).
pub const MAX_EDIT_BYTES: u64 = 2 * 1024 * 1024;
/// Largest file the Preview tab serves.
pub const MAX_SERVE_BYTES: u64 = 64 * 1024 * 1024;
/// The file list stops here so a huge folder can't freeze the window.
pub const MAX_ENTRIES: usize = 3000;
const MAX_DEPTH: usize = 10;
/// Folders the list leaves out: tools' caches and installs, not the team's work.
pub const SKIP_DIRS: &[&str] = &[".git", "node_modules", "__pycache__", ".venv", "venv", "target", ".bubs", ".next",
    ".cache", ".pytest_cache", ".mypy_cache", ".idea", ".vscode"];

#[derive(Default)]
pub struct FilesState {
    /// The workspace last found (canonical); the preview address serves from it.
    pub root: Mutex<Option<PathBuf>>,
}

/// The folder as the Bubs app reports it, made canonical. It must exist and be a folder.
pub fn set_root(state: &FilesState, raw: &str) -> Result<PathBuf, String> {
    let p = expand_home(raw.trim());
    if p.as_os_str().is_empty() {
        return Err("The Bubs app didn't say which folder the team works in.".into());
    }
    if !p.is_dir() {
        return Err(format!("The team's folder {} doesn't exist yet. It appears after the first request that writes a file.", p.display()));
    }
    let c = p.canonicalize().map_err(|_| format!("Couldn't open the team's folder {}.", p.display()))?;
    *state.root.lock().unwrap() = Some(c.clone());
    Ok(c)
}

pub fn root(state: &FilesState) -> Result<PathBuf, String> {
    state.root.lock().unwrap().clone().ok_or_else(|| "Open the Files tab first, so Bubs knows the team's folder.".to_string())
}

fn expand_home(raw: &str) -> PathBuf {
    crate::snaphome::expand_home(raw)
}

/// A path the page sent, checked: relative, plain names only (no `..`, no root, no drive), at most 1024 bytes.
pub fn clean_rel(rel: &str) -> Result<PathBuf, String> {
    let rel = rel.trim_start_matches('/');
    if rel.is_empty() || rel.len() > 1024 || rel.contains('\0') || rel.contains('\\') {
        return Err("That isn't a file in the team's folder.".into());
    }
    let mut out = PathBuf::new();
    for c in Path::new(rel).components() {
        match c {
            Component::Normal(n) => out.push(n),
            Component::CurDir => {}
            _ => return Err("That isn't a file in the team's folder.".into()),
        }
    }
    if out.as_os_str().is_empty() {
        return Err("That isn't a file in the team's folder.".into());
    }
    Ok(out)
}

/// The real file for a relative path: inside root, and no link anywhere on the way.
pub fn resolve(root: &Path, rel: &str) -> Result<PathBuf, String> {
    let rel = clean_rel(rel)?;
    let mut cur = root.to_path_buf();
    for part in rel.components() {
        cur.push(part);
        match fs::symlink_metadata(&cur) {
            Ok(m) if m.file_type().is_symlink() => return Err("Bubs doesn't follow links out of the team's folder.".into()),
            Ok(_) => {}
            Err(_) => return Err(format!("{} isn't there any more.", rel.display())),
        }
    }
    // Belt and braces: the canonical path must still be under the root.
    let c = cur.canonicalize().map_err(|_| format!("{} isn't there any more.", rel.display()))?;
    if !c.starts_with(root) {
        return Err("That isn't a file in the team's folder.".into());
    }
    Ok(c)
}

fn mtime_ms(m: &fs::Metadata) -> u64 {
    m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_millis() as u64).unwrap_or(0)
}

fn rel_string(root: &Path, p: &Path) -> String {
    p.strip_prefix(root).unwrap_or(p).components()
        .map(|c| c.as_os_str().to_string_lossy().into_owned()).collect::<Vec<_>>().join("/")
}

/// Every file and folder under root, folders first, then by name. Links and the SKIP_DIRS are left out.
pub fn list(root: &Path) -> Value {
    let mut out = Vec::new();
    let mut truncated = false;
    walk(root, root, 0, &mut out, &mut truncated);
    json!({"root": root.display().to_string(), "name": root.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default(),
           "entries": out, "truncated": truncated})
}

fn walk(root: &Path, dir: &Path, depth: usize, out: &mut Vec<Value>, truncated: &mut bool) {
    let Ok(rd) = fs::read_dir(dir) else { return };
    let mut items: Vec<(bool, String, PathBuf, fs::Metadata)> = rd.filter_map(|e| e.ok()).filter_map(|e| {
        let m = fs::symlink_metadata(e.path()).ok()?;
        if m.file_type().is_symlink() { return None; }
        let name = e.file_name().to_string_lossy().into_owned();
        Some((m.is_dir(), name, e.path(), m))
    }).collect();
    items.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.to_lowercase().cmp(&b.1.to_lowercase())));
    for (is_dir, name, path, m) in items {
        if out.len() >= MAX_ENTRIES {
            *truncated = true;
            return;
        }
        if is_dir && SKIP_DIRS.contains(&name.as_str()) {
            continue;
        }
        if !is_dir && name == ".bubs-start.log" {
            continue; // the run check's own log
        }
        out.push(json!({"path": rel_string(root, &path), "dir": is_dir, "size": if is_dir { 0 } else { m.len() },
                        "mtime": mtime_ms(&m), "depth": depth}));
        if is_dir && depth + 1 < MAX_DEPTH {
            walk(root, &path, depth + 1, out, truncated);
        }
    }
}

/// One file for the editor: its text, or why it can't be edited here (too big, not text).
pub fn read(root: &Path, rel: &str) -> Result<Value, String> {
    let p = resolve(root, rel)?;
    let m = fs::metadata(&p).map_err(|e| e.to_string())?;
    if !m.is_file() {
        return Err("That's a folder, not a file.".into());
    }
    let base = json!({"path": rel_string(root, &p), "size": m.len(), "mtime": mtime_ms(&m)});
    if m.len() > MAX_EDIT_BYTES {
        return Ok(merge(base, json!({"text": null, "why": "This file is over 2 MB, too big to edit here. Open it in your own editor."})));
    }
    let mut bytes = Vec::with_capacity(m.len() as usize);
    fs::File::open(&p).and_then(|mut f| f.read_to_end(&mut bytes)).map_err(|_| "Couldn't read that file.".to_string())?;
    if bytes.iter().take(8192).any(|&b| b == 0) {
        return Ok(merge(base, json!({"text": null, "why": "This isn't a text file, so it can't be edited here."})));
    }
    match String::from_utf8(bytes) {
        Ok(t) => Ok(merge(base, json!({"text": t}))),
        Err(_) => Ok(merge(base, json!({"text": null, "why": "This file isn't UTF-8 text, so it can't be edited here."}))),
    }
}

fn merge(mut a: Value, b: Value) -> Value {
    if let (Some(a), Value::Object(b)) = (a.as_object_mut(), b) {
        a.extend(b);
    }
    a
}

/// Save an existing file. `seen` is the change time the page read; if the file changed since (the team
/// wrote it again, say), nothing is written unless `force`. The new text goes to a fresh file next to it
/// (created exclusively, never a predictable name) that then replaces the old one in one step.
pub fn write(root: &Path, rel: &str, text: &str, seen: u64, force: bool) -> Result<Value, String> {
    if text.len() as u64 > MAX_EDIT_BYTES {
        return Err("That's over 2 MB, too big to save from here.".into());
    }
    let p = resolve(root, rel)?;
    let m = fs::metadata(&p).map_err(|e| e.to_string())?;
    if !m.is_file() {
        return Err("That's a folder, not a file.".into());
    }
    if !force && seen != 0 && mtime_ms(&m) != seen {
        return Ok(json!({"saved": false, "conflict": true, "mtime": mtime_ms(&m)}));
    }
    let dir = p.parent().ok_or("That file has no folder.")?;
    let name = p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    let (tmp, mut f) = fresh_file(dir, &name)?;
    let r = f.write_all(text.as_bytes()).and_then(|_| f.sync_all());
    drop(f);
    if r.is_err() {
        let _ = fs::remove_file(&tmp);
        return Err("Couldn't save: the disk refused the write.".into());
    }
    let _ = fs::set_permissions(&tmp, m.permissions());
    if fs::rename(&tmp, &p).is_err() {
        let _ = fs::remove_file(&tmp);
        return Err("Couldn't save that file.".into());
    }
    let nm = fs::metadata(&p).map(|m| mtime_ms(&m)).unwrap_or(0);
    Ok(json!({"saved": true, "conflict": false, "mtime": nm, "path": rel_string(root, &p)}))
}

fn fresh_file(dir: &Path, name: &str) -> Result<(PathBuf, fs::File), String> {
    for _ in 0..16 {
        let mut b = [0u8; 8];
        fill_random(&mut b);
        let tag: String = b.iter().map(|x| format!("{x:02x}")).collect();
        let tmp = dir.join(format!(".{name}.bubs-{tag}"));
        match fs::OpenOptions::new().write(true).create_new(true).open(&tmp) {
            Ok(f) => return Ok((tmp, f)),
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(_) => return Err("Couldn't save: Bubs may not write in that folder.".into()),
        }
    }
    Err("Couldn't save that file.".into())
}

fn fill_random(b: &mut [u8]) {
    let ok = fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(b)).is_ok();
    if !ok {
        // Windows: no /dev/urandom. Time, process and a counter are enough for a name made with create_new.
        use std::hash::{BuildHasher, Hasher};
        let mut h = std::collections::hash_map::RandomState::new().build_hasher();
        h.write_u128(std::time::SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0));
        h.write_u32(std::process::id());
        for (i, x) in h.finish().to_le_bytes().iter().enumerate() {
            if i < b.len() { b[i] = *x; }
        }
    }
}

/// Where a new file or folder would go: every folder on the way exists (or is made, with `make`), is a real
/// folder and no link; the last part must not exist yet. Returns the full path.
fn new_path(root: &Path, rel: &str, make: bool) -> Result<PathBuf, String> {
    let rel = clean_rel(rel)?;
    let parts: Vec<_> = rel.components().collect();
    let mut cur = root.to_path_buf();
    for part in &parts[..parts.len() - 1] {
        cur.push(part);
        match fs::symlink_metadata(&cur) {
            Ok(m) if m.file_type().is_symlink() => return Err("Bubs doesn't follow links out of the team's folder.".into()),
            Ok(m) if !m.is_dir() => return Err("That isn't a folder in the team's folder.".into()),
            Ok(_) => {}
            Err(_) if make => fs::create_dir(&cur).map_err(|_| "Couldn't make that folder.".to_string())?,
            Err(_) => return Err(format!("{} isn't there any more.", rel.display())),
        }
    }
    let c = cur.canonicalize().map_err(|_| "That isn't a file in the team's folder.".to_string())?;
    if !c.starts_with(root) {
        return Err("That isn't a file in the team's folder.".into());
    }
    let p = c.join(parts[parts.len() - 1]);
    if fs::symlink_metadata(&p).is_ok() {
        return Err(format!("There is already a {}.", rel_string(root, &p)));
    }
    Ok(p)
}

/// A new empty file, or a folder. Folders on the way are made; nothing that exists is replaced.
pub fn create(root: &Path, rel: &str, folder: bool) -> Result<Value, String> {
    let p = new_path(root, rel, true)?;
    let made = if folder { fs::create_dir(&p).map(|_| ()) } else { fs::OpenOptions::new().write(true).create_new(true).open(&p).map(|_| ()) };
    made.map_err(|e| if e.kind() == std::io::ErrorKind::AlreadyExists { format!("There is already a {}.", rel_string(root, &p)) }
                     else { "Couldn't make that here.".to_string() })?;
    let m = fs::metadata(&p).map_err(|e| e.to_string())?;
    Ok(json!({"path": rel_string(root, &p), "dir": folder, "mtime": mtime_ms(&m)}))
}

/// Rename or move a file or folder inside the team's folder. Never replaces anything at the new name.
pub fn rename(root: &Path, rel: &str, to: &str) -> Result<Value, String> {
    let src = resolve(root, rel)?;
    let dst = new_path(root, to, true)?;
    if src.is_dir() && dst.starts_with(&src) {
        return Err("A folder can't go inside itself.".into());
    }
    if src.is_dir() {
        fs::rename(&src, &dst).map_err(|_| "Couldn't rename that.".to_string())?;
    } else {
        // A hard link fails if the name was taken in the meantime; rename would quietly replace it.
        match fs::hard_link(&src, &dst) {
            Ok(()) => { let _ = fs::remove_file(&src); }
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => return Err(format!("There is already a {}.", to.trim_matches('/'))),
            Err(_) => fs::rename(&src, &dst).map_err(|_| "Couldn't rename that.".to_string())?,
        }
    }
    Ok(json!({"path": rel_string(root, &dst)}))
}

/// Delete a file (a copy goes to `keep` first, under the time and its path) or an empty folder.
pub fn delete(root: &Path, rel: &str, keep: &Path) -> Result<Value, String> {
    let p = resolve(root, rel)?;
    let r = rel_string(root, &p);
    if p.is_dir() {
        if fs::read_dir(&p).map(|mut d| d.next().is_some()).unwrap_or(true) {
            return Err("Only empty folders are deleted from here. Delete the files in it first.".into());
        }
        fs::remove_dir(&p).map_err(|_| "Couldn't delete that folder.".to_string())?;
        return Ok(json!({"deleted": r, "kept": ""}));
    }
    let stamp = std::time::SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    let copy = keep.join(stamp.to_string()).join(clean_rel(&r)?);
    if let Some(d) = copy.parent() {
        fs::create_dir_all(d).map_err(|_| "Couldn't keep a copy, so nothing was deleted.".to_string())?;
    }
    fs::copy(&p, &copy).map_err(|_| "Couldn't keep a copy, so nothing was deleted.".to_string())?;
    fs::remove_file(&p).map_err(|_| "Couldn't delete that file.".to_string())?;
    Ok(json!({"deleted": r, "kept": copy.display().to_string()}))
}

/// What a built file is served as in the Preview tab.
pub fn mime(path: &Path) -> &'static str {
    match path.extension().and_then(|e| e.to_str()).map(|e| e.to_ascii_lowercase()).as_deref() {
        Some("html") | Some("htm") => "text/html; charset=utf-8",
        Some("css") => "text/css; charset=utf-8",
        Some("js") | Some("mjs") => "text/javascript; charset=utf-8",
        Some("json") | Some("map") => "application/json",
        Some("svg") => "image/svg+xml",
        Some("png") => "image/png",
        Some("jpg") | Some("jpeg") => "image/jpeg",
        Some("gif") => "image/gif",
        Some("webp") => "image/webp",
        Some("avif") => "image/avif",
        Some("ico") => "image/x-icon",
        Some("woff") => "font/woff",
        Some("woff2") => "font/woff2",
        Some("ttf") => "font/ttf",
        Some("wasm") => "application/wasm",
        Some("mp4") => "video/mp4",
        Some("webm") => "video/webm",
        Some("mp3") => "audio/mpeg",
        Some("wav") => "audio/wav",
        Some("txt") | Some("md") => "text/plain; charset=utf-8",
        Some("xml") => "application/xml",
        Some("pdf") => "application/pdf",
        _ => "application/octet-stream",
    }
}

/// A request for `bubsfiles://localhost/<path>`: (status, content type, body). A folder serves its index.html.
pub fn serve(root: Option<&Path>, url_path: &str) -> (u16, &'static str, Vec<u8>) {
    let Some(root) = root else {
        return (404, "text/plain; charset=utf-8", b"Open the Files tab first, so Bubs knows the team's folder.".to_vec());
    };
    let decoded = percent_decode(url_path.split(['?', '#']).next().unwrap_or(""));
    let rel = decoded.trim_start_matches('/');
    let target = if rel.is_empty() { Ok(root.to_path_buf()) } else { resolve(root, rel) };
    let mut p = match target {
        Ok(p) => p,
        Err(e) => return (404, "text/plain; charset=utf-8", e.into_bytes()),
    };
    if p.is_dir() {
        p = p.join("index.html");
        if fs::symlink_metadata(&p).map(|m| m.file_type().is_symlink()).unwrap_or(false) {
            return (404, "text/plain; charset=utf-8", b"Bubs doesn't follow links.".to_vec());
        }
    }
    match fs::metadata(&p) {
        Ok(m) if m.is_file() && m.len() <= MAX_SERVE_BYTES => match fs::read(&p) {
            Ok(b) => (200, mime(&p), b),
            Err(_) => (500, "text/plain; charset=utf-8", b"Couldn't read that file.".to_vec()),
        },
        Ok(m) if m.is_file() => (413, "text/plain; charset=utf-8", b"That file is too big to preview.".to_vec()),
        _ => (404, "text/plain; charset=utf-8", format!("There's no {} in the team's folder.", if rel.is_empty() { "index.html" } else { rel }).into_bytes()),
    }
}

fn percent_decode(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' && i + 2 < b.len() {
            let hex = |c: u8| (c as char).to_digit(16).map(|d| d as u8);
            if let (Some(h), Some(l)) = (hex(b[i + 1]), hex(b[i + 2])) {
                out.push(h * 16 + l);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// An address the Preview tab may show inside the window: the team's built files, or a server on this
/// computer (the app Bubs built, running). Anything else opens in a separate preview window.
pub fn preview_kind(raw: &str) -> Result<(&'static str, String), String> {
    let raw = raw.trim();
    let with_scheme = if raw.contains("://") { raw.to_string() } else if raw.starts_with("localhost") || raw.starts_with("127.") || raw.starts_with('[') {
        format!("http://{raw}")
    } else {
        format!("https://{raw}")
    };
    let u = url::Url::parse(&with_scheme).map_err(|_| "That isn't a web address.".to_string())?;
    match u.scheme() {
        "bubsfiles" => Ok(("files", u.to_string())),
        "http" | "https" => {
            let local = match u.host() {
                Some(url::Host::Domain(d)) => d == "localhost" || d.ends_with(".localhost"),
                Some(url::Host::Ipv4(ip)) => ip.is_loopback(),
                Some(url::Host::Ipv6(ip)) => ip.is_loopback(),
                None => false,
            };
            if u.username() != "" || u.password().is_some() {
                return Err("Addresses with a name and password in them aren't opened.".into());
            }
            Ok((if local { "local" } else { "web" }, u.to_string()))
        }
        _ => Err("Only web addresses (http and https) open here.".into()),
    }
}

/// Open the team's folder in the computer's own file manager or editor.
pub fn open_folder(root: &Path) -> Result<(), String> {
    #[cfg(target_os = "linux")]
    let mut cmd = std::process::Command::new("xdg-open");
    #[cfg(target_os = "macos")]
    let mut cmd = std::process::Command::new("open");
    #[cfg(target_os = "windows")]
    let mut cmd = std::process::Command::new("explorer");
    cmd.arg(root).stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null());
    cmd.spawn().map(|_| ()).map_err(|_| "Couldn't open the folder: this computer has no program set for folders.".to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp() -> PathBuf {
        let mut b = [0u8; 6];
        fill_random(&mut b);
        let d = std::env::temp_dir().join(format!("bubs-files-{}", b.iter().map(|x| format!("{x:02x}")).collect::<String>()));
        fs::create_dir_all(d.join("src")).unwrap();
        fs::write(d.join("index.html"), "<h1>Hi</h1>").unwrap();
        fs::write(d.join("src/app.js"), "let a = 1;\n").unwrap();
        fs::create_dir_all(d.join("node_modules/x")).unwrap();
        fs::write(d.join("node_modules/x/i.js"), "").unwrap();
        d.canonicalize().unwrap()
    }

    #[test]
    fn paths_stay_inside() {
        for bad in ["../etc/passwd", "src/../../x", "", "a\0b", "..", "src\\..\\x"] {
            assert!(clean_rel(bad).is_err(), "{bad} accepted");
        }
        assert_eq!(clean_rel("src/./app.js").unwrap(), PathBuf::from("src/app.js"));
        assert_eq!(clean_rel("/index.html").unwrap(), PathBuf::from("index.html"));
    }

    #[test]
    fn new_rename_delete_stay_inside_and_replace_nothing() {
        let d = tmp();
        let root = d.canonicalize().unwrap();
        fs::write(root.join("a.txt"), "a").unwrap();
        assert_eq!(create(&root, "src/routes/orders.js", false).unwrap()["path"], "src/routes/orders.js");
        assert!(create(&root, "docs", true).unwrap()["dir"].as_bool().unwrap());
        assert!(create(&root, "a.txt", false).is_err());
        assert!(create(&root, "../out.txt", false).is_err());
        assert!(rename(&root, "src/routes/orders.js", "a.txt").is_err());
        assert_eq!(fs::read_to_string(root.join("a.txt")).unwrap(), "a");
        assert_eq!(rename(&root, "a.txt", "b/a.txt").unwrap()["path"], "b/a.txt");
        assert!(!root.join("a.txt").exists());
        assert!(rename(&root, "src", "src/x").is_err());
        let keep = d.join("..").join(format!("{}-kept", d.file_name().unwrap().to_string_lossy()));
        assert!(delete(&root, "src", &keep).is_err());
        let out = delete(&root, "b/a.txt", &keep).unwrap();
        assert_eq!(fs::read_to_string(out["kept"].as_str().unwrap()).unwrap(), "a");
        assert_eq!(delete(&root, "b", &keep).unwrap()["deleted"], "b");
        let _ = fs::remove_dir_all(&keep);
    }

    #[test]
    fn lists_reads_and_writes() {
        let d = tmp();
        let l = list(&d);
        let paths: Vec<String> = l["entries"].as_array().unwrap().iter().map(|e| e["path"].as_str().unwrap().to_string()).collect();
        assert_eq!(paths, vec!["src", "src/app.js", "index.html"]);
        let r = read(&d, "src/app.js").unwrap();
        assert_eq!(r["text"], "let a = 1;\n");
        let seen = r["mtime"].as_u64().unwrap();
        let w = write(&d, "src/app.js", "let a = 2;\n", seen, false).unwrap();
        assert_eq!(w["saved"], true);
        assert_eq!(fs::read_to_string(d.join("src/app.js")).unwrap(), "let a = 2;\n");
        // no temporary files left next to it
        assert_eq!(fs::read_dir(d.join("src")).unwrap().count(), 1);
        // a stale change time is a conflict, and nothing is written
        let c = write(&d, "src/app.js", "let a = 3;\n", 1, false).unwrap();
        assert_eq!(c["conflict"], true);
        assert_eq!(fs::read_to_string(d.join("src/app.js")).unwrap(), "let a = 2;\n");
        assert!(write(&d, "new.txt", "x", 0, false).is_err(), "only existing files are saved");
        assert!(read(&d, "../x").is_err());
        fs::remove_dir_all(&d).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn links_are_not_followed() {
        let d = tmp();
        let outside = d.parent().unwrap().join(format!("{}-secret", d.file_name().unwrap().to_string_lossy()));
        fs::write(&outside, "secret").unwrap();
        std::os::unix::fs::symlink(&outside, d.join("link.txt")).unwrap();
        std::os::unix::fs::symlink(d.parent().unwrap(), d.join("up")).unwrap();
        assert!(read(&d, "link.txt").is_err());
        assert!(write(&d, "link.txt", "x", 0, true).is_err());
        assert_eq!(serve(Some(&d), "/link.txt").0, 404);
        assert_eq!(serve(Some(&d), "/up/").0, 404);
        let l = list(&d);
        assert!(!l.to_string().contains("link.txt") && !l.to_string().contains("\"up\""));
        assert_eq!(fs::read_to_string(&outside).unwrap(), "secret");
        fs::remove_file(&outside).unwrap();
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn binary_and_big_files_are_not_edited() {
        let d = tmp();
        fs::write(d.join("logo.png"), [0x89, b'P', b'N', b'G', 0, 0, 1]).unwrap();
        assert!(read(&d, "logo.png").unwrap()["text"].is_null());
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn serves_built_files() {
        let d = tmp();
        let (s, t, b) = serve(Some(&d), "/");
        assert_eq!((s, t, b.as_slice()), (200, "text/html; charset=utf-8", &b"<h1>Hi</h1>"[..]));
        assert_eq!(serve(Some(&d), "/src/app.js?v=2").1, "text/javascript; charset=utf-8");
        assert_eq!(serve(Some(&d), "/%2e%2e/etc/passwd").0, 404);
        assert_eq!(serve(Some(&d), "/missing.css").0, 404);
        assert_eq!(serve(None, "/").0, 404);
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn preview_addresses() {
        assert_eq!(preview_kind("localhost:5173").unwrap(), ("local", "http://localhost:5173/".into()));
        assert_eq!(preview_kind("http://127.0.0.1:3000/a").unwrap().0, "local");
        assert_eq!(preview_kind("http://[::1]:8000").unwrap().0, "local");
        assert_eq!(preview_kind("example.com").unwrap(), ("web", "https://example.com/".into()));
        assert_eq!(preview_kind("http://localhost.evil.com").unwrap().0, "web");
        assert_eq!(preview_kind("bubsfiles://localhost/index.html").unwrap().0, "files");
        assert!(preview_kind("file:///etc/passwd").is_err());
        assert!(preview_kind("javascript:alert(1)").is_err());
        assert!(preview_kind("http://user:pw@localhost/").is_err());
    }
}
