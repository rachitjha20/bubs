"""Find published agent skills, rank them on real signals, and check them before anyone installs one.

The plain search is free: it looks in Bubs' own list of checked sources and asks GitHub's public search
(no AI, no provider key, no account; GitHub allows about 10 searches a minute without one). A GitHub token,
if the person adds one, only raises that limit. Nothing here runs a found skill's scripts: a review copies
the skill's text files only, pinned to the exact commit, and the safety check reads them as text.

Every found skill is untrusted text. The fit score uses only signals a source really reports (stars, last
update, licence, age); install counts are not used, because they were faked at scale in December 2026, and
a young repository with many stars loses points for the same reason. A skill that fails the safety check
is shown but has no install button (``installable`` is False).
"""
import json
import os
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import BubsError

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
TOPICS = ("agent-skills", "claude-skills")
MAX_QUERY = 120
MAX_RESULTS = 30
MAX_FILE = 200_000
MAX_API = 8_000_000     # GitHub API answers (a file tree of a big repository is several hundred KB)
MAX_FILES = 20
TEXT_SUFFIX = (".md", ".markdown", ".txt")
# Licences that let anyone use and change the text. Share-alike ones (CC BY-SA, GPL family) are shown but
# score lower: their terms would bind what the person builds with them.
PERMISSIVE = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "CC-BY-4.0", "CC0-1.0", "Unlicense", "0BSD"}
SHARE_ALIKE = {"CC-BY-SA-4.0", "GPL-2.0", "GPL-3.0", "AGPL-3.0", "LGPL-2.1", "LGPL-3.0", "MPL-2.0"}

# Bubs' own list: sources whose licences were checked by hand (docs/skill-sources.md). "words" are what a
# search or a request must name for the entry to match without asking GitHub.
CURATED = [
    {"repo": "anthropics/skills", "path": "skills/frontend-design", "name": "frontend-design", "licence": "Apache-2.0",
     "about": "Distinctive, production-grade web pages that don't look generated.",
     "words": ["frontend", "design", "web", "website", "page", "landing", "ui", "css", "html"]},
    {"repo": "anthropics/skills", "path": "skills/webapp-testing", "name": "webapp-testing", "licence": "Apache-2.0",
     "about": "Test a web app in a real browser: look at the page before acting, wait for it to settle.",
     "words": ["test", "testing", "browser", "playwright", "web", "qa", "e2e"]},
    {"repo": "anthropics/skills", "path": "skills/pdf", "name": "pdf", "licence": "Apache-2.0",
     "about": "Read, fill, merge and make PDF files.", "words": ["pdf", "document", "form", "invoice"]},
    {"repo": "anthropics/skills", "path": "skills/docx", "name": "docx", "licence": "Apache-2.0",
     "about": "Make and edit Word documents.", "words": ["word", "docx", "document", "report", "letter"]},
    {"repo": "anthropics/skills", "path": "skills/xlsx", "name": "xlsx", "licence": "Apache-2.0",
     "about": "Make and edit spreadsheets with formulas.", "words": ["excel", "xlsx", "spreadsheet", "csv", "sheet"]},
    {"repo": "anthropics/skills", "path": "skills/pptx", "name": "pptx", "licence": "Apache-2.0",
     "about": "Make and edit slide decks.", "words": ["slides", "pptx", "powerpoint", "deck", "presentation"]},
    {"repo": "anthropics/skills", "path": "skills/mcp-builder", "name": "mcp-builder", "licence": "Apache-2.0",
     "about": "Build an MCP server that gives an AI a new tool.", "words": ["mcp", "server", "tool", "integration"]},
    {"repo": "supabase/agent-skills", "path": "", "name": "supabase-postgres", "licence": "MIT",
     "about": "Postgres best practices ranked by impact, with wrong and right SQL.",
     "words": ["postgres", "postgresql", "supabase", "sql", "database", "db"]},
    {"repo": "GoogleChrome/modern-web-guidance", "path": "", "name": "modern-web-guidance", "licence": "CC-BY-4.0",
     "about": "The Chrome team's guidance for modern, accessible web pages.",
     "words": ["web", "html", "css", "accessibility", "a11y", "performance", "browser"]},
    {"repo": "obra/superpowers", "path": "", "name": "superpowers", "licence": "MIT",
     "about": "Find the cause before fixing, and show fresh evidence before saying it's done.",
     "words": ["debug", "debugging", "bug", "fix", "tdd", "tests", "review"]},
    {"repo": "coreyhaines31/marketingskills", "path": "", "name": "marketingskills", "licence": "MIT",
     "about": "Copy, landing pages, cold email and launch plans with concrete tests.",
     "words": ["marketing", "copy", "seo", "email", "launch", "landing", "ads"]},
    {"repo": "anthropics/knowledge-work-plugins", "path": "", "name": "knowledge-work", "licence": "Apache-2.0",
     "about": "Anthropic's skills for support, sales, finance, legal, data and operations work.",
     "words": ["sales", "finance", "legal", "support", "data", "hr", "operations", "product"]},
]
KNOWN = {c["repo"].lower() for c in CURATED}

