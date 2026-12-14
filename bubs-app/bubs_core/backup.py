"""Backups, restore and upgrade safety for the local database.

backup()   An online, consistent copy made with SQLite's backup API (safe while the app is running), written
           to a new file only (never over an existing one), mode 0600, integrity-checked, with a small
           manifest beside it: app version, schema version, row counts, SHA-256.
verify()   Integrity check, the tables Bubs needs, and a schema version this release understands. A backup
           made by a NEWER Bubs is refused rather than half-read.
restore()  Verify the backup, copy it into a temporary file next to the target, upgrade that copy with this
           release's migrations, check it again, keep the current database as a pre-restore backup, and only
           then swap the file in. If any step fails the current database is untouched.

Backups are plain SQLite files, not encrypted, exactly like the live database. Restoring a backup brings
back memories deleted after it was taken: deletion can't reach copies (see MEMORY_ARCHITECTURE).
Stop the web app (and any other Bubs process) before a restore; a running process keeps its old file open.
"""
import datetime as dt
import hashlib
import json
import os
import sqlite3
import tempfile

from . import BubsError, __version__
from .db import Database, home, migrations

REQUIRED_TABLES = ("schema_version", "memories", "settings", "runs", "run_tasks", "trace")
COUNTED = ("memories", "runs", "run_tasks", "settings")


def latest_schema():
    return max(v for v, _ in migrations())


def backups_dir():
    path = os.path.join(home(), "backups")
    os.makedirs(path, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def _stamp():
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _counts(conn):
    out = {}
    for t in COUNTED:
        try:
            out[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.Error:
            out[t] = None
    return out


def _reserve(directory, prefix, suffix=""):
    """A new, uniquely named, empty file created exclusively (O_CREAT | O_EXCL via mkstemp) in directory.
    Bubs only ever writes staging data into a file it has just created this way, never into an existing
    one, so a file that happens to sit at a predictable name can't be overwritten."""
    os.makedirs(directory, exist_ok=True)
    for _ in range(20):
        fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix, dir=directory)
        os.close(fd)
        # SQLite would replay a stale journal beside the name; with a fresh unique name there is none, but
        # if there is, give the name up rather than touch it.
        if not any(os.path.exists(path + side) for side in ("-wal", "-shm", "-journal")):
            return path
        os.remove(path)
    raise BubsError(f"could not reserve a staging file in {directory}")


def _discard(path):
    """Remove a staging file Bubs created, and the journal files SQLite may have made beside it."""
    for side in ("", "-wal", "-shm", "-journal"):
        try:
            os.remove(path + side)
        except FileNotFoundError:
            pass


def _publish(staged, path):
    """Move staged to path without ever replacing an existing file at path."""
    try:
        os.link(staged, path)               # atomic and exclusive: fails if path exists
    except FileExistsError:
        raise BubsError(f"{path} already exists; Bubs never writes a backup over another file") from None
    except OSError:                         # no hard links on this file system: check, then rename
        if os.path.lexists(path):
            raise BubsError(f"{path} already exists; Bubs never writes a backup over another file") from None
        os.rename(staged, path)
        return
    os.remove(staged)


def _copy(src_conn, dest_path):
    dest = sqlite3.connect(dest_path)
    try:
        src_conn.backup(dest)
        dest.execute("PRAGMA journal_mode = DELETE")     # one self-contained file, no -wal beside it
    finally:
        dest.close()
    try:
        os.chmod(dest_path, 0o600)
    except OSError:
        pass


def verify(path):
    """Return {"schema", "counts", "integrity"} or raise BubsError saying why the file can't be used."""
    if not os.path.isfile(path):
        raise BubsError(f"no backup at {path}")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise BubsError(f"{path}: can't open ({e})")
    try:
        try:
            ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
        except sqlite3.DatabaseError as e:
            raise BubsError(f"{path}: not a Bubs database ({e})")
        if ok != "ok":
            raise BubsError(f"{path}: failed its integrity check: {ok}")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "schema_version" not in tables or "memories" not in tables:
            raise BubsError(f"{path}: not a Bubs database (no schema_version or memories table)")
        schema = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] or 0
        if schema > latest_schema():
            raise BubsError(f"{path}: made by a newer Bubs (schema {schema}; this is {__version__} with schema "
                            f"{latest_schema()}). Use that newer Bubs to restore it.")
        return {"schema": schema, "counts": _counts(conn), "integrity": ok}
    finally:
        conn.close()


