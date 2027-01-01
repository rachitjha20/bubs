"""The browser test (app 2.0.0b36): Bubs opens the app a build made in a real browser, tries what a customer
would do, and keeps a screenshot of each step it judged.

Aditya chose this on 29 Dec 2026 ("Browser test and Finish button"): with Run code on, the team could start
the app and fetch its pages, but nobody saw them or clicked anything, and the b31 cafe answer said layout and
contrast were never measured in a browser. Bubs' focus is checking AI work, so every result here comes from
what the browser did, never from what a model says it did:

- Bubs itself opens every page it can reach from the start page, on a phone-sized and a desktop-sized
  screen, and checks each one: did it load, JavaScript errors, files that failed to load, broken images,
  a page wider than the phone, and text whose contrast is below the WCAG AA ratio.
- A model writes a few journeys (go to a page, click, fill, choose, then "see" a text that proves it
  worked) from the map of pages Bubs found. Bubs runs them step by step; a journey passes only if every
  step did, including the last "see". That is one small model call, inside the run's cost limit; with no
  room left (or no model that can write them) only Bubs' own page checks run.
- The journeys' words are guesses (the 30 Dec run of Desktop 0.15.1 looked for "Book" where the button said
  "Confirm my spot", and Finish then renamed a working button). So matching ignores case, punctuation and
  text split across tags, a form's only send button is pressed when the journey named it wrongly, and a few
  small model calls (MAX_REPAIRS) may pick a step's words from what the page really has; Bubs checks every
  pick against the page. A journey ends "passed", "failed" (only on what the app did: a page or server error,
  a send button that does nothing, a covered control, an error message the page shows) or "unsure" (Bubs'
  test lost its way). Only failed journeys are problems and Finish gaps.

Which browser: one already on the computer, no download. Chrome, Chromium, Edge or Brave are driven with
the DevTools protocol, Firefox with WebDriver BiDi, both over a local WebSocket. The page was written by an
AI, so the browser runs headless with a new, empty profile (none of the person's cookies or sign-ins), with
its own sandbox on, and every address other than the app on 127.0.0.1 goes to a dead proxy. The app and
the browser get an environment without Bubs' keys or tokens (runcheck.safe_env)."""
import base64
import contextlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

from . import lookkit, runcheck, security

PHONE = {"name": "phone", "width": 390, "height": 844, "mobile": True}
DESKTOP = {"name": "desktop", "width": 1280, "height": 800, "mobile": False}
MAX_PAGES = 6                # pages Bubs opens by itself, from the start page's links
MAX_JOURNEYS = 5
MAX_STEPS = 16
MAX_REPAIRS = 6              # small model calls per test, each picking a step's words from what the page shows
STEP_SECONDS = 10            # longest wait for a page to settle after a step
SEE_SECONDS = 3              # how long a "see" waits for a page that updates by script
SEND_SECONDS = 4             # how long a form's send button gets to change something before "nothing happened"
TOTAL_SECONDS = 240          # the whole browser test, after the browser starts
LAUNCH_SECONDS = 20
RISKY = re.compile(r"log ?out|sign ?out|delete|remove|reset|destroy|cancel|unsubscribe|\.(zip|pdf|csv|png|jpe?g)$", re.I)
DEAD_PROXY = "127.0.0.1:9"    # nothing listens here: any address but the app's fails


class BrowserError(Exception):
    pass


# ------------------------------------------------------------------ finding a browser

def _candidates():
    """(kind, path) of browsers to try, most likely first. BUBS_BROWSER names one by its path."""
    out = []
    env = os.environ.get("BUBS_BROWSER")
    if env:
        out.append(("firefox" if "firefox" in os.path.basename(env).lower() else "chrome", env))
    names = [("chrome", n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                                     "microsoft-edge", "microsoft-edge-stable", "brave-browser", "chrome")]
    names += [("firefox", "firefox")]
    for kind, n in names:
        p = shutil.which(n)
        if p:
            out.append((kind, p))
    if sys.platform == "darwin":
        for kind, p in (("chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                        ("chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"),
                        ("chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                        ("chrome", "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
                        ("firefox", "/Applications/Firefox.app/Contents/MacOS/firefox")):
            out.append((kind, p))
    if os.name == "nt":
        for base in filter(None, (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"),
                                  os.environ.get("LOCALAPPDATA"))):
            for kind, rel in (("chrome", r"Google\Chrome\Application\chrome.exe"),
                              ("chrome", r"Microsoft\Edge\Application\msedge.exe"),
                              ("chrome", r"BraveSoftware\Brave-Browser\Application\brave.exe"),
                              ("firefox", r"Mozilla Firefox\firefox.exe")):
                out.append((kind, os.path.join(base, rel)))
    seen, found = set(), []
    for kind, p in out:
        real = os.path.realpath(p)
        if real not in seen and os.path.isfile(real) and os.access(real, os.X_OK):
            seen.add(real)
            found.append((kind, p))
    return found


def find_browser():
    """{"kind", "path", "name"} of the browser Bubs would use, or None."""
    c = _candidates()
    if not c:
        return None
    kind, path = c[0]
    base = os.path.basename(path).lower()
    name = ("Firefox" if kind == "firefox" else "Microsoft Edge" if "edge" in base or "msedge" in base else
            "Brave" if "brave" in base else "Chromium" if "chromium" in base else "Google Chrome")
    return {"kind": kind, "path": path, "name": name}


NO_BROWSER = ("no Chrome, Chromium, Edge, Brave or Firefox was found on this computer, so the browser test "
              "didn't run. Install one of them (any is fine) and run the test again.")


# ------------------------------------------------------------------ a small WebSocket client (RFC 6455)

class WebSocket:
    def __init__(self, url, timeout=LAUNCH_SECONDS):
        m = re.match(r"ws://(127\.0\.0\.1|localhost):(\d+)(/.*)?$", url)
        if not m:
            raise BrowserError(f"not a local browser address: {url}")
        host, port, path = m.group(1), int(m.group(2)), m.group(3) or "/"
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        # No Origin header: the browser refuses DevTools connections that carry one it wasn't told to allow,
        # which is what keeps a page's own scripts out.
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
                          .encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise BrowserError("the browser closed the connection")
            head += chunk
        head, self.buf = head.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise BrowserError("the browser refused the connection: " + head.split(b"\r\n", 1)[0].decode("latin-1"))
        self.lock = threading.Lock()

    def send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x81])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        body = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        with self.lock:
            self.sock.sendall(head + mask + body)

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self.buf)))
            if not chunk:
                raise BrowserError("the browser closed the connection")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self, timeout):
        """One whole text message, or None if none came within timeout seconds."""
        self.sock.settimeout(timeout)
        parts = []
        try:
            while True:
                b1, b2 = self._read(2)
                n = b2 & 0x7F
                if n == 126:
                    n = struct.unpack(">H", self._read(2))[0]
                elif n == 127:
                    n = struct.unpack(">Q", self._read(8))[0]
                mask = self._read(4) if b2 & 0x80 else None
                data = self._read(n)
                if mask:
                    data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
                op = b1 & 0x0F
                if op == 0x8:
                    raise BrowserError("the browser closed the connection")
                if op == 0x9:              # ping: answer it
                    continue
                if op in (0x1, 0x2, 0x0):
                    parts.append(data)
                    if b1 & 0x80:
                        return b"".join(parts).decode("utf-8", errors="replace")
        except socket.timeout:
            if parts:
                raise BrowserError("the browser stopped in the middle of a message")
            return None

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ------------------------------------------------------------------ the two protocols

class _Protocol:
    """Send a command, wait for its answer; events go to self.events."""

    def __init__(self, ws):
        self.ws, self.next_id, self.events = ws, 0, []

    def cmd(self, method, params=None, timeout=STEP_SECONDS, **extra):
        self.next_id += 1
        mid = self.next_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}, **extra}))
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                raise BrowserError(f"the browser didn't answer {method} within {timeout} s")
            raw = self.ws.recv(left)
            if raw is None:
                continue
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    err = msg["error"]
                    raise BrowserError(f"{method}: " + (err.get("message") if isinstance(err, dict) else
                                                        str(msg.get("message") or err)))
                return msg.get("result") or {}
            if "method" in msg:
                self.events.append(msg)
                del self.events[:-200]


