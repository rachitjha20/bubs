"""The security check (app 2.0.0b43): at the end of every build Bubs reads the files the team made and
looks for the mistakes that most often leave an AI-built app open to anyone.

Aditya chose this on 30 Dec 2026. Research on what people hit with AI app builders put two problems on top:
secret keys left in the page or the code, and databases or admin pages left open to anyone. This module
looks for those, and a few close relatives, by reading files only: nothing is run and nothing is sent
anywhere. With running code on, the browser test adds what it saw when it asked the running app for its
admin pages and lists without signing in (browsertest.probe).

Every finding rests on evidence from the build's own files: the file, the line, and what is on it (a key is
shown masked). False alarms cost real tasks and money in an earlier build, so the rules are narrow on
purpose: placeholders, examples and tests are left alone, a sign-in check anywhere near an admin route
counts, and anything that is a judgement call is a NOTE that never sends the team back. A finding whose
level is FIX sends the team back once, inside the run's cost limit (orchestrator._security_fix).

It is a check, not a guarantee: finding nothing means none of these mistakes was found, not that the app
is secure. The answer and the screens say so.
"""
import base64
import json
import os
import re

FIX, NOTE = "fix", "note"
MAX_FILES = 3000
MAX_BYTES = 1_000_000
MAX_FINDINGS = 30
SKIP_DIRS = {"node_modules", ".git", "coverage", "__pycache__", ".venv", "venv", ".next", ".bubs", ".cache",
             ".turbo", ".parcel-cache", "vendor", "bower_components"}
TEXT = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".html", ".htm", ".py",
        ".json", ".env", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".php", ".rb", ".go", ".java",
        ".kt", ".swift", ".dart", ".sql", ".rules", ".sh", ".txt", ".xml", ".properties", ".config", ".cs")
LOCKS = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock", "composer.lock",
         "Cargo.lock", "bun.lockb"}
DOC = (".md", ".mdx", ".rst")
SERVER_DIRS = ("server", "api", "backend", "routes", "controllers", "functions", "netlify", "supabase",
               "lib/server", "src/server", "app/api", "pages/api", "src/app/api", "src/pages/api")
FRONT_DIRS = ("public", "static", "dist", "build", "www", "assets", "client", "src", "app", "pages",
              "components", "frontend", "web")
DB_FILES = (".db", ".sqlite", ".sqlite3", ".db3")

