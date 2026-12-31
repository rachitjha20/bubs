//! Folders when Bubs Desktop runs as a snap. There HOME is the snap's own private folder
//! (~/snap/bubs-desktop/<revision>), which isn't where people keep their work and which removing the snap
//! deletes. snapd gives the person's real home folder in SNAP_REAL_HOME, so the folder dialog and `~/`
//! start there. Bubs' own files (~/.bubs: token, keys, chats) stay in the snap's folder, as before.
//!
//! snapd copies the private folder to the new revision at each update and later deletes the old
//! revisions' copies, so a folder saved as …/snap/bubs-desktop/x1/cafe stops existing after a second
//! update while …/<current revision>/cafe still has the files. Such paths are moved to the current one.
//! Outside a snap none of these variables are set and everything works on HOME as before.

use std::ffi::OsString;
use std::path::{Path, PathBuf};

fn var(name: &str) -> Option<OsString> {
    std::env::var_os(name).filter(|v| !v.is_empty())
}

/// The person's own home folder: SNAP_REAL_HOME in a snap, else HOME (USERPROFILE on Windows).
pub fn user_home() -> Option<PathBuf> {
    var("SNAP_REAL_HOME").or_else(|| var("HOME")).or_else(|| var("USERPROFILE")).map(PathBuf::from)
}

/// `~/rest` from the person's own home folder; any other path as it is, moved to the current revision.
pub fn expand_home(raw: &str) -> PathBuf {
    if let Some(rest) = raw.strip_prefix("~/") {
        if let Some(h) = user_home() {
            return h.join(rest);
        }
    }
    PathBuf::from(current_revision(raw))
}

/// A folder inside an older snap revision's private folder, moved to the current revision's.
pub fn current_revision(raw: &str) -> String {
    remap(raw, var("SNAP_USER_DATA").map(PathBuf::from).as_deref())
}

fn is_revision(s: &str) -> bool {
    let digits = |t: &str| !t.is_empty() && t.bytes().all(|b| b.is_ascii_digit());
    s == "current" || digits(s) || s.strip_prefix('x').is_some_and(digits)
}

fn remap(raw: &str, user_data: Option<&Path>) -> String {
    let (Some(ud), Some(name)) = (user_data, user_data.and_then(Path::file_name)) else { return raw.to_string() };
    let Some(base) = ud.parent() else { return raw.to_string() };
    let Ok(rest) = Path::new(raw).strip_prefix(base) else { return raw.to_string() };
    let mut parts = rest.components();
    let Some(first) = parts.next() else { return raw.to_string() };
    let first = first.as_os_str();
    if first == name || !is_revision(&first.to_string_lossy()) {
        return raw.to_string();
    }
    let inner = parts.as_path();
    if inner.as_os_str().is_empty() { ud.display().to_string() } else { ud.join(inner).display().to_string() }
}

// Snaps exist only on Linux, and these paths are Linux paths.
#[cfg(all(test, unix))]
mod tests {
    use super::remap;
    use std::path::Path;

    #[test]
    fn old_revision_folders_move_to_the_current_one() {
        let ud = Some(Path::new("/home/me/snap/bubs-desktop/x3"));
        assert_eq!(remap("/home/me/snap/bubs-desktop/x1/cafe", ud), "/home/me/snap/bubs-desktop/x3/cafe");
        assert_eq!(remap("/home/me/snap/bubs-desktop/12/cafe/src", ud), "/home/me/snap/bubs-desktop/x3/cafe/src");
        assert_eq!(remap("/home/me/snap/bubs-desktop/current/cafe", ud), "/home/me/snap/bubs-desktop/x3/cafe");
    }

    #[test]
    fn other_folders_stay_as_they_are() {
        let ud = Some(Path::new("/home/me/snap/bubs-desktop/x3"));
        for p in ["/home/me/snap/bubs-desktop/x3/cafe", "/home/me/snap/bubs-desktop/common/cafe",
                  "/home/me/snap/bubs-desktop/xyz/cafe", "/home/me/Projects/cafe", "/home/me/snap/other/x1/cafe"] {
            assert_eq!(remap(p, ud), p);
        }
        assert_eq!(remap("/home/me/snap/bubs-desktop/x1/cafe", None), "/home/me/snap/bubs-desktop/x1/cafe");
    }
}
