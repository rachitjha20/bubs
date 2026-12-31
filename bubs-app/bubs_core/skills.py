"""The Skills page (app 2.0.0b45): what each teammate knows, when it's read, and the person's own skills.

A role's knowledge comes in packs:
- core: expertise/<role>.md, sent with every task that role does (it can't be turned off);
- topic: expertise/<role>-<topic>.md, sent only when the goal, the task or the chosen technology names one of
  its "Load words" (orchestrator.sections); the person can turn one off;
- own: a skill the person wrote for a role, kept in <BUBS_HOME>/skills/own/<role>/<slug>.md. Sent with every
  task of that role, or only on its own "Load words: a, b." line if it has one. It can be turned off too.
Skills Bubs learned from the web (learned skills, b33) stay where they are; this page only shows them.

Which packs a task really got (after the context fit) is traced as "skills" per task, so the page can say
which teammates' skills the last chat used.
"""
import json
import os
import re

from .catalog import load_words
from . import BubsError

OWN_MAX = 4000          # characters per own skill: it travels with every task of that role
OWN_LIMIT = 20          # own skills per role
TITLE_MAX = 80
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
_ROLE = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
_PACK = re.compile(r"^(own:[a-z][a-z0-9-]{1,90}|inst:[a-z0-9][a-z0-9-]{0,47}|[a-z][a-z0-9-]{1,90})$")
_CREDIT = re.compile(r"^\s*(.*\b(?:adapted|Written from|Adapted)\b.*)$", re.M)
SECTION_PREFIX = "Expertise: expertise/"
OWN_PREFIX = "Your own skill: "


def _home():
    from .db import home
    return home()


def folder():
    return os.path.join(_home(), "skills")


def _prefs_path():
    return os.path.join(folder(), "settings.json")


def prefs():
    try:
        with open(_prefs_path(), encoding="utf-8") as f:
            p = json.load(f)
        off = p.get("off") if isinstance(p, dict) else None
        return {"off": sorted({x for x in off if isinstance(x, str) and _PACK.match(x)}) if isinstance(off, list) else []}
    except (OSError, ValueError):
        return {"off": []}


def off_set():
    return set(prefs()["off"])


def set_off(pack, off):
    """Turn a topic pack or an own skill off (or on again) for this person. Core packs always stay on."""
    if not isinstance(pack, str) or not _PACK.match(pack):
        raise BubsError("That isn't a skill Bubs knows.")
    if not pack.startswith(("own:", "inst:")) and "-" not in pack:
        raise BubsError("A teammate's core skill can't be turned off: it is what the role is.")
    p = prefs()
    s = set(p["off"])
    (s.add if off else s.discard)(pack)
    os.makedirs(folder(), exist_ok=True)
    tmp = _prefs_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"off": sorted(s)}, f)
    os.replace(tmp, _prefs_path())
    return {"off": sorted(s)}


def credit(text):
    """The pack's own credit line ("Some rules adapted from ..."), if it has one."""
    m = _CREDIT.findall(text or "")
    return m[-1].strip() if m else ""


def summary(text):
    """The first plain paragraph of a pack, without its "Load words" sentence: what it is for."""
    for block in re.split(r"\n\s*\n", text or ""):
        b = " ".join(x.strip() for x in block.strip().splitlines())
        if not b or b.startswith("#") or b.startswith("-"):
            continue
        b = re.sub(r"\s*Load words:[^.]*\.", "", b).strip()
        if b:
            return b[:240]
    return ""


def title(rid, topic, text):
    m = re.match(r"#\s*(.+)", (text or "").strip())
    head = m.group(1).strip() if m else ""
    if topic is None:
        return "Core"
    pretty = {"web": "Web", "laravel": "Laravel", "postgres": "PostgreSQL", "system-design": "System design",
              "material": "Material", "apple": "Apple", "astryx": "Astryx"}
    return pretty.get(topic) or (head or topic.replace("-", " ").capitalize())


