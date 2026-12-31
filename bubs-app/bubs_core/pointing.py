"""Point at part of a page: "show what you mean" (30 Dec 2026).

The person picks a page the team built (a file in the run's folder, or an app running on this computer).
Bubs opens it in a headless browser on this computer, the same way the browser test does (browsertest.py:
an empty profile, its own sandbox, every address but 127.0.0.1 goes nowhere, no keys in its environment),
and returns a screenshot with the boxes of the visible parts. The page draws the boxes over the screenshot,
so the person can hover and click without the page running anything of Bubs' own. Clicking gives the
part's tag, words and CSS path; where() then guesses the file and line it comes from.

Why a picture and not the live preview: an app on 127.0.0.1 is another site, and Bubs puts no script into a
page it didn't write, so the same way works for every page and in the web app too. The limit: the page is
seen as it first opens (a menu opened by hand in the preview isn't there).
Everything read from the page is untrusted: pictures.note() wraps it before any AI sees it."""
import base64
import os
import re
import time
import urllib.parse

from . import browsertest

MAX_BOXES = 600
MIN_W, MAX_W, MIN_H, MAX_H = 320, 1920, 320, 1600
SKIP_DIRS = {"node_modules", ".git", ".next", "dist", "build", ".venv", "venv", "__pycache__", ".cache", "coverage",
             ".svelte-kit", ".nuxt", "target", "vendor"}
TEXT_EXT = {".html", ".htm", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".css", ".scss", ".php",
            ".py", ".erb", ".hbs", ".ejs", ".njk", ".liquid", ".md", ".mdx", ".blade.php", ".twig", ".jinja", ".j2"}
MAX_FILES = 4000
MAX_FILE_BYTES = 1_000_000


class PointError(Exception):
    pass


# Runs in the page after it loads: the visible parts, smallest last, with what the person needs to recognise
# them. Only reads the page; it changes nothing and sends nothing anywhere.
BOXES = r"""
(() => {
const W = innerWidth, H = innerHeight, out = [];
const norm = (s, n) => String(s || '').replace(/\s+/g, ' ').trim().slice(0, n);
const esc = (s) => (window.CSS && CSS.escape) ? CSS.escape(s) : String(s).replace(/[^a-zA-Z0-9_-]/g, '\\$&');
const path = (el) => {
  const parts = [];
  for (let e = el; e && e.nodeType === 1 && parts.length < 6; e = e.parentElement) {
    if (e.id) { parts.unshift('#' + esc(e.id)); break; }
    let p = e.tagName.toLowerCase();
    const cls = [...e.classList].filter((c) => /^[a-zA-Z_-][\w-]{0,40}$/.test(c)).slice(0, 2);
    if (cls.length) p += '.' + cls.map(esc).join('.');
    const sib = e.parentElement ? [...e.parentElement.children].filter((x) => x.tagName === e.tagName) : [];
    if (sib.length > 1) p += ':nth-of-type(' + (sib.indexOf(e) + 1) + ')';
    parts.unshift(p);
    if (e.tagName === 'BODY') break;
  }
  return parts.join(' > ');
};
const all = document.body ? document.body.querySelectorAll('*') : [];
for (const el of all) {
  if (out.length >= %(max)d) break;
  const t = el.tagName.toLowerCase();
  if (['script', 'style', 'noscript', 'template', 'meta', 'link', 'br'].includes(t)) continue;
  const r = el.getBoundingClientRect();
  if (r.width < 4 || r.height < 4 || r.bottom <= 0 || r.right <= 0 || r.top >= H || r.left >= W) continue;
  const cs = getComputedStyle(el);
  if (cs.visibility === 'hidden' || cs.display === 'none' || Number(cs.opacity) === 0) continue;
  if (r.width >= W * 0.98 && r.height >= H * 0.98 && t !== 'img') continue;   // the page itself: not a pick
  const own = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' ');
  out.push({
    tag: t,
    box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
    text: norm(el.innerText || el.getAttribute('alt') || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.value || '', 160),
    own: norm(own, 80),
    id: norm(el.id, 80),
    classes: norm([...el.classList].join(' '), 160),
    role: norm(el.getAttribute('role'), 30),
    label: norm(el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('alt'), 100),
    href: t === 'a' ? norm(el.getAttribute('href'), 200) : '',
    selector: path(el),
  });
}
return { boxes: out, width: W, height: H, title: norm(document.title, 120) };
})()
""" % {"max": MAX_BOXES}


def _size(v, lo, hi, default):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def parse_address(raw):
    """("files", "/path") for a page in the team's folder, or ("app", "http://127.0.0.1:port/path") for an
    app on this computer. Anything else is refused: Bubs only points at what the team built here."""
    a = str(raw or "").strip()
    if not a or len(a) > 2000 or "\0" in a:
        raise PointError("Say which page to point at: a file the team wrote or an app on this computer, such as localhost:3000.")
    if a.startswith("files:"):
        a = a[6:]
        if not a.startswith("/"):
            a = "/" + a
        path = urllib.parse.urlsplit(a).path or "/"
        if ".." in path.split("/"):
            raise PointError("That page is outside the team's folder.")
        return "files", path
    if a.startswith("/") and not a.startswith("//"):
        return "files", a
    if "://" not in a:
        a = "http://" + a
    u = urllib.parse.urlsplit(a)
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or host not in ("localhost", "127.0.0.1", "::1", "[::1]"):
        raise PointError("Bubs can point only at pages the team built: its files, or an app running on this "
                         "computer (localhost). For any other site, paste a screenshot instead.")
    if not u.port:
        raise PointError("Add the app's port, such as localhost:3000.")
    q = ("?" + u.query) if u.query else ""
    return "app", f"http://127.0.0.1:{u.port}{u.path or '/'}{q}"


