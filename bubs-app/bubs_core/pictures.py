"""Pictures with a request: "show what you mean" (Aditya chose it on 30 Dec 2026).

The person can paste or pick a screenshot, or point at part of a page the team built (pointing.py). The
pictures travel with the request to the Captain and to every task whose AI can look at pictures; a task
whose AI can't gets a plain note instead, and what was pointed at always arrives as words too.

- Only PNG, JPEG, WebP and GIF, told apart by their first bytes, never by a name or a type the client sent.
- At most MAX_PICTURES per request and MAX_BYTES each. The pages shrink a picture before sending it
  (longest side LONG_EDGE), so a picture costs a few hundred to about 1,600 tokens per call.
- They are kept with the run, in <BUBS_HOME>/pictures/<run id>/, on this computer only, and go when the
  run's pictures are deleted (delete_run).
- Anything about a pointed-at part (its words, its place in the page) came from a page an AI wrote: it is
  wrapped as untrusted data, never read as the person's instructions.
"""
import base64
import json
import math
import os
import re
import struct

from . import BubsError

MAX_PICTURES = 4
MAX_BYTES = 5 * 1024 * 1024
LONG_EDGE = 1568                  # Anthropic's advice for the best speed; others scale down to about this
TYPES = {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
EXT = {v: k if k != "jpeg" else "jpg" for k, v in TYPES.items()}


def kind_of(data):
    """The picture type from its first bytes, or None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


def size_of(data, kind):
    """(width, height) read from the file's header, or (0, 0) when the header can't be read."""
    try:
        if kind == "image/png":
            return struct.unpack(">II", data[16:24])
        if kind == "image/gif":
            return struct.unpack("<HH", data[6:10])
        if kind == "image/webp":
            chunk = data[12:16]
            if chunk == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
            if chunk == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return w & 0x3FFF, h & 0x3FFF
            if chunk == b"VP8L":
                b = int.from_bytes(data[21:25], "little")
                return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
        if kind == "image/jpeg":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg = struct.unpack(">H", data[i + 2:i + 4])[0]
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return w, h
                i += 2 + seg
    except (struct.error, IndexError):
        pass
    return 0, 0


def tokens_for(w, h, provider=""):
    """About how many input tokens one picture costs on this provider (an estimate, shown before sending).
    Anthropic: w*h/750 after scaling to LONG_EDGE (and about 1.15 megapixels). OpenAI-style: 85 + 170 per
    512-pixel tile after scaling into 2048 and a 768 short side. Gemini: 258 per 768-pixel tile."""
    w, h = max(1, int(w or 0)), max(1, int(h or 0))
    if w == 1 and h == 1:
        w, h = 1000, 700                       # unknown size: count it like an ordinary screenshot
    if provider == "gemini":
        if w <= 384 and h <= 384:
            return 258
        return 258 * math.ceil(w / 768) * math.ceil(h / 768)
    if provider in ("openai", "openrouter", "xai", "groq", "together", "qwen", "openai-compatible"):
        s = min(1.0, 2048 / max(w, h))
        w, h = w * s, h * s
        s = min(1.0, 768 / min(w, h))
        w, h = w * s, h * s
        return 85 + 170 * math.ceil(w / 512) * math.ceil(h / 512)
    s = min(1.0, LONG_EDGE / max(w, h), math.sqrt(1_150_000 / (w * h)))
    return max(1, math.ceil(w * s * h * s / 750))


# ------------------------------------------------------------------ which AIs can look at pictures
# Checked 30 Dec 2026 against each provider's model pages. True = can, False = can't, None = Bubs doesn't
# know (it sends the pictures, and if the provider refuses them the call is made again without them).
_OLLAMA_SEES = re.compile(r"llava|vision|[-_.:]vl\b|vl[-_:]|gemma3|gemma-3|minicpm-v|moondream|llama4|mistral-small3|qwen2\.5vl|qwen3-vl|granite3\.2-vision", re.I)


def can_see(provider, model=""):
    p, m = str(provider or "").lower(), str(model or "").lower()
    if p in ("anthropic", "gemini", "mock"):
        return True
    if p == "openai":
        if re.match(r"(gpt-3\.5|o1-mini|o3-mini|text-|davinci|babbage)", m):
            return False
        return True
    if p == "deepseek":
        return False
    if p == "groq":
        return bool(re.search(r"llama-4|scout|maverick|vision", m))
    if p == "qwen":
        return True if re.search(r"vl|omni|qvq|qwen3\.[5-9]", m) else False
    if p == "mistral":
        return True if re.search(r"pixtral|medium|small|large-2[5-9]", m) else None
    if p == "xai":
        return True if re.search(r"vision|grok-[4-9]", m) else None
    if p in ("ollama", "lmstudio"):
        return bool(_OLLAMA_SEES.search(m)) if m else None
    return None


def provider_sees(prov):
    """can_see for a provider object (its name and model)."""
    if prov is None:
        return None
    return can_see(getattr(prov, "name", ""), getattr(prov, "model", "") or "")


# ------------------------------------------------------------------ keeping them with a run

def folder(run_id):
    from .db import home
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(run_id)):
        raise ValueError("bad run id")
    return os.path.join(home(), "pictures", run_id)


def _text(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def clean_pointed(raw):
    """What the person pointed at, kept to known fields and short strings. None when there's nothing."""
    if not isinstance(raw, dict):
        return None
    out = {}
    for k, n in (("page", 300), ("tag", 30), ("text", 200), ("selector", 300), ("id", 100), ("classes", 200),
                 ("role", 40), ("label", 120), ("file", 300), ("href", 300)):
        if raw.get(k):
            out[k] = _text(raw[k], n)
    if isinstance(raw.get("line"), int) and 0 < raw["line"] < 10_000_000:
        out["line"] = raw["line"]
    if isinstance(raw.get("box"), (list, tuple)) and len(raw["box"]) == 4 and all(isinstance(x, (int, float)) for x in raw["box"]):
        out["box"] = [int(x) for x in raw["box"]]
    if isinstance(raw.get("area"), bool):
        out["area"] = raw["area"]
    return out or None


def check(items):
    """Validate the pictures a client sent ([{data: base64 or data: URL, name?, pointed?}]). Returns
    [(bytes, meta)] or raises BubsError with a sentence the person can act on."""
    if not items:
        return []
    if not isinstance(items, list):
        raise BubsError("pictures must be a list")
    if len(items) > MAX_PICTURES:
        raise BubsError(f"Up to {MAX_PICTURES} pictures go with one message. Remove {len(items) - MAX_PICTURES}.")
    out = []
    for n, it in enumerate(items, 1):
        if not isinstance(it, dict) or not isinstance(it.get("data"), str):
            raise BubsError(f"picture {n} has no data")
        raw = it["data"]
        if raw.startswith("data:"):
            raw = raw.split(",", 1)[-1]
        if len(raw) > MAX_BYTES * 4 // 3 + 8:
            raise BubsError(f"Picture {n} is bigger than {MAX_BYTES // (1024 * 1024)} MB. Use a smaller one.")
        try:
            data = base64.b64decode(raw, validate=True)
        except (ValueError, TypeError):
            raise BubsError(f"picture {n} isn't readable") from None
        if len(data) > MAX_BYTES:
            raise BubsError(f"Picture {n} is bigger than {MAX_BYTES // (1024 * 1024)} MB. Use a smaller one.")
        kind = kind_of(data)
        if not kind:
            raise BubsError(f"Picture {n} isn't a PNG, JPEG, WebP or GIF picture.")
        w, h = size_of(data, kind)
        meta = {"media_type": kind, "w": w, "h": h, "bytes": len(data),
                "label": _text(it.get("name") or it.get("label") or ("Pointed at" if it.get("pointed") else "Picture"), 80)}
        p = clean_pointed(it.get("pointed"))
        if p:
            meta["pointed"] = p
        out.append((data, meta))
    return out


def save(run_id, checked):
    """Keep checked pictures with a run. Returns the metadata list that goes on the plan."""
    if not checked:
        return []
    d = folder(run_id)
    os.makedirs(d, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    metas = []
    for n, (data, meta) in enumerate(checked, 1):
        name = f"{n}.{EXT[meta['media_type']]}"
        with open(os.path.join(d, name), "wb") as f:
            f.write(data)
        metas.append({"file": name, **meta})
    with open(os.path.join(d, "pictures.json"), "w", encoding="utf-8") as f:
        json.dump(metas, f)
    return metas


def load(run_id, metas):
    """[{media_type, data(base64)}] for a plan's pictures; ones that are gone are left out."""
    out = []
    for m in metas or []:
        name = str(m.get("file") or "")
        if not re.fullmatch(r"[1-9]\.(png|jpg|webp|gif)", name):
            continue
        try:
            with open(os.path.join(folder(run_id), name), "rb") as f:
                data = f.read()
        except (OSError, ValueError):
            continue
        if kind_of(data) != m.get("media_type"):
            continue
        out.append({"media_type": m["media_type"], "data": base64.b64encode(data).decode("ascii")})
    return out


def read(run_id, name):
    """One picture's bytes and type, for showing it in the chat. None when it isn't there."""
    if not re.fullmatch(r"[1-9]\.(png|jpg|webp|gif)", str(name or "")):
        return None
    try:
        with open(os.path.join(folder(run_id), name), "rb") as f:
            data = f.read()
    except (OSError, ValueError):
        return None
    kind = kind_of(data)
    return (data, kind) if kind else None


def listing(run_id):
    """The metadata of a run's pictures (for the chat), or []."""
    try:
        with open(os.path.join(folder(run_id), "pictures.json"), encoding="utf-8") as f:
            metas = json.load(f)
    except (OSError, ValueError):
        return []
    return [m for m in metas if isinstance(m, dict) and re.fullmatch(r"[1-9]\.(png|jpg|webp|gif)", str(m.get("file") or ""))]


def delete_run(run_id):
    import shutil
    try:
        shutil.rmtree(folder(run_id), ignore_errors=True)
    except ValueError:
        pass


def note(metas, seen):
    """The words that go with the pictures in a request. seen: whether this AI gets the pictures themselves.
    Everything about a pointed-at part is untrusted (it came from a page an AI wrote)."""
    from . import security
    if not metas:
        return ""
    lines = []
    for n, m in enumerate(metas, 1):
        p = m.get("pointed")
        what = f"Picture {n}: {m.get('label') or 'Picture'}" + (f" ({m['w']} x {m['h']})" if m.get("w") else "")
        if p:
            bits = []
            if p.get("page"):
                bits.append(f"page: {p['page']}")
            if p.get("area"):
                bits.append("an area the person dragged a box around")
            if p.get("tag"):
                bits.append(f"element: <{p['tag']}>" + (f" id={p['id']}" if p.get("id") else "")
                            + (f" class={p['classes']}" if p.get("classes") else ""))
            if p.get("text"):
                bits.append(f"its words: {p['text']}")
            if p.get("selector"):
                bits.append(f"CSS path: {p['selector']}")
            if p.get("file"):
                bits.append(f"probably in: {p['file']}" + (f", line {p['line']}" if p.get("line") else ""))
            if p.get("box"):
                bits.append("place on the page (x, y, width, height): " + ", ".join(str(x) for x in p["box"]))
            what += ". The person pointed at this part of a page the team built:\n" + security.untrusted("POINTED AT", "\n".join(bits))
        lines.append(what)
    if seen:
        head = (f"The person attached {len(metas)} picture(s); they come with this message. Look at them: they "
                "show what the person means. A picture of a pointed-at part has an orange box around that part.")
    else:
        head = (f"The person attached {len(metas)} picture(s), but the AI doing this task can't look at pictures, so "
                "only these words about them reach you. Work from the words and what was pointed at, and say "
                "if you need the picture described.")
    return head + "\n" + "\n".join(lines)