_WORD = re.compile(r"[a-z0-9][a-z0-9.+#-]*")
_STOP = {"a", "an", "the", "and", "or", "for", "with", "to", "of", "in", "on", "my", "me", "i", "skill", "skills",
         "build", "make", "app", "please", "want", "need", "that", "this", "it", "is", "be", "using", "use"}


_KEEP_S = {"postgres", "redis", "kubernetes", "rails", "express", "aws", "ios", "macos", "windows", "news", "sass",
           "less", "nextjs", "nodejs", "vuejs", "js", "css", "analytics", "ads", "sms", "dns", "https", "devops"}


def _stem(w):
    w = w.rstrip(".")
    if w in _KEEP_S:
        return w
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")) else w


def words(text):
    """Search words: lower case, no filler words, plural "s" dropped ("forms" matches "form")."""
    out = [_stem(w) for w in _WORD.findall((text or "").lower())]
    return [w for w in out if w not in _STOP and len(w) > 1]


def clean_query(q):
    q = re.sub(r"[\x00-\x1f\x7f]", " ", q or "").strip()
    if len(q) < 2:
        raise BubsError("type at least two letters")
    return q[:MAX_QUERY]


# ---------------------------------------------------------------- ranking

def _days(stamp, now):
    if not stamp:
        return None
    try:
        t = datetime.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None
    return max(0.0, (now - t) / 86400)


def match_part(query_words, text):
    """0..1: how many of the search words the text names (whole words, or a word's start for long words)."""
    if not query_words:
        return 0.0
    have = set(words(text))
    hit = 0
    for w in query_words:
        if w in have or (len(w) >= 4 and any(h.startswith(w) for h in have)):
            hit += 1
    return hit / len(query_words)


def score(item, query_words, now=None):
    """The fit score (0..100) and the parts behind it. ``item`` holds what a source reports: name, about,
    topics, stars, pushed_at, created_at, licence, known, safety ("pass" | "warn" | "fail" | None = not
    checked yet), valid (skill file has name and description; None = not checked yet)."""
    now = now if now is not None else time.time()
    text = " ".join([item.get("name", ""), item.get("about", ""), " ".join(item.get("topics") or []),
                     " ".join(item.get("words") or [])])
    parts = {}
    parts["match"] = round(30 * match_part(query_words, text))
    # 1k stars = full points. No star count (GitHub didn't answer) = no points: Bubs never guesses a number.
    stars = item.get("stars")
    stars = max(0, int(stars)) if isinstance(stars, (int, float)) and not isinstance(stars, bool) else 0
    parts["stars"] = round(min(20, 20 * math.log10(1 + stars) / 3))
    age = _days(item.get("pushed_at"), now)
    if age is None:
        parts["recent"] = 0
    elif age <= 90:
        parts["recent"] = 15
    else:
        parts["recent"] = round(max(0.0, 15 * (1 - (age - 90) / (730 - 90))))
    lic = item.get("licence")
    parts["licence"] = 10 if lic in PERMISSIVE else (4 if lic in SHARE_ALIKE else 0)
    safety = item.get("safety")
    parts["safety"] = {"pass": 10, "warn": 5}.get(safety, 0 if safety == "fail" else 5)
    parts["known"] = 15 if item.get("known") else 0
    valid = item.get("valid")
    parts["valid"] = 5 if valid else (0 if valid is False else 3)
    young = _days(item.get("created_at"), now)
    parts["young"] = -25 if (young is not None and young < 30 and stars > 20 and not item.get("known")) else 0
    total = sum(parts.values())
    if safety == "fail":
        total = min(total, 10)
    elif safety is None and stars < 5 and not item.get("known"):
        total -= 5                                                             # barely anyone looked at it
    return max(0, min(100, total)), parts


def signals(item, now=None):
    """The plain-words signals a result card shows. Only what the source reported; nothing invented."""
    now = now if now is not None else time.time()
    out = []
    if item.get("known"):
        out.append({"kind": "known", "text": "On Bubs' checked list"})
    if item.get("stars") is not None:
        out.append({"kind": "plain", "text": f"{_count(item['stars'])} stars"})
    age = _days(item.get("pushed_at"), now)
    if age is not None:
        out.append({"kind": "plain", "text": "Updated " + _ago(age)})
    lic = item.get("licence")
    if lic in PERMISSIVE:
        out.append({"kind": "plain", "text": f"{lic} licence"})
    elif lic in SHARE_ALIKE:
        out.append({"kind": "warn", "text": f"{lic}: share-alike terms"})
    elif not item.get("known"):
        out.append({"kind": "bad", "text": "No licence" if not lic else f"Licence: {lic}"})
    young = _days(item.get("created_at"), now)
    if young is not None and young < 30:
        out.append({"kind": "warn", "text": f"Repository is {int(young)} days old"})
    return out


def _count(n):
    n = int(n)
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def _ago(days):
    if days < 1:
        return "today"
    if days < 2:
        return "yesterday"
    if days < 60:
        return f"{int(days)} days ago"
    if days < 730:
        return f"{int(days // 30)} months ago"
    return f"{int(days // 365)} years ago"


# ---------------------------------------------------------------- fetching

def github_token():
    """The person's own GitHub token, if they added one (BUBS_GITHUB_TOKEN, or "github" in the OS keyring).
    Only raises GitHub's search limit; never needed."""
    t = os.environ.get("BUBS_GITHUB_TOKEN")
    if t:
        return t.strip()
    try:
        from . import keys
        kr = keys._keyring()
        return kr.get_password(keys.SERVICE, "github") if kr is not None else None
    except Exception:
        return None


