"""SQLite connection, data location and versioned SQL migrations."""
import os
import sqlite3
import threading

from . import BubsError

MIGRATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")


def home():
    path = os.environ.get("BUBS_HOME") or os.path.join(os.path.expanduser("~"), ".bubs")
    os.makedirs(path, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def default_path():
    return os.path.join(home(), "bubs.db")


def migrations():
    files = sorted(f for f in os.listdir(MIGRATIONS) if f.endswith(".sql"))
    return [(int(f.split("_", 1)[0]), f) for f in files]


BUSY_SECONDS = 30


class StorageError(BubsError, sqlite3.OperationalError):
    """The database could not be used for a reason outside Bubs (locked by another program, disk full).
    Still a sqlite3.OperationalError, so code that catches sqlite errors keeps working."""


def storage_error(e, path):
    """A plain-language StorageError for a lock or disk problem, else None."""
    if not isinstance(e, sqlite3.OperationalError) or isinstance(e, StorageError):
        return None
    msg = str(e).lower()
    if "locked" in msg or "busy" in msg:
        return StorageError(f"the Bubs database is busy: another program has kept it locked for over {BUSY_SECONDS} s."
                            f" Close other Bubs windows or tools using {path} and try again. Nothing saved was lost.")
    if "disk is full" in msg or "disk i/o error" in msg or "readonly" in msg or "read-only" in msg:
        return StorageError(f"Bubs could not write to its database at {path} ({e}). Check that the disk has free"
                            " space and the folder is writable, then try again. What was saved before is kept.")
    return None


class Database:
    """One connection shared across threads behind a lock (SQLite serialises writes anyway)."""

    def __init__(self, path=None):
        self.path = path or default_path()
        new = self.path != ":memory:" and not os.path.exists(self.path)
        # wait up to BUSY_SECONDS for another process's write lock before giving up (sqlite's default is 5 s)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=BUSY_SECONDS)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        if new:
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        try:
            self._refuse_newer()        # before any PRAGMA that writes: a refused file is left byte-for-byte as is
        except Exception:
            self.conn.close()
            raise
        with self.lock:
            self.conn.execute("PRAGMA foreign_keys = ON")
            self.conn.execute("PRAGMA secure_delete = ON")  # deleted memory text is overwritten on disk
            if self.path != ":memory:":
                self.conn.execute("PRAGMA journal_mode = WAL")
        try:
            self.migrate()
        except Exception:
            self.conn.close()
            raise

    def _refuse_newer(self):
        """Opened by an OLDER Bubs than the one that wrote it: refuse instead of running on a schema this code
        doesn't understand."""
        has = self.conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'").fetchone()
        if not has:
            return
        current = self.conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] or 0
        known = max(v for v, _ in migrations())
        if current > known:
            raise BubsError(f"{self.path} was written by a newer Bubs (schema {current}; this release knows "
                            f"up to {known}). Upgrade Bubs, or restore a backup made by this version.")

    def version(self):
        self.conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT)")
        row = self.conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
        return row[0] or 0

    def migrate(self):
        with self.lock:
            current = self.version()
            for version, name in migrations():
                if version <= current:
                    continue
                with open(os.path.join(MIGRATIONS, name), encoding="utf-8") as f:
                    sql = f.read()
                try:
                    self.conn.execute("BEGIN")
                    for stmt in _statements(sql):
                        self.conn.execute(stmt)
                    self.conn.execute("INSERT INTO schema_version VALUES (?, ?, datetime('now'))", (version, name))
                    self.conn.execute("COMMIT")
                except sqlite3.Error as e:
                    self.conn.execute("ROLLBACK")
                    raise BubsError(f"migration {name} failed: {e}") from None

    def _execute(self, sql, args):
        try:
            return self.conn.execute(sql, args)
        except sqlite3.Error as e:
            self._release_snapshot()
            friendly = storage_error(e, self.path)
            if friendly:
                raise friendly from e
            raise

    def _release_snapshot(self):
        """Python 3.12 and older don't reset a statement that failed, and that statement keeps holding a read
        snapshot of the database: this connection then stops seeing other processes' writes and every write
        from it fails with "database is locked". Seen on SQLite older than 3.44, where the FTS secure-delete
        probe fails, and on any caught error (a bad search query). Ending a transaction releases it. Inside
        an explicit transaction the caller's ROLLBACK does that."""
        if self.conn.in_transaction:
            return
        try:
            self.conn.execute("BEGIN")
            self.conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def q(self, sql, args=()):
        with self.lock:
            return self._execute(sql, args).fetchall()

    def x(self, sql, args=()):
        with self.lock:
            return self._execute(sql, args).lastrowid

    def changed(self, sql, args=()):
        """Run a write and return how many rows it changed (for compare-and-set updates)."""
        with self.lock:
            return self._execute(sql, args).rowcount

    def tx(self, immediate=False):
        """A transaction. immediate=True takes the write lock at the start (BEGIN IMMEDIATE), for a
        read-then-write that another connection must not interleave with (a board claim)."""
        return _Tx(self, immediate)

    def close(self):
        with self.lock:
            self.conn.close()


class _Tx:
    def __init__(self, db, immediate=False):
        self.db, self.immediate = db, immediate

    def __enter__(self):
        self.db.lock.acquire()
        try:
            self.db.conn.execute("BEGIN IMMEDIATE" if self.immediate else "BEGIN")
        except sqlite3.Error as e:
            self.db.lock.release()
            friendly = storage_error(e, self.db.path)
            if friendly:
                raise friendly from e
            raise
        return self.db

    def __exit__(self, exc_type, *_):
        try:
            self.db.conn.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.db.lock.release()


def _statements(sql):
    """Split a migration into statements; CREATE TRIGGER bodies contain ';' so complete_statement decides."""
    out, buf = [], ""
    for line in sql.splitlines(keepends=True):
        if line.strip().startswith("--") and not buf.strip():
            continue
        buf += line
        if sqlite3.complete_statement(buf):
            if buf.strip():
                out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return out
