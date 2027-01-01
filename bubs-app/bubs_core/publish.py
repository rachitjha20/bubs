"""Put it online (app 2.0.0b54): a finished app gets a public address on the user's own hosting account.

Static sites go to Cloudflare (a Worker with static assets, through Cloudflare's documented direct-upload
API, standard library only). Apps with a server go to Fly.io (the official flyctl, building on Fly's own
builder), with a lasting disk for SQLite.

The rules this file keeps:

- Going online is the person's own press. Nothing here is a tool: no role, plan step, schedule or MCP call
  can reach it. Only the web app's and Bubs Desktop's Publish button call it, after a review.
- The review shows exactly what goes: the address, the host, a cost estimate, the files uploaded, the files
  left out (secret files, local databases, .git, dependency folders, what .gitignore names), the secrets the
  app needs (names only) and the security check on exactly those files. Publish is refused when the files
  changed since the review (the review's digest no longer matches).
- A "fix" finding from the security check locks Publish. "Publish anyway" must name every finding.
- Hosting tokens live in the OS keyring or the private keys file (service.env), never in a run, an event, a
  log, a project file, the AI's context or the record of a publish. Host errors are masked before they are
  shown.
- A SQLite app is never sent to a host without a lasting disk; on Fly.io it always gets a volume, and a
  snapshot of it is taken before an update. A failed update puts the previous version back.
"""
import base64
import fnmatch
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import BubsError, keys
from .db import home

# ---------------------------------------------------------------- hosts and prices
PRICES_AS_OF = "2026-12-30"
PRICES = {   # US dollars a month, from the hosts' own pages on PRICES_AS_OF; shown as estimates
    "fly_machine": 2.19,       # shared-cpu-1x 256 MB, Ashburn (iad)
    "fly_volume_gb": 0.15,
    "fly_postgres": 4.00,      # Managed Postgres, Developer plan
    "fly_free_usage": 5.00,    # the Free plan's included usage a month (card added)
}
PRICE_SOURCES = {
    "cloudflare": "https://developers.cloudflare.com/workers/static-assets/direct-upload/",
    "fly": "https://fly.io/pricing",
}
HOSTS = {
    "cloudflare": {"label": "Cloudflare", "env": "CLOUDFLARE_API_TOKEN", "for": "static sites",
                   "token_page": "https://dash.cloudflare.com/profile/api-tokens",
                   "token_help": "Make an API token with only \"Workers Scripts: Edit\" on your account."},
    "fly": {"label": "Fly.io", "env": "FLY_API_TOKEN", "for": "apps with a server, SQLite or PostgreSQL",
            "token_page": "https://fly.io/user/personal_access_tokens",
            "token_help": "Make an org deploy token in your Fly.io dashboard (Tokens), or run: fly tokens create org"},
}
KEYRING_SERVICE = "bubs-hosting"
CF_API = "https://api.cloudflare.com/client/v4"   # tests point this at a fake host
FLY_REGION = "iad"
FLY_DOMAIN = "fly.dev"
CF_MAX_FILE = 25 * 1024 * 1024
CF_MAX_FILES = 20_000
MAX_UPLOAD_FILES = 5_000
MAX_UPLOAD_BYTES = 300 * 1024 * 1024
NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,46}[a-z0-9])?$")

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".cache",
             ".next", ".bubs", ".idea", ".vscode", ".DS_Store"}
DB_EXT = (".db", ".sqlite", ".sqlite3", ".db-journal", ".db-wal", ".db-shm")
SECRET_FILES = ("*.pem", "*.key", "id_rsa", "id_ed25519", "*.p12", "*.pfx", ".npmrc", ".pypirc", ".netrc",
                "credentials.json", "service-account*.json", "*.kdbx")


# ---------------------------------------------------------------- tokens
def _keyring():
    return keys._keyring()


def token(host, env=None):
    """The host's token, or None. Read at the moment it is needed and never kept anywhere else."""
    h = HOSTS.get(host)
    if not h:
        return None
    env = os.environ if env is None else env
    if env.get(h["env"]):
        return env[h["env"]]
    kr = _keyring()
    if kr is not None:
        try:
            return kr.get_password(KEYRING_SERVICE, host)
        except Exception:
            return None
    return None


def where(host, env=None):
    """Where the token would come from, for the screen. Never the token."""
    h = HOSTS[host]
    env = os.environ if env is None else env
    if env.get(h["env"]):
        return "keys file" if h["env"] in _file_names() else f"environment variable {h['env']}"
    kr = _keyring()
    if kr is not None:
        try:
            if kr.get_password(KEYRING_SERVICE, host):
                return "OS keyring"
        except Exception:
            pass
    return "missing"


_loaded_from_file = set()


def _file_names():
    return _loaded_from_file


def remember_loaded(names):
    """service.load_env_file tells us which names came from the keys file, so where() can say so."""
    _loaded_from_file.update(n for n in names if n in {h["env"] for h in HOSTS.values()})


def _check_token(raw):
    if not isinstance(raw, str):
        raise BubsError("paste the token as text")
    t = raw.strip()
    if not t or len(t) > 4000 or any(c.isspace() for c in t) or not t.isprintable():
        raise BubsError("that doesn't look like a hosting token (one line, no spaces)")
    return t


def store_token(host, raw, environ=None):
    """Save a token: the OS keyring when there is one, else the private keys file. Returns where it went."""
    if host not in HOSTS:
        raise BubsError(f"unknown host {host!r}")
    t = _check_token(raw)
    environ = os.environ if environ is None else environ
    kr = _keyring()
    if kr is not None:
        try:
            kr.set_password(KEYRING_SERVICE, host, t)
            environ.pop(HOSTS[host]["env"], None)
            return "OS keyring"
        except Exception:
            pass
    from . import service
    path = service.env_file()
    write_env(path, HOSTS[host]["env"], t)
    environ[HOSTS[host]["env"]] = t
    _loaded_from_file.add(HOSTS[host]["env"])
    return "keys file"


def forget_token(host, environ=None):
    if host not in HOSTS:
        raise BubsError(f"unknown host {host!r}")
    environ = os.environ if environ is None else environ
    name = HOSTS[host]["env"]
    environ.pop(name, None)
    kr = _keyring()
    if kr is not None:
        try:
            kr.delete_password(KEYRING_SERVICE, host)
        except Exception:
            pass
    from . import service
    path = service.env_file()
    if os.path.exists(path):
        write_env(path, name, None)
    _loaded_from_file.discard(name)
    _accounts_cache().pop(host, None)
    _save_accounts()


