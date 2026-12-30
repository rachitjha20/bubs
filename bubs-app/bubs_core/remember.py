"""Memory that asks first (2.0.0b44).

At the end of a request Bubs may offer, once, a few things to remember for later requests. Nothing is kept
until the person says yes, and each offer shows the exact words that would be kept, which the person can
edit first. Kept memories are listed (and edited or deleted) in Bubs' memory view.

What can become an offer:
- Only the person's own words: the request they typed (plan["request"], or plan["goal"] when the Captain
  didn't restate it) and notes they type into the offer card. Never a model's output, a project's files,
  attached documents or web pages, so text from those can't plant a memory by itself.
- Never a secret (API key, password, token), and no emails, phone or card numbers unless the person turned
  "allow personal details" on. Anything the person said no to is not offered again.

An offer is a memory row with status 'candidate' and source 'offer'. Candidates are never put in a prompt
(MemoryStore.search reads only 'active' rows), so an unanswered offer changes nothing, and it expires.
"""
import datetime as dt
import re

from . import BubsError, security
from .memory import CATEGORIES, content_hash, extract, now, similarity

MAX_OFFERS = 3            # per request: the card stays one glance
MAX_CHARS = 300           # one memory is a sentence, not a document
OFFER_DAYS = 30           # an offer nobody answered goes away
SETTING = "memory_offers"   # "true" (default): offer at the end of a request; "false": never offer

# Requests often say who the person is or what they run without the trigger words memory.extract looks
# for ("I'm a dentist", "my shop sells tea"). These count as facts about the person or their project.
_ABOUT = [
    ("fact", re.compile(r"(?i)\b(i'?m an? |i am an? |i (?:run|own|manage) (?:a|an|my|the) |i work (?:at|for|as)\b|my (?:name|company|business|shop|"
                        r"store|cafe|café|restaurant|clinic|brand|startup|team|clients?|customers?|audience) "
                        r"(?:is|are|sells?|makes?|does)\b)")),
    ("preference", re.compile(r"(?i)\b(make sure (?:you )?always|don'?t ever|never ever|i want (?:you )?to always|"
                              r"(?:write|answer|reply) (?:in|with) (?:simple|plain|short|british|american|hindi|"
                              r"english)\b)")),
]


def enabled(store):
    return store.enabled() and store.setting(SETTING, "true") != "false"


def _declined_key(text):
    return "memory_declined." + content_hash(text)[:24]


def _clean(text):
    text = " ".join((text or "").split())
    return text[:MAX_CHARS].rstrip() + ("…" if len(text) > MAX_CHARS else "")


def user_words(plan):
    """The words the person typed for this request, or "" when Bubs wrote them (Finish this, a workflow)."""
    if plan.get("finish") or plan.get("workflow"):
        return ""
    w = plan.get("request") or plan.get("goal") or ""
    return w if isinstance(w, str) else ""


def candidates(store, text, scope="global"):
    """What in the person's own words is worth offering: [(category, content)], filtered and de-duplicated."""
    allow = store.setting("allow_sensitive") == "true"
    found, _ = extract(text, allow_sensitive=allow)
    picked = [(c["category"], c["content"]) for c in found]
    seen = {content_hash(c) for _, c in picked}
    for s in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
        s = s.strip()
        if len(s) < 12 or content_hash(s) in seen:
            continue
        for cat, rule in _ABOUT:
            if rule.search(s):
                picked.append((cat, s))
                seen.add(content_hash(s))
                break
    out = []
    for cat, s in picked:
        s = _clean(s)
        if not ok_to_keep(store, s, allow)[0]:
            continue
        if store.setting(_declined_key(s)) == "true" or _known(store, s, scope):
            continue
        out.append((cat, s))
        if len(out) >= MAX_OFFERS:
            break
    return out


def ok_to_keep(store, text, allow=None):
    """(True, "") or (False, why). Used for offers and for anything the person types or edits in."""
    if allow is None:
        allow = store.setting("allow_sensitive") == "true"
    if not text.strip():
        return False, "empty"
    if security.has_secret(text):
        return False, "this looks like a password, key or token. Bubs never keeps those in memory"
    kinds = security.sensitive_kinds(text)
    if kinds and not allow:
        return False, ("this has personal details (" + ", ".join(k.replace("_", " ") for k in kinds) +
                       "). Bubs keeps those only if you allow personal details in memory settings")
    return True, ""


def _known(store, text, scope):
    """Already kept (or already offered and waiting) in this scope or for every chat."""
    h = content_hash(text)
    if store.db.q("SELECT 1 FROM memories WHERE content_hash = ? AND scope IN (?, 'global')"
                  " AND status IN ('active','candidate')", (h, scope)):
        return True
    for r in store._fts(text, scope, limit=5, statuses=("active", "candidate")):
        if similarity(r["content"], text) >= store.DEDUP_SIMILARITY:
            return True
    return False