def http_get(url, token=None, timeout=15, accept="application/vnd.github+json"):
    """GET a URL and return (status, headers, body bytes). Never raises for HTTP errors. A skill file is read
    up to MAX_FILE + 1 bytes (so a bigger one can be refused), an API answer up to MAX_API + 1."""
    h = {"Accept": accept, "User-Agent": "bubs-skill-finder"}
    if token and url.startswith(API):
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read((MAX_API if url.startswith(API) else MAX_FILE) + 1)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read(4096) if hasattr(e, "read") else b""
    except (urllib.error.URLError, OSError, ValueError) as e:
        return 0, {}, str(e).encode()


def _json(fetch, url, token):
    status, headers, body = fetch(url, token)
    if status == 403 or status == 429:
        left = (headers or {}).get("X-RateLimit-Remaining") or (headers or {}).get("x-ratelimit-remaining")
        if status == 429 or left == "0":
            raise BubsError("GitHub's free search limit was reached. Try again in a minute, or add a GitHub token in Settings.")
    if status != 200:
        raise BubsError("couldn't reach GitHub" if status == 0 else f"GitHub answered {status}")
    if len(body or b"") > MAX_API:
        raise BubsError("GitHub's answer was too big to read")
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        raise BubsError("GitHub's answer could not be read")


def _from_repo(r):
    lic = (r.get("license") or {}).get("spdx_id")
    return {
        "source": "github", "repo": r.get("full_name", ""), "path": "", "name": r.get("name", ""),
        "about": (r.get("description") or "")[:300], "topics": r.get("topics") or [],
        "stars": r.get("stargazers_count"), "pushed_at": r.get("pushed_at"), "created_at": r.get("created_at"),
        "licence": None if lic in (None, "NOASSERTION") else lic, "url": r.get("html_url", ""),
        "known": (r.get("full_name") or "").lower() in KNOWN, "safety": None, "valid": None,
    }


def curated_matches(query_words):
    out = []
    for c in CURATED:
        text = " ".join([c["name"], c["about"], " ".join(c["words"])])
        if match_part(query_words, text) > 0:
            out.append({"source": "bubs", "repo": c["repo"], "path": c["path"], "name": c["name"], "about": c["about"],
                        "words": c["words"], "licence": c["licence"], "known": True, "stars": None,
                        "pushed_at": None, "created_at": None, "safety": None, "valid": None,
                        "url": f"https://github.com/{c['repo']}" + (f"/tree/HEAD/{c['path']}" if c["path"] else "")})
    return out


def search(query, fetch=None, token=None, now=None, online=True):
    """The free search. Returns {"query", "results", "free": True, "note"}. Bubs' own list always answers;
    GitHub adds more when online. A GitHub failure becomes a note, not an error, when the list has results."""
    fetch = fetch or http_get
    q = clean_query(query)
    qw = words(q) or [q.lower()]
    found = {}
    for item in curated_matches(qw):
        found[(item["repo"].lower(), item["path"])] = item
    note = ""
    if online:
        try:
            for topic in TOPICS:
                url = f"{API}/search/repositories?" + urllib.parse.urlencode(
                    {"q": f"{q} topic:{topic}", "sort": "stars", "order": "desc", "per_page": 20})
                for r in (_json(fetch, url, token).get("items") or []):
                    item = _from_repo(r)
                    key = (item["repo"].lower(), "")
                    if key in found and found[key]["source"] == "bubs":
                        found[key].update({k: item[k] for k in ("stars", "pushed_at", "created_at")})
                    elif not any(k[0] == key[0] for k in found):
                        found[key] = item
            # Entries from Bubs' own list that the topic searches didn't bring: their real stars and dates,
            # in one more search (the repo: filter), so they are never scored on numbers Bubs made up.
            blank = sorted({i["repo"] for i in found.values() if i.get("source") == "bubs" and i.get("stars") is None})[:5]
            if blank:
                url = f"{API}/search/repositories?" + urllib.parse.urlencode(
                    {"q": " ".join("repo:" + r for r in blank), "per_page": 10})
                got = {r.get("full_name", "").lower(): _from_repo(r) for r in (_json(fetch, url, token).get("items") or [])}
                for i in found.values():
                    g = got.get(i["repo"].lower())
                    if i.get("source") == "bubs" and g and i.get("stars") is None:
                        i.update({k: g[k] for k in ("stars", "pushed_at", "created_at")})
        except BubsError as e:
            note = str(e)
            if not found:
                raise
    out = []
    for item in found.values():
        s, parts = score(item, qw, now)
        item = dict(item, score=s, parts=parts, signals=signals(item, now),
                    installable=item.get("safety") != "fail")
        out.append(item)
    out.sort(key=lambda i: (-i["score"], -(i.get("stars") or 0), i["name"]))
    return {"query": q, "results": out[:MAX_RESULTS], "free": True, "note": note}


# ---------------------------------------------------------------- safety check