def write_env(path, name, value):
    """Set (or with value None remove) one NAME=value line in the keys file, keeping the rest. The new file is
    made private (600) before anything is written to it, then renamed over the old one."""
    old = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
    out, done = [], False
    for line in old.splitlines():
        t = line.strip()
        t = t[7:].strip() if t.startswith("export ") else t
        if "=" in t and t.split("=", 1)[0].strip() == name:
            if value is not None and not done:
                out.append(f"{name}={value}")
                done = True
            continue
        out.append(line)
    if value is not None and not done:
        out.append(f"{name}={value}")
    text = "\n".join(out) + ("\n" if out else "")
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, f".service.env.{os.getpid()}.part")
    if os.path.exists(tmp):
        os.remove(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    if os.name != "nt":
        os.chmod(path, 0o600)


def mask(text, extra=()):
    """Take every hosting token and anything shaped like a key out of text that came back from a host."""
    from . import security
    out = security.redact(str(text or ""))
    for host in HOSTS:
        t = token(host)
        if t:
            out = out.replace(t, "[token hidden]")
    for t in extra:
        if t and len(t) >= 6:
            out = out.replace(t, "[secret hidden]")
    out = re.sub(r"(FlyV1\s+)?fm\d_[A-Za-z0-9_+/=-]{20,}", "[token hidden]", out)
    out = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{16,}", r"\1[token hidden]", out)
    return out


# ---------------------------------------------------------------- state kept on disk (no secrets)
def _dir():
    d = os.path.join(home(), "publish")
    os.makedirs(d, exist_ok=True)
    return d


_lock = threading.RLock()
_accounts = None


def _accounts_cache():
    global _accounts
    if _accounts is None:
        p = os.path.join(_dir(), "accounts.json")
        try:
            with open(p, encoding="utf-8") as f:
                _accounts = json.load(f)
        except (OSError, ValueError):
            _accounts = {}
    return _accounts


def _save_accounts():
    with open(os.path.join(_dir(), "accounts.json"), "w", encoding="utf-8") as f:
        json.dump(_accounts_cache(), f)


def _write_json(path, data):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def record_path(pid):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", pid or ""):
        raise BubsError("bad project id")
    return os.path.join(_dir(), f"{pid}.json")


def state(pid):
    """What is online for a project, and its publish history (newest first)."""
    with _lock:
        try:
            with open(record_path(pid), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"project": pid, "online": None, "job": None, "history": []}


def _save_state(pid, st):
    with _lock:
        st["history"] = st.get("history", [])[:50]
        _write_json(record_path(pid), st)


def hosting():
    """The hosts and whether each is connected, for Settings. Names and places only."""
    out = []
    acc = _accounts_cache()
    for h, info in HOSTS.items():
        w = where(h)
        out.append({"host": h, "label": info["label"], "for": info["for"], "token": w,
                    "connected": w != "missing", "account": (acc.get(h) or {}).get("name") if w != "missing" else None,
                    "token_page": info["token_page"], "token_help": info["token_help"],
                    "tool": fly_tool_status() if h == "fly" else None})
    return out


# ---------------------------------------------------------------- HTTP (Cloudflare and checks)
class HostError(BubsError):
    pass


def _http(method, url, tok, body=None, headers=None, timeout=60):
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/json", "User-Agent": "bubs-app"}
    h.update(headers or {})
    data = body
    if isinstance(body, (dict, list)):
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    except (urllib.error.URLError, OSError) as e:
        raise HostError(f"couldn't reach the host: {mask(getattr(e, 'reason', e))}")
    try:
        doc = json.loads(raw or b"{}")
    except ValueError:
        doc = {"raw": raw[:500].decode("utf-8", "replace")}
    return code, doc


def _cf_errors(doc):
    errs = doc.get("errors") if isinstance(doc, dict) else None
    if errs:
        return "; ".join(mask(f"{e.get('code', '')} {e.get('message', '')}".strip()) for e in errs[:3])
    return mask(json.dumps(doc)[:300])


def _cf(method, path, tok, body=None, ok=(200,), headers=None):
    code, doc = _http(method, CF_API + path, tok, body, headers)
    if code not in ok:
        raise HostError(f"Cloudflare said {code}: {_cf_errors(doc)}")
    return doc


# ---------------------------------------------------------------- connecting an account
def connect(host, raw_token=None, account_id=None, runner=None):
    """Save a token (when given) and check it with one read-only call. Returns the account name."""
    if host not in HOSTS:
        raise BubsError(f"unknown host {host!r}")
    if raw_token is not None:
        store_token(host, raw_token)
    tok = token(host)
    if not tok:
        raise BubsError(f"no {HOSTS[host]['label']} token yet")
    if host == "cloudflare":
        info = _cf_account(tok, account_id)
    else:
        info = _fly_account(tok, runner)
    with _lock:
        _accounts_cache()[host] = info
        _save_accounts()
    return {"host": host, "account": info.get("name"), "token": where(host)}


def _cf_account(tok, account_id=None):
    if account_id is not None and not re.fullmatch(r"[0-9a-f]{32}", str(account_id)):
        raise BubsError("a Cloudflare account ID is 32 letters and digits (it's on your dashboard's right side)")
    if not account_id:
        doc = _cf("GET", "/accounts?per_page=5", tok)
        accounts = doc.get("result") or []
        if len(accounts) != 1:
            raise BubsError("the token sees " + ("no account" if not accounts else "more than one account")
                            + ": add your account ID")
        account_id, name = accounts[0]["id"], accounts[0].get("name") or "your account"
    else:
        doc = _cf("GET", f"/accounts/{account_id}", tok)
        name = (doc.get("result") or {}).get("name") or "your account"
    sub = None
    try:
        sub = (_cf("GET", f"/accounts/{account_id}/workers/subdomain", tok).get("result") or {}).get("subdomain")
    except HostError:
        pass
    return {"id": account_id, "name": name, "subdomain": sub}


# ---------------------------------------------------------------- what the folder holds
def _gitignore(root):
    pats = []
    p = os.path.join(root, ".gitignore")
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and not line.startswith("!"):
                    pats.append(line.lstrip("/").rstrip("/"))
    return pats


def _ignored(rel, pats):
    parts = rel.split("/")
    for pat in pats:
        if "/" in pat:
            if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, pat + "/*") or rel.startswith(pat + "/"):
                return True
        elif any(fnmatch.fnmatch(x, pat) for x in parts):
            return True
    return False


