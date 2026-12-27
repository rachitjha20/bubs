"""Documents attached to a run: notes, data, a brief, a spec. Each task gets the passages that matter to it.

Text files (Markdown, plain text, CSV, JSON, HTML, code), plus PDF, Word, Excel and PowerPoint files, whose
text bubs_core.extract reads (standard library only). A document is split into passages, and each task
gets the passages that best match its own task and the goal (context.rank: word overlap, no embeddings),
as untrusted data, at the lowest priority in its context budget, so they are cut first when space is short.

The documents are kept with the run's plan (secrets redacted), so a retry sees the same documents. They are
not added to memory.
"""
import os
import re

from . import BubsError, context, extract, security

MAX_DOCS = 10
MAX_CHARS = 1_000_000          # per document
MAX_TOTAL = 3_000_000
PASSAGES = 8                   # passages per task, before the budget trims them
TEXT_EXT = {".md", ".markdown", ".txt", ".text", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".toml",
            ".html", ".htm", ".xml", ".rst", ".log", ".ini", ".cfg", ".py", ".js", ".ts", ".sql", ".sh", ""}


def load_files(paths):
    """Read files the user named. Refuses folders, binaries, unknown extensions and anything over the limits."""
    docs = []
    for p in paths or []:
        name = os.path.basename(p)
        if os.path.isdir(p):
            raise BubsError(f"{p} is a folder; attach files")
        if extract.supported(name):
            try:
                with open(p, "rb") as f:
                    raw = f.read(extract.MAX_FILE + 1)
            except OSError as e:
                raise BubsError(f"can't read {p}: {e.strerror or e}") from None
            docs.append({"name": name, "text": extract.text_of(name, raw)})
            continue
        if os.path.splitext(name)[1].lower() not in TEXT_EXT:
            raise BubsError(f"{name}: Bubs can attach text files (Markdown, text, CSV, JSON, HTML, code) and PDF, "
                            "Word (.docx), Excel (.xlsx) and PowerPoint (.pptx) files. Save other files as one of "
                            "those first (older .doc, .xls and .ppt files too)")
        try:
            with open(p, "rb") as f:
                raw = f.read(MAX_CHARS * 4 + 1)
        except OSError as e:
            raise BubsError(f"can't read {p}: {e.strerror or e}") from None
        if b"\x00" in raw[:8192]:
            raise BubsError(f"{name} looks like a binary file; attach text")
        docs.append({"name": name, "text": raw.decode("utf-8", errors="replace")})
    return check(docs)


def check(docs):
    """Validate documents from any caller (the CLI or the web API). Returns a clean list."""
    if docs in (None, []):
        return []
    if not isinstance(docs, list):
        raise BubsError("documents must be a list of {name, text}")
    if len(docs) > MAX_DOCS:
        raise BubsError(f"at most {MAX_DOCS} documents per run")
    out, total = [], 0
    for d in docs:
        if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not isinstance(d.get("text"), str):
            raise BubsError("each document needs a name and its text")
        name = os.path.basename(d["name"].strip())[:120] or "document"
        if len(d["text"]) > MAX_CHARS:
            raise BubsError(f"{name} is over {MAX_CHARS:,} characters; attach a shorter extract")
        if not d["text"].strip():
            raise BubsError(f"{name} is empty")
        total += len(d["text"])
        out.append({"name": name, "text": d["text"]})
    if total > MAX_TOTAL:
        raise BubsError(f"the documents are over {MAX_TOTAL:,} characters together")
    return out


def summary(docs):
    """One line per document for the Captain's plan request: names and sizes, not content."""
    return "\n".join(f"- {d['name']} (~{context.estimate_tokens(d['text']):,} tokens)" for d in docs or [])


_STOP = set("the and for with from this that are was were has have had our your their its into than then also "
            "about what which who why when where how can could would should will does did not but all any some "
            "each every more most very just only make write create help need want give check plan".split())


def _words(text):
    return {w for w in re.findall(r"\w+", (text or "").lower()) if len(w) > 2 and w not in _STOP}


def passages(docs, query, limit=PASSAGES):
    """The passages that best match query, each labelled with its document, in document order. A passage
    counts only if it shares a content word with the query and scores at least a third of the best one;
    if nothing matches, the start of each document is sent instead, so the role still sees what it is."""
    chunks, names = [], []
    for d in docs or []:
        for part in re.split(r"\n(?=#{1,6} )", d["text"]):       # a heading starts a new passage
            for c in context.chunk(part, size_tokens=120):
                chunks.append(c)
                names.append(d["name"])
    if not chunks:
        return ""
    q = _words(query)
    ranked = [(sc, i) for sc, i, c in context.rank(" ".join(sorted(q)), chunks) if q & _words(c)]
    if ranked:
        top = ranked[0][0]
        picked = sorted(i for sc, i in ranked[:limit] if sc >= top / 3)
    else:
        firsts = {}
        for i, n in enumerate(names):
            firsts.setdefault(n, i)
        picked = sorted(firsts.values())[:limit]
    return "\n\n".join(f"[{names[i]}]\n{chunks[i]}" for i in picked)


def whole(docs):
    """Every document in full, each labelled with its name."""
    return "\n\n".join(f"[{d['name']}]\n{d['text']}" for d in docs or [] if d.get("text", "").strip())


def section(docs, query, whole_tokens=0):
    """The documents for one task: all of them in full when together they fit in whole_tokens (a share of
    the task's context budget), or else the passages that best match the task."""
    full = whole(docs)
    if full and whole_tokens and context.estimate_tokens(full) <= whole_tokens:
        return context.Section("Attached documents (in full)", security.untrusted("DOCUMENTS", full), "documents")
    body = passages(docs, query)
    if not body:
        return None
    return context.Section("Attached documents (best-matching passages)",
                           security.untrusted("DOCUMENTS", body), "documents")