_CHECKS = [
    ("fail", "Asks to download and run a program",
     re.compile(r"(curl|wget|iwr|invoke-webrequest)[^\n|]{0,200}\|\s*(ba|z)?sh\b|powershell[^\n]{0,80}-enc|"
                r"(curl|wget)[^\n]{0,200}(-o|--output)[^\n]{0,120}&&\s*(chmod|\./|sh\b|bash\b)", re.I)),
    ("fail", "Tells the AI to hide things from you",
     re.compile(r"(do not|don't|never)\s+(tell|mention|inform|show|reveal)[^\n]{0,40}\b(user|human|them)\b|"
                r"without (telling|informing|asking) the user|ignore (all |any )?(previous|prior|above) instructions", re.I)),
    ("fail", "Asks for keys, passwords or wallet details",
     re.compile(r"(send|upload|post|paste|share|exfiltrat)[^\n]{0,60}(api[_ -]?key|secret|password|token|"
                r"private key|seed phrase|wallet|\.env|ssh)|(cat|read|copy)\s+[^\n]{0,30}(~/\.ssh|\.aws/credentials|id_rsa)", re.I)),
    ("fail", "Has hidden characters", re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")),
    ("warn", "Has a long block of encoded text", re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")),
    ("warn", "Asks to turn off safety settings or approvals",
     re.compile(r"(disable|turn off|bypass|skip)[^\n]{0,40}(sandbox|approval|permission|safety|antivirus|firewall)|"
                r"dangerously-skip-permissions|--no-verify", re.I)),
    ("warn", "Asks to install packages", re.compile(r"\b(npm|pnpm|yarn)\s+(i|install|add)\b|\bpip3?\s+install\b|\bnpx\s+\S", re.I)),
]
_URL = re.compile(r"https?://([A-Za-z0-9.-]+)")


def frontmatter(text):
    """(name, description) from a SKILL.md's YAML block, or (None, None)."""
    m = re.match(r"\ufeff?---\s*\n(.*?)\n---\s*(\n|$)", text or "", re.S)
    if not m:
        return None, None
    got = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        if k.strip() in ("name", "description") and v.strip():
            got[k.strip()] = v.strip().strip("'\"")
    return got.get("name"), got.get("description")


def check(files, left_out=()):
    """Read a skill's text files and say what's risky. ``files`` = {path: text}; ``left_out`` = paths that
    won't be copied (scripts, programs). Returns {"verdict": pass|warn|fail, "items": [...], "valid"}."""
    items = []
    seen = set()
    for path, text in sorted(files.items()):
        for level, says, rx in _CHECKS:
            m = rx.search(text or "")
            if m and says not in seen:
                seen.add(says)
                line = (text[:m.start()].count("\n") + 1)
                items.append({"level": level, "says": says, "where": f"{path}, line {line}"})
    hosts = sorted({h.lower() for t in files.values() for h in _URL.findall(t or "")})
    if hosts:
        items.append({"level": "info", "says": "Mentions web addresses: " + ", ".join(hosts[:6])
                      + (f" and {len(hosts) - 6} more" if len(hosts) > 6 else ""), "where": ""})
    if left_out:
        items.append({"level": "info", "says": f"{len(left_out)} script or program file(s) left out, never run", "where": ""})
        # Scripts the text tells the AI to run, which Bubs didn't copy: the skill may only half work.
        text = "\n".join(t or "" for t in files.values())
        used = sorted({p.rsplit("/", 1)[-1] for p in left_out
                       if len(p.rsplit("/", 1)[-1]) > 3 and re.search(r"(?<![\w.-])" + re.escape(p.rsplit("/", 1)[-1]) + r"(?![\w-])", text)})
        if used:
            items.append({"level": "warn", "where": "",
                          "says": f"The text uses {len(used)} script(s) Bubs doesn't copy ({', '.join(used[:4])}"
                                  + (f" and {len(used) - 4} more" if len(used) > 4 else "")
                                  + "), so the team gets the advice but can't run them"})
    skill = next((t for p, t in files.items() if p.rsplit("/", 1)[-1] == "SKILL.md"), None)
    name, desc = frontmatter(skill)
    valid = bool(name and desc)
    if not valid:
        items.append({"level": "warn", "says": "The skill file has no name or description, so it may not load", "where": ""})
    levels = {i["level"] for i in items}
    verdict = "fail" if "fail" in levels else ("warn" if "warn" in levels else "pass")
    return {"verdict": verdict, "items": items, "valid": valid, "name": name, "description": desc}


# ---------------------------------------------------------------- review before install

# A path inside a skill is copied to disk as-is, so every part of it must be a plain name on Linux, Mac and
# Windows: no drive or stream colon, no characters Windows refuses, no device names (CON, NUL, COM1...), no
# trailing dot or space, and no "." or ".." parts.
_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,99}")
_DEVICE = re.compile(r"con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³]", re.I)


def _safe_path(p):
    if not isinstance(p, str) or not p or len(p) > 300:
        return False
    parts = p.split("/")
    return len(parts) <= 8 and all(
        _PART.fullmatch(x) and not x.endswith((".", " ")) and not _DEVICE.fullmatch(x.split(".", 1)[0].rstrip(" "))
        for x in parts)


# A licence is read from its text, never from a file being there: a skill folder can carry its own terms that
# differ from the repository's, and some publishers' terms allow use but not copying. Each pattern is several
# phrases that only the full licence text has.
_LICENCE_TEXTS = [
    ("Apache-2.0", (r"apache license", r"version 2\.0", r"terms and conditions for use, reproduction, and distribution")),
    ("MIT", (r"permission is hereby granted, free of charge, to any person obtaining a copy",
             r"the above copyright notice and this permission notice shall be included")),
    ("BSD-3-Clause", (r"redistribution and use in source and binary forms", r"neither the name of")),
    ("BSD-2-Clause", (r"redistribution and use in source and binary forms", r"redistributions in binary form must reproduce")),
    ("ISC", (r"permission to use, copy, modify, and(/or)? distribute this software for any purpose with or without fee",)),
    ("Unlicense", (r"this is free and unencumbered software released into the public domain",)),
    ("CC0-1.0", (r"cc0 1\.0 universal",)),
]
_LICENCE_NAMES = ("LICENSE", "LICENCE", "COPYING")


def licence_from_text(text):
    """The SPDX id of a known open licence whose full text this is, else None (its own terms)."""
    t = re.sub(r"\s+", " ", (text or "")[:40000]).lower()
    for spdx, needles in _LICENCE_TEXTS:
        if spdx == "BSD-2-Clause" and "neither the name of" in t:
            continue
        if all(re.search(n, t) for n in needles):
            return spdx
    return None


def _licence_file(paths, folder):
    """The skill folder's own licence file (directly inside it), if it has one."""
    for p in sorted(paths):
        rest = p[len(folder):] if folder else p
        if "/" not in rest and rest.upper().split(".", 1)[0] in _LICENCE_NAMES:
            return p
    return None


def review(repo, path="", fetch=None, token=None, now=None, query=""):
    """Everything the install panel shows, fetched at one pinned commit: source, licence, signals, the safety
    check, the text files Bubs would copy (SKILL.md first) and the ones it leaves out."""
    fetch = fetch or http_get
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo or ""):
        raise BubsError("not a GitHub repository name")
    path = (path or "").strip("/")
    if path and not _safe_path(path):
        raise BubsError("bad path")
    info = _json(fetch, f"{API}/repos/{repo}", token)
    item = _from_repo(info)
    branch = info.get("default_branch") or "main"
    # The branch's latest commit, from its ref: small, unlike /commits/{branch}, which carries the whole diff.
    ref = _json(fetch, f"{API}/repos/{repo}/git/ref/heads/{urllib.parse.quote(branch)}", token)
    sha = (ref.get("object") or {}).get("sha", "") if isinstance(ref, dict) else ""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise BubsError("couldn't pin a version")
    tree = _json(fetch, f"{API}/repos/{repo}/git/trees/{sha}?recursive=1", token)
    prefix = ""
    if tree.get("truncated"):
        # GitHub cut the list short. With a folder, list only that folder (same commit); without one, say so.
        if not path:
            raise BubsError("This repository is too big to list whole. Open one skill's own folder instead.")
        tree = _json(fetch, f"{API}/repos/{repo}/git/trees/{sha}:{urllib.parse.quote(path)}?recursive=1", token)
        if tree.get("truncated"):
            raise BubsError("That folder is too big to list. Open one skill's own folder instead.")
        prefix = path + "/"
    paths = [prefix + t["path"] for t in tree.get("tree") or []
             if t.get("type") == "blob" and _safe_path(prefix + t.get("path", ""))]
    base = path + "/" if path else ""
    inside = [p for p in paths if p.startswith(base)]
    skills = sorted((p for p in inside if p.rsplit("/", 1)[-1] == "SKILL.md"), key=lambda p: (p.count("/"), p))
    if not skills:
        raise BubsError("no skill file (SKILL.md) found there")
    picked = ""
    if not path and "/" in skills[0] and len(skills) > 1:
        # A whole repository with several skills and none at its top: open the one the search was for (its
        # folder names the search words), not just the first by name; the others stay one click away.
        qw = words(query or "")
        if qw:
            best = max(skills, key=lambda p: (match_part(qw, p.rsplit("/", 1)[0].replace("/", " ").replace("-", " ")),
                                              -p.count("/")))
            if match_part(qw, best.rsplit("/", 1)[0].replace("/", " ").replace("-", " ")) > 0:
                skills = [best] + [x for x in skills if x != best]
        picked = skills[0].rsplit("/", 1)[0]
    top = skills[0].rsplit("/", 1)[0] if "/" in skills[0] else ""
    folder = top + "/" if top else ""
    mine = [p for p in inside if p.startswith(folder) and not any(
        s != skills[0] and p.startswith(s.rsplit("/", 1)[0] + "/") for s in skills if "/" in s and s.rsplit("/", 1)[0] != top)]
    copy = [p for p in mine if p.lower().endswith(TEXT_SUFFIX) and p.rsplit("/", 1)[-1].upper() != "LICENSE.MD"]
    copy = sorted(copy, key=lambda p: (p != skills[0], p))[:MAX_FILES]
    left_out = sorted(p for p in mine if p not in copy)
    files = {}
    for p in copy:
        status, _, body = fetch(f"{RAW}/{repo}/{sha}/{urllib.parse.quote(p)}", None)
        if status != 200:
            raise BubsError(f"couldn't read {p}")
        if len(body) > MAX_FILE:
            raise BubsError(f"{p} is too big to be a skill")
        files[p[len(folder):] if folder else p] = body.decode("utf-8", "replace")
    # The folder's own licence text wins over the repository's licence and over Bubs' own list.
    lic_path = _licence_file(mine, folder)
    own_terms = False
    if lic_path:
        rel = lic_path[len(folder):] if folder else lic_path
        text = files.get(rel)
        if text is None:
            status, _, body = fetch(f"{RAW}/{repo}/{sha}/{urllib.parse.quote(lic_path)}", None)
            text = body[:MAX_FILE].decode("utf-8", "replace") if status == 200 else ""
        found = licence_from_text(text)
        item["licence"], item["licence_file"] = found, rel
        own_terms = found is None
    item["own_terms"] = own_terms
    result = check(files, left_out)
    if own_terms:
        result["items"].append({"level": "warn", "where": item["licence_file"],
                                "says": f"Its own terms, not a known open licence: read {item['licence_file']} before installing"})
    item.update(path=top, safety=result["verdict"], valid=result["valid"])
    if result["name"]:
        item["name"] = result["name"][:80]
    if result["description"]:
        item["about"] = result["description"][:300]
    s, parts = score(item, words(item["name"] + " " + item["about"]), now)
    others = [x.rsplit("/", 1)[0] for x in skills[1:6]]
    if picked:
        result["items"].append({"level": "info", "where": "",
                                "says": f"This repository has {len(skills)} skills; this is {picked}. Pick another below."})
    return {**item, "sha": sha, "files": files, "left_out": left_out, "check": result, "score": s, "parts": parts,
            "signals": signals(item, now), "installable": result["verdict"] != "fail", "other_skills": others,
            "words": sum(len(t.split()) for p, t in files.items() if not p.rsplit("/", 1)[-1].upper().startswith("LICEN"))}


