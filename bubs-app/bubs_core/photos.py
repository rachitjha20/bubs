"""Pictures for the apps Bubs builds (part 3 of the look fix).

A site people see needs pictures, and "no photos in v1" was one reason the 0.15.1 builds looked average.
After the designer, Bubs fills the look sheet's picture slots ("photos": [{"for", "search", "alt"}]) from the
first source that is there, in this order, and writes them into look/photos/ with look/photos.json (which
picture is for what, its size, alt text and credit) and look/CREDITS.md:

1. The person's own photos: image files in the project's photos/ folder, or the pictures sent with the
   request when it asks for them to be used ("use these photos"). Never pictures sent only to show something.
2. Stock photos with the person's own free key (PEXELS_API_KEY or UNSPLASH_ACCESS_KEY in the keys file):
   - Pexels: the photo is downloaded into the app; the page credits the photographer and links Pexels.
   - Unsplash: its rules say apps must show the photo from Unsplash's own address (hotlink), call its
     download address when a photo is used, and credit the photographer and Unsplash with links. So the
     manifest keeps the address, LOOK.md says to allow https://images.unsplash.com in the page's img-src.
   (When the person said yes to AI pictures for this run, those come before stock photos.)
3. AI pictures: only when the person said yes for this run (the run's "ai_pictures"), on their OpenAI key,
   at most MAX_AI, and counted in the run's usage as calls whose price Bubs doesn't know.
4. Otherwise the kit's own drawings (look/art/), as before: no key, no cost, nothing leaves the computer.

Every download is checked: a real JPEG, PNG or WebP, at most MAX_BYTES, from the service's own hosts.
"""
import base64
import json
import os
import re
import shutil
import urllib.parse
import urllib.request

from . import keys, pictures

FOLDER = "look"
OWN_FOLDER = "photos"
MAX_SLOTS = 4
MAX_OWN = 12
MAX_AI = 3
MAX_BYTES = 6 * 1024 * 1024
TIMEOUT = 20
PHOTO_KEYS = {"pexels": "PEXELS_API_KEY", "unsplash": "UNSPLASH_ACCESS_KEY"}
SLOTS = ("hero", "card", "section", "about", "gallery")
EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
HOSTS = {"pexels": ("images.pexels.com",), "unsplash": ("images.unsplash.com", "plus.unsplash.com"),
         "openai": ()}
AI_MODEL = "gpt-image-2.6-flare"          # settings can change it (orchestrator.ai_picture_model)
USE_WORDS = re.compile(r"\b(use|put|add|include|show)\b[^.]{0,40}\b(photos?|pictures?|images?|pics?)\b|"
                       r"\b(my|our|these|the attached)\s+(photos|pictures|images|pics)\b", re.I)

SHEET_FIELD = ('"photos": [{"for": "hero|card|section|about|gallery", "search": "<3 to 6 plain words a stock '
               'photo search would find, e.g. yoga class morning light>", "alt": "<what the picture shows>"}] '
               '(up to 4; Bubs fills them from the person\'s own photos, their stock photo key, AI pictures if '
               'they said yes, or the kit\'s drawings)')


def photo_key(name, env=None):
    env = os.environ if env is None else env
    v = env.get(PHOTO_KEYS.get(name, ""), "")
    return v.strip() or None


def slots(sheet):
    """The look sheet's picture slots, cleaned: [{"for", "search", "alt"}], at most MAX_SLOTS."""
    out = []
    for s in (sheet or {}).get("photos") or []:
        if not isinstance(s, dict):
            continue
        search = " ".join(str(s.get("search") or "").split())[:80]
        if not search:
            continue
        kind = str(s.get("for") or "section").lower()
        out.append({"for": kind if kind in SLOTS else "section", "search": search,
                    "alt": " ".join(str(s.get("alt") or search).split())[:160]})
    return out[:MAX_SLOTS]


def wants_own(request):
    return bool(USE_WORDS.search(str(request or "")))


