"""Publishing a finished file under its final name without ever replacing anything there.

publish_new(staged, path) moves a staging file Bubs created to ``path`` only if nothing exists at ``path``:

1. ``os.link`` (atomic, fails if ``path`` exists), then the staging name is removed.
2. Only if the file system can't make hard links (FAT, some network shares and container mounts): create
   ``path`` with ``O_CREAT | O_EXCL`` (also atomic, also fails if it exists) and copy the bytes into it.
   While the copy runs the file is visible but incomplete; if the copy fails the partial file, which Bubs
   itself just created, is removed.

There is no check-then-rename anywhere: on POSIX ``rename`` replaces an existing file, so a file created by
someone else between the check and the rename would be lost. Any other error (permissions, I/O, a full
disk) is raised as is and nothing at ``path`` is touched.
"""
import errno
import os
import shutil

from . import BubsError

# errno values meaning "this file system can't make a hard link here", not "something went wrong".
_NO_LINKS = {getattr(errno, n) for n in ("EPERM", "ENOTSUP", "EOPNOTSUPP", "EMLINK", "ENOSYS", "EXDEV")
             if hasattr(errno, n)}
_NO_LINKS_WIN = {1, 50}      # ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED


def links_unsupported(e):
    if isinstance(e, FileExistsError):
        return False
    if getattr(e, "winerror", None) in _NO_LINKS_WIN:
        return True
    return e.errno in _NO_LINKS


def exists_error(path):
    return BubsError(f"{path} already exists; Bubs never writes over another file")


def publish_new(staged, path, mode=None):
    """Give ``staged`` the name ``path`` if, and only if, nothing exists at ``path``. Returns the method used
    ("link" or "exclusive-copy"). Raises BubsError if ``path`` exists; the staging file is left for the
    caller to discard."""
    try:
        os.link(staged, path)
    except FileExistsError:
        raise exists_error(path) from None
    except OSError as e:
        if not links_unsupported(e):
            raise
        return _exclusive_copy(staged, path, mode)
    os.remove(staged)
    return "link"


def _exclusive_copy(staged, path, mode):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags, 0o600 if mode is None else mode)
    except FileExistsError:
        raise exists_error(path) from None
    partial = True
    try:
        with os.fdopen(fd, "wb") as out, open(staged, "rb") as src:
            shutil.copyfileobj(src, out, 1 << 20)
            out.flush()
            os.fsync(out.fileno())
        partial = False
    finally:
        if partial:              # the copy failed: remove the partial file we created ourselves
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
    os.remove(staged)
    return "exclusive-copy"
