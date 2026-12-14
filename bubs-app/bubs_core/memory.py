"""Adaptive local memory: SQLite + FTS5, extraction pipeline, lifecycle, consent and retention.

Nothing here talks to the network. Memory leaves the machine only as part of a prompt that a run the
user started sends, and only the memories retrieval selected for that run.
"""
import datetime as dt
import hashlib
import json
import re
import sqlite3

from . import BubsError, security
from .db import Database

CATEGORIES = ("preference", "project", "decision", "procedure", "fact", "summary")


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def normalise(text):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (text or "").lower())).strip()


def content_hash(text):
    return hashlib.sha256(normalise(text).encode()).hexdigest()


def _words(text):
    return set(normalise(text).split())


def similarity(a, b):
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


# ---------------------------------------------------------------- extraction (rule-based, no model needed)
_RULES = [
    ("preference", re.compile(r"(?i)\b(i (?:always |usually )?prefer|i like|i don'?t like|i hate|please (?:always|never)|"
                              r"always use|never use|call me|my preference)\b"), 0.7),
    ("decision", re.compile(r"(?i)\b(we (?:decided|chose|agreed|will go with)|decision:|let'?s go with|"
                            r"we'?re going with|final answer:)\b"), 0.8),
    ("procedure", re.compile(r"(?i)\b(to (?:deploy|release|build|test|run)\b.*\b(?:run|use|do)|steps? to|"
                             r"the process is|first .* then)\b"), 0.6),
    ("project", re.compile(r"(?i)\b(the project|our (?:app|product|stack|repo|company|team)|the repo|"
                           r"we use|we'?re building|our customers)\b"), 0.6),
    ("fact", re.compile(r"(?i)\b(remember (?:that)?|note that|fyi|for the record|fact:)\b"), 0.6),
]
_ONE_TIME = re.compile(r"(?i)\b(this time|just (?:this|now|today)|for now|today only|this once|right now)\b")
_EXPLICIT = re.compile(r"(?i)\b(remember|from now on|always|never|going forward)\b")


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [p.strip() for p in parts if len(p.strip()) >= 12]


def extract(text, allow_sensitive=False):
    """Turn free text into memory candidates. Returns (candidates, rejected) where each rejected item says why.

    Steps: split, sensitive filter, classify, one-time filter, score importance/confidence.
    Dedup and policy are applied by ``MemoryStore.ingest`` because they need the database.
    """
    candidates, rejected = [], []
    for s in sentences(text):
        if security.has_secret(s):
            rejected.append({"text": "[REDACTED]", "why": "contains a secret"})
            continue
        kinds = security.sensitive_kinds(s)
        if kinds and not allow_sensitive:
            rejected.append({"text": s[:40] + "…", "why": "sensitive: " + ", ".join(kinds)})
            continue
        for category, rule, base in _RULES:
            if rule.search(s):
                if _ONE_TIME.search(s):
                    rejected.append({"text": s, "why": "one-time instruction"})
                    break
                explicit = bool(_EXPLICIT.search(s))
                candidates.append({
                    "category": category,
                    "content": s,
                    "importance": min(1.0, base + (0.15 if explicit else 0)),
                    "confidence": 0.9 if explicit else 0.6,
                    "explicit": explicit,
                })
                break
    return candidates, rejected


