"""Which of the skill's workflows fits a goal best, so Bubs can suggest it and ask before using it.

Offline and free: word matching against each workflow's title, its "Entry conditions" and the "When"
column of the skill's workflow table (which quotes the phrases people use, such as "is this a good
idea"). A quoted phrase found in the goal counts most. Bubs only suggests: the user decides whether to
use the workflow or let the Captain plan freely.
"""
import os
import re

MIN_SCORE = 1.0          # weaker matches are not suggested

_STOP = set("a an and the for with from this that are was were has have had our your their its into than "
            "then also about what which who why when where how can could would should will does did not but "
            "all any some each every more most very just only make write create help need want give use using "
            "used someone says say asks ask even they them it is be to of in on or as at by if my me i you we "
            "us do get new one always before".split())


def _stem(w):
    for end in ("ing", "ers", "ies", "ed", "es", "er", "s"):
        if len(w) > len(end) + 3 and w.endswith(end):
            return w[: -len(end)] + ("y" if end == "ies" else "")
    return w


def words(text):
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in _STOP and len(w) > 2}


def when_table(catalog):
    """workflow id -> the 'When' text from the skill's section 5 table."""
    try:
        with open(os.path.join(catalog.root, "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return {}
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^\| `workflows/([a-z0-9-]+)\.md` \| (.+?) \|$", text, re.M)}


def rank(goal, items):
    """items: [{id, title, text}] where text describes when it fits. Returns them scored, best first."""
    g_words, g_low = words(goal), " " + re.sub(r"\s+", " ", (goal or "").lower()) + " "
    out = []
    for it in items:
        phrases = [p.lower() for p in re.findall(r'"([^"]{3,60})"', it["text"])]
        hits = [p for p in phrases if p in g_low]
        near = max([len(words(p) & g_words) / len(words(p)) for p in phrases if p not in hits and len(words(p)) >= 2]
                   + [0])          # most of a quoted phrase's words ("build me a website for my business")
        shared = g_words & words(it["text"] + " " + it["title"])
        score = 3 * len(hits) + (1.5 * near if near >= 0.6 else 0) + len(shared) / max(1.0, len(g_words) ** 0.5)
        if score > 0:
            why = f'your request says "{hits[0]}"' if hits else "it covers " + ", ".join(sorted(shared)[:4])
            out.append({**it, "score": round(score, 2), "why": why})
    out.sort(key=lambda r: (-r["score"], r["id"]))
    return out


def workflows(catalog, goal, limit=3):
    """The workflows worth suggesting for goal, best first (may be empty)."""
    when = when_table(catalog)
    items = []
    for wid in catalog.workflows():
        wf = catalog.workflow(wid)
        items.append({"id": wid, "title": wf["title"], "roles": wf["roles"],
                      "text": f"{when.get(wid, '')} {wf.get('entry', '')} {wf.get('use_when', '')}"})
    picks = [r for r in rank(goal, items) if r["score"] >= MIN_SCORE][:limit]
    return [{k: r[k] for k in ("id", "title", "roles", "score", "why")} for r in picks]
