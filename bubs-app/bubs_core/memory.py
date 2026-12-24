"""Adaptive local memory: SQLite + FTS5, extraction pipeline, lifecycle, consent and retention.

Nothing here talks to the network. Memory leaves the machine only as part of a prompt that a run the
user started sends, and only the memories retrieval selected for that run.
"""
import datetime as dt
import hashlib
import json
import os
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


# Words that say nothing about a memory's subject. Without this, "the" or "for" in a task matched almost
# every memory and each brief carried up to 6 unrelated ones.
STOPWORDS = frozenset("""a an and are as at be been but by can could did do does for from had has have how i if in
into is it its just me my no not of on or our please should so than that the their them then there these they
this those to too us was we were what when where which who why will with would you your about also all any
some very can't don't won't i'm it's let's make get""".split())

# Words that state a stance rather than a subject; topic() drops them so two memories about the same subject
# compare equal ("I prefer British spelling" vs "Always use American spelling").
_STANCE = frozenset("""prefer prefers preferred like likes love hate dislike always never usually use using used
want wants decided decide chose choose agreed agree going go went instead rather don dont avoid stop start
remember note fyi record fact decision preference forward now call""".split())


def terms(text):
    """The words of a query that can find a memory: no stopwords, at least 3 letters."""
    return [w for w in normalise(text).split() if len(w) > 2 and w not in STOPWORDS]


def topic(text):
    return {w for w in terms(text) if w not in _STANCE}


def may_disagree(a, b):
    """Two different memories about the same subject: most of the smaller one's subject words are shared."""
    if normalise(a) == normalise(b):
        return False
    ta, tb = topic(a), topic(b)
    if not ta or not tb:
        return False
    shared = ta & tb
    return bool(shared) and len(shared) / min(len(ta), len(tb)) >= 0.5 and ta != tb


def similarity(a, b):
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