# ---------------------------------------------------------------- own skills
def _own_dir(rid):
    if not _ROLE.match(rid or ""):
        raise BubsError("That isn't a teammate Bubs knows.")
    return os.path.join(folder(), "own", rid)


def slugify(t):
    s = re.sub(r"[^a-z0-9]+", "-", (t or "").lower()).strip("-")[:48].strip("-")
    return s or "my-skill"


def own(rid):
    """The person's own skills for one role: [{id, slug, title, text, words}]."""
    d = _own_dir(rid)
    out = []
    if not os.path.isdir(d):
        return out
    for n in sorted(os.listdir(d))[:OWN_LIMIT]:
        p = os.path.join(d, n)
        if not n.endswith(".md") or not _SLUG.match(n[:-3]) or os.path.islink(p) or not os.path.isfile(p):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                text = f.read(OWN_MAX + 200)
        except (OSError, UnicodeDecodeError):
            continue
        m = re.match(r"#\s*(.+)", text.strip())
        out.append({"id": f"own:{rid}-{n[:-3]}", "slug": n[:-3], "title": (m.group(1).strip() if m else n[:-3])[:TITLE_MAX],
                    "text": text[:OWN_MAX], "words": sorted(load_words(text))})
    return out


def save_own(rid, title_, text, slug=None):
    """Write (or replace) an own skill. The text is the person's: kept as they wrote it, with a title line."""
    title_ = " ".join(str(title_ or "").split())[:TITLE_MAX]
    text = str(text or "").replace("\r\n", "\n").strip()
    if not title_:
        raise BubsError("Give the skill a short name.")
    if not text:
        raise BubsError("Write what the teammate should know or do.")
    body = f"# {title_}\n\n{text}\n"
    if len(body) > OWN_MAX:
        raise BubsError(f"Keep a skill under {OWN_MAX} characters: it is sent with every task of that teammate.")
    d = _own_dir(rid)
    slug = slug or slugify(title_)
    if not _SLUG.match(slug):
        raise BubsError("That isn't a skill name Bubs can save.")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, slug + ".md")
    if not os.path.exists(path) and len(own(rid)) >= OWN_LIMIT:
        raise BubsError(f"A teammate can have up to {OWN_LIMIT} skills of your own.")
    if os.path.islink(path):
        raise BubsError("That isn't a skill Bubs can save.")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
    os.replace(tmp, path)
    return next(s for s in own(rid) if s["slug"] == slug)


def delete_own(rid, slug):
    if not _SLUG.match(slug or ""):
        raise BubsError("That isn't a skill of yours.")
    path = os.path.join(_own_dir(rid), slug + ".md")
    if not os.path.isfile(path) or os.path.islink(path):
        raise BubsError("That skill isn't there any more.")
    os.remove(path)
    set_off(f"own:{rid}-{slug}", False)


def own_for_task(rid, words):
    """Own skills to send with a task of this role: all of them, except those turned off and those with their
    own "Load words" line that the request doesn't name."""
    try:
        mine = own(rid)
    except BubsError:
        return []
    off = off_set()
    return [s for s in mine if s["id"] not in off and (not s["words"] or set(s["words"]) & words)]


# ---------------------------------------------------------------- the page
def used_in(db, run_ids):
    """{role: [pack ids]} the given runs' tasks were sent (from the "skills" trace)."""
    out = {}
    ids = [r for r in run_ids if isinstance(r, str)][:20]
    if not ids:
        return out
    q = ",".join("?" * len(ids))
    for row in db.q(f"SELECT detail FROM trace WHERE event='skills' AND run_id IN ({q})", tuple(ids)):
        try:
            d = json.loads(row["detail"] or "{}")
        except ValueError:
            continue
        role = d.get("role")
        if isinstance(role, str):
            s = out.setdefault(role, [])
            for p in d.get("packs") or []:
                if isinstance(p, str) and p not in s:
                    s.append(p)
    return out