# ------------------------------------------------------------------ sources
def own_photos(workspace, request_pictures=()):
    """[(bytes, name)] of the person's photos: photos/ in the project, then request pictures they asked to use."""
    found = []
    d = os.path.join(workspace, OWN_FOLDER)
    if os.path.isdir(d):
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            if os.path.isfile(p) and not os.path.islink(p) and os.path.getsize(p) <= MAX_BYTES:
                with open(p, "rb") as f:
                    data = f.read()
                if pictures.kind_of(data) in EXT:
                    found.append((data, n))
            if len(found) >= MAX_OWN:
                break
    for data, n in request_pictures or ():
        if len(found) < MAX_OWN and pictures.kind_of(data) in EXT:
            found.append((data, n))
    return found


def _get(url, headers=None, opener=None, limit=MAX_BYTES):
    req = urllib.request.Request(url, headers={"User-Agent": "Bubs", **(headers or {})})
    with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("too large")
    return data


def _host_ok(url, source):
    u = urllib.parse.urlparse(str(url or ""))
    return u.scheme == "https" and u.hostname in HOSTS[source]


def pexels(slot, key, opener=None):
    """One Pexels photo for a slot, downloaded: {"data", "credit", "credit_url", "page", "alt"} or None."""
    orient = "landscape" if slot["for"] in ("hero", "section", "about") else "square"
    q = urllib.parse.urlencode({"query": slot["search"], "per_page": 3, "orientation": orient})
    d = json.loads(_get(f"https://api.pexels.com/v1/search?{q}", {"Authorization": key}, opener, 2_000_000))
    for p in d.get("photos") or []:
        src = (p.get("src") or {}).get("landscape" if orient == "landscape" else "large")
        if not _host_ok(src, "pexels"):
            continue
        data = _get(src, opener=opener)
        if pictures.kind_of(data) in EXT:
            return {"data": data, "credit": f"Photo by {str(p.get('photographer') or 'a photographer')[:80]} on Pexels",
                    "credit_url": str(p.get("url") or "https://www.pexels.com")[:300],
                    "alt": " ".join(str(p.get("alt") or slot["alt"]).split())[:160]}
    return None


def unsplash(slot, key, opener=None):
    """One Unsplash photo for a slot, hotlinked as its rules ask: {"url", "credit", "credit_url", "alt"} or None.
    Calls the photo's download address, which Unsplash asks for when an app uses a photo."""
    orient = "landscape" if slot["for"] in ("hero", "section", "about") else "squarish"
    q = urllib.parse.urlencode({"query": slot["search"], "per_page": 3, "orientation": orient})
    auth = {"Authorization": f"Client-ID {key}", "Accept-Version": "v1"}
    d = json.loads(_get(f"https://api.unsplash.com/search/photos?{q}", auth, opener, 2_000_000))
    for p in d.get("results") or []:
        url = (p.get("urls") or {}).get("regular")
        if not _host_ok(url, "unsplash"):
            continue
        dl = (p.get("links") or {}).get("download_location")
        if isinstance(dl, str) and urllib.parse.urlparse(dl).hostname == "api.unsplash.com":
            try:
                _get(dl, auth, opener, 200_000)
            except Exception:
                pass
        user = p.get("user") or {}
        ref = "?utm_source=bubs_app&utm_medium=referral"
        profile = str((user.get("links") or {}).get("html") or "https://unsplash.com")[:300]
        return {"url": url, "credit": f"Photo by {str(user.get('name') or 'a photographer')[:80]} on Unsplash",
                "credit_url": profile + ref, "site_url": "https://unsplash.com/" + ref,
                "alt": " ".join(str(p.get("alt_description") or slot["alt"]).split())[:160]}
    return None