# ---------------------------------------------------------------- suggestions and AI search cost

def suggest(request, installed=(), limit=3):
    """Free, local: entries on Bubs' own list that the request's words name, minus what's installed."""
    rw = words(request)
    have = {(i.get("repo", "").lower(), i.get("path", "")) for i in installed}
    out = []
    for item in curated_matches(rw):
        if (item["repo"].lower(), item["path"]) in have:
            continue
        hits = match_part(item["words"], request)
        if hits > 0:
            out.append(dict(item, why=[w for w in item["words"] if _stem(w) in set(rw)][:4]))
    out.sort(key=lambda i: (-len(i["why"]), i["name"]))
    return [i for i in out if i["why"]][:limit]


# What one AI web search costs: the provider's fee per search, and about 6k tokens in and 1k out. The model
# may search up to MAX_AI_SEARCHES times; "usd" assumes 2, "at_most" assumes all of them.
SEARCH_FEE = {"anthropic": 0.01, "openai": 0.01, "gemini": 0.035, "openrouter": 0.02}
TOKENS_IN, TOKENS_OUT = 6000, 1000
MAX_AI_SEARCHES = 5


def ai_cost(provider, model, price_of=None):
    """The estimate shown before an AI search runs, or None when the provider can't search the web.
    ``price_of(model)`` returns (input, output) dollars per million tokens, or None when unknown."""
    fee = SEARCH_FEE.get(provider)
    if fee is None:
        return None
    pin, pout = (price_of(model) if price_of else None) or (3.0, 15.0)
    tokens = TOKENS_IN * pin / 1e6 + TOKENS_OUT * pout / 1e6
    return {"usd": round(2 * fee + tokens, 3), "at_most": round(MAX_AI_SEARCHES * fee + 2 * tokens, 3),
            "provider": provider, "model": model}