# Keys with a shape of their own: a match is a real key unless it reads as a placeholder.
KEYS = [
    ("an OpenAI key", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{32,}")),
    ("an Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{32,}")),
    ("a Stripe secret key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}")),
    ("a Stripe test secret key", re.compile(r"\b[sr]k_test_[A-Za-z0-9]{20,}")),
    ("a Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("a Google OAuth client secret", re.compile(r"\bGOCSPX-[A-Za-z0-9_\-]{20,}")),
    ("a GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("an AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{20,}")),
    ("a Slack webhook", re.compile(r"https://hooks\.slack\.com/services/T[A-Z0-9]{6,}/B[A-Z0-9]{6,}/[A-Za-z0-9]{16,}")),
    ("a SendGrid key", re.compile(r"\bSG\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{30,}")),
    ("a Twilio key", re.compile(r"\bSK[0-9a-f]{32}\b")),
    ("a Resend key", re.compile(r"\bre_[A-Za-z0-9]{8,}_[A-Za-z0-9]{16,}")),
    ("a Razorpay secret", re.compile(r"\brzp_live_[A-Za-z0-9]{14,}")),
    ("a private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----")),
    ("a database address with its password", re.compile(
        r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqps?)://[^\s:/@'\"`]+:([^\s@/'\"`]{6,})@[^\s'\"`]+")),
]
JWT = re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.(eyJ[A-Za-z0-9_\-]{10,})\.[A-Za-z0-9_\-]{10,}")
# NAME = "value" written in code, where the name says it is a secret.
ASSIGN = re.compile(r"""(?ix)\b([A-Za-z_][\w]*?(?:secret|api_?key|private_?key|access_?token|auth_?token|
                    client_?secret|service_?role(?:_?key)?|password|passwd)[\w]*)["']?\s*[:=]\s*["'`]([^"'`\s]{12,})["'`]""")
PLACEHOLDER = re.compile(r"(?i)your|example|xxx|\.\.\.|change|replace|placeholder|dummy|sample|fake|test|here|"
                         r"insert|<|>|\{|\}|\$|\*\*\*|todo|redacted|secret_key_base|enter|put_|my_?key|_key_?here|"
                         r"\benv\b|process\.|import\.meta|os\.environ|getenv")
PUBLIC_ENV = re.compile(r"^\s*(?:export\s+)?((?:VITE|NEXT_PUBLIC|REACT_APP|PUBLIC|EXPO_PUBLIC|NUXT_PUBLIC|GATSBY|"
                        r"VUE_APP)_[A-Z0-9_]*?(?:SECRET|SERVICE_ROLE|PRIVATE|PASSWORD|STRIPE_SK|ADMIN_KEY)[A-Z0-9_]*)"
                        r"\s*=\s*(.*)$", re.M)
PUBLIC_USE = re.compile(r"\b(?:import\.meta\.env|process\.env)\.((?:VITE|NEXT_PUBLIC|REACT_APP|PUBLIC|EXPO_PUBLIC|"
                        r"VUE_APP)_[A-Z0-9_]*?(?:SECRET|SERVICE_ROLE|PRIVATE|PASSWORD|ADMIN_KEY)[A-Z0-9_]*)")
ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", re.M)
SECRET_NAME = re.compile(r"(?i)secret|key|token|password|passwd|private|service_role|credential|dsn|database_url|"
                         r"mongo|postgres|webhook")

# Sign-in, in the words code uses for it. Any of these near an admin route counts as a check.
AUTH = re.compile(r"(?i)auth|login|log_in|logged|signin|sign_in|signed|session|jwt|bearer|token|verify|protect|"
                  r"guard|ensure|require(?!\s*\()|is_?admin|admin_?only|admin_?required|passport|basic_?auth|"
                  r"permission|roles?\b|clerk|getuser|currentuser|current_user|get_current|depends\(|"
                  r"401|403|unauthori[sz]ed|forbidden|password|cookie|api_?key|x-api-key|apikey|secret")
ADMIN_WORD = r"(?:admin|staff|owner|backoffice|back-office|manage(?:r|ment)?|superuser)"
EXPRESS_ROUTE = re.compile(r"\b(app|router|[a-z]\w*Router|routes|server|api)\s*\.\s*(get|post|put|patch|delete|all|use)"
                           r"\s*\(\s*(['\"`])(/[^'\"`]*)\3\s*(,?)(.*)$", re.M)
PY_ROUTE = re.compile(r"^(\s*)@\s*(\w+)\s*\.\s*(route|get|post|put|patch|delete|api_route)\s*\(\s*['\"](/[^'\"]*)['\"]",
                      re.M)
SQL_TABLE = re.compile(r"(?is)\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?((?:\"?public\"?\.)?\"?[A-Za-z_][\w]*\"?)")
SQL_RLS = re.compile(r"(?is)\balter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?((?:\"?public\"?\.)?\"?[A-Za-z_][\w]*\"?)"
                     r"\s+enable\s+row\s+level\s+security")
SQL_OPEN_POLICY = re.compile(r"(?is)\bcreate\s+policy\s+(\"[^\"]*\"|\S+)\s+on\s+(\S+)\s+(?:as\s+permissive\s+)?"
                             r"(?:for\s+(all|insert|update|delete|select)\s+)?(?:to\s+[\w, ]+?\s+)?"
                             r"(?:using\s*\(\s*true\s*\)|with\s+check\s*\(\s*true\s*\))")
STATIC_SERVE = re.compile(r"express\.static\s*\(\s*([^)]*?)\s*[,)]")
FLASK_STATIC = re.compile(r"static_folder\s*=\s*['\"](\.|\./?|)['\"]")
SQL_CONCAT = re.compile(r"""(?ix)\.(?:query|execute|exec|run|all|get|prepare|raw)\s*\(\s*
                        (?:`[^`]*\$\{[^}]*\b(?:req|request|params|query|body)\b[^}]*\}[^`]*`|
                        f["'][^"']*\{[^}]*\b(?:request|form|args|params|query|body)\b[^}]*\}[^"']*["']|
                        ["'][^"']*(?:select|insert|update|delete)[^"']*["']\s*\+\s*(?:req|request)\b)""")
FLASK_DEBUG = re.compile(r"\.run\s*\([^)]*debug\s*=\s*True")


def _walk(root):
    out = []
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
            out.append(rel)
            if len(out) >= MAX_FILES:
                return out
    return out


def _read(root, rel):
    p = os.path.join(root, rel)
    try:
        if os.path.getsize(p) > MAX_BYTES:
            return None
        with open(p, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def _is_env(rel):
    base = rel.rsplit("/", 1)[-1]
    return base == ".env" or (base.startswith(".env.") and not _is_example(rel)) or base.endswith(".env")


def _is_example(rel):
    return bool(re.search(r"(?i)(example|sample|template|dist|defaults?)(\.|$)|\.env\.(example|sample|template)", rel))


def _is_test(rel):
    return bool(re.search(r"(?i)(^|/)(tests?|__tests__|spec|e2e|cypress|fixtures?|mocks?|__mocks__)/|"
                          r"\.(test|spec)\.[a-z]+$|(^|/)test_[^/]+\.py$|_test\.(py|go)$", rel))


def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def mask(value):
    v = str(value)
    return (v[:4] + "\u2026" + f" ({len(v)} characters)") if len(v) > 6 else "\u2026"


def _placeholder(value):
    v = str(value)
    if PLACEHOLDER.search(v):
        return True
    core = re.sub(r"^[a-z]{2,4}[_-](?:live_|test_|proj-|ant-)?", "", v)
    return len(set(core)) < 6 or bool(re.fullmatch(r"(.)\1+|[x0]+|[a-z]+|[A-Z_]+", core))


def _strong(value):
    """A value that looks made, not typed: letters and digits mixed, long enough."""
    v = str(value)
    return len(v) >= 16 and bool(re.search(r"[A-Za-z]", v)) and bool(re.search(r"\d", v)) and not _placeholder(v)


def _jwt_role(token_payload):
    try:
        pad = token_payload + "=" * (-len(token_payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(pad.encode()).decode("utf-8", errors="replace"))
        return data.get("role") if isinstance(data, dict) else None
    except (ValueError, TypeError):
        return None


class _Project:
    """What kind of app the folder holds, so a rule can tell a page from server code."""

    def __init__(self, root, files):
        self.root, self.files = root, files
        self.pkg = {}
        if "package.json" in files:
            try:
                self.pkg = json.loads(_read(root, "package.json") or "{}") or {}
            except ValueError:
                self.pkg = {}
        deps = set()
        if isinstance(self.pkg, dict):
            for k in ("dependencies", "devDependencies"):
                deps.update((self.pkg.get(k) or {}).keys() if isinstance(self.pkg.get(k), dict) else [])
        self.deps = deps
        self.bundler = bool(deps & {"vite", "react-scripts", "next", "nuxt", "@sveltejs/kit", "astro", "parcel",
                                    "webpack", "gatsby", "@vue/cli-service", "expo", "react-native"})
        self.server = bool(deps & {"express", "fastify", "koa", "hapi", "@hapi/hapi", "hono", "next", "nuxt"}) or any(
            f.endswith(".py") and re.search(r"(?m)^\s*(from|import)\s+(flask|fastapi|django|starlette)",
                                            _read(root, f) or "") for f in files[:400] if f.endswith(".py"))
        self.plain_site = "index.html" in files and not self.server and not (self.pkg.get("scripts") or {}).get("start") \
            if isinstance(self.pkg, dict) else "index.html" in files
        self.supabase = "@supabase/supabase-js" in deps or any(f.startswith("supabase/") for f in files) or any(
            "supabase" in (f.lower()) for f in files if f.endswith(".sql"))
        self.git = os.path.isdir(os.path.join(root, ".git"))
        self.ignore = _read(root, ".gitignore") if ".gitignore" in files else None

    def in_browser(self, rel):
        """True when this file reaches the browser: a page, or front-end code a bundler ships."""
        low = rel.lower()
        if low.endswith((".html", ".htm")):
            return True
        if any(low.startswith(d + "/") or ("/" + d + "/") in low for d in SERVER_DIRS):
            return False
        if self.plain_site:
            return not low.endswith((".py", ".sql", ".sh")) and not _is_env(rel)
        if low.split("/")[0] in ("public", "static", "dist", "build", "www", "assets"):
            return True
        if self.bundler and low.endswith((".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".mjs")):
            top = low.split("/")[0]
            if top in ("server", "api", "backend", "scripts", "functions") or low in ("server.js", "server.ts",
                                                                                         "vite.config.js",
                                                                                         "vite.config.ts"):
                return False
            if re.search(r"(?m)^\s*['\"]use server['\"]", _read(self.root, rel) or ""):
                return False
            return top in FRONT_DIRS or "/" not in low
        return False

    def env_ignored(self, rel):
        if self.ignore is None:
            return False
        base = rel.rsplit("/", 1)[-1]
        for line in self.ignore.splitlines():
            pat = line.strip()
            if not pat or pat.startswith("#") or pat.startswith("!"):
                continue
            pat = pat.lstrip("/")
            if pat in (base, rel, "*.env", ".env*", ".env.*", "*.env*") or (pat.endswith("*") and base.startswith(pat[:-1])):
                return True
        return False


def _finding(level, kind, title, where, line, evidence, fix):
    return {"level": level, "kind": kind, "title": title, "file": where, "line": line,
            "evidence": evidence[:220], "fix": fix}


def _secrets(p, rel, text, out):
    in_page = p.in_browser(rel)
    env = _is_env(rel)
    if env or _is_example(rel) or _is_test(rel) or rel.endswith(DOC):
        return
    seen = set()
    for label, rx in KEYS:
        for m in rx.finditer(text):
            val = m.group(0)
            if label.startswith("a database address"):
                if _placeholder(m.group(1)) or re.search(r"(?i)localhost|127\.0\.0\.1|@db:|@postgres:|@mysql:", val):
                    continue
            elif label != "a private key" and _placeholder(val):
                continue
            key = (label, val)
            if key in seen:
                continue
            seen.add(key)
            ln = _line_of(text, m.start())
            shown = "a private key block" if label == "a private key" else mask(val)
            if in_page:
                out.append(_finding(FIX, "secret-in-page", f"{label[0].upper() + label[1:]} is in a file the browser "
                                    "loads, so anyone who opens the app can read it", rel, ln, shown,
                                    "Move the call that needs it to the server and read the key there from an "
                                    "environment variable (.env, not shipped to the browser)."))
            else:
                out.append(_finding(FIX, "secret-in-code", f"{label[0].upper() + label[1:]} is written into the code",
                                    rel, ln, shown, "Read it from an environment variable (.env) instead, so it is "
                                    "never in the code that gets shared or put online."))
    for m in JWT.finditer(text):
        if _jwt_role(m.group(1)) == "service_role":
            out.append(_finding(FIX, "secret-in-page" if in_page else "secret-in-code",
                                "A Supabase service_role key (it skips every access rule) is "
                                + ("in a file the browser loads" if in_page else "written into the code"),
                                rel, _line_of(text, m.start()), mask(m.group(0)),
                                "Use the anon key in the browser and keep service_role on the server only, read "
                                "from an environment variable."))
    if rel.endswith((".json", ".yml", ".yaml", ".toml", ".lock")) and rel.rsplit("/", 1)[-1] in LOCKS:
        return
    for m in ASSIGN.finditer(text):
        name, val = m.group(1), m.group(2)
        if any(val == f[1] for f in seen) or not _strong(val) or re.match(r"(?i)https?://", val):
            continue
        if re.search(r"(?i)publishable|public|anon|site_?key|recaptcha", name):
            continue
        out.append(_finding(FIX, "secret-in-page" if in_page else "secret-in-code",
                            f"{name} is set to a real-looking value in "
                            + ("a file the browser loads" if in_page else "the code"),
                            rel, _line_of(text, m.start()), f"{name} = {mask(val)}",
                            "Read it from an environment variable (.env) on the server instead."))
    for m in PUBLIC_USE.finditer(text):
        out.append(_finding(FIX, "secret-in-page", f"{m.group(1)} is a secret read through a public variable, "
                            "which the bundler copies into the page", rel, _line_of(text, m.start()), m.group(0),
                            "Rename it without the public prefix and use it only in server code."))


def _env_file(p, rel, text, out):
    if not _is_env(rel) or _is_example(rel):
        return
    for m in PUBLIC_ENV.finditer(text):
        val = m.group(2).strip().strip("'\"")
        if not val or _placeholder(val):
            continue
        out.append(_finding(FIX, "secret-in-page", f"{m.group(1)} has a public prefix, so the bundler puts this "
                            "secret into the page", rel, _line_of(text, m.start()), f"{m.group(1)}={mask(val)}",
                            "Drop the public prefix and use the value only in server code."))
    real = [(m.group(1), m.group(2).strip().strip("'\"")) for m in ENV_LINE.finditer(text)
            if SECRET_NAME.search(m.group(1)) and len(m.group(2).strip().strip("'\"")) >= 8
            and not _placeholder(m.group(2).strip().strip("'\""))]
    if not real:
        return
    if p.plain_site or (p.in_browser(rel) and not p.bundler):
        out.append(_finding(FIX, "env-served", "The .env file with real keys sits in a folder that is put online "
                            "as it is, so anyone could download it", rel, 1, ", ".join(n for n, _ in real[:4]),
                            "Keep keys out of a plain website's folder; call the service from a small server."))
    elif (p.git or p.ignore is not None) and not p.env_ignored(rel):
        out.append(_finding(FIX, "env-not-ignored", f"{rel} holds real keys and .gitignore doesn't leave it out, "
                            "so pushing the code publishes them", rel, 1, ", ".join(n for n, _ in real[:4]),
                            f"Add {rel.rsplit('/', 1)[-1]} to .gitignore and keep a .env.example with empty values."))


def _static_root(p, rel, text, out):
    """express.static or a Flask static folder that serves the project's root, where .env or the database is."""
    exposed = [f for f in p.files if "/" not in f and (_is_env(f) or f.endswith(DB_FILES))]
    for m in STATIC_SERVE.finditer(text):
        arg = m.group(1).strip()
        root_like = re.fullmatch(r"""(?x)['"]\.?/?['"]|__dirname|process\.cwd\(\)|path\.(?:join|resolve)\(\s*
                                 (?:__dirname|process\.cwd\(\))\s*\)|path\.(?:join|resolve)\(\s*(?:__dirname|
                                 process\.cwd\(\))\s*,\s*['"]\.?/?['"]\s*\)""", arg)
        here = rel.rsplit("/", 1)[0] if "/" in rel else ""
        if root_like and here == "" and exposed:
            out.append(_finding(FIX, "files-served", "The server shares the whole project folder with the browser, "
                                "including " + ", ".join(exposed[:3]), rel, _line_of(text, m.start()), m.group(0),
                                "Serve only a public/ folder (express.static('public')) and keep .env and the "
                                "database outside it."))
        lit = re.fullmatch(r"""['"]([^'"]+)['"]|path\.(?:join|resolve)\(\s*__dirname\s*,\s*['"]([^'"]+)['"]\s*\)""", arg)
        if lit:
            d = (lit.group(1) or lit.group(2) or "").strip("./")
            if d:
                base = (here + "/" + d).strip("/") if here else d
                inside = [f for f in p.files if f.startswith(base + "/") and (_is_env(f) or f.endswith(DB_FILES))]
                if inside:
                    out.append(_finding(FIX, "files-served", f"The folder {d}/ is shared with the browser and holds "
                                        + ", ".join(inside[:3]), rel, _line_of(text, m.start()), m.group(0),
                                        "Move the database and .env out of the folder the browser can reach."))
    for m in FLASK_STATIC.finditer(text):
        if exposed:
            out.append(_finding(FIX, "files-served", "Flask shares the whole project folder as static files, "
                                "including " + ", ".join(exposed[:3]), rel, _line_of(text, m.start()), m.group(0),
                                "Point static_folder at a folder that holds only pages and pictures."))
    if p.plain_site and rel == "index.html":
        for f in p.files:
            if f.endswith(DB_FILES):
                out.append(_finding(FIX, "files-served", "A database file is in a plain website's folder, so "
                                    "putting the site online would let anyone download it", f, 1, f,
                                    "Keep data on a server, not in the site's folder."))


def _route_ok(text, start, chain, window=25):
    """True when sign-in shows up in the route's middleware or its first lines."""
    if AUTH.search(chain or ""):
        return True
    lines = text[start:].splitlines()[:window]
    body = [lines[0]] if lines else []
    for ln in lines[1:]:          # up to the next route: its check is not this one's
        if EXPRESS_ROUTE.search(ln) or re.match(r"\s*@\s*\w+\s*\.\s*(route|get|post|put|patch|delete)\b", ln):
            break
        body.append(ln)
    return bool(AUTH.search("\n".join(body)))


def _admin_routes(p, rel, text, out):
    if p.in_browser(rel) and not rel.endswith((".py",)):
        return
    if rel.endswith(JS_SERVER):
        uses = [(m.start(), m.group(4), m.group(6)) for m in EXPRESS_ROUTE.finditer(text) if m.group(2) == "use"]
        global_auth = [pos for pos, path, rest in uses if AUTH.search(rest or "") and not re.search(ADMIN_WORD, path)]
        for m in EXPRESS_ROUTE.finditer(text):
            verb, path, rest = m.group(2), m.group(4), m.group(6)
            if not re.search(r"(?i)(^|/|-)" + ADMIN_WORD + r"(\b|/|-|$)", path):
                continue
            if any(pos < m.start() for pos in global_auth):
                continue
            prefix_auth = any(AUTH.search(r or "") and path.startswith(pp) for pos, pp, r in uses if pos < m.start())
            if prefix_auth:
                continue
            if verb == "use":
                target = re.match(r"\s*([A-Za-z_$][\w$]*)\s*\)?", rest or "")
                if target and not AUTH.search(rest):
                    src = _router_file(p, text, rel, target.group(1))
                    if src is None or AUTH.search(_read(p.root, src) or ""):
                        continue
                    out.append(_finding(FIX, "open-admin", f"The admin section {path} is mounted with no sign-in "
                                        f"check, and {src} has none either", rel, _line_of(text, m.start()),
                                        m.group(0).strip()[:200], "Put a sign-in check (for example a middleware that "
                                        "answers 401 without a valid session) in front of it."))
                continue
            if _route_ok(text, m.start(), rest):
                continue
            out.append(_finding(FIX, "open-admin", f"{verb.upper()} {path} is an admin route with no sign-in check",
                                rel, _line_of(text, m.start()), m.group(0).strip()[:200],
                                "Check who is asking before answering (a session or password check that "
                                "answers 401 or sends them to a login page)."))
    elif rel.endswith(".py"):
        for m in PY_ROUTE.finditer(text):
            path = m.group(4)
            if not re.search(r"(?i)(^|/|-)" + ADMIN_WORD + r"(\b|/|-|$)", path):
                continue
            before = "\n".join(text[:m.start()].splitlines()[-3:])
            if AUTH.search(before) or _route_ok(text, m.start(2) - 1, ""):
                continue
            if re.search(r"(?m)^\s*@\w+\.before_request", text) and AUTH.search(text):
                continue
            out.append(_finding(FIX, "open-admin", f"{path} is an admin page with no sign-in check", rel,
                                _line_of(text, m.start()), m.group(0).strip()[:200],
                                "Add a login check (a decorator such as login_required, or a FastAPI dependency) "
                                "before it answers."))


JS_SERVER = (".js", ".mjs", ".cjs", ".ts")


def _router_file(p, text, rel, name):
    m = re.search(r"\b" + re.escape(name) + r"\s*=\s*require\(\s*['\"](\.[^'\"]+)['\"]\s*\)|import\s+"
                  + re.escape(name) + r"\s+from\s+['\"](\.[^'\"]+)['\"]", text)
    if not m:
        return None
    spec = m.group(1) or m.group(2)
    base = os.path.normpath(os.path.join(os.path.dirname(rel), spec)).replace(os.sep, "/")
    for cand in (base, base + ".js", base + ".ts", base + ".mjs", base + ".cjs", base + "/index.js"):
        if cand in p.files:
            return cand
    return None


def _sql(p, files, out):
    if not p.supabase:
        return
    sql = [(f, _read(p.root, f) or "") for f in files if f.endswith(".sql") and not _is_test(f)]
    if not sql:
        return
    rls = set()
    for _, t in sql:
        rls |= {_norm(x) for x in SQL_RLS.findall(t)}
    for f, t in sql:
        for m in SQL_TABLE.finditer(t):
            name = _norm(m.group(1))
            if name in rls or "." in m.group(1).replace('"', "") and not m.group(1).replace('"', "").startswith("public."):
                continue
            out.append(_finding(FIX, "open-database", f"The table {name} has no row level security, so anyone with "
                                "the app's public key can read and change every row", f, _line_of(t, m.start()),
                                m.group(0).strip()[:200], f"Add: alter table {name} enable row level security; then "
                                "policies that let each person reach only their own rows."))
        for m in SQL_OPEN_POLICY.finditer(t):
            action = (m.group(3) or "all").lower()
            level = NOTE if action == "select" else FIX
            out.append(_finding(level, "open-database", f"The policy {m.group(1)} on {_norm(m.group(2))} lets anyone "
                                + {"select": "read every row", "all": "read and change every row"}.get(
                                    action, f"{action} rows"), f,
                                _line_of(t, m.start()), m.group(0).strip()[:200],
                                "Limit it, for example using (auth.uid() = user_id)."))


def _norm(name):
    return name.replace('"', "").replace("public.", "").lower()


def _firebase(p, rel, text, out):
    base = rel.rsplit("/", 1)[-1]
    if base in ("firestore.rules", "storage.rules") or (rel.endswith(".rules") and "service cloud." in text):
        for m in re.finditer(r"allow\s+([a-z, ]+?)\s*(?::\s*if\s+true\s*)?;", text):
            acts = m.group(1)
            writes = re.search(r"write|create|update|delete", acts)
            out.append(_finding(FIX if writes else NOTE, "open-database",
                                f"{base} lets anyone {'change' if writes else 'read'} the data (allow {acts.strip()} "
                                "with no condition)", rel, _line_of(text, m.start()), m.group(0).strip(),
                                "Require sign-in, for example: allow read, write: if request.auth != null "
                                "&& request.auth.uid == userId;"))
    elif base == "database.rules.json":
        for m in re.finditer(r"\"\.(read|write)\"\s*:\s*(true|\"true\")", text):
            w = m.group(1) == "write"
            out.append(_finding(FIX if w else NOTE, "open-database", f"database.rules.json lets anyone "
                                f"{'change' if w else 'read'} the data", rel, _line_of(text, m.start()), m.group(0),
                                "Use \"auth != null\" (and the person's own id) instead of true."))


def _injection(p, rel, text, out):
    if p.in_browser(rel) or _is_test(rel):
        return
    for m in SQL_CONCAT.finditer(text):
        out.append(_finding(FIX, "sql-injection", "A database query is built by pasting in what the visitor sent, "
                            "so a visitor can rewrite the query", rel, _line_of(text, m.start()),
                            m.group(0).strip()[:200], "Pass the values as parameters (? or $1 placeholders) "
                            "instead of putting them into the text."))
    if rel.endswith(".py"):
        for m in FLASK_DEBUG.finditer(text):
            out.append(_finding(NOTE, "debug-on", "The app runs with debug=True, which lets anyone who reaches it run "
                                "code through the error page", rel, _line_of(text, m.start()), m.group(0),
                                "Turn debug off before it goes online (read it from an environment variable)."))


def check(root):
    """Every finding in the folder: {"files": n, "findings": [...], "fix": n, "note": n}. Reads files only."""
    if not root or not os.path.isdir(root):
        return {"files": 0, "findings": [], "fix": 0, "note": 0}
    files = _walk(root)
    p = _Project(root, files)
    out = []
    for rel in files:
        low = rel.lower()
        base = low.rsplit("/", 1)[-1]
        if not (low.endswith(TEXT) or base.startswith(".env") or base in ("firestore.rules", "storage.rules")):
            continue
        if base in {x.lower() for x in LOCKS}:
            continue
        text = _read(root, rel)
        if not text:
            continue
        _secrets(p, rel, text, out)
        _env_file(p, rel, text, out)
        if low.endswith(JS_SERVER + (".py",)):
            _static_root(p, rel, text, out)
            _admin_routes(p, rel, text, out)
            _injection(p, rel, text, out)
        elif rel == "index.html":
            _static_root(p, rel, text, out)
        _firebase(p, rel, text, out)
    _sql(p, files, out)
    seen, uniq = set(), []
    for f in out:
        k = (f["kind"], f["file"], f["line"], f["title"])
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    uniq.sort(key=lambda f: (f["level"] != FIX, f["file"], f["line"]))
    uniq = uniq[:MAX_FINDINGS]
    return {"files": len(files), "findings": uniq, "fix": sum(f["level"] == FIX for f in uniq),
            "note": sum(f["level"] == NOTE for f in uniq)}


def fixes(report):
    return [f for f in (report or {}).get("findings") or [] if f["level"] == FIX]


def line(f):
    return f"{f['file']}:{f['line']}: {f['title']} ({f['evidence']})"


# ---------------------------------------------------------------- what the browser test asks the running app
PROBE_SKIP = re.compile(r"(?i)log ?out|sign ?out|delete|remove|reset|destroy|drop|clear|wipe|purge|seed|migrate|"
                        r"cancel|unsubscribe|:\w|\*|\(|\[")


def probe_paths(root, limit=12):
    """GET routes from the build's own server code worth asking without signing in: admin pages and lists
    under /api. Paths with a parameter or a word that changes data are left out."""
    if not root or not os.path.isdir(root):
        return []
    found = []
    for rel in _walk(root):
        if not rel.endswith(JS_SERVER + (".py",)) or _is_test(rel):
            continue
        text = _read(root, rel) or ""
        if rel.endswith(".py"):
            routes = [(m.group(3), m.group(4)) for m in PY_ROUTE.finditer(text)]
        else:
            routes = [(m.group(2), m.group(4)) for m in EXPRESS_ROUTE.finditer(text)]
        for verb, path in routes:
            if verb not in ("get", "route", "all", "api_route") or PROBE_SKIP.search(path) or path == "/":
                continue
            admin = re.search(r"(?i)(^|/|-)" + ADMIN_WORD + r"(\b|/|-|$)", path)
            if admin or path.startswith("/api/"):
                found.append((0 if admin else 1, path))
    seen, out = set(), []
    for _, path in sorted(found):
        if path not in seen:
            seen.add(path)
            out.append(path)
    return out[:limit]


EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_KEY = re.compile(r"(?i)^(phone|mobile|tel|telephone|whatsapp|contact_?number)$")
LOGIN_PAGE = re.compile(r"(?i)type=['\"]?password|log ?in|sign ?in|unauthori[sz]ed|forbidden|access denied")


def _records(data):
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v[:5]):
                return v
    return []


def judge(path, status, ctype, body, fallback=None):
    """What one unauthenticated GET shows. None when it shows nothing worth saying."""
    if status is None or status >= 300:
        return None
    text = body or ""
    if fallback is not None and text.strip() == fallback.strip():
        return None                      # the page every unknown address gets (a single-page app): no evidence
    admin = re.search(r"(?i)(^|/|-)" + ADMIN_WORD + r"(\b|/|-|$)", path)
    if "json" in (ctype or ""):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        recs = _records(data)
        personal = [r for r in recs if any(isinstance(v, str) and EMAIL.search(v) for v in r.values())
                    or any(PHONE_KEY.match(str(k)) and v for k, v in r.items())]
        if personal:
            return {"level": FIX, "kind": "open-data", "path": path, "status": status,
                    "title": f"GET {path} gave {len(personal)} "
                             + ("person's" if len(personal) == 1 else "people's")
                             + " contact details to a visitor who hadn't signed in",
                    "evidence": f"HTTP {status}, {len(recs)} record(s), fields: "
                                + ", ".join(sorted({str(k) for r in personal[:3] for k in r})[:8]),
                    "fix": "Answer this list only to a signed-in owner or admin; customers see only their own."}
        if admin and data not in (None, [], {}):
            return {"level": FIX, "kind": "open-admin", "path": path, "status": status,
                    "title": f"GET {path} answered an admin request from a visitor who hadn't signed in",
                    "evidence": f"HTTP {status}, {len(text)} bytes of JSON", "fix": "Check who is asking first."}
        return None
    if admin and "html" in (ctype or "text/html") and not LOGIN_PAGE.search(text[:20000]):
        return {"level": FIX, "kind": "open-admin", "path": path, "status": status,
                "title": f"{path} opened for a visitor who hadn't signed in, with no login form",
                "evidence": f"HTTP {status}, {len(text)} bytes, no password field or sign-in words",
                "fix": "Send visitors who aren't signed in to a login page (or answer 401)."}
    return None


def probe(port, paths, timeout=5):
    """Ask the running app for each path with a plain GET and no cookies, as a visitor who never signed in.
    [{path, status, open?}] plus the findings judge() makes of them."""
    import secrets as _secrets
    import urllib.error
    from .runcheck import _local
    opener = _local()

    def get(path):
        try:
            with opener.open(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
                return r.status, r.headers.get("content-type", ""), r.read(200_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("content-type", "") if e.headers else "", ""
        except (OSError, ValueError):
            return None, "", ""
    fallback = get(f"/bubs-no-such-page-{_secrets.token_hex(4)}")
    fb = fallback[2] if fallback[0] and fallback[0] < 300 else None
    asked, found = [], []
    for path in paths or []:
        status, ctype, body = get(path)
        asked.append({"path": path, "status": status})
        j = judge(path, status, ctype, body, fb)
        if j:
            found.append(j)
    return {"asked": asked, "open": found}


def folder():
    from .db import home
    return os.path.join(home(), "security-checks")


def save(run_id, report):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(run_id)):
        raise ValueError("bad run id")
    os.makedirs(folder(), exist_ok=True)
    with open(os.path.join(folder(), f"{run_id}.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)


def load(run_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(run_id)):
        raise ValueError("bad run id")
    try:
        with open(os.path.join(folder(), f"{run_id}.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


FIX_BRIEF = ("SECURITY FIX: Bubs read the build's files after the team finished and found the problems below. "
             "Each one names the file and line it was seen on. Open each file with read_file, fix the problem "
             "in the file with write_file, and keep everything else as it is (same technology, same look, same "
             "features). Move keys to environment variables read on the server (add the name with an empty "
             "value to .env.example, never the real key), and put a sign-in check in front of admin pages and "
             "data. If a problem is not real, say why in one line instead of changing the file. End with the "
             "files you changed.\n\nProblems:\n{problems}")

CAVEAT = ("This is a check for common mistakes, not a guarantee: it reads the build's files (and, with running "
          "code on, asks the running app a few questions without signing in). It does not prove the app is secure.")


def summary(report):
    """Plain lines for the Captain's final answer."""
    if not report:
        return ""
    f = report.get("findings") or []
    left = [x for x in f if x["level"] == FIX]
    notes = [x for x in f if x["level"] == NOTE]
    lines = [f"Bubs read the {report.get('files', 0)} files in the folder for common security mistakes "
             "(keys in the page or the code, open databases and admin pages, queries built from visitor input)."]
    fixed = report.get("fixed") or []
    if report.get("fix_round"):
        fr = report["fix_round"]
        lines.append(f"It found {fr.get('found', 0)} and sent the team back once to fix them: "
                     + (f"{len(fixed)} fixed (gone when Bubs read the files again)" if fixed else "none went away")
                     + (f", {len(left)} still there." if left else "."))
        if fr.get("skipped"):
            lines.append("The fix round did not run: " + fr["skipped"] + ".")
    if left:
        lines.append("Still there (say so plainly near the top; the build isn't done):")
        lines += [f"- {line(x)}" for x in left[:15]]
    elif not report.get("fix_round"):
        lines.append("It found none of these.")
    if notes:
        lines.append("Worth a look (not sent back): " + "; ".join(line(x) for x in notes[:6]))
    probes = report.get("probes") or []
    if probes:
        lines.append("The browser test asked the running app for " + ", ".join(p["path"] for p in probes[:8])
                     + " without signing in.")
    open_ = report.get("open") or []
    if open_:
        lines += [f"- {o['title']} ({o['evidence']})" for o in open_[:8]]
    lines.append(CAVEAT + " Never call the build secure.")
    return "\n".join(lines)
