"""The web app's Files tab (app 2.0.0b45): list, read and change the files in a chat's folder.

The same rules as Bubs Desktop's Files tab (desktop/src-tauri/src/files.rs):
- everything stays inside one folder, the run's workspace (or the configured one); the page names files only
  by a path relative to it, and a path with "..", a root, a drive or a backslash is refused;
- no link is ever followed, anywhere on the way;
- a save replaces a file in one step (a fresh hidden file next to it, then a rename) and refuses when the file
  changed since the page read it ("seen"), unless forced;
- new files and folders never replace anything; a rename never replaces anything either;
- a delete keeps a copy first, in <BUBS_HOME>/deleted/<time>/<path>, and removes only files and empty folders.
"""
import os
import shutil
import stat
import time

from . import BubsError

MAX_EDIT_BYTES = 2 * 1024 * 1024
MAX_RAW_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 3000
MAX_DEPTH = 10
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "target", ".bubs", ".next", ".cache",
             ".pytest_cache", ".mypy_cache", ".idea", ".vscode", ".bubs-run"}
SKIP_FILES = {".bubs-start.log"}
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
               "avif": "image/avif", "ico": "image/x-icon", "svg": "image/svg+xml", "bmp": "image/bmp"}
NOT_IN = "That isn't a file in the team's folder."


def _mtime_ms(st):
    return int(st.st_mtime_ns // 1_000_000)


def root_of(path):
    if not path:
        raise BubsError("Bubs doesn't know this chat's folder yet. It appears after the first request that writes a file.")
    p = os.path.realpath(os.path.expanduser(str(path)))
    if not os.path.isdir(p):
        raise BubsError(f"The team's folder {path} doesn't exist yet. It appears after the first request that writes a file.")
    return p


def clean_rel(rel):
    """A relative path from the page, as its parts: plain names only."""
    if not isinstance(rel, str):
        raise BubsError(NOT_IN)
    rel = rel.lstrip("/")
    if not rel or len(rel.encode()) > 1024 or "\0" in rel or "\\" in rel or ":" in rel.split("/", 1)[0]:
        raise BubsError(NOT_IN)
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise BubsError(NOT_IN)
    return parts


def resolve(root, rel, must_exist=True):
    """The real path for rel inside root, with no link anywhere on the way. With must_exist False the last
    part may be missing (a new file), but every folder before it must exist and be a real folder."""
    parts = clean_rel(rel)
    cur = root
    for i, part in enumerate(parts):
        cur = os.path.join(cur, part)
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            if not must_exist and i == len(parts) - 1:
                break
            raise BubsError(f"{'/'.join(parts)} isn't there any more.") from None
        if stat.S_ISLNK(st.st_mode):
            raise BubsError("Bubs doesn't follow links out of the team's folder.")
        if i < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            raise BubsError(NOT_IN)
    real_parent = os.path.realpath(os.path.dirname(cur))
    if real_parent != root and not real_parent.startswith(root + os.sep):
        raise BubsError(NOT_IN)
    return cur


def _rel(root, p):
    return os.path.relpath(p, root).replace(os.sep, "/")


def listing(root):
    out, truncated = [], False

    def walk(d, depth):
        nonlocal truncated
        try:
            names = os.listdir(d)
        except OSError:
            return
        items = []
        for n in names:
            p = os.path.join(d, n)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISLNK(st.st_mode):
                continue
            items.append((not stat.S_ISDIR(st.st_mode), n.lower(), n, p, st))
        for not_dir, _, n, p, st in sorted(items):
            if len(out) >= MAX_ENTRIES:
                truncated = True
                return
            is_dir = not not_dir
            if (is_dir and n in SKIP_DIRS) or (not is_dir and (n in SKIP_FILES or n.startswith(".") and ".bubs-" in n)):
                continue
            out.append({"path": _rel(root, p), "dir": is_dir, "size": 0 if is_dir else st.st_size,
                        "mtime": _mtime_ms(st), "depth": depth})
            if is_dir and depth + 1 < MAX_DEPTH:
                walk(p, depth + 1)

    walk(root, 0)
    return {"root": root, "name": os.path.basename(root), "entries": out, "truncated": truncated}


def kind_of(path):
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    return "image" if ext in IMAGE_TYPES else "text"


def read(root, rel):
    p = resolve(root, rel)
    st = os.stat(p)
    if not stat.S_ISREG(st.st_mode):
        raise BubsError("That's a folder, not a file.")
    base = {"path": _rel(root, p), "size": st.st_size, "mtime": _mtime_ms(st), "kind": kind_of(p)}
    if base["kind"] == "image":
        return {**base, "text": None, "why": ""}
    if st.st_size > MAX_EDIT_BYTES:
        return {**base, "text": None, "why": "This file is over 2 MB, too big to edit here. Open it in your own editor."}
    with open(p, "rb") as f:
        data = f.read()
    if b"\0" in data[:8192]:
        return {**base, "text": None, "why": "This isn't a text file, so it can't be edited here."}
    try:
        return {**base, "text": data.decode("utf-8")}
    except UnicodeDecodeError:
        return {**base, "text": None, "why": "This file isn't UTF-8 text, so it can't be edited here."}


def raw(root, rel):
    """(bytes, content type) of a picture, for the editor's picture view."""
    p = resolve(root, rel)
    st = os.stat(p)
    ctype = IMAGE_TYPES.get(p.rsplit(".", 1)[-1].lower()) if "." in p else None
    if not stat.S_ISREG(st.st_mode) or not ctype:
        raise BubsError("Only pictures are shown this way.")
    if st.st_size > MAX_RAW_BYTES:
        raise BubsError("That picture is too big to show here.")
    with open(p, "rb") as f:
        return f.read(), ctype


def _fresh(dirpath, name):
    for _ in range(16):
        tmp = os.path.join(dirpath, f".{name}.bubs-{os.urandom(8).hex()}")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            return tmp, fd
        except FileExistsError:
            continue
    raise BubsError("Couldn't save that file.")


def save(root, rel, text, seen=0, force=False):
    if not isinstance(text, str):
        raise BubsError("Nothing to save.")
    data = text.encode("utf-8")
    if len(data) > MAX_EDIT_BYTES:
        raise BubsError("That's over 2 MB, too big to save from here.")
    p = resolve(root, rel)
    st = os.stat(p)
    if not stat.S_ISREG(st.st_mode):
        raise BubsError("That's a folder, not a file.")
    if not force and seen and _mtime_ms(st) != int(seen):
        return {"saved": False, "conflict": True, "mtime": _mtime_ms(st)}
    tmp, fd = _fresh(os.path.dirname(p), os.path.basename(p))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, stat.S_IMODE(st.st_mode))
        os.replace(tmp, p)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise BubsError("Couldn't save: the disk refused the write.") from None
    return {"saved": True, "conflict": False, "mtime": _mtime_ms(os.stat(p)), "path": _rel(root, p)}