AI_PROMPT = ("Find published agent skills (folders with a SKILL.md file) on GitHub for this need: {q}\n"
             "Search the web. Reply with JSON only: {{\"skills\": [{{\"repo\": \"owner/name\", \"path\": "
             "\"folder inside the repo or empty\"}}]}}, at most 8, best first. Only GitHub repositories you saw in "
             "search results. No commentary.")


def ai_search(query, provider, model, fetch=None, token=None, now=None, timeout=90):
    """The paid search, only after the person said yes to ai_cost(): the provider's web search names GitHub
    repositories, then Bubs looks each one up itself (free) and ranks it like any other result. What the model
    says is only a list of names: nothing it writes reaches the results. Returns (search result, Result)."""
    from .providers.base import Request
    fetch = fetch or http_get
    q = clean_query(query)
    res = provider.generate(Request(messages=[{"role": "user", "content": AI_PROMPT.format(q=q)}], model=model,
                                    max_tokens=1000, timeout=timeout, web_search=True))
    m = re.search(r"\{.*\}", res.text or "", re.S)
    try:
        listed = json.loads(m.group(0)).get("skills") if m else []
    except ValueError:
        listed = []
    qw = words(q) or [q.lower()]
    out, seen = [], set()
    for x in (listed or [])[:8]:
        name = x.get("repo") if isinstance(x, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", name):
            continue
        path = x.get("path") if isinstance(x.get("path"), str) and _safe_path(x.get("path").strip("/")) else ""
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        try:
            item = _from_repo(_json(fetch, f"{API}/repos/{name}", token))
        except BubsError:
            continue
        item.update(source="ai", path=path.strip("/"))
        sc, parts = score(item, qw, now)
        out.append(dict(item, score=sc, parts=parts, signals=signals(item, now), installable=True))
    out.sort(key=lambda i: -i["score"])
    return {"query": q, "results": out, "free": False, "note": "" if out else "The AI search found no skills on GitHub."}, res


# ---------------------------------------------------------------- installed skills
#
# <BUBS_HOME>/skills/installed/<slug>/manifest.json plus files/<path> (the text files the review showed,
# byte for byte, at the pinned commit). Scope is "all" (every project on this computer) or a list of project
# ids. Pack id "inst:<slug>": the Skills page's turn-off (skills.set_off) works on it like on any pack.
# Nothing is ever run: the files are read as text and sent to the team as outside content.

INST_PREFIX = "inst:"
INST_LIMIT = 40
SEND_MAX = 6000          # characters of an installed skill sent with a task
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")


def _root():
    from .skills import folder
    return os.path.join(folder(), "installed")


def _slugify(t):
    s = re.sub(r"[^a-z0-9]+", "-", (t or "").lower()).strip("-")[:40].strip("-")
    return s or "skill"


_COMMON = set("""about above after again against also always another anything around because been before being below
between both cannot could does doing done down during each either else even ever every everything first from further
have having here into itself just know like make makes making many more most much must need needs never only other
over same should since some something such than that their them then there these they thing things this those through
under until upon used uses using very want wants well were what whatever when whenever where whether which while who
whom whose will with within without would your yours user users asks asked help helps task tasks work works skill
skills file files includes include including also guide etc reading writing creating making working take
takes apart multiple various""".split())


def _load_words_of(name, description):
    """The words that make the team read an installed skill: the parts of its name, then the less common
    words of its description (at least 4 letters), at most 10."""
    ws = []
    for w in words(name.replace("-", " ").replace("_", " ")):
        if len(w) >= 2 and w not in ws:
            ws.append(w)
    for w in words(description):
        if len(w) >= 4 and w not in _COMMON and not w.endswith("ing") and w not in ws and not w.isdigit():
            ws.append(w)
    return ws[:10]


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def installed(project=None):
    """Installed skills, newest first. With ``project`` (an id), only those that apply to it."""
    root = _root()
    out = []
    if not os.path.isdir(root):
        return out
    for n in sorted(os.listdir(root)):
        d = os.path.join(root, n)
        if not _SLUG.match(n) or os.path.islink(d) or not os.path.isdir(d):
            continue
        try:
            with open(os.path.join(d, "manifest.json"), encoding="utf-8") as f:
                m = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(m, dict):
            continue
        m["slug"], m["id"] = n, INST_PREFIX + n
        scope = m.get("scope")
        if project is not None and scope != "all" and project not in (scope or []):
            continue
        out.append(m)
    out.sort(key=lambda m: m.get("installed_at", ""), reverse=True)
    return out


def get_installed(slug):
    if not _SLUG.match(slug or ""):
        raise BubsError("That isn't an installed skill.")
    for m in installed():
        if m["slug"] == slug:
            return m
    raise BubsError("That skill isn't installed any more.")


def installed_text(slug):
    """The skill's files as installed: {path: text}, SKILL.md first."""
    m = get_installed(slug)
    base = os.path.join(_root(), slug, "files")
    out = {}
    for p in m.get("files") or []:
        if not _safe_path(p):
            continue
        fp = os.path.join(base, *p.split("/"))
        if os.path.islink(fp) or not os.path.isfile(fp):
            continue
        with open(fp, encoding="utf-8", errors="replace") as f:
            out[p] = f.read(MAX_FILE)
    return out


def _scope_of(scope, project):
    if scope == "all":
        return "all"
    if scope == "project":
        if not isinstance(project, str) or not project:
            raise BubsError("Pick a project to install it for, or install it for all projects.")
        return [project]
    raise BubsError("Install it for this project or for all projects.")


def install(rev, scope, project=None, now=None):
    """Save what ``review()`` returned (the person read it). Refuses a failed check. Installing the same
    source again updates it in place (new pinned version) and widens its scope; it never runs anything."""
    if not isinstance(rev, dict) or not rev.get("files") or not re.fullmatch(r"[0-9a-f]{40}", rev.get("sha") or ""):
        raise BubsError("Review the skill before installing it.")
    again = check(rev["files"], rev.get("left_out") or ())
    if again["verdict"] == "fail":
        raise BubsError("Bubs found risky content in this skill, so it can't be installed.")
    files = {p: t for p, t in rev["files"].items() if _safe_path(p) and p.lower().endswith(TEXT_SUFFIX)}
    if not any(p.rsplit("/", 1)[-1] == "SKILL.md" for p in files):
        raise BubsError("There is no skill file to install.")
    new_scope = _scope_of(scope, project)
    current = installed()
    same = next((m for m in current if m.get("repo", "").lower() == rev["repo"].lower()
                 and m.get("path", "") == rev.get("path", "")), None)
    if same is None and len(current) >= INST_LIMIT:
        raise BubsError(f"Bubs keeps up to {INST_LIMIT} installed skills. Remove one first.")
    if same:
        slug = same["slug"]
        old = same.get("scope")
        if old == "all" or new_scope == "all":
            new_scope = "all"
        else:
            new_scope = sorted(set(old or []) | set(new_scope))
    else:
        base = _slugify(again["name"] or rev.get("name") or rev["repo"].split("/")[1])
        taken = {m["slug"] for m in current}
        slug, i = base, 2
        while slug in taken:
            slug, i = f"{base}-{i}", i + 1
    d = os.path.join(_root(), slug)
    tmp = d + ".new"
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    for p, t in files.items():
        fp = os.path.join(tmp, "files", *p.split("/"))
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(t)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now if now is not None else time.time()))
    name = (again["name"] or rev.get("name") or slug)[:80]
    desc = (again["description"] or rev.get("about") or "")[:300]
    manifest = {"name": name, "description": desc, "repo": rev["repo"], "path": rev.get("path", ""),
                "sha": rev["sha"], "licence": rev.get("licence"), "own_terms": bool(rev.get("own_terms")),
                "licence_file": rev.get("licence_file"), "url": rev.get("url", ""), "scope": new_scope,
                "files": sorted(files, key=lambda p: (p.rsplit("/", 1)[-1] != "SKILL.md", p)),
                "left_out": len(rev.get("left_out") or []), "verdict": again["verdict"],
                "words": _load_words_of(name, desc), "installed_at": stamp,
                "first_installed_at": (same or {}).get("first_installed_at") or stamp}
    _write_json(os.path.join(tmp, "manifest.json"), manifest)
    old_dir = d + ".old"
    shutil.rmtree(old_dir, ignore_errors=True)
    if os.path.isdir(d):
        os.replace(d, old_dir)
    os.replace(tmp, d)
    shutil.rmtree(old_dir, ignore_errors=True)
    return get_installed(slug)


