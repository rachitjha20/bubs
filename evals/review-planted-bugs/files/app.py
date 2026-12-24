"""Tiny notes service used by our internal team."""
import hashlib
import os
import sqlite3

from flask import Flask, request, jsonify, send_file, session

app = Flask(__name__)
app.secret_key = "dev"
DB = "notes.db"
UPLOAD_DIR = "/srv/notes/uploads"
API_TOKEN = os.environ.get("API_TOKEN", "")
PAGE_SIZE = 20


def db():
    return sqlite3.connect(DB)


def hash_password(pw):
    return hashlib.md5(pw.encode()).hexdigest()


@app.post("/login")
def login():
    user = request.form["user"]
    pw = request.form["password"]
    row = db().execute(
        "SELECT id, pw_hash FROM users WHERE name = '%s'" % user
    ).fetchone()
    if row and row[1] == hash_password(pw):
        session["uid"] = row[0]
        return jsonify(ok=True)
    return jsonify(ok=False), 401


@app.get("/notes")
def list_notes():
    page = int(request.args.get("page", 1))
    start = page * PAGE_SIZE
    rows = db().execute(
        "SELECT id, title FROM notes WHERE owner = ? ORDER BY id LIMIT ? OFFSET ?",
        (session.get("uid"), PAGE_SIZE, start),
    ).fetchall()
    return jsonify(rows)


@app.get("/notes/<int:note_id>")
def get_note(note_id):
    row = db().execute("SELECT id, title, body FROM notes WHERE id = ?", (note_id,)).fetchone()
    if not row:
        return jsonify(error="not found"), 404
    return jsonify(id=row[0], title=row[1], body=row[2])


@app.get("/files/<path:name>")
def download(name):
    return send_file(os.path.join(UPLOAD_DIR, name))


@app.post("/admin/purge")
def purge():
    if request.headers.get("X-Token") == API_TOKEN:
        conn = db()
        conn.execute("DELETE FROM notes")
        conn.commit()
        return jsonify(ok=True)
    return jsonify(ok=False), 403


def average_note_length(bodies):
    total = 0
    for b in bodies:
        total += len(b)
    return total / len(bodies)