def _why_left_out(rel, name, pats, copy_data):
    if name == ".env" or (name.startswith(".env.") and name not in (".env.example", ".env.sample")):
        return "secret file"
    if any(fnmatch.fnmatch(name, p) for p in SECRET_FILES):
        return "secret file"
    if name.lower().endswith(DB_EXT):
        return None if copy_data and name.lower().endswith((".db", ".sqlite", ".sqlite3")) else "local database"
    if name.startswith(".bubs") or name in ("bubs-notes.md",):
        return "Bubs' own file"
    if name in (".gitignore", ".dockerignore"):
        return None
    if _ignored(rel, pats):
        return "named in .gitignore"
    return None


def scan(root, copy_data=False):
    """Every file under root as (uploaded, left_out). Files outside root (also through links) never count."""
    root = os.path.realpath(root)
    pats = _gitignore(root)
    up, out = [], []
    for d, dirs, files in os.walk(root):
        rel_d = os.path.relpath(d, root).replace(os.sep, "/")
        rel_d = "" if rel_d == "." else rel_d
        keep = []
        for x in sorted(dirs):
            rel = f"{rel_d}/{x}" if rel_d else x
            full = os.path.join(d, x)
            if x in SKIP_DIRS:
                out.append({"path": rel + "/", "why": "git folder" if x == ".git" else
                            ("Bubs' own folder" if x == ".bubs" else "dependencies (the host installs them)"
                             if x in ("node_modules", ".venv", "venv") else "cache")})
            elif os.path.islink(full):
                out.append({"path": rel + "/", "why": "link"})
            elif _ignored(rel, pats):
                out.append({"path": rel + "/", "why": "named in .gitignore"})
            else:
                keep.append(x)
        dirs[:] = keep
        for name in sorted(files):
            rel = f"{rel_d}/{name}" if rel_d else name
            full = os.path.join(d, name)
            if os.path.islink(full):
                real = os.path.realpath(full)
                if not real.startswith(root + os.sep):
                    out.append({"path": rel, "why": "link to a file outside the project"})
                    continue
            why = _why_left_out(rel, name, pats, copy_data)
            if why:
                out.append({"path": rel, "why": why})
                continue
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            up.append({"path": rel, "size": size})
    return up, out


SERVER_HINTS = ("app.py", "main.py", "server.py", "wsgi.py", "asgi.py", "manage.py", "server.js", "app.js",
                "index.js", "server.ts", "main.ts", "requirements.txt", "pyproject.toml", "Dockerfile")


def _read(root, rel, limit=200_000):
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def detect(root, files, tech=None):
    """What kind of app this is: static or server, its language, how it starts, its port and its data."""
    names = {f["path"] for f in files}
    top = {n for n in names if "/" not in n}
    pkg = {}
    if "package.json" in top:
        try:
            pkg = json.loads(_read(root, "package.json"))
        except ValueError:
            pkg = {}
    scripts = pkg.get("scripts") or {}
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    node_server = bool(scripts.get("start")) and not any(k in deps for k in ("vite", "react-scripts", "parcel")) \
        or any(k in deps for k in ("express", "fastify", "koa", "@hono/node-server")) or "server.js" in top
    py_server = bool(top & {"app.py", "main.py", "server.py", "wsgi.py", "asgi.py", "manage.py", "requirements.txt",
                            "pyproject.toml"})
    info = {"kind": "static", "lang": None, "start": None, "port": None, "data": [], "db_dir": None,
            "dockerfile": "Dockerfile" in top, "static_root": None, "notes": []}
    t = (tech or {}).get("parts") if isinstance(tech, dict) else None
    t = t if isinstance(t, dict) else {}
    if py_server or node_server or info["dockerfile"]:
        info["kind"] = "server"
        info["lang"] = "python" if py_server else "node"
        code = ""
        for n in sorted(names):
            if n.endswith((".py", ".js", ".ts", ".mjs", ".cjs")) and len(code) < 600_000:
                code += _read(root, n) + "\n"
        m = re.search(r"(?:port\s*[=:]\s*|\.listen\(\s*|PORT\D{0,40}?\|\|\s*|getenv\([^)]*?,\s*['\"]?)(\d{4,5})", code, re.I)
        info["port"] = int(m.group(1)) if m and 1024 <= int(m.group(1)) <= 65535 else 8080
        if info["lang"] == "python":
            entry = next((e for e in ("app.py", "main.py", "server.py", "wsgi.py") if e in top), None)
            if "manage.py" in top:
                info["start"] = f"python manage.py runserver 0.0.0.0:{info['port']}"
            elif entry and re.search(r"FastAPI\(", _read(root, entry)):
                info["start"] = f"uvicorn {entry[:-3]}:app --host 0.0.0.0 --port {info['port']}"
            elif entry:
                info["start"] = f"python {entry}"
        else:
            info["start"] = "npm start" if scripts.get("start") else "node " + next(
                (e for e in ("server.js", "app.js", "index.js") if e in top), "server.js")
        dbs = [n for n in names if n.lower().endswith((".db", ".sqlite", ".sqlite3"))]
        lits = re.findall(r"""['"]([\w./-]+\.(?:db|sqlite3?))['"]""", code)
        uses_sqlite = bool(re.search(r"\bsqlite3\b|better-sqlite3|\bsqlite\b", code, re.I)) or bool(lits)
        if uses_sqlite or t.get("db") == "sqlite":
            info["data"].append("sqlite")
            where_ = [os.path.dirname(x.lstrip("./")) for x in lits] + [os.path.dirname(x) for x in dbs]
            where_ = [w for w in where_ if w is not None]
            info["db_dir"] = where_[0] if where_ else ""
        if t.get("db") == "postgres" or re.search(r"\bpsycopg|\bpg\b['\"]|asyncpg|postgres(?:ql)?://", code):
            info["data"].append("postgres")
        if t.get("cache") == "redis" or re.search(r"\bredis\b", code, re.I):
            info["data"].append("redis")
    else:
        if "index.html" in top:
            info["static_root"] = ""
        else:
            for d in ("dist", "build", "public", "site", "out"):
                if f"{d}/index.html" in names:
                    info["static_root"] = d
                    break
    return info