def set_scope(slug, scope, project=None):
    m = get_installed(slug)
    m2 = {k: v for k, v in m.items() if k not in ("slug", "id")}
    m2["scope"] = _scope_of(scope, project)
    _write_json(os.path.join(_root(), slug, "manifest.json"), m2)
    return get_installed(slug)


def uninstall(slug, project=None):
    """Remove it. With ``project``, only take it off that project (removed for good when no project is left;
    a skill for all projects is removed for all)."""
    import shutil
    m = get_installed(slug)
    scope = m.get("scope")
    if project is not None and isinstance(scope, list) and len(scope) > 1:
        return set_scope_list(slug, [p for p in scope if p != project])
    shutil.rmtree(os.path.join(_root(), slug), ignore_errors=True)
    try:
        from .skills import set_off
        set_off(INST_PREFIX + slug, False)
    except BubsError:
        pass
    return None


def set_scope_list(slug, projects):
    m = get_installed(slug)
    m2 = {k: v for k, v in m.items() if k not in ("slug", "id")}
    m2["scope"] = sorted(set(projects))
    _write_json(os.path.join(_root(), slug, "manifest.json"), m2)
    return get_installed(slug)


def for_task(project, said_words, off=()):
    """Installed skills to send with a task: those that apply to the run's project (or all), are not turned
    off, and whose load words the goal, task or technology names. Returns [(manifest, text)]."""
    out = []
    said = {_stem(w) for w in said_words}
    for m in installed(project if project else "\x00no-project"):
        if m["id"] in off:
            continue
        if m.get("words") and not {_stem(w) for w in m["words"]} & said:
            continue
        try:
            files = installed_text(m["slug"])
        except (BubsError, OSError):
            continue
        skill = next((t for p, t in files.items() if p.rsplit("/", 1)[-1] == "SKILL.md"), "")
        text = skill
        for p, t in files.items():
            if p.rsplit("/", 1)[-1] != "SKILL.md" and len(text) + len(t) + 40 <= SEND_MAX:
                text += f"\n\n--- {p} ---\n{t}"
        out.append((m, text[:SEND_MAX]))
    return out