def backup(db, path=None):
    """Copy the open Database to a new file. Returns the manifest (also written to <file>.json)."""
    path = os.path.abspath(path or os.path.join(backups_dir(), f"bubs-{_stamp()}.db"))
    for p in (path, path + ".json"):
        if os.path.lexists(p):
            raise BubsError(f"{p} already exists; Bubs never writes a backup over another file")
    directory = os.path.dirname(path)
    tmp = _reserve(directory, "." + os.path.basename(path) + ".", ".part")
    try:
        with db.lock:
            _copy(db.conn, tmp)
        info = verify(tmp)
        digest = _sha256(tmp)
        _publish(tmp, path)
    except BaseException:
        _discard(tmp)
        raise
    manifest = {"file": os.path.basename(path), "made_by": __version__, "schema": info["schema"],
                "counts": info["counts"], "sha256": digest,
                "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "encrypted": False}
    try:
        with open(path + ".json", "x", encoding="utf-8") as f:    # exclusive: never over an existing file
            json.dump(manifest, f, indent=2)
    except FileExistsError:
        os.remove(path)                     # the backup we just published; the other file is left alone
        raise BubsError(f"{path}.json appeared while backing up; nothing was written over it") from None
    manifest["path"] = path
    return manifest


def list_backups():
    d = backups_dir()
    out = []
    for n in sorted(os.listdir(d)):
        if n.endswith(".db"):
            p = os.path.join(d, n)
            meta = {}
            if os.path.isfile(p + ".json"):
                try:
                    with open(p + ".json", encoding="utf-8") as f:
                        meta = json.load(f)
                except (OSError, ValueError):
                    meta = {}
            out.append({"path": p, "bytes": os.path.getsize(p), "made_by": meta.get("made_by"),
                        "schema": meta.get("schema"), "created_at": meta.get("created_at")})
    return out


def restore(path, target):
    """Replace the database at target with the backup at path, upgraded to this release's schema.

    Returns {"restored_from", "target", "previous" (pre-restore backup or None), "schema_before", "schema"}.
    Nothing at target changes unless every check passes."""
    path, target = os.path.abspath(path), os.path.abspath(target)
    if path == target:
        raise BubsError("that is the live database, not a backup")
    info = verify(path)
    if os.path.isfile(path + ".json"):
        with open(path + ".json", encoding="utf-8") as f:
            meta = json.load(f)
        if meta.get("sha256") and meta["sha256"] != _sha256(path):
            raise BubsError(f"{path}: checksum differs from its manifest; the file changed after the backup")
    staged = _reserve(os.path.dirname(target), "." + os.path.basename(target) + ".restore-", ".part")
    previous = None
    try:
        src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            _copy(src, staged)
        finally:
            src.close()
        upgraded = Database(staged)                     # runs this release's migrations on the copy only
        try:
            ok = upgraded.q("PRAGMA integrity_check")[0][0]
            schema = upgraded.version()
            tables = {r[0] for r in upgraded.q("SELECT name FROM sqlite_master WHERE type = 'table'")}
            upgraded.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            upgraded.conn.execute("PRAGMA journal_mode = DELETE")
        finally:
            upgraded.close()
        if ok != "ok":
            raise BubsError(f"restored copy failed its integrity check: {ok}")
        missing = [t for t in REQUIRED_TABLES if t not in tables]
        if missing:
            raise BubsError(f"restored copy is missing tables {missing}")
        if os.path.exists(target):
            previous = _reserve(backups_dir(), f"pre-restore-{_stamp()}-", ".db")
            live = sqlite3.connect(target)
            try:
                _copy(live, previous)
            except BaseException:
                _discard(previous)
                previous = None
                raise
            finally:
                live.close()
        for side in ("-wal", "-shm"):
            if os.path.exists(target + side):
                os.remove(target + side)
        os.replace(staged, target)
    finally:
        _discard(staged)
    return {"restored_from": path, "target": target, "previous": previous,
            "schema_before": info["schema"], "schema": schema}