def snapshot(address, workspace, width=None, height=None, found=None, browser_cls=None):
    """{image (PNG, base64), width, height, page, boxes, title} for the page at address."""
    kind, target = parse_address(address)
    w = _size(width, MIN_W, MAX_W, 1280)
    h = _size(height, MIN_H, MAX_H, 800)
    srv = None
    if kind == "files":
        if not workspace or not os.path.isdir(workspace):
            raise PointError("This chat has no folder of files yet, so there's no page to point at.")
        rel = target.lstrip("/")
        full = os.path.realpath(os.path.join(workspace, rel or "index.html"))
        root = os.path.realpath(workspace)
        if os.path.commonpath([full, root]) != root:
            raise PointError("That page is outside the team's folder.")
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
            rel = os.path.relpath(full, root).replace(os.sep, "/")
        if not os.path.isfile(full):
            raise PointError(f"There's no page at {target} in the team's folder.")
        srv = browsertest._static_server(workspace)
        url = f"http://127.0.0.1:{srv.server_address[1]}/" + urllib.parse.quote(rel or "index.html")
        page = "/" + (rel or "index.html")
    else:
        url, page = target, target
    B = browser_cls or browsertest.Browser
    try:
        with B(found=found) as br:
            d = br.driver
            d.viewport({"width": w, "height": h, "mobile": False})
            d.go(url)
            end = time.monotonic() + browsertest.STEP_SECONDS
            while time.monotonic() < end:
                try:
                    if d.eval("document.readyState") == "complete":
                        break
                except browsertest.BrowserError:
                    pass
                time.sleep(0.25)
            time.sleep(0.6)                          # fonts and first paint
            info = d.eval(BOXES) or {}
            shot = d.shot()
    except browsertest.BrowserError as e:
        msg = str(e)
        if msg == browsertest.NO_BROWSER or "no Chrome" in msg:
            raise PointError("Pointing needs Chrome, Chromium, Edge, Brave or Firefox on this computer. Paste a "
                             "screenshot instead, or install one of them.") from None
        raise PointError(f"Bubs couldn't open that page: {msg}") from None
    finally:
        if srv:
            srv.shutdown()
            srv.server_close()
    boxes = [b for b in (info.get("boxes") or []) if isinstance(b, dict)][:MAX_BOXES]
    return {"image": base64.b64encode(shot).decode("ascii"), "width": int(info.get("width") or w),
            "height": int(info.get("height") or h), "page": page, "kind": kind, "boxes": boxes,
            "title": str(info.get("title") or "")[:120]}


# ------------------------------------------------------------------ which file a part comes from

def _files(workspace):
    n = 0
    for dirpath, dirs, files in os.walk(workspace):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for f in sorted(files):
            low = f.lower()
            if not any(low.endswith(e) for e in TEXT_EXT):
                continue
            p = os.path.join(dirpath, f)
            if os.path.islink(p):
                continue
            n += 1
            if n > MAX_FILES:
                return
            yield p


def where(workspace, info, limit=3):
    """[{file, line, why}] for the files most likely to hold the pointed-at part, best first. It looks for
    the part's id, its class names and its own words; the page's own file counts extra."""
    if not workspace or not os.path.isdir(workspace) or not isinstance(info, dict):
        return []
    root = os.path.realpath(workspace)
    needles = []
    pid = str(info.get("id") or "").strip()
    if pid and re.fullmatch(r"[\w:.-]{1,80}", pid):
        needles.append((re.compile(r"""id\s*=\s*["'{]?\s*["']?""" + re.escape(pid) + r"""\b"""), 6, f"id {pid}"))
    words = str(info.get("own") or info.get("text") or "").strip()
    if 3 <= len(words) <= 160:
        w = words[:60]
        needles.append((re.compile(re.escape(w)), 4, "its words"))
    for c in str(info.get("classes") or "").split()[:4]:
        if re.fullmatch(r"[A-Za-z_-][\w-]{2,40}", c) and not re.fullmatch(r"(flex|grid|block|hidden|active|container|row|col|btn|p-\d|m-\d)", c):
            needles.append((re.compile(r"""\b""" + re.escape(c) + r"""\b"""), 1, f"class {c}"))
    if not needles:
        return []
    page = str(info.get("page") or "").lstrip("/")
    scored = []
    for p in _files(workspace):
        try:
            if os.path.getsize(p) > MAX_FILE_BYTES:
                continue
            with open(p, encoding="utf-8", errors="replace") as f:
                lines = f.read().split("\n")
        except OSError:
            continue
        score, best, top, why = 0, None, -1, []
        for rx, weight, label in needles:
            for i, line in enumerate(lines, 1):
                if rx.search(line):
                    score += weight
                    why.append(label)
                    if weight > top:             # the line of the strongest clue: id, then words, then a class
                        best, top = i, weight
                    break
        if not score:
            continue
        rel = os.path.relpath(os.path.realpath(p), root).replace(os.sep, "/")
        if page and rel == page:
            score += 3
        if rel.endswith(".css") or rel.endswith(".scss"):
            score -= 1                         # the look lives there, but the part itself is in the markup
        scored.append((-score, rel, best or 1, why))
    scored.sort()
    return [{"file": rel, "line": line, "why": ", ".join(dict.fromkeys(why))} for _, rel, line, why in scored[:limit]]