# ---------------------------------------------------------------- extraction (rule-based, no model needed)
_RULES = [
    ("preference", re.compile(r"(?i)\b(i (?:always |usually )?prefer|i like|i don'?t like|i hate|please (?:always|never)|"
                              r"always use|never use|call me|my preference|from now on|going forward)\b"), 0.7),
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
        self.listeners = []   # called after any change (e.g. to invalidate cached context)

    # settings and consent
    def setting(self, key, default=None):
        row = self.db.q("SELECT value FROM settings WHERE key = ?", (key,))
        return row[0]["value"] if row else default

    def set_setting(self, key, value):
        self.db.x("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                  (key, str(value).lower() if isinstance(value, bool) else str(value)))
        self._event(0, "setting", f"{key}={value}")

    def delete_setting(self, key):
        self.db.x("DELETE FROM settings WHERE key = ?", (key,))
        self._event(0, "setting", f"{key} removed")

    def settings_with_prefix(self, prefix):
        rows = self.db.q("SELECT key, value FROM settings WHERE key LIKE ?", (prefix.replace("%", "") + "%",))
        return {r["key"][len(prefix):]: r["value"] for r in rows}

    def enabled(self):
        return self.setting("memory_enabled", "true") == "true"

    def _event(self, mid, action, detail=None):
        self.db.x("INSERT INTO memory_events(memory_id, action, detail, at) VALUES (?, ?, ?, ?)",
                  (mid, action, security.redact(detail) if detail else None, now()))
        for fn in list(self.listeners):
            fn(action, mid)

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
        report = {"added": [], "merged": [], "promoted": [], "rejected": [], "conflicts": []}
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
            report["conflicts"].extend({"new": mid, "old": o["id"]} for o in self.disagreeing(mid))
        return report

    # memories that may disagree: listed for the user to settle; nothing is changed without them
    CONFLICT_KINDS = ("preference", "decision", "procedure", "project", "fact")

    def _settled(self, a, b):
        lo, hi = sorted((int(a), int(b)))
        return self.setting(f"conflict_ok.{lo}-{hi}") == "true"

    def disagreeing(self, mid):
        """Other active memories, same category and scope (or global), that may say the opposite of this one."""
        m = self.get(mid)
        if m["category"] not in self.CONFLICT_KINDS or m["status"] not in ("active", "candidate"):
            return []
        scopes = (m["scope"], "global")
        rows = self.db.q("SELECT * FROM memories WHERE id != ? AND category = ? AND status = 'active' AND scope IN (?, ?)",
                         (mid, m["category"], *scopes))
        return [dict(r) for r in rows if may_disagree(m["content"], r["content"]) and not self._settled(mid, r["id"])]

    def conflicts(self, scope=None):
        """Pairs of active memories that may disagree, newest first: [{"new": row, "old": row}]."""
        sql = "SELECT * FROM memories WHERE status = 'active'"
        args = ()
        if scope:
            sql += " AND scope IN (?, 'global')"
            args = (scope,)
        rows = [dict(r) for r in self.db.q(sql + " ORDER BY id DESC LIMIT 2000", args)]
        out = []
        for i, a in enumerate(rows):
            if a["category"] not in self.CONFLICT_KINDS:
                continue
            for b in rows[i + 1:]:
                if (b["category"] == a["category"] and (b["scope"] == a["scope"] or "global" in (a["scope"], b["scope"]))
                        and may_disagree(a["content"], b["content"]) and not self._settled(a["id"], b["id"])):
                    out.append({"new": a, "old": b})
        return out

    def settle(self, keep, other=None):
        """Settle a disagreement. With other: keep `keep`, the other becomes superseded (history kept). Without:
        both stay, and this pair is not listed again ("both are right")."""
        if other is None:
            raise BubsError("name the other memory")
        keep, other = int(keep), int(other)
        self.get(keep), self.get(other)
        return keep, other

    def keep(self, keep, over):
        keep, over = self.settle(keep, over)
        self.db.x("UPDATE memories SET status = 'superseded', updated_at = ? WHERE id = ?", (now(), over))
        self._event(over, "superseded", f"user kept {keep}")
        self._event(keep, "update", f"kept over {over}")

    def both(self, a, b):
        a, b = self.settle(a, b)
        lo, hi = sorted((a, b))
        self.set_setting(f"conflict_ok.{lo}-{hi}", "true")
        self._event(a, "update", f"agrees with {b}")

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
        words = list(dict.fromkeys(terms(query)))[:12]
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words)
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
        ranked = sorted(by_id.values(), key=lambda r: r["score"], reverse=True)
        # Two memories that may disagree and that the user hasn't settled: the newer one is sent, so a brief
        # never carries both "always X" and "never X". `memory conflicts` lists them for the user to settle.
        kept = []
        for r in ranked:
            clash = next((k for k in kept if k["category"] == r["category"] and may_disagree(k["content"], r["content"])
                          and not self._settled(k["id"], r["id"])), None)
            if clash is None:
                kept.append(r)
            elif r["id"] > clash["id"] and not clash["pinned"]:
                kept[kept.index(clash)] = r
        ranked = kept[:limit]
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
        """Delete a memory: the row and its search-index entry go, the freed pages are zeroed (secure_delete),
        and the write-ahead log is checkpointed and truncated so the text doesn't linger there either.
        Copies outside this file (backups, exports, disk snapshots) are not touched. Returns the checkpoint result."""
        self.get(mid)
        self.db.x("DELETE FROM memories WHERE id = ?", (mid,))
        self._scrub_index()
        self._event(mid, "delete")
        return self.checkpoint()

    def _scrub_index(self):
        """SQLite before 3.44 has no FTS5 secure-delete: deleted words stay in the index's segments until it
        is rebuilt. Rebuild it then (cheap at personal-memory sizes)."""
        if not self.secure_delete:
            self.db.x("INSERT INTO memories_fts(memories_fts) VALUES ('rebuild')")

    def checkpoint(self):
        """Flush the WAL into the database and truncate it to zero bytes. 'busy' means another connection
        was reading; the WAL then still holds old pages until the next successful checkpoint (see purge)."""
        if self.db.path == ":memory:":
            return {"wal_cleared": True, "busy": False}
        busy, _, _ = self.db.q("PRAGMA wal_checkpoint(TRUNCATE)")[0]
        wal = self.db.path + "-wal"
        size = os.path.getsize(wal) if os.path.exists(wal) else 0
        return {"wal_cleared": not busy and size == 0, "busy": bool(busy), "wal_bytes": size}

    def purge(self):
        """Privacy purge: optimise the search index, rebuild the database file without free pages (VACUUM),
        then checkpoint and truncate the WAL. Best effort within this file; it can't reach backups, exports,
        filesystem snapshots or flash-storage remapping."""
        self.db.x("INSERT INTO memories_fts(memories_fts) VALUES ('rebuild')")
        self.db.x("VACUUM")
        result = self.checkpoint()
        result["vacuumed"] = True
        self._event(0, "purge", f"wal_cleared={result['wal_cleared']}")
        result.update(self.checkpoint())
        return result

    def count(self, scope=None):
        sql = "SELECT COUNT(*) FROM memories" + (" WHERE scope = ?" if scope else "")
        return self.db.q(sql, (scope,) if scope else ())[0][0]

    def delete_all(self, scope=None):
        if scope:
            n = len(self.db.q("SELECT id FROM memories WHERE scope = ?", (scope,)))
            self.db.x("DELETE FROM memories WHERE scope = ?", (scope,))
        else:
            n = len(self.db.q("SELECT id FROM memories"))
            self.db.x("DELETE FROM memories")
        self._event(0, "delete_all", f"scope={scope or 'all'} count={n}")
        self.db.x("INSERT INTO memories_fts(memories_fts) VALUES ('optimize')")
        self._scrub_index()
        self.checkpoint()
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

    MAX_CONTENT = 4000
    STATUSES = ("candidate", "active", "superseded", "expired")

    def validate_import(self, data):
        """Check a whole export before anything is written. Returns (rows_to_add, skipped, errors)."""
        errors, rows, skipped = [], [], 0
        if not isinstance(data, dict) or data.get("format") != "bubs-memory":
            raise BubsError("not a Bubs memory export")
        if data.get("version") != 1:
            raise BubsError(f"unsupported export version {data.get('version')!r}")
        items = data.get("memories")
        if not isinstance(items, list):
            raise BubsError("'memories' must be a list")
        seen = set()
        for n, m in enumerate(items):
            where = f"memory {n}"
            if not isinstance(m, dict):
                errors.append(f"{where}: not an object")
                continue
            content, cat = m.get("content"), m.get("category")
            if not isinstance(content, str) or not content.strip():
                errors.append(f"{where}: content must be non-empty text")
                continue
            if len(content) > self.MAX_CONTENT:
                errors.append(f"{where}: content longer than {self.MAX_CONTENT} characters")
                continue
            if cat not in CATEGORIES:
                errors.append(f"{where}: unknown category {cat!r}")
                continue
            scope = m.get("scope", "global")
            if not isinstance(scope, str) or not re.fullmatch(r"global|project:[\w .:-]{1,80}", scope):
                errors.append(f"{where}: bad scope {scope!r}")
                continue
            status = m.get("status", "active")
            if status not in self.STATUSES:
                errors.append(f"{where}: bad status {status!r}")
                continue
            try:
                imp, conf = float(m.get("importance", 0.5)), float(m.get("confidence", 0.5))
            except (TypeError, ValueError):
                errors.append(f"{where}: importance and confidence must be numbers")
                continue
            if not (0 <= imp <= 1 and 0 <= conf <= 1):
                errors.append(f"{where}: importance and confidence must be between 0 and 1")
                continue
            exp = m.get("expires_at")
            if exp is not None:
                try:
                    dt.datetime.fromisoformat(exp)
                except (TypeError, ValueError):
                    errors.append(f"{where}: expires_at is not an ISO date")
                    continue
            ref = m.get("source_ref")
            if ref is not None and (not isinstance(ref, str) or len(ref) > 200):
                errors.append(f"{where}: source_ref must be short text")
                continue
            key = (content_hash(content), scope)
            if (status == "superseded" or security.has_secret(content) or key in seen or
                    self.db.q("SELECT 1 FROM memories WHERE content_hash = ? AND scope = ?", key)):
                skipped += 1
                continue
            seen.add(key)
            rows.append({"content": content, "category": cat, "scope": scope, "status": status,
                         "importance": imp, "confidence": conf, "pinned": bool(m.get("pinned")),
                         "source_ref": ref, "expires_at": exp})
        return rows, skipped, errors

    def import_(self, data):
        """All-or-nothing: if any entry is invalid nothing is written and the errors are listed."""
        rows, skipped, errors = self.validate_import(data)
        if errors:
            raise BubsError("import refused, nothing written: " + "; ".join(errors[:10]) +
                            (f" (+{len(errors) - 10} more)" if len(errors) > 10 else ""))
        with self.db.tx():
            for r in rows:
                self.add(r["content"], r["category"], r["scope"], "import", r["source_ref"], r["importance"],
                         r["confidence"], r["status"], r["pinned"], r["expires_at"])
        return {"added": len(rows), "skipped": skipped}

    # feedback and run summaries: the user's words, reviewed before they count
    def feedback(self, run_id, text, rating=None, scope="global"):
        """The user's feedback on a run. Extracted memories keep the normal policy; a rating with no
        extractable rule is kept as a candidate note so it can be confirmed or deleted."""
        if not self.enabled():
            raise BubsError("memory is turned off")
        report = self.ingest(text, scope=scope, source="feedback", source_ref=f"run:{run_id}")
        if not report["added"] and not report["merged"] and text.strip() and not security.has_secret(text):
            note = (f"Feedback on run {run_id}" + (f" (rated {rating}/5)" if rating else "") + f": {text.strip()}")
            report["added"].append(self.add(note[:self.MAX_CONTENT], "procedure", scope, "feedback",
                                            f"run:{run_id}", 0.6, 0.6, "candidate"))
        return report

    def summarize_run(self, run, scope="global"):
        """If the user turned summaries on: a short, factual record of a run, kept as a CANDIDATE (it is
        built from model output, which isn't trusted until the user confirms it)."""
        if not self.enabled() or self.setting("summarize_runs") != "true":
            return None
        counts = {}
        for r in run["tasks"].values():
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        roles = ", ".join(sorted({r["role"] for r in run["tasks"].values()}))
        text = (f"Run {run['id']} on \"{security.redact(run['goal'])[:200]}\": {run['status']}; "
                + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())) + f"; roles: {roles}")
        return self.add(text, "summary", scope, "run", f"run:{run['id']}", 0.4, 0.5, "candidate")

    def backup(self, path):
        """Kept for callers of 2.0.0a1-a4; see bubs_core.backup for the manifest and safety checks."""
        from . import backup
        return backup.backup(self.db, path)["path"]

    @staticmethod
    def restore(backup_path, target_path):
        """Checked, upgrading restore that keeps the current file as a pre-restore backup."""
        from . import backup
        backup.restore(backup_path, target_path)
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

    def health(self, scope=None, stale_days=90):
        """What needs a look: disagreeing pairs, candidates waiting, memories never used in `stale_days`."""
        cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=stale_days)).replace(microsecond=0).isoformat()
        where, args = "", ()
        if scope:
            where, args = " AND scope IN (?, 'global')", (scope,)
        n = lambda sql: self.db.q(sql + where, (cut, *args) if "?" in sql else args)[0][0]  # noqa: E731
        return {"active": n("SELECT COUNT(*) FROM memories WHERE status = 'active'"),
                "candidates": n("SELECT COUNT(*) FROM memories WHERE status = 'candidate'"),
                "conflicts": len(self.conflicts(scope)),
                "unused": n("SELECT COUNT(*) FROM memories WHERE status = 'active' AND pinned = 0"
                            " AND COALESCE(last_used_at, created_at) < ?"),
                "stale_days": stale_days}

    def to_json(self, scope=None):
        return json.dumps(self.export(scope), indent=2, ensure_ascii=False)