def create(root, rel, folder=False):
    """A new empty file or folder. Folders on the way are made; nothing that exists is replaced."""
    parts = clean_rel(rel)
    cur = root
    for part in parts[:-1]:
        cur = os.path.join(cur, part)
        try:
            st = os.lstat(cur)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
                raise BubsError(NOT_IN)
        except FileNotFoundError:
            os.mkdir(cur)
    p = os.path.join(cur, parts[-1])
    try:
        if folder:
            os.mkdir(p)
        else:
            os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
    except FileExistsError:
        raise BubsError(f"There is already a {'/'.join(parts)}.") from None
    st = os.stat(p)
    return {"path": _rel(root, p), "dir": folder, "mtime": _mtime_ms(st)}


def rename(root, rel, to):
    src = resolve(root, rel)
    dst = resolve(root, to, must_exist=False)
    if os.path.lexists(dst):
        raise BubsError(f"There is already a {to.strip('/')}.")
    if os.path.isdir(src) and (dst + os.sep).startswith(src + os.sep):
        raise BubsError("A folder can't go inside itself.")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.link(src, dst) if not os.path.isdir(src) else os.rename(src, dst)
        if not os.path.isdir(dst):
            os.remove(src)
    except OSError:
        if os.path.lexists(dst):
            raise BubsError(f"There is already a {to.strip('/')}.") from None
        os.rename(src, dst)
    return {"path": _rel(root, dst)}


def delete(root, rel, keep_dir):
    """Delete a file or an empty folder, keeping a copy of a file in keep_dir first."""
    p = resolve(root, rel)
    st = os.lstat(p)
    if stat.S_ISDIR(st.st_mode):
        if os.listdir(p):
            raise BubsError("Only empty folders are deleted from here. Delete the files in it first.")
        os.rmdir(p)
        return {"deleted": _rel(root, p), "kept": ""}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    copy = os.path.join(keep_dir, stamp, *clean_rel(_rel(root, p)))
    os.makedirs(os.path.dirname(copy), exist_ok=True)
    shutil.copy2(p, copy)
    os.remove(p)
    return {"deleted": _rel(root, p), "kept": copy}