def ai_picture(slot, sheet, key, opener=None, model=AI_MODEL):
    """One AI picture for a slot on the person's OpenAI key: {"data", "credit"} or None."""
    look = (sheet or {}).get("signature") or ""
    prompt = (f"A natural, realistic photograph for a website ({slot['for']} picture): {slot['search']}. "
              f"{look} No text, no logos, no watermarks, no recognisable real people.")[:900]
    body = json.dumps({"model": model, "prompt": prompt, "n": 1, "size": "1536x1024"
                       if slot["for"] in ("hero", "section", "about") else "1024x1024"}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/images/generations", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with (opener or urllib.request.urlopen)(req, timeout=120) as r:
        d = json.loads(r.read(40_000_000))
    b64 = ((d.get("data") or [{}])[0] or {}).get("b64_json")
    if not b64:
        return None
    data = base64.b64decode(b64)
    if pictures.kind_of(data) not in EXT or len(data) > MAX_BYTES * 2:
        return None
    return {"data": data, "credit": "Picture made with AI for this site", "alt": slot["alt"]}


# ------------------------------------------------------------------ fill the slots
def gather(workspace, sheet, request="", request_pictures=(), ai=False, env=None, opener=None,
           recorder=None, actor="bubs:pictures", ai_model=AI_MODEL):
    """Fill the sheet's slots and write look/photos/, look/photos.json and look/CREDITS.md.
    Returns {"source", "pictures": [manifest entries], "files", "notes", "ai_calls"}."""
    workspace = os.path.realpath(workspace)     # the recorder's form (Windows short names, links)
    want = slots(sheet)
    out = {"source": "drawn", "pictures": [], "files": [], "notes": [], "ai_calls": 0}
    if not want:
        out["notes"].append("the design named no pictures, so the kit's drawings are used")
        return out
    root = os.path.join(workspace, FOLDER, "photos")
    own = own_photos(workspace, request_pictures if wants_own(request) else ())
    env = os.environ if env is None else env

    def save(name, data):
        full = os.path.join(root, name)
        if recorder is not None:
            recorder.before(workspace, full, actor)
        try:
            os.makedirs(root, exist_ok=True)
            with open(full, "wb") as f:
                f.write(data)
        finally:
            if recorder is not None:
                recorder.after(workspace, full, actor)
        out["files"].append(f"{FOLDER}/photos/{name}")
        return f"/look/photos/{name}"

    def entry(slot, got, source, i):
        e = {"for": slot["for"], "alt": got.get("alt") or slot["alt"], "source": source,
             "credit": got.get("credit", ""), "credit_url": got.get("credit_url", "")}
        if got.get("data"):
            kind = pictures.kind_of(got["data"])
            w, h = pictures.size_of(got["data"], kind)
            e.update(src=save(f"{slot['for']}-{i + 1}.{EXT[kind]}", got["data"]), width=w, height=h)
        else:
            e["src"] = got["url"]
            if got.get("site_url"):
                e["site_url"] = got["site_url"]
        return e

    if own:
        out["source"] = "own"
        for i, slot in enumerate(want):
            data, name = own[i % len(own)]
            out["pictures"].append(entry(slot, {"data": data, "alt": slot["alt"]}, "own", i))
        for j, (data, name) in enumerate(own[len(want):]):           # the rest, for a gallery
            out["pictures"].append(entry({"for": "gallery", "alt": os.path.splitext(name)[0][:80]},
                                         {"data": data}, "own", len(want) + j))
    elif ai and keys.get("openai", env):                # the person's yes for this run wins over stock
        out["source"] = "ai"
        for i, slot in enumerate(want[:MAX_AI]):
            out["ai_calls"] += 1
            try:
                got = ai_picture(slot, sheet, keys.get("openai", env), opener, ai_model)
            except Exception as e:
                out["notes"].append(f"the AI picture for \u201c{slot['search']}\u201d failed ({type(e).__name__})")
                continue
            if got:
                out["pictures"].append(entry(slot, got, "ai", i))
    else:
        if ai:
            out["notes"].append("AI pictures were allowed for this run, but no OpenAI key is set")
        src = next((s for s in ("pexels", "unsplash") if photo_key(s, env)), None)
        if src:
            out["source"] = src
            fetch = pexels if src == "pexels" else unsplash
            for i, slot in enumerate(want):
                try:
                    got = fetch(slot, photo_key(src, env), opener)
                except Exception as e:
                    out["notes"].append(f"{src.title()} didn't answer for \u201c{slot['search']}\u201d "
                                        f"({type(e).__name__})")
                    continue
                if got:
                    out["pictures"].append(entry(slot, got, src, i))
                else:
                    out["notes"].append(f"{src.title()} found nothing for \u201c{slot['search']}\u201d")
    if not out["pictures"]:
        out["source"] = "drawn"
        if not out["notes"]:
            out["notes"].append("no photos of the person's and no stock photo key, so the kit's drawings are used")
        return out
    _write_manifest(workspace, out, recorder, actor)
    return out


def credits_md(entries):
    lines = ["# Picture credits", ""]
    for e in entries:
        if e["source"] == "own":
            continue
        who = f"[{e['credit']}]({e['credit_url']})" if e.get("credit_url") else e["credit"]
        lines.append(f"- {e['src']}: {who}")
    if any(e["source"] == "pexels" for e in entries):
        lines.append("\nPhotos provided by [Pexels](https://www.pexels.com).")
    if any(e["source"] == "unsplash" for e in entries):
        lines.append("\nPhotos from [Unsplash](https://unsplash.com/?utm_source=bubs_app&utm_medium=referral), "
                     "shown from Unsplash's own address as its rules ask.")
    return "\n".join(lines) + "\n"


def _write_manifest(workspace, out, recorder, actor):
    files = {"photos.json": json.dumps(out["pictures"], indent=1) + "\n", "CREDITS.md": credits_md(out["pictures"])}
    for rel, text in files.items():
        full = os.path.join(workspace, FOLDER, rel)
        if recorder is not None:
            recorder.before(workspace, full, actor)
        try:
            with open(full, "w", encoding="utf-8") as f:
                f.write(text)
        finally:
            if recorder is not None:
                recorder.after(workspace, full, actor)
        out["files"].append(f"{FOLDER}/{rel}")
    guide = os.path.join(workspace, FOLDER, "LOOK.md")
    if os.path.exists(guide):
        if recorder is not None:
            recorder.before(workspace, guide, actor)
        try:
            with open(guide, "a", encoding="utf-8") as f:
                f.write("\n" + guide_part(out) + "\n")
        finally:
            if recorder is not None:
                recorder.after(workspace, guide, actor)


def guide_part(out):
    """The pictures section of LOOK.md."""
    rows = "\n".join(f"- {e['for']}: `{e['src']}` (alt: \u201c{e['alt']}\u201d"
                     + (f", {e['width']}x{e['height']}" if e.get("width") else "") + ")" for e in out["pictures"])
    text = ("## Pictures (look/photos.json)\n" + rows + "\n- Put each picture in its slot (`k-photo` in the hero, "
            "card tops, sections) with its alt text, `loading=\"lazy\"` below the first screen, and "
            "`object-fit: cover`. Never stretch one; never add pictures from other sites.")
    if any(e["source"] in ("pexels", "unsplash") for e in out["pictures"]):
        text += ("\n- Credit: show each photo's credit line, linked, in the footer or under the picture, as "
                 "look/CREDITS.md lists them (the photo services ask for it).")
    if any(e["source"] == "unsplash" for e in out["pictures"]):
        text += ("\n- Unsplash photos stay at their Unsplash address (its rules): add https://images.unsplash.com "
                 "to the page's Content-Security-Policy img-src, and nothing else.")
    if out["source"] == "ai":
        text += "\n- These pictures were made with AI: don't present them as photos of the real place or people."
    return text


def brief(out):
    """One line for the code roles."""
    if not out or not out.get("pictures"):
        return ""
    return (f"PICTURES: Bubs put {len(out['pictures'])} picture(s) in look/photos.json ("
            + {"own": "the person's own photos", "pexels": "Pexels photos", "unsplash": "Unsplash photos",
               "ai": "AI pictures the person allowed"}.get(out["source"], out["source"])
            + "); use them in their slots as look/LOOK.md says, with the credits it lists.")


def summary(out):
    if not out:
        return ""
    n = len(out.get("pictures") or [])
    head = {"own": f"Pictures: {n} of your own photos are in the app.",
            "pexels": f"Pictures: {n} Pexels photos on your key, credited in the app.",
            "unsplash": f"Pictures: {n} Unsplash photos on your key, credited and shown from Unsplash as its rules ask.",
            "ai": f"Pictures: {n} made with AI on your OpenAI key ({out.get('ai_calls', 0)} call(s); Bubs doesn't know their price).",
            "drawn": "Pictures: the kit's drawings (put photos in the project's photos/ folder, or add a free "
                     "Pexels or Unsplash key in Settings, to get photos next time)."}[out.get("source", "drawn")]
    return "\n".join([head] + [f"- {n}" for n in (out.get("notes") or [])[:4]])