def offer(store, plan, run_id, scope="global"):
    """Make this request's offers (at most MAX_OFFERS). Returns the new candidate ids."""
    if store is None or not enabled(store) or plan.get("reply_to") and not user_words(plan).strip():
        return []
    expires = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=OFFER_DAYS)).replace(microsecond=0).isoformat()
    ids = []
    for cat, text in candidates(store, user_words(plan), scope):
        ids.append(store.add(text, cat, scope, "offer", f"run:{run_id}", 0.6, 0.9, "candidate",
                             expires_at=expires))
    return ids


def _row(m):
    return {"id": m["id"], "category": m["category"], "content": m["content"], "scope": m["scope"],
            "run": (m["source_ref"] or "")[4:] if (m["source_ref"] or "").startswith("run:") else None,
            "created_at": m["created_at"]}


def pending(store, run_id=None):
    """Offers waiting for an answer, newest first (optionally for one request)."""
    store.expire()
    sql = "SELECT * FROM memories WHERE source = 'offer' AND status = 'candidate'"
    args = ()
    if run_id:
        sql += " AND source_ref = ?"
        args = (f"run:{run_id}",)
    return [_row(dict(r)) for r in store.db.q(sql + " ORDER BY id DESC LIMIT 200", args)]


def kept(store, scope=None):
    """What Bubs remembers and uses, for the memory view."""
    return [_row(m) | {"pinned": bool(m["pinned"]), "used": m["use_count"], "last_used_at": m["last_used_at"]}
            for m in store.list(scope=scope, status="active", limit=500)]


def _check_scope(scope, run_scope):
    if scope in (None, "", "run"):
        return run_scope
    if scope == "global" or (isinstance(scope, str) and re.fullmatch(r"project:[0-9a-f]{12}", scope)):
        return scope
    raise BubsError("a memory is for every chat (global) or for one project")


def answer(store, keep=(), drop=(), add=(), run_id=None, scope="global"):
    """The person's answer to an offer card, all at once.

    keep: [{"id", "content"?, "scope"?}]: kept as said (or as edited). drop: [id]: deleted and not offered
    again. add: [{"content", "category"?, "scope"?}]: the person's own note, typed into the card.
    """
    out = {"kept": [], "dropped": [], "added": [], "refused": []}
    offers = {o["id"]: o for o in pending(store)}
    for k in keep or ():
        if not isinstance(k, dict) or int(k.get("id", 0) or 0) not in offers:
            raise BubsError("that offer isn't waiting any more")
        o = offers[int(k["id"])]
        text = _clean(k.get("content") if isinstance(k.get("content"), str) else o["content"])
        ok, why = ok_to_keep(store, text)
        if not ok:
            out["refused"].append({"id": o["id"], "why": why})
            continue
        sc = _check_scope(k.get("scope"), o["scope"])
        if text != o["content"]:
            store.db.x("UPDATE memories SET content = ?, content_hash = ?, updated_at = ? WHERE id = ?",
                       (text, content_hash(text), now(), o["id"]))
        store.db.x("UPDATE memories SET status = 'active', confidence = 1.0, scope = ?, expires_at = NULL,"
                   " source = 'user', updated_at = ? WHERE id = ?", (sc, now(), o["id"]))
        store._event(o["id"], "kept", "edited" if text != o["content"] else "as offered")
        out["kept"].append(o["id"])
    for d in drop or ():
        try:
            mid = int(d)
        except (TypeError, ValueError):
            raise BubsError("drop takes offer ids") from None
        if mid not in offers:
            continue
        store.set_setting(_declined_key(offers[mid]["content"]), "true")
        store.delete(mid)
        out["dropped"].append(mid)
    for a in add or ():
        text = _clean(a.get("content") if isinstance(a, dict) and isinstance(a.get("content"), str) else "")
        ok, why = ok_to_keep(store, text)
        if not ok:
            out["refused"].append({"content": text[:40], "why": why})
            continue
        cat = a.get("category") if a.get("category") in CATEGORIES else "fact"
        mid = store.add(text, cat, _check_scope(a.get("scope"), scope), "user",
                        f"run:{run_id}" if run_id else None, 0.7, 1.0, "active")
        out["added"].append(mid)
    return out


def edit(store, mid, content=None, scope=None):
    """Change a kept memory's words (history kept) or whether it is for one project or every chat."""
    m = store.get(mid)
    if m["status"] != "active":
        raise BubsError("only a kept memory can be edited")
    if content is not None:
        text = _clean(content)
        ok, why = ok_to_keep(store, text)
        if not ok:
            raise BubsError(why)
        if text != m["content"]:
            mid = store.correct(mid, text)
    if scope is not None:
        store.update(mid, scope=_check_scope(scope, m["scope"]))
    return _row(store.get(mid))