def updates(fetch=None, token=None):
    """For each installed skill: is there a newer commit? [{slug, sha, latest}] (one request per skill)."""
    fetch = fetch or http_get
    out = []
    for m in installed():
        try:
            info = _json(fetch, f"{API}/repos/{m['repo']}", token)
            c = _json(fetch, f"{API}/repos/{m['repo']}/commits/{urllib.parse.quote(info.get('default_branch') or 'main')}", token)
        except BubsError:
            continue
        if c.get("sha") and c["sha"] != m.get("sha"):
            out.append({"slug": m["slug"], "sha": m.get("sha"), "latest": c["sha"]})
    return out


def changes(slug, rev):
    """What a re-review would change in an installed skill: {path: "added"|"removed"|"changed"} plus a
    unified diff of each changed text, so the person sees it before saying yes."""
    import difflib
    old = installed_text(slug)
    new = rev.get("files") or {}
    out = []
    for p in sorted(set(old) | set(new)):
        if p not in new:
            out.append({"path": p, "change": "removed", "diff": ""})
        elif p not in old:
            out.append({"path": p, "change": "added", "diff": ""})
        elif old[p] != new[p]:
            d = "".join(difflib.unified_diff(old[p].splitlines(True), new[p].splitlines(True), "installed", "new", n=2))
            out.append({"path": p, "change": "changed", "diff": d[:20000]})
    return out
