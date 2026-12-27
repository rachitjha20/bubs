"""Context optimisation: dedup, ranking, compression, a priority-ordered token budget and a cache-aware split.

Token counts here are ESTIMATES. ASCII text counts about 4 characters per token (the V1 rule); every
other character (Devanagari, Tamil, Chinese, emoji, accented letters...) counts as a whole token, because
common tokenizers split those scripts far finer than English and 4 characters per token would undercount
Hindi several times over. That errs on the high side, so budgets are cut early rather than overrun. Real
counts only come from a provider's usage fields and are recorded by ``usage.Ledger`` as 'actual'.
"""
import hashlib
import math
import re
import threading
from dataclasses import dataclass, field

CHARS_PER_TOKEN = 4

# Lower number = more important. Required sections are never dropped; they may only be compressed if
# compressible. The security policy is required and never compressed.
PRIORITY = {
    "security": 0,
    "task": 1,
    "role": 2,
    "captain": 3,
    "profile": 3.5,
    "memory": 4,
    "dependencies": 5,
    "expertise": 5.5,
    "workflow": 6,
    "history": 7,
    "documents": 8,
}


def estimate_tokens(text):
    text = text or ""
    ascii_chars = sum(1 for c in text if c < "\x80")
    return math.ceil(ascii_chars / CHARS_PER_TOKEN) + (len(text) - ascii_chars)


def _chars_for(text, tokens):
    """How many characters of this text fit in about ``tokens`` estimated tokens."""
    est = estimate_tokens(text)
    if not est:
        return tokens * CHARS_PER_TOKEN
    return int(tokens * len(text) / est)


@dataclass
class Section:
    name: str
    text: str
    kind: str = "documents"         # a PRIORITY key
    stable: bool = False            # same across calls -> belongs in the cacheable prefix
    required: bool = False
    compressible: bool = True
    meta: dict = field(default_factory=dict)

    @property
    def priority(self):
        return PRIORITY.get(self.kind, 9)

    @property
    def tokens(self):
        return estimate_tokens(self.text)


# ---------------------------------------------------------------- dedup
def _para_key(p):
    return re.sub(r"\W+", " ", p.lower()).strip()


def dedup(sections):
    """Drop paragraphs already present in a higher-priority section. Returns (sections, removed_count)."""
    seen, removed, out = set(), 0, []
    for s in sorted(sections, key=lambda s: s.priority):
        kept = []
        for p in re.split(r"\n\s*\n", s.text):
            k = _para_key(p)
            if len(k) > 30 and k in seen and not s.required:
                removed += 1
                continue
            if len(k) > 30:
                seen.add(k)
            kept.append(p)
        out.append(Section(s.name, "\n\n".join(kept), s.kind, s.stable, s.required, s.compressible, dict(s.meta)))
    order = {s.name: i for i, s in enumerate(sections)}
    return sorted(out, key=lambda s: order[s.name]), removed


# ---------------------------------------------------------------- compression and summaries
_FENCE = re.compile(r"^[ \t]*(```|~~~)")


def squeeze(text):
    """Whitespace compression that keeps meaning: trailing spaces go and runs of blank lines shrink to one,
    and outside fenced code blocks runs of spaces inside a line become one. A line's leading indentation is
    always kept (Python, YAML, nested lists), and a fenced code block keeps its inner spacing."""
    out, fence = [], None
    for line in (text or "").split("\n"):
        m = _FENCE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
                out.append(line.rstrip())
                continue
            lead = re.match(r"[ \t]*", line).group(0)
            out.append(lead + re.sub(r"[ \t]+", " ", line[len(lead):]).rstrip())
        else:
            if m and m.group(1) == fence:
                fence = None
            out.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip("\n").rstrip()


def summarise(text, max_tokens):
    """Extractive, hierarchical summary: headings, then the first sentence of each paragraph, then more
    sentences while they fit. Marked so the model knows it is a summary."""
    text = squeeze(text)
    if estimate_tokens(text) <= max_tokens:
        return text
    paras = [p for p in text.split("\n\n") if p.strip()]
    firsts, rests = [], []
    for p in paras:
        if p.lstrip().startswith("#"):
            firsts.append(p.splitlines()[0])
            continue
        sents = re.split(r"(?<=[.!?])\s+", p)
        firsts.append(sents[0])
        rests.append(sents[1:])
    out = []
    budget = _chars_for(text, max_tokens) - 40
    for f in firsts:
        if sum(len(x) + 1 for x in out) + len(f) > budget:
            break
        out.append(f)
    summary = "\n".join(out)
    return f"[summary of {estimate_tokens(text)} est. tokens]\n{summary}"


def truncate(text, max_tokens):
    """Keep head and tail (where conclusions usually are)."""
    limit = max(0, _chars_for(text, max_tokens) - 30)
    if len(text) <= limit:
        return text
    head = int(limit * 0.7)
    return text[:head] + "\n…[cut]…\n" + text[len(text) - (limit - head):]