def page(catalog, db, learned=None, run_ids=None):
    """Everything the Skills page shows. learned = the learned-skill rows (b33), newest first."""
    off = off_set()
    used = used_in(db, run_ids or [])
    roles = []
    for rid, r in catalog.roles().items():
        packs = []
        core = catalog.expertise(rid)
        if core:
            packs.append({"id": rid, "kind": "core", "title": "Core", "words": [], "summary": summary(core),
                          "credit": credit(core), "chars": len(core), "off": False})
        for topic, text in catalog.expertise_extras(rid).items():
            pid = f"{rid}-{topic}"
            words = sorted(load_words(text) | set(topic.split("-")))
            packs.append({"id": pid, "kind": "topic", "title": title(rid, topic, text), "words": words,
                          "summary": summary(text), "credit": credit(text), "chars": len(text), "off": pid in off})
        try:
            mine = own(rid)
        except BubsError:
            mine = []
        for s in mine:
            packs.append({"id": s["id"], "kind": "own", "title": s["title"], "words": s["words"], "summary": summary(s["text"]),
                          "credit": "", "chars": len(s["text"]), "off": s["id"] in off, "slug": s["slug"]})
        roles.append({"id": rid, "name": r.get("name", rid), "emoji": r.get("emoji", ""), "team": r.get("team") or "custom",
                      "does": r.get("does", ""), "custom": bool(r.get("custom")), "packs": packs,
                      "used": used.get(rid, [])})
    from . import skillfind
    inst = [{"id": m["id"], "kind": "installed", "title": m.get("name", m["slug"]), "slug": m["slug"],
             "summary": m.get("description", ""), "words": m.get("words") or [], "repo": m.get("repo", ""),
             "sha": m.get("sha", ""), "licence": m.get("licence"), "own_terms": bool(m.get("own_terms")), "scope": m.get("scope"), "off": m["id"] in off,
             "installed_at": m.get("installed_at", ""),
             "used": any(m["id"] in v for v in used.values())} for m in skillfind.installed()]
    return {"roles": roles, "learned": learned or [], "installed": inst, "off": sorted(off),
            "used_runs": list(run_ids or [])[:20]}


def pack_text(catalog, pid):
    """The words of one pack, for the reader."""
    if not isinstance(pid, str) or not _PACK.match(pid):
        raise BubsError("That isn't a skill Bubs knows.")
    if pid.startswith("inst:"):
        from . import skillfind
        m = skillfind.get_installed(pid[5:])
        files = skillfind.installed_text(m["slug"])
        text = "\n\n".join(t if p.endswith("SKILL.md") else f"--- {p} ---\n{t}" for p, t in files.items())
        lic = m.get("licence") or (f"its own terms in {m.get('licence_file') or 'its licence file'}, not an open licence"
                                   if m.get("own_terms") else "no licence named")
        return {"id": pid, "role": "", "kind": "installed", "title": m.get("name", m["slug"]), "text": text,
                "words": m.get("words") or [], "credit": f"From {m.get('repo')} at {m.get('sha', '')[:7]} ({lic}).",
                "repo": m.get("repo"), "sha": m.get("sha"), "scope": m.get("scope"), "url": m.get("url", "")}
    if pid.startswith("own:"):
        rest = pid[4:]
        for rid in catalog.roles():
            if rest.startswith(rid + "-"):
                for s in own(rid):
                    if s["slug"] == rest[len(rid) + 1:]:
                        return {"id": pid, "role": rid, "kind": "own", "title": s["title"], "text": s["text"], "words": s["words"]}
        raise BubsError("That skill isn't there any more.")
    roles = catalog.roles()
    if pid in roles:
        text = catalog.expertise(pid)
        if text:
            return {"id": pid, "role": pid, "kind": "core", "title": "Core", "text": text, "words": [], "credit": credit(text)}
    for rid in roles:
        if pid.startswith(rid + "-"):
            topic = pid[len(rid) + 1:]
            text = catalog.expertise_extras(rid).get(topic)
            if text:
                return {"id": pid, "role": rid, "kind": "topic", "title": title(rid, topic, text), "text": text,
                        "words": sorted(load_words(text) | set(topic.split("-"))), "credit": credit(text)}
    raise BubsError("That isn't a skill Bubs knows.")