class Chrome:
    """Chrome, Chromium, Edge or Brave over the DevTools protocol."""

    def __init__(self, ws):
        self.p = _Protocol(ws)
        t = self.p.cmd("Target.createTarget", {"url": "about:blank"})
        self.session = self.p.cmd("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})["sessionId"]
        for m in ("Page.enable", "Runtime.enable"):
            self._s(m)
        self._s("Page.addScriptToEvaluateOnNewDocument", {"source": PRELOAD})

    def _s(self, method, params=None, timeout=STEP_SECONDS):
        return self.p.cmd(method, params, timeout=timeout, sessionId=self.session)

    def viewport(self, vp):
        self._s("Emulation.setDeviceMetricsOverride", {"width": vp["width"], "height": vp["height"],
                                                        "deviceScaleFactor": 1, "mobile": vp["mobile"]})

    def go(self, url):
        r = self._s("Page.navigate", {"url": url}, timeout=STEP_SECONDS + 5)
        if r.get("errorText"):
            raise BrowserError(f"the page didn't open ({r['errorText']})")

    def eval(self, expr):
        r = self._s("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        if r.get("exceptionDetails"):
            d = r["exceptionDetails"]
            raise BrowserError("script error: " + str((d.get("exception") or {}).get("description") or d.get("text"))[:300])
        return (r.get("result") or {}).get("value")

    def shot(self):
        return base64.b64decode(self._s("Page.captureScreenshot", {"format": "png"}, timeout=20)["data"])


class Firefox:
    """Firefox over WebDriver BiDi."""

    def __init__(self, ws):
        self.p = _Protocol(ws)
        self.p.cmd("session.new", {"capabilities": {"alwaysMatch": {"acceptInsecureCerts": False}}})
        tree = self.p.cmd("browsingContext.getTree", {})
        ctxs = tree.get("contexts") or []
        self.ctx = ctxs[0]["context"] if ctxs else self.p.cmd("browsingContext.create", {"type": "tab"})["context"]
        self.p.cmd("script.addPreloadScript", {"functionDeclaration": "() => {" + PRELOAD + "}"})

    def viewport(self, vp):
        self.p.cmd("browsingContext.setViewport", {"context": self.ctx, "viewport": {"width": vp["width"],
                                                                                    "height": vp["height"]}})

    def go(self, url):
        self.p.cmd("browsingContext.navigate", {"context": self.ctx, "url": url, "wait": "complete"},
                   timeout=STEP_SECONDS + 5)

    def eval(self, expr):
        r = self.p.cmd("script.evaluate", {"expression": expr, "target": {"context": self.ctx},
                                           "awaitPromise": True, "resultOwnership": "none"})
        if r.get("type") == "exception":
            raise BrowserError("script error: " + str((r.get("exceptionDetails") or {}).get("text"))[:300])
        return _bidi_value(r.get("result") or {})

    def shot(self):
        return base64.b64decode(self.p.cmd("browsingContext.captureScreenshot", {"context": self.ctx},
                                           timeout=20)["data"])


def _bidi_value(v):
    """A BiDi remote value as plain JSON (what Runtime.evaluate's returnByValue gives for Chrome)."""
    t, val = v.get("type"), v.get("value")
    if t in ("string", "number", "boolean"):
        return val
    if t in ("null", "undefined"):
        return None
    if t == "array":
        return [_bidi_value(x) for x in val or []]
    if t == "object":
        return {(k if isinstance(k, str) else str(_bidi_value(k))): _bidi_value(x) for k, x in val or []}
    return None


# ------------------------------------------------------------------ starting and stopping the browser

class Browser:
    """One headless browser with a new, empty profile, for one test. Use as a context manager."""

    def __init__(self, found=None, env=None):
        self.found = found or find_browser()
        if not self.found:
            raise BrowserError(NO_BROWSER)
        self.env = env or runcheck.safe_env()
        self.proc = self.ws = self.driver = None
        self.profile = None

    def _profile_dir(self):
        # A snap Firefox can't see /tmp or hidden folders in home: its own folder is the place it can.
        if self.found["kind"] == "firefox" and "/snap/" in os.path.realpath(self.found["path"]) + self.found["path"]:
            base = os.path.join(os.path.expanduser("~"), "snap", "firefox", "common")
            os.makedirs(base, exist_ok=True)
            return tempfile.mkdtemp(prefix="bubs-test-profile-", dir=base)
        return tempfile.mkdtemp(prefix="bubs-test-profile-")

    def __enter__(self):
        self.profile = self._profile_dir()
        try:
            if self.found["kind"] == "firefox":
                self._start_firefox()
            else:
                self._start_chrome()
        except Exception:
            self.close()
            raise
        return self

    def __exit__(self, *exc):
        self.close()

    def _popen(self, args):
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        return subprocess.Popen(args, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, **kw)

    def _start_chrome(self):
        args = [self.found["path"], "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}",
                "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
                "--disable-background-networking", "--disable-component-update", "--disable-default-apps",
                "--mute-audio", "--hide-scrollbars", "--password-store=basic", "--use-mock-keychain",
                f"--proxy-server=http://{DEAD_PROXY}", "--proxy-bypass-list=127.0.0.1;localhost",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost", "about:blank"]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.insert(1, "--no-sandbox")      # Chrome won't start its sandbox as root (containers, CI)
        self.proc = self._popen(args)
        port_file = os.path.join(self.profile, "DevToolsActivePort")
        end = time.monotonic() + LAUNCH_SECONDS
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                raise BrowserError(f"{self.found['name']} stopped as it started: " + self._err())
            try:
                with open(port_file) as f:
                    lines = f.read().split()
                if len(lines) >= 2:
                    self.ws = WebSocket(f"ws://127.0.0.1:{int(lines[0])}{lines[1]}")
                    self.driver = Chrome(self.ws)
                    return
            except (OSError, ValueError):
                pass
            time.sleep(0.2)
        raise BrowserError(f"{self.found['name']} didn't start within {LAUNCH_SECONDS} s")

    def _start_firefox(self):
        prefs = {"remote.active-protocols": 1, "network.proxy.type": 1, "network.proxy.http": "127.0.0.1",
                 "network.proxy.http_port": 9, "network.proxy.ssl": "127.0.0.1", "network.proxy.ssl_port": 9,
                 "network.proxy.no_proxies_on": "127.0.0.1, localhost", "network.proxy.allow_hijacking_localhost": False,
                 "network.dns.disableIPv6": True, "browser.shell.checkDefaultBrowser": False,
                 "datareporting.policy.dataSubmissionEnabled": False, "toolkit.telemetry.reportingpolicy.firstRun": False,
                 "app.update.enabled": False, "extensions.update.enabled": False, "browser.startup.page": 0}
        with open(os.path.join(self.profile, "user.js"), "w") as f:
            for k, v in prefs.items():
                f.write(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n")
        self.proc = self._popen([self.found["path"], "--headless", "--no-remote", "--profile", self.profile,
                                 "--remote-debugging-port=0", "about:blank"])
        url, got = None, []
        end = time.monotonic() + LAUNCH_SECONDS

        def read():
            for line in iter(self.proc.stderr.readline, b""):
                got.append(line.decode("utf-8", errors="replace"))
        threading.Thread(target=read, daemon=True).start()
        while time.monotonic() < end and url is None:
            for line in list(got):
                m = re.search(r"(ws://127\.0\.0\.1:\d+)", line)
                if m:
                    url = m.group(1) + "/session"
            if self.proc.poll() is not None and url is None:
                raise BrowserError("Firefox stopped as it started: " + "".join(got)[-300:])
            time.sleep(0.2)
        if url is None:
            raise BrowserError(f"Firefox didn't start within {LAUNCH_SECONDS} s")
        self.ws = WebSocket(url)
        self.driver = Firefox(self.ws)

    def _err(self):
        try:
            return (self.proc.stderr.read(2000) or b"").decode("utf-8", errors="replace")[-300:]
        except (OSError, ValueError):
            return ""

    def close(self):
        if self.ws:
            self.ws.close()
        if self.proc is not None:
            if self.proc.poll() is None:
                runcheck._stop(self.proc)
            if self.proc.stderr:
                self.proc.stderr.close()
        if self.profile:
            shutil.rmtree(self.profile, ignore_errors=True)
        self.proc = self.ws = self.driver = None


# ------------------------------------------------------------------ what runs inside the page

# Before any page script: keep the page's errors, so Bubs can report them.
PRELOAD = r"""
window.__bubsErrors = [];
const keep = (m) => { try { if (window.__bubsErrors.length < 30) window.__bubsErrors.push(String(m).slice(0, 300)); } catch (e) {} };
window.addEventListener('error', (e) => {
  const t = e.target;
  if (!(t && t !== window && (t.src || t.href))) keep(e.message || 'script error');   // files: see checks()
}, true);
window.addEventListener('unhandledrejection', (e) => keep('unhandled promise: ' + ((e.reason && e.reason.message) || e.reason)));
const ce = console.error;
console.error = function (...a) { keep('console.error: ' + a.map(String).join(' ')); return ce.apply(this, a); };
"""

HELPER = r"""
(() => {
if (window.__bubs) return true;
const norm = (s) => String(s || '').replace(/\s+/g, ' ').trim().toLowerCase();
const shown = (el) => {
  const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
  return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity || '1') > 0.05;
};
const textOf = (el) => norm(el.innerText || el.value || el.getAttribute('aria-label') || el.title ||
  (el.querySelector && el.querySelector('img[alt]') && el.querySelector('img[alt]').alt) || '');
const CLICK = 'a[href],button,[role=button],[role=link],[role=tab],[role=menuitem],input[type=submit],input[type=button],input[type=checkbox],input[type=radio],summary,[onclick]';
const clickables = () => [...document.querySelectorAll(CLICK)].filter(shown);
const fields = () => [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),textarea,select')].filter(shown);
const fieldText = (el) => {
  const bits = [...(el.labels || [])].map((l) => l.innerText);
  bits.push(el.getAttribute('aria-label'), el.placeholder, el.name, el.id);
  const lb = el.getAttribute('aria-labelledby');
  if (lb) bits.push(...lb.split(/\s+/).map((i) => (document.getElementById(i) || {}).innerText));
  return bits.filter(Boolean).map(norm);
};
// Words as a person reads them: case, punctuation and spacing don't matter ("You're booked!" = "you re
// booked"), and text split across tags counts as one ("<span>Thu</span><strong>31</strong>" is "thu 31").
const words = (s) => String(s || '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const squash = (s) => words(s).replace(/ /g, '');
const spaced = (el) => {
  const bits = [];
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode()) && bits.length < 40) if (n.textContent.trim()) bits.push(n.textContent.trim());
  return bits.join(' ');
};
const clickNames = (el) => [textOf(el), spaced(el), el.getAttribute('aria-label'), el.title, el.value,
  ...[...el.querySelectorAll('img[alt]')].map((i) => i.alt)].filter(Boolean);
const pick = (list, want, names) => {
  const ww = words(want), ws = squash(want);
  if (!ww) return null;
  const re = new RegExp('(^| )' + ww.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '( |$)');
  const scored = [];
  for (const el of list) {
    let best = null;
    for (const raw of names(el)) {
      const n = words(raw), ns = squash(raw);
      if (!n) continue;
      let s = null;
      if (n === ww) s = [0, n.length];
      else if (ns === ws) s = [1, n.length];
      else if (re.test(n)) s = [2, n.length];
      else if (ns.includes(ws) && ws.length > 2) s = [3, n.length];
      else if (ws.includes(ns) && ns.length > 2) s = [4, -n.length];
      if (s && (!best || s[0] < best[0] || (s[0] === best[0] && s[1] < best[1]))) best = s;
    }
    if (best) scored.push([best[0], best[1], el]);
  }
  scored.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return scored.length ? scored[0][2] : null;
};
// The button that sends a form: its submit button, when it has exactly one a person can see.
const sender = (form) => {
  if (!form) return null;
  const b = [...form.querySelectorAll('button,input[type=submit],input[type=image]')]
    .filter((e) => shown(e) && !/^(button|reset)$/i.test(e.getAttribute('type') || (e.tagName === 'BUTTON' ? 'submit' : e.type)));
  return b.length === 1 ? b[0] : null;
};
const sig = () => location.href + '|' + (document.body ? document.body.innerText.length + ':' +
  document.body.innerText.slice(0, 2000) : '') + '|' + performance.getEntriesByType('resource').length;
const say = (el) => el.tagName.toLowerCase() + ' "' + ((/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) ? '' : spaced(el)) ||
  textOf(el) || fieldText(el)[0] || '').replace(/\s+/g, ' ').slice(0, 60) + '"';
const covered = (el) => {
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return null;
  const top = document.elementFromPoint(x, y);
  if (!top || top === el || el.contains(top) || top.contains(el)) return null;
  if (el.labels && [...el.labels].some((l) => l === top || l.contains(top))) return null;
  return top;
};
const lum = (c) => {
  const m = String(c).match(/rgba?\(([^)]+)\)/);
  if (!m) return null;
  const p = m[1].split(/[,\s/]+/).filter(Boolean).map(Number);
  if (p.length > 3 && p[3] < 0.5) return null;
  const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(p[0]) + 0.7152 * f(p[1]) + 0.0722 * f(p[2]);
};
const bgOf = (el) => {
  for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
    const cs = getComputedStyle(e);
    if (cs.backgroundImage && cs.backgroundImage !== 'none') return null;   // text on a picture: can't tell
    const l = lum(cs.backgroundColor);
    if (l !== null) return l;
  }
  return lum('rgb(255,255,255)');
};
window.__bubs = {
  click(want) {
    let el = pick(clickables(), want, clickNames), how = '';
    if (!el) el = pick(fields().filter((e) => /checkbox|radio/.test(e.type)), want, fieldText);
    const last = window.__bubsLastField;
    if (!el && last && last.isConnected && sender(last.form)) {
      // The journey filled in a form and then named its button with a word it guessed ("Book" for
      // "Confirm my spot"): the form has one button that sends it, so that is the one a person presses.
      el = sender(last.form);
      how = ' (the button that sends the form; the journey called it "' + want + '")';
    }
    if (!el) return { ok: false, cause: 'test', detail: 'nothing to click that says "' + want + '"', options: [...new Set(clickables().map(textOf).filter(Boolean))].slice(0, 25) };
    el.scrollIntoView({ block: 'center', inline: 'center' });
    const over = covered(el);
    if (over) return { ok: false, cause: 'app', detail: say(el) + ' is covered by ' + say(over) + ', so a person can\'t tap it' };
    if (el.disabled) return { ok: false, cause: 'test', detail: say(el) + ' is disabled (it may need fields filled in first)' };
    const form = el.form || (el.closest && el.closest('form'));
    const sends = !!form && sender(form) === el;
    if (sends && !form.checkValidity()) {
      const bad = [...form.elements].find((e) => e.willValidate && !e.checkValidity());
      return { ok: false, cause: 'test', detail: 'the form wasn\'t sent: the browser says ' + (bad ? say(bad) + ': ' + bad.validationMessage : 'a field is not filled in right') +
               '. The journey\'s made-up details may not fit what the field asks for' };
    }
    window.__bubsBefore = sends ? sig() : null;
    window.__bubsSent = say(el);
    el.click();
    return { ok: true, sends, detail: 'clicked ' + say(el) + how };
  },
  changed() {
    // After pressing a form's send button on the same page: did anything happen at all?
    return window.__bubsBefore == null || sig() !== window.__bubsBefore;
  },
  fill(want, value) {
    const el = pick(fields(), want, fieldText);
    if (!el) return { ok: false, cause: 'test', detail: 'no field called "' + want + '"', options: fields().map((e) => fieldText(e)[0]).filter(Boolean).slice(0, 25) };
    el.scrollIntoView({ block: 'center' });
    el.focus();
    window.__bubsLastField = el;
    if (el.tagName === 'SELECT') {
      const o = [...el.options].find((o) => norm(o.text) === norm(value) || norm(o.value) === norm(value)) ||
        [...el.options].find((o) => norm(o.text).includes(norm(value)));
      if (!o) return { ok: false, cause: 'test', detail: say(el) + ' has no option "' + value + '"', options: [...el.options].map((o) => o.text).slice(0, 25) };
      el.value = o.value;
    } else if (/checkbox|radio/.test(el.type)) {
      el.checked = !/^(no|false|off|0|)$/i.test(String(value));
    } else {
      const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, String(value));
    }
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return { ok: true, detail: 'filled ' + say(el) };
  },
  see(want) {
    const text = document.body ? document.body.innerText : '';
    const ok = words(text).includes(words(want)) || (squash(want).length > 3 && squash(text).includes(squash(want)));
    return { ok, detail: ok ? 'the page shows "' + want + '"' : 'the page does not show "' + want + '"',
             excerpt: ok ? '' : norm(text).slice(0, 400) };
  },
  shows(quote) {
    return !!words(quote) && words(document.body ? document.body.innerText : '').includes(words(quote));
  },
  text() {
    return norm(document.body ? document.body.innerText : '').slice(0, 3000);
  },
  signals() {
    // What only the app can cause: script errors, and requests to this app that failed on the server.
    const bad = [];
    try {
      for (const r of performance.getEntriesByType('resource')) {
        const u = new URL(r.name);
        if (r.responseStatus >= 500 && u.host === location.host) bad.push(r.responseStatus + ' ' + u.pathname);
      }
      const n = performance.getEntriesByType('navigation')[0];
      if (n && n.responseStatus >= 500) bad.push(n.responseStatus + ' ' + location.pathname);
    } catch (e) {}
    return { errors: (window.__bubsErrors || []).slice(0, 10), server: bad.slice(0, 10) };
  },
  checks() {
    const out = { errors: (window.__bubsErrors || []).slice(0, 10), status: null, broken_images: [], failed: [],
                  overflow: 0, low_contrast: [] };
    try { const n = performance.getEntriesByType('navigation')[0]; out.status = n && n.responseStatus || null; } catch (e) {}
    try {
      for (const r of performance.getEntriesByType('resource')) {
        const u = new URL(r.name);
        if (r.responseStatus >= 400 && u.host === location.host && u.pathname !== '/favicon.ico') out.failed.push(r.responseStatus + ' ' + u.pathname);
      }
    } catch (e) {}
    const failedPaths = out.failed.map((f) => f.split(' ')[1]);
    for (const img of document.images) {
      if (!(img.complete && img.naturalWidth === 0 && shown(img))) continue;
      let p = img.getAttribute('src') || '';
      try { p = new URL(img.src).pathname; } catch (e) {}
      if (!failedPaths.includes(p)) out.broken_images.push(p);
    }
    const w = document.documentElement.scrollWidth, vw = document.documentElement.clientWidth;
    if (w > vw + 2) out.overflow = w;
    const seen = new Set();
    const walk = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
    let n, looked = 0;
    while ((n = walk.nextNode()) && looked < 400) {
      const t = n.textContent.trim();
      const el = n.parentElement;
      if (!t || !el || seen.has(el) || !shown(el)) continue;
      seen.add(el); looked++;
      const cs = getComputedStyle(el);
      const fg = lum(cs.color), bg = bgOf(el);
      if (fg === null || bg === null) continue;
      const ratio = (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05);
      const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight) >= 700;
      const need = size >= 24 || (bold && size >= 18.66) ? 3 : 4.5;
      if (ratio < need && out.low_contrast.length < 8) out.low_contrast.push({ text: t.slice(0, 50), ratio: Math.round(ratio * 100) / 100, need });
    }
    out.failed = out.failed.slice(0, 10); out.broken_images = out.broken_images.slice(0, 10);
    return out;
  },
  map() {
    const links = [];
    for (const a of document.querySelectorAll('a[href]')) {
      try { const u = new URL(a.href, location.href); if (u.host === location.host) links.push(u.pathname + u.search); } catch (e) {}
    }
    const heads = [...document.querySelectorAll('h1,h2,h3')].filter(shown).map((h) => norm(h.innerText)).filter(Boolean);
    return { title: document.title, path: location.pathname + location.search,
             headings: [...new Set(heads)].slice(0, 12),
             clickables: [...new Set(clickables().map(textOf).filter(Boolean))].slice(0, 40).map((s) => s.slice(0, 60)),
             fields: fields().slice(0, 25).map((e) => ({ name: (fieldText(e)[0] || '').slice(0, 50), type: e.type || e.tagName.toLowerCase() })),
             forms: [...document.forms].filter(shown).slice(0, 5).map((f) => ({ fields: fields().filter((e) => e.form === f).map((e) => (fieldText(e)[0] || '').slice(0, 50)).slice(0, 12),
                                                                            send: sender(f) ? textOf(sender(f)).slice(0, 60) : '' })),
             links: [...new Set(links)].slice(0, 40) };
  },
};
return true;
})()
"""


# ------------------------------------------------------------------ the test

STEP_KINDS = ("go", "click", "fill", "choose", "see", "not_see", "screen")


def clean_journeys(raw):
    """Journeys from a model, as Bubs will run them: only known step kinds, short text, a few of each."""
    if isinstance(raw, str):
        m = re.search(r"\{.*\}|\[.*\]", raw, re.S)
        try:
            raw = json.loads(m.group(0)) if m else None
        except ValueError:
            raw = None
    if isinstance(raw, dict):
        raw = raw.get("journeys")
    out = []
    for j in raw if isinstance(raw, list) else []:
        if not isinstance(j, dict) or not isinstance(j.get("steps"), list):
            continue
        steps = []
        for s in j["steps"][:MAX_STEPS]:
            if not isinstance(s, dict):
                continue
            kind = next((k for k in STEP_KINDS if k in s), None)
            if not kind:
                continue
            step = {kind: str(s[kind])[:200]}
            if kind in ("fill", "choose"):
                step["with"] = str(s.get("with", s.get("value", s.get("option", ""))))[:200]
            steps.append(step)
        if steps:
            screen = "desktop" if str(j.get("screen", "")).lower() == "desktop" else "phone"
            out.append({"name": str(j.get("name") or f"Journey {len(out) + 1}")[:80], "screen": screen, "steps": steps})
        if len(out) >= MAX_JOURNEYS:
            break
    return out


def describe_step(s):
    k = next(iter(s))
    if k == "go":
        return f"Open {s['go']}"
    if k == "click":
        return f"Tap \u201c{s['click']}\u201d"
    if k in ("fill", "choose"):
        return f"Put \u201c{s['with']}\u201d in \u201c{s[k]}\u201d"
    if k == "see":
        return f"See \u201c{s['see']}\u201d"
    if k == "not_see":
        return f"Not see \u201c{s['not_see']}\u201d"
    return f"Use a {s['screen']} screen"


class Tester:
    """Runs the browser test against an app on 127.0.0.1:port and writes the report to out_dir."""

    def __init__(self, port, out_dir, browser=None, deadline=TOTAL_SECONDS, should_stop=None, repair=None):
        self.base = f"http://127.0.0.1:{int(port)}"
        self.out_dir, self.browser = out_dir, browser
        self.repair, self.repairs = repair, 0
        self.known = {"/"}                 # paths Bubs found links to, or reached by clicking
        self.surveyed = set()              # pages Bubs' own checks opened
        self.deadline = time.monotonic() + deadline
        self.should_stop = should_stop or (lambda: False)
        self.shots = 0
        self.look = None          # the project's look sheet (lookkit.load), for the look check
        os.makedirs(out_dir, exist_ok=True)

    # -- low level
    @property
    def d(self):
        return self.browser.driver

    def _left(self):
        if self.should_stop():
            raise BrowserError("the run was stopped")
        if time.monotonic() > self.deadline:
            raise BrowserError("the browser test ran out of time")

    def settle(self):
        """Wait for the page to finish loading after a step (a navigation swaps the page under us)."""
        time.sleep(0.4)
        end = time.monotonic() + STEP_SECONDS
        while time.monotonic() < end:
            try:
                if self.d.eval("document.readyState") == "complete":
                    self.d.eval(HELPER)
                    time.sleep(0.25)
                    return True
            except BrowserError:
                pass
            time.sleep(0.25)
        return False

    def call(self, js):
        for _ in range(3):
            try:
                self.d.eval(HELPER)
                return self.d.eval(js)
            except BrowserError as e:
                last = e
                time.sleep(0.4)
        raise last

    def shot(self, label):
        self.shots += 1
        name = f"{self.shots:02d}-{re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')[:40] or 'page'}.png"
        try:
            data = self.d.shot()
        except BrowserError:
            return None
        with open(os.path.join(self.out_dir, name), "wb") as f:
            f.write(data)
        return name

    def open(self, path):
        path = "/" + str(path or "/").lstrip("/")
        if "://" in path or path.startswith("//"):
            raise BrowserError(f"{path} is not a page of this app")
        self.d.go(self.base + path)
        self.settle()

    # -- Bubs' own look at every page it can reach
    def survey(self):
        """Open the start page and the pages its links reach (up to MAX_PAGES), on a phone and a desktop screen."""
        pages, todo, seen, maps, shapes = [], ["/"], set(), [], set()
        while todo and len(pages) < MAX_PAGES:
            self._left()
            path = todo.pop(0)
            key = path.split("#")[0]
            if key in seen or RISKY.search(key) or _shape(key) in shapes:
                continue                # /class/1 and /class/2 are one page to look at: see another instead
            seen.add(key)
            shapes.add(_shape(key))
            self.surveyed.add(key)
            page = {"path": path, "problems": [], "notes": []}
            for vp in (PHONE, DESKTOP):
                self.d.viewport(vp)
                try:
                    self.open(path)
                except BrowserError as e:
                    page["problems"].append(f"didn't open: {e}")
                    break
                c = self.call("window.__bubs.checks()") or {}
                try:        # the look check (lookkit.py, 2.0.0b51): notes only, never a failure of the app
                    page["notes"] += lookkit.notes(self.call(lookkit.probe(self.look)), vp["name"], key, self.look)
                except BrowserError:
                    pass
                page[f"{vp['name']}_shot"] = self.shot(f"{'home' if path == '/' else path} {vp['name']}")
                if vp is PHONE:
                    m = self.call("window.__bubs.map()") or {}
                    maps.append(m)
                    page["title"] = m.get("title") or ""
                    for link in m.get("links") or []:
                        self.known.add(link.split("#")[0])
                        self.known.add(link.split("#")[0].split("?")[0])
                        if link.split("#")[0] not in seen and link not in todo:
                            todo.append(link)
                    if c.get("status") and c["status"] >= 400:
                        page["problems"].append(f"the page answered HTTP {c['status']}")
                    for e in c.get("errors") or []:
                        page["problems"].append(f"error in the page: {e}")
                    for f_ in c.get("failed") or []:
                        page["problems"].append(f"a file it needs failed to load: {f_}")
                    for img in c.get("broken_images") or []:
                        page["problems"].append(f"a picture doesn't show: {img}")
                    if c.get("overflow"):
                        page["problems"].append(f"on a phone the page is {c['overflow']} px wide for a "
                                                f"{PHONE['width']} px screen, so it scrolls sideways")
                    for lc in c.get("low_contrast") or []:
                        page["notes"].append(f"hard to read: \u201c{lc['text']}\u201d has contrast {lc['ratio']}:1 "
                                             f"(needs {lc['need']}:1)")
            pages.append(page)
        return pages, maps

    # -- the journeys
    def _ask(self, ask):
        """The model's help with a step the journey's words didn't fit (the planner guessed them): it picks from
        what is really on the page, and Bubs checks its pick is there. None when there is no help left."""
        if not self.repair or self.repairs >= MAX_REPAIRS:
            return None
        self.repairs += 1
        try:
            got = self.repair(ask)
        except Exception:                   # no help is never a reason to lose the test
            return None
        return got if isinstance(got, dict) else None

    def _do(self, kind, s, journey_name):
        """One click, fill or choose; when its words aren't on the page, once more with the words that are."""
        js = (f"window.__bubs.click({json.dumps(s['click'])})" if kind == "click" else
              f"window.__bubs.fill({json.dumps(s[kind])}, {json.dumps(s['with'])})")
        r = self.call(js) or {}
        if r.get("ok") or r.get("cause") != "test" or not r.get("options"):
            return r
        want = s[kind] if kind == "click" else (s["with"] if "has no option" in r.get("detail", "") else s[kind])
        got = self._ask({"kind": "option" if "has no option" in r.get("detail", "") else kind, "want": want,
                         "options": r["options"], "journey": journey_name, "step": describe_step(s)})
        pick = str((got or {}).get("pick") or "").strip()
        if not pick or not any(_words(pick) == _words(o) for o in r["options"]):
            return r                        # nothing fits, or the model named something that isn't there
        if kind == "click":
            r2 = self.call(f"window.__bubs.click({json.dumps(pick)})") or {}
        elif "has no option" in r.get("detail", ""):
            r2 = self.call(f"window.__bubs.fill({json.dumps(s[kind])}, {json.dumps(pick)})") or {}
        else:
            r2 = self.call(f"window.__bubs.fill({json.dumps(pick)}, {json.dumps(s['with'])})") or {}
        if r2.get("ok"):
            r2["detail"] = (r2.get("detail", "") + f" (the journey said \u201c{want}\u201d; this is the page's own "
                            "word for it)")
        return r2

    def _see(self, kind, want, journey_name, step):
        r = None
        end = time.monotonic() + SEE_SECONDS     # a page that updates by script gets a moment
        while True:
            r = self.call(f"window.__bubs.see({json.dumps(want)})") or {}
            if bool(r.get("ok")) == (kind == "see") or time.monotonic() > end:
                break
            time.sleep(0.4)
        ok = bool(r.get("ok")) if kind == "see" else not r.get("ok")
        row = {"ok": ok, "detail": r.get("detail", "") if kind == "see" or not ok else
               f"the page doesn't show \u201c{want}\u201d", "cause": "" if ok else "app" if kind == "not_see" else "test"}
        if not ok and r.get("excerpt"):
            row["page_text"] = r["excerpt"]
        if ok or kind != "see":
            return row
        # The words to see were a guess too ("You're booked" where the page says "Your spot is confirmed").
        # The model reads the page and must quote it; Bubs only takes a quote the page really shows.
        got = self._ask({"kind": "see", "want": want, "page_text": self.call("window.__bubs.text()") or "",
                         "journey": journey_name, "step": step}) or {}
        verdict, quote = str(got.get("verdict") or "").lower(), str(got.get("quote") or "").strip()[:200]
        if verdict in ("worked", "failed") and quote and self.call(f"window.__bubs.shows({json.dumps(quote)})"):
            if verdict == "worked":
                return {"ok": True, "cause": "", "detail": f"the page shows \u201c{quote}\u201d (the journey expected "
                        f"\u201c{want}\u201d)"}
            row.update(cause="app", detail=f"the page shows \u201c{quote}\u201d, so it didn't work (the journey "
                       f"expected \u201c{want}\u201d)")
        return row

    def journey(self, j):
        """Run one journey. Its result is "passed", "failed" (the app did something wrong: a page error, a
        server error, a button that does nothing, a covered control, an error message) or "unsure" (Bubs'
        test couldn't find its way, such as a guessed button name, so it says nothing about the app)."""
        res = {"name": j["name"], "screen": j["screen"], "ok": True, "result": "passed", "steps": [], "shot": None}
        self.d.viewport(DESKTOP if j["screen"] == "desktop" else PHONE)
        steps = j["steps"] if next(iter(j["steps"][0])) == "go" else [{"go": "/"}] + j["steps"]
        seen_errors, seen_server = set(), set()
        signals = []

        def watch():
            try:
                sg = self.call("window.__bubs.signals()") or {}
            except BrowserError:
                return
            for e in sg.get("errors") or []:
                if e not in seen_errors:
                    seen_errors.add(e)
                    signals.append(f"error in the page: {e}")
            for e in sg.get("server") or []:
                if e not in seen_server:
                    seen_server.add(e)
                    signals.append(f"the app answered {e.split(' ', 1)[0]} (a server error) for {e.split(' ', 1)[-1]}")
        try:
            for s in steps:
                self._left()
                kind = next(iter(s))
                row = {"step": describe_step(s), "ok": True, "detail": ""}
                if kind == "go":
                    self.open(s["go"])
                    c = self.call("window.__bubs.checks()") or {}
                    path = "/" + str(s["go"]).lstrip("/")
                    if c.get("status") and c["status"] >= 400:
                        known = path.split("#")[0] in self.known or c["status"] >= 500
                        row.update(ok=False, cause="app" if known else "test",
                                   detail=f"the page answered HTTP {c['status']}" + ("" if known else
                                          ": no page Bubs found links to this address, so the journey may have "
                                          "guessed it"))
                    else:
                        row["detail"] = "opened"
                    before = len(signals)
                    watch()
                    if path.split("#")[0] in self.surveyed:
                        del signals[before:]     # Bubs' page checks already report this page's own errors
                elif kind == "screen":
                    self.d.viewport(DESKTOP if s["screen"] == "desktop" else PHONE)
                elif kind in ("click", "fill", "choose"):
                    try:
                        was = self.d.eval("location.pathname + location.search")
                    except BrowserError:
                        was = None
                    r = self._do(kind, s, j["name"])
                    row.update(ok=bool(r.get("ok")), detail=r.get("detail", ""))
                    if not row["ok"]:
                        row["cause"] = r.get("cause") or "test"
                    if r.get("options") and not row["ok"]:
                        row["options"] = r["options"]
                    before, at = len(signals), None
                    if kind == "click" and r.get("ok"):
                        self.settle()
                        if r.get("sends"):
                            changed, end = False, time.monotonic() + SEND_SECONDS
                            while time.monotonic() < end:
                                try:
                                    changed = bool(self.call("window.__bubs.changed()"))
                                except BrowserError:
                                    changed = True       # the page went away under us: it did something
                                if changed:
                                    break
                                time.sleep(0.4)
                            if not changed:
                                row.update(ok=False, cause="app", detail=r.get("detail", "") + ", and nothing "
                                           "happened: the page didn't change and nothing was sent to the app")
                        try:
                            at = self.d.eval("location.pathname + location.search")
                            self.known.add(at.split("?")[0])
                        except BrowserError:
                            pass
                    watch()
                    if at and at != was and (at in self.surveyed or at.split("?")[0] in self.surveyed):
                        del signals[before:]     # a new page's own errors: Bubs' page checks report those
                else:
                    row.update(self._see(kind, s[kind], j["name"], describe_step(s)))
                if not row.get("cause"):
                    row.pop("cause", None)
                res["steps"].append(row)
                if not row["ok"]:
                    break
            watch()
        except BrowserError as e:
            res["steps"].append({"step": "(the browser)", "ok": False, "cause": "test", "detail": str(e)})
        if all(x["ok"] for x in res["steps"]) and not any(next(iter(s)) == "see" for s in steps):
            res["steps"].append({"step": "(Bubs)", "ok": False, "cause": "test", "detail": "this journey never "
                                 "checked what the page showed at the end, so it can't count as passed"})
        bad = next((x for x in res["steps"] if not x["ok"]), None)
        if bad is None:
            res["result"] = "passed"
        elif bad.get("cause") == "app":
            res["result"] = "failed"
        elif signals:
            # Bubs' test lost its way, but the app also broke on the way: that part is a real fault.
            res["result"] = "failed"
            bad["detail"] += "; on the way the app broke: " + "; ".join(signals[:3])
            bad["cause"] = "app"
        else:
            res["result"] = "unsure"
        res["ok"] = res["result"] == "passed"
        if signals:
            res["errors"] = signals[:5]
        res["shot"] = self.shot(j["name"])
        return res


def _shape(path):
    """A page's address with its ids taken out: /class/12?day=3 and /class/7?day=4 have the same shape."""
    p = path.split("?")[0]
    p = re.sub(r"/(\d+|(?=[^/]*\d)[\w-]{6,})(?=/|$)", "/:id", p)
    q = sorted(set(re.findall(r"[?&]([^=&]+)=", path)))
    return p + ("?" + "&".join(q) if q else "")


def _words(s):
    """Python's twin of the page helper's words(): lower case, punctuation as spaces."""
    return " ".join(re.sub(r"[^\w]+|_", " ", str(s or "").lower()).split())


def run(port, out_dir, plan_journeys=None, should_stop=None, found=None, deadline=TOTAL_SECONDS, repair=None,
        browser=None, probes=None, look=None):
    """The whole browser test against the app on port. plan_journeys(page_maps) -> (journeys, note) is the
    model's part; without it only Bubs' own page checks run. repair(ask) -> dict is the model's help with a
    step whose words aren't on the page (see Tester._ask). browser: one already started, which is left running
    (tests share one). Writes report.json in out_dir and returns it."""
    found = found or find_browser()
    report = {"ran": False, "browser": found and found["name"], "pages": [], "journeys": [], "problems": [],
              "notes": [], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if not found:
        report["detail"] = NO_BROWSER
        _probe(report, port, probes)
        return _write(out_dir, report)
    try:
        with (contextlib.nullcontext(browser) if browser else Browser(found)) as b:
            t = Tester(port, out_dir, b, deadline=deadline, should_stop=should_stop, repair=repair)
            t.look = look
            report["ran"] = True
            pages, maps = t.survey()
            report["pages"] = pages
            journeys, note = ([], "")
            if plan_journeys:
                try:
                    journeys, note = plan_journeys(maps)
                except Exception as e:          # a model that can't plan must not lose the page checks
                    note = f"no journeys: {security.redact(str(e))[:200]}"
            if note:
                report["journeys_note"] = note
            report["forms"] = has_fields(maps)
            for j in journeys:
                if t.should_stop() or time.monotonic() > t.deadline:
                    report["notes"].append("some journeys were not tried: the browser test ran out of time")
                    break
                res = t.journey(j)
                res["sends_form"] = sends_form(j)
                report["journeys"].append(res)
    except BrowserError as e:
        report["detail"] = security.redact(str(e))
    _probe(report, port, probes)
    for p in report["pages"]:
        report["problems"] += [f"{p['path']}: {x}" for x in p["problems"]]
        report["notes"] += [f"{p['path']}: {x}" for x in p["notes"]]
    report["unsure"] = []
    for j in report["journeys"]:
        bad = next((s for s in j["steps"] if not s["ok"]), {})
        if result_of(j) == "failed":
            report["problems"].append(f"journey \u201c{j['name']}\u201d failed at \u201c{bad.get('step')}\u201d: "
                                      f"{bad.get('detail')}")
        elif result_of(j) == "unsure":
            # Not a fault found in the app: Bubs' own test couldn't find its way (a guessed button name, a
            # guessed address). It is never a gap to fix, so Finish doesn't change a working app to suit it.
            report["unsure"].append(f"journey \u201c{j['name']}\u201d couldn't be tested past \u201c{bad.get('step')}"
                                    f"\u201d: {bad.get('detail')}")
    report["passed"] = sum(1 for j in report["journeys"] if result_of(j) == "passed")
    report["failed"] = sum(1 for j in report["journeys"] if result_of(j) == "failed")
    if report["journeys"] and tried_main_job(report) is False:
        lost = any(j.get("sends_form") and result_of(j) == "unsure" for j in report["journeys"])
        report["untried"] = ("the journey that fills in the main form and sends it couldn't find its way, so the "
                             "app's main job (such as booking or ordering) is not confirmed in the browser" if lost else
                             "no journey filled in a form and sent it, so the app's main job (such as booking or "
                             "ordering) was not tried in the browser")
    report["ok"] = report["ran"] and not report["problems"]
    return _write(out_dir, report)


def _probe(report, port, probes):
    """The security check's part (2.0.0b44): after the journeys (so there is data, such as a booking), ask the
    app for its admin pages and lists as a visitor who never signed in. Needs no browser."""
    if not probes:
        return
    try:
        from . import seccheck
        report["security"] = seccheck.probe(port, probes)
    except Exception as e:          # never lose the browser test over it
        report["security"] = {"asked": [], "open": [], "error": f"{type(e).__name__}: {e}"[:200]}


def result_of(j):
    """passed, failed or unsure; reports from before the 30 Dec 2026 fix had only ok, and every miss counted as failed."""
    return j.get("result") or ("passed" if j.get("ok") else "failed")


def _write(out_dir, report):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    return report


def summary(report):
    """The browser test in a few plain lines, for reviews and the final answer."""
    if not report:
        return ""
    if not report.get("ran"):
        return "Browser test: not run (" + (report.get("detail") or "no reason given") + ")." + "".join(
            "\n- " + n for n in report.get("services") or [])
    lines = [f"Browser test in {report.get('browser')} (Bubs clicked through the app itself; screenshots kept): "
             f"{len(report['pages'])} page(s) opened on a phone and a desktop screen, "
             f"{report.get('passed', 0)} of {len(report['journeys'])} journey(s) passed"
             + (f", {len(report['unsure'])} couldn't be tested" if report.get("unsure") else "") + "."]
    for j in report["journeys"]:
        r = result_of(j)
        mark = {"passed": "PASSED", "failed": "FAILED"}.get(r, "COULDN'T TEST")
        bad = next((s for s in j["steps"] if not s["ok"]), None)
        lines.append(f"- {mark}: {j['name']}" + (f" (at \u201c{bad['step']}\u201d: {bad['detail']})" if bad else ""))
    if report.get("unsure"):
        lines.append("- COULDN'T TEST means Bubs' test lost its way (for example it guessed a button's words); it is "
                     "not a fault found in the app. Don't change working buttons, links or text to match it.")
    if report.get("untried"):
        lines.append(f"- NOT TRIED: {report['untried']}. Don't call the main job tested.")
    if report.get("journeys_note"):
        lines.append(f"- {report['journeys_note']}")
    lines += [f"- problem: {p}" for p in report["problems"] if not p.startswith("journey ")][:15]
    lines += [f"- look: {n}" for n in report["notes"]][:8]
    lines += [f"- data: {n}" for n in report.get("services") or []]
    if report.get("detail"):
        lines.append(f"- stopped early: {report['detail']}")
    if report.get("payments_messages"):
        lines.append("- " + services_line(report))
    return "\n".join(lines)


def folder(run_id):
    from .db import home
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(run_id)):
        raise ValueError("bad run id")
    return os.path.join(home(), "browser-tests", run_id)


def load(run_id):
    try:
        with open(os.path.join(folder(run_id), "report.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


JOURNEY_PROMPT = """You test a web app the way its real users would, in a browser. Bubs will do exactly the steps
you write, one by one, and judge each step by what the browser shows, so only use pages, buttons, links and
fields from the map below, or ones an earlier step of the same journey leads to.

Write up to {n} journeys that try the main things the request asked for. The FIRST journey does the main job
of the app from start to end, the way a customer would: fill in its main form with made-up details and send it
(for a booking site: pick a class, fill in the booking form, press the book button, see the confirmation; for a
shop: add to the cart, check out, see the order number). Looking at a form is not trying it: a journey that
doesn't press the button that sends the form doesn't count. If the request lets people undo it (cancel a
booking, remove an item), another journey does that too, then checks the page shows it. Then the owner or admin
side, if there is one: sign in and use one screen. Use made-up test data, never real people. If a sign-in is
needed, use only accounts the README or the team's notes give. Bubs runs the app in a scratch copy, so what
the journeys add is thrown away afterwards.

Reply with JSON only, no other text:
{{"journeys": [{{"name": "Customer orders a coffee", "screen": "phone",
  "steps": [{{"go": "/"}}, {{"click": "Menu"}}, {{"click": "Add to cart"}}, {{"fill": "Name", "with": "Test Customer"}},
            {{"choose": "Table", "with": "T1"}}, {{"click": "Place order"}}, {{"see": "Order confirmed"}}]}}]}}

Step kinds: go (a path on this app), click (the words on a button or link), fill (a field's label, placeholder
or name, with "with"), choose (a drop-down, with "with"), see / not_see (words the page must or must not show).
screen is "phone" or "desktop". End every journey with a "see" step that proves it worked.

Copy the words of buttons, links and fields exactly as the map shows them (a form's "send" is the words on
its button); don't invent shorter or nicer names. For a page the map doesn't show, write the words you expect
and Bubs will match them to the real page. Keep "see" words short and certain, the two or three words that
must be there (such as the class name, or "confirmed"), not a whole sentence you imagine. Made-up details must
fit the field: a phone number with the right number of digits, an email address with an @, a date in the
future. Don't "go" to an address the map doesn't show: get there by clicking, like a person."""

# A step whose words aren't on the page: the model picks from what the page really shows (30 Dec 2026). Bubs checks
# every pick and quote against the page itself, so the model can't make a step pass on its own say-so.
REPAIR_PROMPT = {
    "click": ("A browser test is following a customer journey ({journey}). The step \u201c{step}\u201d wants to tap "
              "\u201c{want}\u201d, but nothing on the page says that. These are the buttons and links the page really "
              "has:\n{options}\nWhich one is the step about? Reply with JSON only: {{\"pick\": \"<its words, copied "
              "exactly>\"}}, or {{\"pick\": \"\"}} when none of them is."),
    "fill": ("A browser test is following a customer journey ({journey}). The step \u201c{step}\u201d wants the field "
             "\u201c{want}\u201d, but no field is called that. These are the fields the page really has:\n{options}\n"
             "Which one is it? Reply with JSON only: {{\"pick\": \"<its name, copied exactly>\"}}, or "
             "{{\"pick\": \"\"}} when none of them is."),
    "option": ("A browser test is following a customer journey ({journey}). The step \u201c{step}\u201d wants to choose "
               "\u201c{want}\u201d, but the drop-down has no such option. Its real options are:\n{options}\nWhich one "
               "is meant (any that fits the journey, if the exact one was only an example)? Reply with JSON only: "
               "{{\"pick\": \"<the option, copied exactly>\"}}, or {{\"pick\": \"\"}} when none fits."),
    "see": ("A browser test is following a customer journey ({journey}). After the steps so far it expected the page to "
            "show \u201c{want}\u201d, which it doesn't. This is all the page shows now:\n{page_text}\n\nDoes the page "
            "show that the journey worked (in other words), that it failed (an error, a refusal), or can't you tell? "
            "Reply with JSON only: {{\"verdict\": \"worked\" | \"failed\" | \"unsure\", \"quote\": \"<the exact words on "
            "the page that show it, copied, at most 15 words>\"}}. Only quote words that are really on the page."),
}


def repair_prompt(ask):
    tmpl = REPAIR_PROMPT.get(ask.get("kind"))
    if not tmpl:
        return None
    opts = security.untrusted("PAGE", "\n".join(f"- {str(o)[:80]}" for o in (ask.get("options") or [])[:25]))
    return tmpl.format(journey=str(ask.get("journey", ""))[:80], step=str(ask.get("step", ""))[:200],
                       want=str(ask.get("want", ""))[:200], options=opts,
                       page_text=security.untrusted("PAGE", str(ask.get("page_text") or "")[:3000]))


def parse_repair(text):
    m = re.search(r"\{.*\}", str(text or ""), re.S)
    try:
        got = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None

# Said to the model once more when its journeys never send a form though the app has fields (the b36 booking
# site's journeys stopped at the booking form, so booking a class, the site's whole point, went untested).
SEND_AGAIN = ("None of these journeys fills in a form and presses the button that sends it, so the app's main "
              "job is still untried. Write them again: the first journey must fill in the main form with made-up "
              "details, press its send or book button, and end with a \"see\" step for the confirmation.")


def sends_form(journey):
    """True when a journey fills a field and then clicks something (the button that sends it)."""
    filled = False
    for s in journey.get("steps") or []:
        k = next(iter(s), None)
        if k in ("fill", "choose"):
            filled = True
        elif k == "click" and filled:
            return True
    return False


def has_fields(maps):
    return any((m or {}).get("fields") for m in maps or [])


def tried_main_job(report):
    """Did any journey that passed send a form? None when the app shows no form at all."""
    if not report.get("forms"):
        return None
    return any(j.get("ok") and j.get("sends_form") for j in report.get("journeys") or [])


# ------------------------------------------------------------------ as a tool Bubs calls at the end of a build

def _static_server(folder_path, look_from=None):
    """A plain local server for a build with no start script but an index.html (a static site). look_from: the
    project folder, when the site sits in a subfolder of it: /look/ is then served from the project's look kit
    too, where the site has no look/ of its own."""
    import functools
    import http.server
    import socketserver

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def translate_path(self, path):
            p = super().translate_path(path)
            if look_from and path.split("?")[0].startswith("/look/") and not os.path.exists(p):
                kit = os.path.realpath(os.path.join(look_from, "look"))
                alt = os.path.realpath(os.path.join(look_from, *path.split("?")[0].lstrip("/").split("/")))
                if alt.startswith(kit + os.sep):
                    return alt
            return p
    class Server(http.server.ThreadingHTTPServer):
        # HTTPServer.server_bind looks up this computer's full name (socket.getfqdn), which can take
        # seconds to minutes where reverse DNS is slow (the macOS CI runners). A local test server needs
        # no name.
        def server_bind(self):
            socketserver.TCPServer.server_bind(self)
            self.server_name, self.server_port = "localhost", self.server_address[1]
    srv = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=folder_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _startable(folder_path):
    scripts = runcheck._scripts(folder_path)
    return bool(scripts and scripts.get("start")) or os.path.isfile(os.path.join(folder_path, "index.html"))


_NOT_APPS = {"node_modules", "look", "dist", "build", "coverage", "venv", ".venv", "__pycache__", "tests", "test"}


def app_root(workspace):
    """The folder Bubs starts for the browser test: the project folder when it has a package.json start script
    or an index.html, else the one subfolder (up to two levels down) that has one. The 1 Jan 2027 paid test
    built its site in yoga/shanti-yoga/, and the test was skipped. None when there is none, or more than one
    (Bubs doesn't guess between two apps)."""
    if not workspace or not os.path.isdir(workspace):
        return None
    if _startable(workspace):
        return workspace
    found, level = [], [workspace]
    for _ in range(2):
        nxt = []
        for d in level:
            try:
                names = sorted(os.listdir(d))
            except OSError:
                continue
            for n in names:
                p = os.path.join(d, n)
                if n.startswith(".") or n in _NOT_APPS or os.path.islink(p) or not os.path.isdir(p):
                    continue
                (found if _startable(p) else nxt).append(p)
        if found:
            return found[0] if len(found) == 1 else None
        level = nxt
    return None


def can_test(workspace):
    """True when Bubs knows how to start what's in the folder, or in one subfolder of it (app_root)."""
    return app_root(workspace) is not None


def not_testable_why(workspace):
    """Why the browser test can't open this build, in plain words (for the answer), or None when it can."""
    if can_test(workspace):
        return None
    return ("there is no start script (package.json) or index.html in the project folder or one subfolder of it, "
            "so Bubs didn't know how to open the build in a browser")


def test_workspace(workspace, run_id, plan_journeys=None, should_stop=None, npm=None, found=None, repair=None,
                   probes=None):
    """Start the build in workspace (npm start, or a static server for a plain site), run the browser test,
    stop it again. The report is kept in folder(run_id)."""
    out_dir = folder(run_id)
    shutil.rmtree(out_dir, ignore_errors=True)
    look_ws = workspace
    workspace = app_root(workspace) or workspace          # a site built in a subfolder is opened there
    scripts = runcheck._scripts(workspace)
    srv = runner = None
    try:
        if scripts and scripts.get("start"):
            runner = runcheck.Runner(workspace, npm=npm)
            if os.path.isfile(os.path.join(workspace, "package.json")) and not os.path.isdir(
                    os.path.join(workspace, "node_modules")) and ((_deps(workspace))):
                inst = runner.run_script("install")
                if not inst.get("ok"):
                    return _write(out_dir, {"ran": False, "detail": "npm install failed, so the app couldn't start: "
                                            + str(inst.get("detail") or inst.get("output") or "")[-300:],
                                            "pages": [], "journeys": [], "problems": [], "notes": []})
            st = runner.start()
            if st.get("started") is None and st.get("missing"):
                # a server the app needs (PostgreSQL) isn't on this computer: not tested, and not a fault found
                return _write(out_dir, {"ran": False, "detail": st.get("detail"), "services": st.get("services") or [],
                                        "pages": [], "journeys": [], "problems": [], "notes": []})
            if not st.get("started"):
                return _write(out_dir, {"ran": False, "detail": "the app didn't start: " + str(st.get("detail")),
                                        "output": st.get("output", ""), "pages": [], "journeys": [],
                                        "problems": ["the app didn't start, so nothing could be tried in a browser"],
                                        "notes": []})
            port = runner.port
        elif os.path.isfile(os.path.join(workspace, "index.html")):
            srv = _static_server(workspace, look_from=look_ws if workspace != look_ws else None)
            port = srv.server_address[1]
        else:
            return _write(out_dir, {"ran": False, "detail": "there is no start script or index.html, so Bubs doesn't "
                                    "know how to open this build", "pages": [], "journeys": [], "problems": [],
                                    "notes": []})
        report = run(port, out_dir, plan_journeys=plan_journeys, should_stop=should_stop, found=found, repair=repair,
                     probes=probes, look=lookkit.load(workspace) or lookkit.load(look_ws))
        if workspace != look_ws:
            report["root"] = os.path.relpath(workspace, look_ws).replace(os.sep, "/")
            _write(out_dir, report)
        if runner is not None and st.get("services"):
            report["services"] = st["services"]     # which database the app had (2.0.0b46)
            _write(out_dir, report)
        return _services_part(look_ws, port, out_dir, report)
    finally:
        if runner is not None:
            runner.stop()
        if srv is not None:
            srv.shutdown()
            srv.server_close()


def _services_part(workspace, port, out_dir, report):
    """Payments and messages (2.0.0b54): with this run's stand-ins up, send each webhook route a notice with a
    wrong signature (a 2xx answer is a hole anyone could use to mark orders paid), and add what the app did
    with the stand-ins (payments created and paid, emails, WhatsApp messages) to the report."""
    from . import standins
    box = standins.active(workspace)
    if box is None or not isinstance(report, dict):
        return report
    try:
        probes = standins.probe_unsigned(f"http://127.0.0.1:{port}", box.services, box=box)
    except Exception:
        probes = []
    for p in probes:
        if p["hole"]:
            report.setdefault("problems", []).append(
                f"/webhooks/{p['service']} accepted a notice with a wrong signature (answered {p['answer']}): "
                "anyone could mark an order paid")
    report["payments_messages"] = {**box.report(), "unsigned_probe": probes}
    return _write(out_dir, report)


def services_line(report):
    s = (report or {}).get("payments_messages")
    if not s:
        return ""
    probe = s.get("unsigned_probe") or []
    held = [p["service"] for p in probe if not p["hole"] and p.get("answer")]
    holes = [p["service"] for p in probe if p["hole"]]
    return ("Payments and messages (local stand-ins, test mode, nothing real sent): "
            f"{s.get('payments_created', 0)} payment(s) started, {s.get('payments_paid', 0)} paid, "
            f"{s.get('emails', 0)} email(s), {s.get('whatsapp', 0)} WhatsApp message(s). "
            + (f"Refused a wrongly signed notice: {', '.join(held)}. " if held else "")
            + (f"ACCEPTED a wrongly signed notice: {', '.join(holes)}. " if holes else "")
            + (f"Stand-in refused: {'; '.join(s['refused'][:3])}." if s.get("refused") else ""))


def _deps(workspace):
    try:
        with open(os.path.join(workspace, "package.json"), encoding="utf-8") as f:
            pkg = json.load(f) or {}
        return bool(pkg.get("dependencies") or pkg.get("devDependencies"))
    except (OSError, ValueError, AttributeError):
        return False


def register(registry, workspace):
    """The browser test as a tool that only Bubs calls (roles don't see it), at the end of a build run with
    running code on. Its level is "external": how often it asks is the run's run_check_ask choice."""
    from .tools import Tool
    jobs = {}

    def fn(run=None):
        job = jobs.pop(run, None) or {}
        ws = workspace() if callable(workspace) else workspace
        report = test_workspace(ws, run, plan_journeys=job.get("plan"), should_stop=job.get("stop"),
                                npm=job.get("npm"), found=job.get("browser"), repair=job.get("repair"),
                                probes=job.get("probes"))
        return {k: report.get(k) for k in ("ran", "ok", "browser", "passed", "detail")} | {
            "journeys": len(report.get("journeys") or []), "problems": len(report.get("problems") or []),
            "unsure": len(report.get("unsure") or [])}
    tool = Tool("browser_test", "Open the app this run built in a browser on this computer (headless, a new empty "
                "profile, local pages only), try what a customer would do, and keep screenshots. It starts the "
                "app first", {"type": "object", "properties": {"run": {"type": "string"}}}, "external", fn)
    tool.hidden = True
    tool.run_tool = True
    tool.jobs = jobs
    registry.register(tool)
    return tool


def register_team(registry, runner):
    """try_in_browser: the tester (and the critic) walk one journey through the app they started with
    start_app_for_testing, in a real browser, instead of judging it by reading the code (b38; the b36 QA
    reported two "major bugs" it found by reading). Offered only when running code is on."""
    from .tools import Tool

    def fn(steps=None, screen="phone", name="Journey"):
        if not runner.proc or runner.proc.poll() is not None or not runner.port:
            return {"ran": False, "detail": "the app is not running: call start_app_for_testing first"}
        js = clean_journeys([{"name": name, "screen": screen, "steps": steps if isinstance(steps, list) else []}])
        if not js:
            return {"ran": False, "detail": "no steps Bubs can do. Steps look like {\"go\": \"/\"}, {\"click\": "
                    "\"Book\"}, {\"fill\": \"Name\", \"with\": \"Test Person\"}, {\"choose\": \"Class\", "
                    "\"with\": \"Hatha\"}, {\"see\": \"You're booked\"}, {\"not_see\": \"Error\"}"}
        found = find_browser()
        if not found:
            return {"ran": False, "detail": NO_BROWSER}
        with tempfile.TemporaryDirectory(prefix="bubs-try-browser-") as out:
            try:
                with Browser(found) as b:
                    res = Tester(runner.port, out, b, deadline=90).journey(js[0])
            except BrowserError as e:
                return {"ran": False, "detail": security.redact(str(e))[:300]}
        res.pop("shot", None)
        return {"ran": True, "browser": found["name"]} | res

    tool = Tool("try_in_browser", "Walk one journey through the app started with start_app_for_testing, in a "
                "real browser (headless, local pages only), the way a customer would: steps such as "
                "{\"go\": \"/\"}, {\"click\": \"Book\"}, {\"fill\": \"Name\", \"with\": \"Test Person\"}, "
                "{\"choose\": \"Class\", \"with\": \"Hatha\"}, {\"see\": \"You're booked\"}. Says which "
                "step failed and what the page showed",
                {"type": "object", "properties": {
                    "steps": {"type": "array", "items": {"type": "object"}},
                    "screen": {"type": "string"}, "name": {"type": "string"}}, "required": ["steps"]},
                "external", fn)
    tool.run_tool = True
    registry.register(tool)
    return tool