# ---------------------------------------------------------------- retrieval for documents
def chunk(text, size_tokens=200):
    paras, out, buf = re.split(r"\n\s*\n", text or ""), [], ""
    for p in paras:
        if buf and estimate_tokens(buf + p) > size_tokens:
            out.append(buf.strip())
            buf = ""
        buf += p + "\n\n"
    if buf.strip():
        out.append(buf.strip())
    return out


def rank(query, chunks, meta=None):
    """Keyword-overlap + metadata ranking (no embeddings needed). meta[i] may hold 'recency' 0..1, 'boost'."""
    q = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2}
    scored = []
    for i, c in enumerate(chunks):
        words = re.findall(r"\w+", c.lower())
        if not words:
            continue
        hits = sum(1 for w in words if w in q)
        cover = len(q & set(words)) / (len(q) or 1)
        m = (meta or {}).get(i, {})
        score = cover * 2 + hits / len(words) + 0.5 * m.get("recency", 0) + m.get("boost", 0)
        scored.append((round(score, 4), i, c))
    return sorted(scored, key=lambda x: (-x[0], x[1]))


# ---------------------------------------------------------------- budget
def fit(sections, budget_tokens):
    """Fit sections into a budget. Order of sacrifice: lowest priority first; compress before dropping.

    Returns (kept_sections, report). The report lists every action so the UI can show it.
    """
    sections, removed = dedup(sections)
    report = {"budget": budget_tokens, "dedup_paragraphs": removed, "actions": [], "estimate": True}
    secs = [Section(s.name, squeeze(s.text) if s.compressible else s.text, s.kind, s.stable, s.required,
                    s.compressible, dict(s.meta)) for s in sections]

    def total():
        return sum(s.tokens for s in secs)

    report["before"] = sum(estimate_tokens(s.text) for s in sections)
    for s in sorted(secs, key=lambda s: -s.priority):
        if total() <= budget_tokens:
            break
        if s.required and not s.compressible:
            continue
        over = total() - budget_tokens
        if not s.required and s.tokens - over < 40:
            report["actions"].append(f"dropped {s.name} ({s.tokens} est. tokens)")
            s.text = ""
            continue
        if s.compressible:
            target = max(40, s.tokens - over)
            new = summarise(s.text, target)
            if estimate_tokens(new) > target:
                new = truncate(new, target)
            if estimate_tokens(new) < s.tokens:
                report["actions"].append(f"compressed {s.name}: {s.tokens} -> {estimate_tokens(new)} est. tokens")
                s.text = new
        if total() > budget_tokens and not s.required:
            report["actions"].append(f"dropped {s.name} ({s.tokens} est. tokens)")
            s.text = ""
    kept = [s for s in secs if s.text.strip()]
    report["after"] = sum(s.tokens for s in kept)
    report["fits"] = report["after"] <= budget_tokens
    if not report["fits"]:
        report["actions"].append("required sections alone exceed the budget")
    return kept, report


# ---------------------------------------------------------------- cache-aware split and reuse
def split_for_cache(sections):
    """Stable sections first (cacheable prefix), volatile after. Returns (prefix, suffix, prefix_hash)."""
    stable = [s for s in sections if s.stable]
    volatile = [s for s in sections if not s.stable]
    prefix = "\n\n".join(_render(s) for s in sorted(stable, key=lambda s: s.priority))
    suffix = "\n\n".join(_render(s) for s in sorted(volatile, key=lambda s: s.priority))
    return prefix, suffix, hashlib.sha256(prefix.encode()).hexdigest()[:16]


def shared_len(sections):
    """Characters at the start of split_for_cache's prefix that every call shares: the security policy
    section and the separator after it. 0 if the prefix doesn't start with it."""
    stable = sorted((s for s in sections if s.stable), key=lambda s: s.priority)
    if len(stable) < 2 or stable[0].kind != "security":
        return 0
    return len(_render(stable[0])) + 2


def _render(s):
    return f"## {s.name}\n{s.text}"


class ContextCache:
    """Reuse assembled prefixes across calls; invalidate when a source changes (role card, policy, memory)."""

    def __init__(self):
        self.entries = {}
        self.versions = {}
        self.hits = self.misses = 0
        self.lock = threading.RLock()

    def bump(self, source):
        """Mark a source changed (e.g. 'memory' after a write, 'role:architect' after an edit)."""
        with self.lock:
            self.versions[source] = self.versions.get(source, 0) + 1
            for k in [k for k, v in self.entries.items() if source in v["deps"]]:
                del self.entries[k]

    def get_or_build(self, key, deps, build):
        with self.lock:
            stamp = tuple((d, self.versions.get(d, 0)) for d in sorted(deps))
            e = self.entries.get(key)
            if e and e["stamp"] == stamp:
                self.hits += 1
                return e["value"]
            self.misses += 1
        value = build()
        with self.lock:
            # Store only if no source changed while building, so a stale value is never cached.
            if stamp == tuple((d, self.versions.get(d, 0)) for d in sorted(deps)):
                self.entries[key] = {"stamp": stamp, "deps": set(deps), "value": value}
        return value