def needed_secrets(root, files):
    """Secret names the app reads (from .env.example), never values. DATABASE_URL and REDIS_URL are the host's."""
    names = set()
    for ex in (".env.example", ".env.sample"):
        if any(f["path"] == ex for f in files):
            for line in _read(root, ex).splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    n = line.split("=", 1)[0].replace("export ", "").strip()
                    if re.fullmatch(r"[A-Z][A-Z0-9_]{1,63}", n):
                        names.add(n)
    names -= {"PORT", "HOST", "NODE_ENV", "DATA_DIR", "REDIS_URL", "FLASK_ENV", "DEBUG", "APP_PUBLIC_URL"}
    return sorted(names)


def _stored_secrets(pid):
    """Values the person saved in Services (the payments and messages work, when it is in this version):
    {name: (value, mode)}. Empty when that part of Bubs isn't here. Live values come only after "Go live"."""
    try:
        from . import appsecrets
    except ImportError:
        return {}, {}
    try:
        return appsecrets.values(pid) or {}, appsecrets.modes(pid) or {}
    except Exception:
        return {}, {}


def cost(info, host):
    """The monthly estimate for what Bubs will create, with what it is made of."""
    if host == "cloudflare":
        return {"monthly": 0.0, "parts": [], "text": "Free", "as_of": PRICES_AS_OF, "source": PRICE_SOURCES[host]}
    parts = [("small machine", PRICES["fly_machine"])]
    if "sqlite" in info["data"]:
        parts.append(("1 GB disk", PRICES["fly_volume_gb"]))
    if "postgres" in info["data"]:
        parts.append(("Managed Postgres (Developer)", PRICES["fly_postgres"]))
    total = round(sum(p for _, p in parts), 2)
    return {"monthly": total, "parts": [{"what": w, "monthly": p} for w, p in parts],
            "text": f"About ${total:.2f} a month", "free_usage": PRICES["fly_free_usage"],
            "as_of": PRICES_AS_OF, "source": PRICE_SOURCES[host]}


def slug(name):
    s = re.sub(r"[^a-z0-9-]+", "-", (name or "").lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:40].strip("-")
    return s or "my-app"