# ---------------------------------------------------------------- store
class MemoryStore:
    DEDUP_SIMILARITY = 0.8

    def __init__(self, db=None):
        self.db = db if isinstance(db, Database) else Database(db)
        try:  # SQLite 3.44+: deleted rows are removed from the search index too, not just tombstoned
            self.db.x("INSERT INTO memories_fts(memories_fts, rank) VALUES ('secure-delete', 1)")
            self.secure_delete = True
        except sqlite3.Error:
            self.secure_delete = False

    # settings and consent
    def setting(self, key, default=None):
        row = self.db.q("SELECT value FROM settings WHERE key = ?", (key,))
        return row[0]["value"] if row else default

    def set_setting(self, key, value):
        self.db.x("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                  (key, str(value).lower() if isinstance(value, bool) else str(value)))
        self._event(0, "setting", f"{key}={value}")

    def enabled(self):
        return self.setting("memory_enabled", "true") == "true"

    def _event(self, mid, action, detail=None):
        self.db.x("INSERT INTO memory_events(memory_id, action, detail, at) VALUES (?, ?, ?, ?)",
                  (mid, action, security.redact(detail) if detail else None, now()))

    # create
    def add(self, content, category, scope="global", source="user", source_ref=None, importance=0.5,
            confidence=0.8, status="active", pinned=False, expires_at=None):
        if category not in CATEGORIES:
            raise BubsError(f"unknown memory category {category!r}; use one of {', '.join(CATEGORIES)}")
        if not (content or "").strip():
            raise BubsError("empty memory")
        if security.has_secret(content):
            raise BubsError("refused: this looks like a secret (API key, password, token). Bubs never stores those in memory")
        if expires_at is None:
            days = int(self.setting(f"retention_days.{category}", "0") or 0)
            if days:
                expires_at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days)).replace(microsecond=0).isoformat()
        t = now()
        mid = self.db.x(
            "INSERT INTO memories(category, content, scope, status, importance, confidence, pinned, source, source_ref,"
            " content_hash, created_at, updated_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (category, content.strip(), scope, status, importance, confidence, int(pinned), source, source_ref,
             content_hash(content), t, t, expires_at))
        self._event(mid, "create", f"source={source} status={status}")
        return mid

    def get(self, mid):
        rows = self.db.q("SELECT * FROM memories WHERE id = ?", (mid,))
        if not rows:
            raise BubsError(f"no memory {mid}")
        return dict(rows[0])

    def list(self, scope=None, category=None, status="active", limit=200):
        sql, args = "SELECT * FROM memories WHERE 1=1", []
        if scope:
            sql += " AND scope = ?"
            args.append(scope)
        if category:
            sql += " AND category = ?"
            args.append(category)
        if status:
            sql += " AND status = ?"
            args.append(status)
        sql += " ORDER BY pinned DESC, updated_at DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.db.q(sql, args)]

    # pipeline: extract -> dedup -> policy -> store
    def ingest(self, text, scope="global", source="extraction", source_ref=None):
        """Run the extraction pipeline on text. Returns a report: added, merged, promoted, rejected."""
        report = {"added": [], "merged": [], "promoted": [], "rejected": []}
        if not self.enabled():
            report["rejected"].append({"text": "", "why": "memory is turned off"})
            return report
        cands, rejected = extract(text, allow_sensitive=self.setting("allow_sensitive") == "true")
        report["rejected"].extend(rejected)
        for c in cands:
            dup = self._find_duplicate(c["content"], c["category"], scope)
            if dup:
                seen = dup["seen_count"] + 1
                status = dup["status"]
                if status == "candidate" and (seen >= 2 or c["explicit"]):
                    status = "active"
                    report["promoted"].append(dup["id"])
                self.db.x("UPDATE memories SET seen_count = ?, status = ?, confidence = MIN(1.0, confidence + 0.1),"
                          " updated_at = ? WHERE id = ?", (seen, status, now(), dup["id"]))
                self._event(dup["id"], "merge", f"seen={seen}")
                report["merged"].append(dup["id"])
                continue
            # Policy: an inferred preference is only a candidate until it is seen again or confirmed.
            status = "active"
            if c["category"] == "preference" and not c["explicit"]:
                status = "candidate"
            mid = self.add(c["content"], c["category"], scope, source, source_ref, c["importance"], c["confidence"], status)
            report["added"].append(mid)
        return report

    def _find_duplicate(self, content, category, scope):
        h = content_hash(content)
        rows = self.db.q("SELECT * FROM memories WHERE content_hash = ? AND scope = ? AND status IN ('active','candidate')",
                         (h, scope))
        if rows:
            return dict(rows[0])
        for r in self._fts(content, scope, limit=5, statuses=("active", "candidate")):
            if r["category"] == category and similarity(r["content"], content) >= self.DEDUP_SIMILARITY:
                return r
        return None

    # retrieval
    def _fts(self, query, scope=None, limit=10, statuses=("active",)):
        terms = [w for w in normalise(query).split() if len(w) > 2][:12]
        if not terms:
            return []
        match = " OR ".join(f'"{w}"' for w in terms)
        sql = ("SELECT m.*, bm25(memories_fts) AS rank FROM memories_fts JOIN memories m ON m.id = memories_fts.rowid"
               f" WHERE memories_fts MATCH ? AND m.status IN ({','.join('?' * len(statuses))})")
        args = [match, *statuses]
        if scope:
            sql += " AND m.scope IN (?, 'global')"
            args.append(scope)
        sql += " ORDER BY rank LIMIT ?"
        args.append(limit)
        try:
            return [dict(r) for r in self.db.q(sql, args)]
        except sqlite3.OperationalError:
            return []

    def search(self, query, scope=None, limit=8, touch=True):
        """Keyword (BM25) + importance + recency + pin ranking over active memories only."""
        if not self.enabled():
            return []
        rows = self._fts(query, scope, limit=limit * 3)
        pinned = [dict(r) for r in self.db.q(
            "SELECT *, 0.0 AS rank FROM memories WHERE pinned = 1 AND status = 'active'" +
            (" AND scope IN (?, 'global')" if scope else ""), (scope,) if scope else ())]
        by_id = {r["id"]: r for r in pinned}
        for r in rows:
            by_id.setdefault(r["id"], r)
        today = dt.datetime.now(dt.timezone.utc)
        for r in by_id.values():
            age = (today - dt.datetime.fromisoformat(r["updated_at"])).days
            recency = 1.0 / (1 + age / 30)
            keyword = -r["rank"] if r["rank"] else 0.0  # bm25 is lower-is-better
            r["score"] = round(keyword + r["importance"] + 0.5 * recency + (2.0 if r["pinned"] else 0), 4)
        ranked = sorted(by_id.values(), key=lambda r: r["score"], reverse=True)[:limit]
        if touch:
            for r in ranked:
                self.db.x("UPDATE memories SET use_count = use_count + 1, last_used_at = ? WHERE id = ?", (now(), r["id"]))
        return ranked

    # lifecycle
    def correct(self, mid, new_content):
        """A correction keeps history: the old row becomes 'superseded', the new one points back to it."""
        old = self.get(mid)
        new_id = self.add(new_content, old["category"], old["scope"], "user", f"correction of {mid}",
                          old["importance"], 1.0, "active", bool(old["pinned"]))
        self.db.x("UPDATE memories SET supersedes = ? WHERE id = ?", (mid, new_id))
        self.db.x("UPDATE memories SET status = 'superseded', updated_at = ? WHERE id = ?", (now(), mid))
        self._event(mid, "superseded", f"by {new_id}")
        return new_id

    def update(self, mid, **fields):
        allowed = {"importance", "confidence", "scope", "expires_at", "status"}
        bad = set(fields) - allowed
        if bad:
            raise BubsError(f"can't update {', '.join(sorted(bad))}; use correct() to change content")
        self.get(mid)
        for k, v in fields.items():
            self.db.x(f"UPDATE memories SET {k} = ?, updated_at = ? WHERE id = ?", (v, now(), mid))
        self._event(mid, "update", ", ".join(sorted(fields)))

    def confirm(self, mid):
        self.update(mid, status="active", confidence=1.0)

    def pin(self, mid, pinned=True):
        self.get(mid)
        self.db.x("UPDATE memories SET pinned = ?, updated_at = ? WHERE id = ?", (int(pinned), now(), mid))
        self._event(mid, "pin" if pinned else "unpin")

    def delete(self, mid):
        """Hard delete: the text is gone from the table and the search index. The event log keeps only the id."""
        self.get(mid)
        self.db.x("DELETE FROM memories WHERE id = ?", (mid,))
        self._event(mid, "delete")

    def delete_all(self, scope=None):
        if scope:
            n = len(self.db.q("SELECT id FROM memories WHERE scope = ?", (scope,)))
            self.db.x("DELETE FROM memories WHERE scope = ?", (scope,))
        else:
            n = len(self.db.q("SELECT id FROM memories"))
            self.db.x("DELETE FROM memories")
        self._event(0, "delete_all", f"scope={scope or 'all'} count={n}")
        self.db.x("INSERT INTO memories_fts(memories_fts) VALUES ('optimize')")
        return n

    def expire(self, at=None):
        """Retention sweep: past expires_at -> 'expired' (pinned memories never expire)."""
        at = at or now()
        rows = self.db.q("SELECT id FROM memories WHERE expires_at IS NOT NULL AND expires_at <= ? AND pinned = 0"
                         " AND status IN ('active','candidate')", (at,))
        for r in rows:
            self.db.x("UPDATE memories SET status = 'expired', updated_at = ? WHERE id = ?", (now(), r["id"]))
            self._event(r["id"], "expire")
        return len(rows)

    def history(self, mid):
        return [dict(r) for r in self.db.q("SELECT * FROM memory_events WHERE memory_id = ? ORDER BY id", (mid,))]

    # portability
    FIELDS = ("category", "content", "scope", "status", "importance", "confidence", "pinned", "source",
              "source_ref", "created_at", "updated_at", "expires_at")

    def export(self, scope=None):
        sql = "SELECT * FROM memories" + (" WHERE scope = ?" if scope else "") + " ORDER BY id"
        rows = self.db.q(sql, (scope,) if scope else ())
        return {"format": "bubs-memory", "version": 1, "exported_at": now(),
                "memories": [{k: r[k] for k in self.FIELDS} for r in rows]}

    def import_(self, data):
        if not isinstance(data, dict) or data.get("format") != "bubs-memory":
            raise BubsError("not a Bubs memory export")
        added = skipped = 0
        for m in data.get("memories", []):
            if security.has_secret(m.get("content", "")) or m.get("category") not in CATEGORIES:
                skipped += 1
                continue
            if self.db.q("SELECT 1 FROM memories WHERE content_hash = ? AND scope = ?",
                         (content_hash(m["content"]), m.get("scope", "global"))):
                skipped += 1
                continue
            status = m.get("status", "active")
            if status == "superseded":
                skipped += 1
                continue
            self.add(m["content"], m["category"], m.get("scope", "global"), "import", m.get("source_ref"),
                     float(m.get("importance", 0.5)), float(m.get("confidence", 0.5)), status,
                     bool(m.get("pinned")), m.get("expires_at"))
            added += 1
        return {"added": added, "skipped": skipped}

    def backup(self, path):
        dest = sqlite3.connect(path)
        with self.db.lock:
            self.db.conn.backup(dest)
        dest.close()
        return path

    @staticmethod
    def restore(backup_path, target_path):
        src = sqlite3.connect(backup_path)
        ok = src.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            src.close()
            raise BubsError(f"backup failed its integrity check: {ok}")
        dest = sqlite3.connect(target_path)
        src.backup(dest)
        src.close()
        dest.close()
        return target_path

    def integrity(self):
        main = self.db.q("PRAGMA integrity_check")[0][0]
        try:
            self.db.x("INSERT INTO memories_fts(memories_fts, rank) VALUES ('integrity-check', 1)")
            fts = "ok"
        except sqlite3.DatabaseError as e:
            fts = str(e)
        return {"database": main, "search_index": fts, "ok": main == "ok" and fts == "ok"}

    def stats(self):
        rows = self.db.q("SELECT category, status, COUNT(*) AS n FROM memories GROUP BY category, status")
        return [dict(r) for r in rows]

    def to_json(self, scope=None):
        return json.dumps(self.export(scope), indent=2, ensure_ascii=False)
