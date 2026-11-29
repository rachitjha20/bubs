import sqlite3
from pathlib import Path

DB_DIR = Path(__file__).resolve().parent.parent / "db"


def connect(path=":memory:", seed=False):
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((DB_DIR / "001_init.sql").read_text())
    if seed and not conn.execute("SELECT 1 FROM restaurants LIMIT 1").fetchone():
        conn.executescript((DB_DIR / "seed.sql").read_text())
    conn.commit()
    return conn