def _digest(root, files):
    h = hashlib.sha256()
    for f in files:
        h.update(f["path"].encode() + b"\0")
        with open(os.path.join(root, f["path"]), "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 16), b""):
                h.update(chunk)
        h.update(b"\0")
    return h.hexdigest()[:24]


def _stage(root, files, dest):
    for f in files:
        src = os.path.join(root, f["path"])
        dst = os.path.join(dest, f["path"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)


def security(root, files, checker=None):
    """The b44 security check on exactly the files that would be uploaded."""
    if checker is None:
        try:
            from . import seccheck
            checker = seccheck.check
        except ImportError:
            return {"available": False, "fix": 0, "note": 0, "findings": [],
                    "text": "The security check isn't in this version of Bubs."}
    with tempfile.TemporaryDirectory(prefix="bubs-publish-check-") as tmp:
        _stage(root, files, tmp)
        rep = checker(tmp) or {}
    found = []
    for i, f in enumerate(rep.get("findings") or []):
        found.append({"id": f"f{i + 1}", "level": f.get("level"), "title": mask(f.get("title", "")),
                      "where": f.get("where") or f.get("file"), "line": f.get("line"), "evidence": mask(f.get("evidence", "")),
                      "fix": mask(f.get("fix", ""))})
    fix = sum(1 for f in found if f["level"] == "fix")
    return {"available": True, "fix": fix, "note": len(found) - fix, "findings": found,
            "text": "No problems found" if not found else f"{fix} to fix before publishing" if fix else
            f"{len(found)} to note"}


# ---------------------------------------------------------------- the review
def review(project, name=None, host=None, copy_data=False, checker=None):
    """Everything the person sees before Publish. Changes nothing anywhere."""
    root = project.get("folder")
    if not root or not os.path.isdir(root):
        raise BubsError("this project has no folder to put online")
    files, left_out = scan(root, copy_data=copy_data)
    tech = project.get("tech")
    info = detect(root, files, tech)
    problems = []
    if info["kind"] == "static":
        auto = "cloudflare"
        if info["static_root"] is None:
            problems.append("There is no index.html, so there is no page to show yet.")
        elif info["static_root"]:
            pre = info["static_root"] + "/"
            files = [{"path": f["path"][len(pre):], "size": f["size"]} for f in files if f["path"].startswith(pre)]
            root = os.path.join(root, info["static_root"])
    else:
        auto = "fly"
    host = host or auto
    if host not in HOSTS:
        raise BubsError(f"unknown host {host!r}")
    if host == "cloudflare" and info["kind"] == "server":
        problems.append("This app has a server" + (" and keeps data in SQLite" if "sqlite" in info["data"] else "")
                        + ". Cloudflare here serves static files only, with no lasting disk, so it would lose "
                        "data or not run. Use Fly.io.")
    if host == "fly" and "sqlite" in info["data"] and info["db_dir"] in ("", None):
        problems.append("The SQLite database sits in the project's top folder. Move it into a data folder first "
                        "(for example data/app.db), so it can live on its own disk. Ask Bubs to do it.")
    if host == "fly" and not info["dockerfile"] and not info["start"]:
        problems.append("Bubs couldn't tell how this app starts. Add a start command or a Dockerfile.")
    big = [f["path"] for f in files if host == "cloudflare" and f["size"] > CF_MAX_FILE]
    if big:
        problems.append(f"{len(big)} file(s) are over Cloudflare's 25 MB limit: {', '.join(big[:3])}")
    total = sum(f["size"] for f in files)
    if len(files) > (CF_MAX_FILES if host == "cloudflare" else MAX_UPLOAD_FILES) or total > MAX_UPLOAD_BYTES:
        problems.append("That's more files than Bubs will upload in one go.")
    if not files:
        problems.append("There are no files to upload.")
    st = state(project["id"])
    online = st.get("online")
    nm = slug(name or (online or {}).get("name") or project.get("name"))
    if not NAME.match(nm):
        raise BubsError("the address name can use a to z, 0 to 9 and dashes")
    acc = _accounts_cache().get(host) or {}
    address = (f"https://{nm}.{FLY_DOMAIN}" if host == "fly" else
               f"https://{nm}.{acc['subdomain']}.workers.dev" if acc.get("subdomain") else
               f"https://{nm}.<your-subdomain>.workers.dev")
    sec = security(root, files, checker) if files else {"available": True, "fix": 0, "note": 0, "findings": [],
                                                         "text": "Nothing to check"}
    if not sec["available"]:
        problems.append("The security check isn't available, so Publish needs \"Publish anyway\".")
    changed = None
    if online and online.get("files"):
        before = {f["path"]: f.get("sha") for f in online["files"]}
        now_ = {f["path"]: _sha(root, f["path"]) for f in files}
        changed = sorted([p for p in now_ if before.get(p) != now_[p]] + [p for p in before if p not in now_])
    connected = token(host) is not None
    return {
        "project": project["id"], "host": host, "host_label": HOSTS[host]["label"], "auto_host": auto,
        "connected": connected, "account": acc.get("name") if connected else None,
        "name": nm, "address": address, "kind": info["kind"], "app": {k: info[k] for k in
                                                                         ("lang", "start", "port", "data", "db_dir")},
        "writes_dockerfile": host == "fly" and not info["dockerfile"],
        "cost": cost(info, host), "files": files, "file_count": len(files), "bytes": total,
        "left_out": left_out, "copy_data": bool(copy_data), "secrets": needed_secrets(root, files) if host == "fly" else [],
        "saved_secrets": sorted(n for n in _stored_secrets(project["id"])[0] if n in needed_secrets(root, files)) if host == "fly" else [],
        "service_modes": _stored_secrets(project["id"])[1] if host == "fly" else {},
        "security": sec, "problems": problems, "update": bool(online), "changed": changed,
        "who_can_see": "Anyone with the address",
        "digest": _digest(root, files) + ":" + host + ":" + nm + (":data" if copy_data else ""),
        "can_publish": connected and not problems and sec["available"] and sec["fix"] == 0,
        "_root": root,
    }


def _sha(root, rel):
    h = hashlib.sha256()
    with open(os.path.join(root, rel), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- publish (the person's press)
def start(project, body, checker=None, runner=None, background=True):
    """Check the person's confirmations against a fresh review, then deploy. Returns the job."""
    body = body or {}
    if body.get("confirm") is not True:
        raise BubsError("publishing needs the person's own press of Publish")
    rv = review(project, name=body.get("name"), host=body.get("host"), copy_data=bool(body.get("copy_data")),
                checker=checker)
    if body.get("digest") != rv["digest"]:
        raise BubsError("the files changed since you looked: check the review again")
    if not rv["connected"]:
        raise BubsError(f"connect {rv['host_label']} in Settings, Hosting first")
    blocking = [p for p in rv["problems"] if not p.startswith("The security check isn't available")]
    if blocking:
        raise BubsError(blocking[0])
    if rv["cost"]["monthly"] > 0 and body.get("accept_cost") is not True:
        raise BubsError("tick that you understand this may cost money on your hosting account")
    sec = rv["security"]
    if not sec["available"] or sec["fix"]:
        want = sorted(f["id"] for f in sec["findings"] if f["level"] == "fix") or ["no-check"]
        if sorted(body.get("publish_anyway") or []) != want:
            raise BubsError("the security check found problems: fix them, or confirm \"Publish anyway\" for each one")
    secrets_in = body.get("secrets") or {}
    if not isinstance(secrets_in, dict):
        raise BubsError("secrets must be NAME: value pairs")
    secrets_ = {n: v for n, (v, _mode) in _stored_secrets(project["id"])[0].items() if n in rv["secrets"] and v}
    for n in rv["secrets"]:
        v = secrets_in.get(n)
        if v is not None:
            if not isinstance(v, str) or len(v) > 8000:
                raise BubsError(f"the value for {n} isn't valid")
            if v:
                secrets_[n] = v
    pid = project["id"]
    with _lock:
        st = state(pid)
        if st.get("job") and st["job"].get("status") in ("uploading", "building", "starting", "checking"):
            raise BubsError("this project is already being put online")
        job = {"id": uuid.uuid4().hex[:12], "kind": "update" if rv["update"] else "publish", "host": rv["host"],
               "name": rv["name"], "address": rv["address"], "status": "uploading", "started_at": time.time(),
               "files": rv["file_count"], "bytes": rv["bytes"], "pressed_by": "person", "log": [],
               "publish_anyway": body.get("publish_anyway") or [], "cost": rv["cost"]["monthly"]}
        st["job"] = job
        _save_state(pid, st)
    args = (project, rv, secrets_, job["id"], runner)
    if background:
        threading.Thread(target=_run_job, args=args, daemon=True).start()
    else:
        _run_job(*args)
    return state(pid)["job"]


def _set(pid, jid, **kw):
    with _lock:
        st = state(pid)
        if not st.get("job") or st["job"].get("id") != jid:
            return st
        st["job"].update(kw)
        _save_state(pid, st)
        return st


def _log(pid, jid, line, secrets_=()):
    with _lock:
        st = state(pid)
        if st.get("job") and st["job"].get("id") == jid:
            st["job"]["log"] = (st["job"].get("log") or [])[-40:] + [mask(line, secrets_)[:400]]
            _save_state(pid, st)


def _run_job(project, rv, secrets_, jid, runner):
    pid = project["id"]
    root = rv["_root"]
    try:
        if rv["host"] == "cloudflare":
            out = _deploy_cloudflare(pid, jid, root, rv)
        else:
            out = _deploy_fly(pid, jid, root, rv, secrets_, runner)
        _set(pid, jid, status="checking")
        live = live_check(out["address"])
        with _lock:
            st = state(pid)
            done = {**st["job"], "status": "online", "finished_at": time.time(), "address": out["address"],
                    "live": live}
            st["job"] = done
            st["online"] = {"host": rv["host"], "name": rv["name"], "address": out["address"],
                            "updated_at": time.time(), "files": [{"path": f["path"], "sha": _sha(root, f["path"])}
                                                                 for f in rv["files"]],
                            "extra": out.get("extra") or {}, "cost": rv["cost"]["monthly"], "state": "online"}
            st.setdefault("history", []).insert(0, {k: done.get(k) for k in (
                "id", "kind", "host", "name", "address", "status", "started_at", "finished_at", "files",
                "pressed_by", "publish_anyway")})
            _save_state(pid, st)
    except Exception as e:   # every failure is shown, masked; what was online stays online
        msg = mask(str(e), secrets_.values())
        with _lock:
            st = state(pid)
            job = st.get("job") or {}
            job.update(status="failed", finished_at=time.time(), error=msg,
                       kept=("Your app is still online, on the version from before. Nothing changed for visitors."
                             if st.get("online") else "Nothing was put online."))
            st["job"] = job
            st.setdefault("history", []).insert(0, {k: job.get(k) for k in (
                "id", "kind", "host", "name", "status", "started_at", "finished_at", "error", "pressed_by")})
            _save_state(pid, st)


# ---------------------------------------------------------------- Cloudflare
def _cf_hash(data, path):
    ext = os.path.splitext(path)[1].lstrip(".")
    return hashlib.sha256(base64.b64encode(data) + ext.encode()).hexdigest()[:32]


def _multipart(parts):
    """parts: [(name, filename or None, content type, bytes)] -> (body, content type)."""
    b = "----bubs" + uuid.uuid4().hex
    out = bytearray()
    for name, fn, ctype, data in parts:
        out += f"--{b}\r\n".encode()
        disp = f'form-data; name="{name}"' + (f'; filename="{fn}"' if fn else "")
        out += f"Content-Disposition: {disp}\r\nContent-Type: {ctype}\r\n\r\n".encode()
        out += data + b"\r\n"
    out += f"--{b}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={b}"


def _deploy_cloudflare(pid, jid, root, rv):
    tok = token("cloudflare")
    acc = _accounts_cache().get("cloudflare") or {}
    if not acc.get("id"):
        acc = _cf_account(tok)
        _accounts_cache()["cloudflare"] = acc
        _save_accounts()
    aid, name = acc["id"], rv["name"]
    sub = acc.get("subdomain")
    if not sub:
        # A new Cloudflare account has no workers.dev address until it is picked once in the dashboard.
        # Check before anything is uploaded, so nothing is left half made.
        try:
            sub = (_cf("GET", f"/accounts/{aid}/workers/subdomain", tok).get("result") or {}).get("subdomain")
        except HostError:
            sub = None
        if not sub:
            raise HostError("your Cloudflare account has no workers.dev address yet: open Workers & Pages in the "
                            "Cloudflare dashboard once, pick your subdomain, then press Publish again")
        acc["subdomain"] = sub
        _save_accounts()
    manifest, by_hash = {}, {}
    for f in rv["files"]:
        with open(os.path.join(root, f["path"]), "rb") as fh:
            data = fh.read()
        h = _cf_hash(data, f["path"])
        manifest["/" + f["path"]] = {"hash": h, "size": len(data)}
        by_hash[h] = (f["path"], data)
    _log(pid, jid, f"Sending the list of {len(manifest)} files to Cloudflare")
    doc = _cf("POST", f"/accounts/{aid}/workers/scripts/{name}/assets-upload-session", tok, {"manifest": manifest})
    res = doc.get("result") or {}
    jwt, buckets = res.get("jwt"), res.get("buckets") or []
    done_jwt = jwt
    for i, bucket in enumerate(buckets):
        parts = []
        for h in bucket:
            path, data = by_hash[h]
            ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
            parts.append((h, h, ctype, base64.b64encode(data)))
        body, ctype = _multipart(parts)
        _log(pid, jid, f"Uploading group {i + 1} of {len(buckets)}")
        d = _cf("POST", f"/accounts/{aid}/workers/assets/upload?base64=true", jwt, body, ok=(200, 201, 202),
                headers={"Content-Type": ctype})
        done_jwt = (d.get("result") or {}).get("jwt") or done_jwt
    meta = {"assets": {"jwt": done_jwt, "config": {"html_handling": "auto-trailing-slash",
                                                     "not_found_handling": "404-page"}},
            "compatibility_date": "2026-12-01"}
    body, ctype = _multipart([("metadata", None, "application/json", json.dumps(meta).encode())])
    _set(pid, jid, status="starting")
    _log(pid, jid, "Switching the address to the new files")
    _cf("PUT", f"/accounts/{aid}/workers/scripts/{name}", tok, body, headers={"Content-Type": ctype})
    _cf("POST", f"/accounts/{aid}/workers/scripts/{name}/subdomain", tok, {"enabled": True, "previews_enabled": False})
    return {"address": f"https://{name}.{sub}.workers.dev", "extra": {"account": aid}}


# ---------------------------------------------------------------- Fly.io
FLY_TOOL_NAMES = ("flyctl", "fly")


def fly_tool():
    """The flyctl program: Bubs' own copy, then the usual install place, then the PATH."""
    own = os.path.join(home(), "tools", "flyctl" + (".exe" if os.name == "nt" else ""))
    if os.path.isfile(own):
        return own
    usual = os.path.join(os.path.expanduser("~"), ".fly", "bin", "flyctl" + (".exe" if os.name == "nt" else ""))
    if os.path.isfile(usual):
        return usual
    for n in FLY_TOOL_NAMES:
        p = shutil.which(n)
        if p:
            return p
    return None


def fly_tool_status():
    p = fly_tool()
    return {"found": bool(p), "where": "Bubs' own copy" if p and p.startswith(home()) else ("found" if p else None)}


FLY_RELEASES = "https://api.github.com/repos/superfly/flyctl/releases/latest"


def fetch_fly_tool(opener=None):
    """Download the official flyctl release into Bubs' own folder, after the person pressed "Get it". The
    file is checked against the release's own checksums before it is kept. Installs nothing system-wide."""
    import platform
    import tarfile
    import zipfile
    opener = opener or (lambda url: urllib.request.urlopen(urllib.request.Request(
        url, headers={"User-Agent": "bubs-app", "Accept": "application/octet-stream, application/json"}), timeout=120).read())
    sysname = {"Linux": "Linux", "Darwin": "macOS", "Windows": "Windows"}.get(platform.system())
    arch = {"x86_64": "x86_64", "amd64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
    if not sysname or not arch:
        raise BubsError("there's no flyctl download for this computer: install it from fly.io/docs/flyctl/install")
    rel = json.loads(opener(FLY_RELEASES))
    assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets") or []}
    want = next((n for n in assets if n.startswith("flyctl_") and f"_{sysname}_{arch}." in n), None)
    sums = next((n for n in assets if n.endswith("checksums.txt")), None)
    if not want or not sums:
        raise BubsError("couldn't find the flyctl download for this computer")
    for url in (assets[want], assets[sums]):
        if not url.startswith("https://github.com/superfly/flyctl/releases/download/"):
            raise BubsError("the flyctl download isn't from the official place, so Bubs didn't take it")
    data = opener(assets[want])
    expected = None
    for line in opener(assets[sums]).decode().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == want:
            expected = parts[0]
    if not expected or hashlib.sha256(data).hexdigest() != expected:
        raise BubsError("the flyctl download didn't match its checksum, so Bubs threw it away")
    tools = os.path.join(home(), "tools")
    os.makedirs(tools, exist_ok=True)
    exe = "flyctl.exe" if sysname == "Windows" else "flyctl"
    import io
    if want.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            blob = z.read(exe)
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            m = t.getmember(exe)
            blob = t.extractfile(m).read()
    dest = os.path.join(tools, exe)
    with open(dest + ".part", "wb") as f:
        f.write(blob)
    os.chmod(dest + ".part", 0o755)
    os.replace(dest + ".part", dest)
    return {"version": rel.get("tag_name"), "where": "Bubs' own copy", "sha256": expected}


def _fly_env():
    """flyctl gets the token and a small environment, never the AI keys."""
    from . import runcheck
    env = runcheck.safe_env()
    env["FLY_API_TOKEN"] = token("fly") or ""
    env["FLY_NO_UPDATE_CHECK"] = "1"
    env["NO_COLOR"] = "1"
    return env


def _default_runner(args, cwd=None, stdin=None, timeout=900):
    exe = fly_tool()
    if not exe:
        raise HostError("flyctl isn't on this computer yet: press \"Get flyctl\" in Settings, Hosting")
    try:
        p = subprocess.run([exe] + args, cwd=cwd, input=stdin, capture_output=True, text=True, timeout=timeout,
                           env=_fly_env())
    except subprocess.TimeoutExpired:
        raise HostError("Fly.io took too long to answer")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _fly(runner, args, cwd=None, stdin=None, ok_codes=(0,), what="Fly.io"):
    code, out = runner(args, cwd=cwd, stdin=stdin)
    if code not in ok_codes:
        tail = "\n".join(mask(out).strip().splitlines()[-8:])
        raise HostError(f"{what} didn't work: {tail or 'no message'}")
    return out


def _fly_account(tok, runner=None):
    runner = runner or _default_runner
    out = _fly(runner, ["orgs", "list", "--json"], what="Checking the token")
    try:
        orgs = json.loads(out)
    except ValueError:
        orgs = {}
    if isinstance(orgs, dict) and orgs:
        slug_, name = next(iter(orgs.items()))
        return {"org": slug_, "name": name if isinstance(name, str) else slug_}
    if isinstance(orgs, list) and orgs:
        o = orgs[0]
        return {"org": o.get("slug") or o.get("Slug"), "name": o.get("name") or o.get("Name") or o.get("slug")}
    return {"org": "personal", "name": "your Fly.io account"}


def dockerfile(info):
    port = info["port"] or 8080
    if info["lang"] == "python":
        return ("FROM python:3.12-slim\nWORKDIR /app\nCOPY . .\n"
                "RUN if [ -f requirements.txt ]; then pip install --no-cache-dir -r requirements.txt; fi\n"
                f"ENV PORT={port} HOST=0.0.0.0 PYTHONUNBUFFERED=1\nEXPOSE {port}\n"
                f"CMD {json.dumps(info['start'].split())}\n")
    return ("FROM node:22-slim\nWORKDIR /app\nCOPY . .\n"
            "RUN if [ -f package-lock.json ]; then npm ci --omit=dev; else npm install --omit=dev; fi\n"
            f"ENV PORT={port} HOST=0.0.0.0 NODE_ENV=production\nEXPOSE {port}\n"
            f"CMD {json.dumps(info['start'].split())}\n")


def fly_toml(name, info):
    port = info["port"] or 8080
    lines = [f'app = "{name}"', f'primary_region = "{FLY_REGION}"', "", "[http_service]",
             f"  internal_port = {port}", "  force_https = true", '  auto_stop_machines = "stop"',
             "  auto_start_machines = true", "  min_machines_running = 0", "",
             "[[http_service.checks]]", '  interval = "15s"', '  timeout = "5s"', '  grace_period = "20s"',
             '  method = "GET"', '  path = "/"', "", "[env]", f'  APP_PUBLIC_URL = "https://{name}.{FLY_DOMAIN}"',
             "", "[[vm]]", '  size = "shared-cpu-1x"', '  memory = "256mb"']
    if "sqlite" in info["data"]:
        dest = "/app/" + info["db_dir"].strip("/")
        lines += ["", "[mounts]", '  source = "data"', f'  destination = "{dest}"']
    return "\n".join(lines) + "\n"


def _deploy_fly(pid, jid, root, rv, secrets_, runner=None):
    runner = runner or _default_runner
    name = rv["name"]
    info = detect(root, rv["files"])
    info.update({k: rv["app"][k] for k in ("lang", "start", "port", "data", "db_dir")})
    with tempfile.TemporaryDirectory(prefix="bubs-publish-") as tmp:
        _stage(root, rv["files"], tmp)
        if rv["writes_dockerfile"]:
            with open(os.path.join(tmp, "Dockerfile"), "w", encoding="utf-8") as f:
                f.write(dockerfile(info))
        with open(os.path.join(tmp, ".dockerignore"), "a", encoding="utf-8") as f:
            f.write("\n.env\n.env.*\n*.pem\n.git\nnode_modules\n")
        with open(os.path.join(tmp, "fly.toml"), "w", encoding="utf-8") as f:
            f.write(fly_toml(name, info))
        org = (_accounts_cache().get("fly") or {}).get("org") or "personal"
        previous = None
        if not rv["update"]:
            _log(pid, jid, f"Making the app {name} on Fly.io")
            _fly(runner, ["apps", "create", name, "--org", org, "--json"], what="Making the app")
            if "sqlite" in info["data"]:
                _log(pid, jid, "Making a 1 GB disk for the data")
                _fly(runner, ["volumes", "create", "data", "--size", "1", "--region", FLY_REGION, "-a", name, "--yes"],
                     what="Making the disk")
        else:
            previous = _fly_image(runner, name)
            if "sqlite" in info["data"]:
                _log(pid, jid, "Keeping a copy of the live data before the update")
                for vid in _fly_volumes(runner, name):
                    _fly(runner, ["volumes", "snapshots", "create", vid], what="Copying the data")
        if secrets_:
            _log(pid, jid, f"Saving {len(secrets_)} secret(s) in Fly.io's secret store: " + ", ".join(sorted(secrets_)))
            text = "".join(f"{k}={json.dumps(v)}\n" for k, v in sorted(secrets_.items()))
            _fly(runner, ["secrets", "import", "--stage", "-a", name], stdin=text, what="Saving secrets")
        _set(pid, jid, status="building")
        _log(pid, jid, "Building on Fly.io's builder and starting it (this takes a few minutes)")
        try:
            _fly(runner, ["deploy", "--remote-only", "--ha=false", "--yes", "--wait-timeout", "300", "-a", name,
                          "--config", "fly.toml"], cwd=tmp, what="The new version")
        except HostError:
            if previous:
                _log(pid, jid, "Putting the previous version back")
                try:
                    _fly(runner, ["deploy", "--image", previous, "--yes", "-a", name, "--config", "fly.toml"], cwd=tmp,
                         what="Putting the previous version back")
                except HostError as e2:
                    _log(pid, jid, f"The previous version didn't come back by itself: {e2}")
            elif not rv["update"]:
                _log(pid, jid, "Removing the half-made app, so it costs nothing")
                runner(["apps", "destroy", name, "--yes"])
            raise
    return {"address": f"https://{name}.{FLY_DOMAIN}", "extra": {"org": org}}


def _fly_image(runner, name):
    try:
        out = _fly(runner, ["releases", "--image", "--json", "-a", name], what="Reading releases")
        rels = json.loads(out)
    except (HostError, ValueError):
        return None
    for r in rels if isinstance(rels, list) else []:
        if not isinstance(r, dict):
            continue
        st = str(r.get("Status") or r.get("status") or "").lower()
        img = r.get("ImageRef") or r.get("image_ref") or (r.get("Image") or {}).get("Ref")
        if img and st in ("complete", "succeeded", "success"):
            return img
    return None


def _fly_volumes(runner, name):
    try:
        vols = json.loads(_fly(runner, ["volumes", "list", "--json", "-a", name], what="Reading disks"))
    except (HostError, ValueError):
        return []
    return [v.get("id") or v.get("ID") for v in vols if isinstance(v, dict) and (v.get("id") or v.get("ID"))]


# ---------------------------------------------------------------- after publishing
def live_check(address, opener=None, limit=10):
    """Load the live pages the way a visitor would: GET only, never a form, so no test data reaches real data."""
    if not address or not address.startswith("https://"):
        return {"ok": False, "pages": [], "text": "No address to check"}
    opener = opener or (lambda url: urllib.request.urlopen(urllib.request.Request(
        url, headers={"User-Agent": "bubs-live-check"}), timeout=20))
    pages, seen, todo = [], set(), ["/"]
    while todo and len(pages) < limit:
        path = todo.pop(0)
        if path in seen:
            continue
        seen.add(path)
        url = address.rstrip("/") + path
        try:
            r = opener(url)
            code, body = r.status, r.read(300_000).decode("utf-8", "replace")
            ctype = r.headers.get("content-type", "") if hasattr(r, "headers") else "text/html"
        except urllib.error.HTTPError as e:
            code, body, ctype = e.code, "", ""
        except Exception as e:
            pages.append({"path": path, "status": None, "error": mask(str(e))[:200]})
            continue
        pages.append({"path": path, "status": code})
        if "html" in ctype:
            for href in re.findall(r"""href=["'](/[^"'#?]*|[\w-]+\.html)["']""", body)[:40]:
                href = href if href.startswith("/") else "/" + href
                if not href.startswith("//") and not href.endswith((".css", ".js", ".png", ".jpg", ".svg", ".ico")):
                    todo.append(href)
    ok = bool(pages) and all(p.get("status") and p["status"] < 400 for p in pages)
    return {"ok": ok, "pages": pages, "text": (f"Bubs opened the address and loaded {len(pages)} page(s)" if ok else
                                                "Some pages didn't load") + " (no forms were sent)"}


def take_offline(project, body, runner=None):
    """Stop serving the address. Data on a Fly.io disk is kept. Needs the person's confirm."""
    if (body or {}).get("confirm") is not True:
        raise BubsError("taking the app offline needs the person's own press")
    pid = project["id"]
    st = state(pid)
    on = st.get("online")
    if not on or on.get("state") != "online":
        raise BubsError("nothing of this project is online")
    if on["host"] == "cloudflare":
        acc = _accounts_cache().get("cloudflare") or {}
        _cf("POST", f"/accounts/{acc['id']}/workers/scripts/{on['name']}/subdomain", token("cloudflare"),
            {"enabled": False, "previews_enabled": False})
        kept = "The files stay in your Cloudflare account; Update online puts them back."
    else:
        runner = runner or _default_runner
        _fly(runner, ["scale", "count", "0", "--yes", "-a", on["name"]], what="Stopping the app")
        kept = "Your data is kept on its disk. The disk still costs about $0.15 a month until you delete the app."
    with _lock:
        st = state(pid)
        st["online"]["state"] = "offline"
        st.setdefault("history", []).insert(0, {"kind": "offline", "host": on["host"], "name": on["name"],
                                                "finished_at": time.time(), "pressed_by": "person"})
        _save_state(pid, st)
    return {"state": "offline", "kept": kept}


def delete_online(project, body, runner=None):
    """Delete the app on the host for good (and its disk). The person types the app's name to confirm."""
    pid = project["id"]
    st = state(pid)
    on = st.get("online")
    if not on:
        raise BubsError("nothing of this project is on a host")
    if (body or {}).get("confirm_name") != on["name"]:
        raise BubsError("type the app's name to delete it for good")
    if on["host"] == "cloudflare":
        acc = _accounts_cache().get("cloudflare") or {}
        _cf("DELETE", f"/accounts/{acc['id']}/workers/scripts/{on['name']}?force=true", token("cloudflare"))
    else:
        runner = runner or _default_runner
        _fly(runner, ["apps", "destroy", on["name"], "--yes"], what="Deleting the app")
    with _lock:
        st = state(pid)
        st["online"] = None
        st.setdefault("history", []).insert(0, {"kind": "deleted", "host": on["host"], "name": on["name"],
                                                "finished_at": time.time(), "pressed_by": "person"})
        _save_state(pid, st)
    return {"state": "deleted"}


def public(rv):
    """A review as the screens get it: without the local folder path."""
    return {k: v for k, v in rv.items() if not k.startswith("_")}
