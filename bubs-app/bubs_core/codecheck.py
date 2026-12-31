"""A code check that runs nothing: does the code a run wrote fit together as one program?

The fifth real cafe-system run (app 2.0.0b23) wrote 47 files, and every role read its own part and called it
done, but `npm start` crashed at once: routes/offers.js took `requireRole` from auth.js, which doesn't export
it. Nothing had looked at the code as one program. This module reads the workspace (it never imports,
installs or runs anything) and reports what a start would trip on first:

- the start file: package.json's "main" and the file its "start" script runs exist;
- every relative import (`require('./x')`, `import ... from './x'`, Python `from .x import y`) points to a
  file that exists;
- every name taken from such a file (`const { a } = require('./x')`, `import { a } from './x'`, `from .x
  import a`) is one the file exports or defines, when that file's exports can be read;
- every package a JavaScript file requires is listed in package.json (Node's own modules aside);
- every page or folder the server serves by a fixed name (`res.sendFile(path.join(__dirname, 'public',
  'order.html'))`, `express.static('public')`, `res.render('menu')`, Flask's `render_template('x.html')`,
  `StaticFiles(directory=...)`) exists. The b30 cafe run's "Pay now" led to a page whose file was never
  written, and the check had passed it (2.0.0b31).

It also gives a code map (each code file and the names it exports), so a later code task builds on the
core instead of improvising a second one. Text only, standard library only, quick on a few hundred files.
"""
import json
import os
import re

JS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")
PY = (".py",)
CODE_FILES = JS + PY + (".json",)
SKIP_DIRS = {"node_modules", ".git", "dist", "build", "coverage", "__pycache__", ".venv", "venv", ".next"}
MAX_FILES = 400
MAX_BYTES = 400_000

NODE_BUILTINS = set("""assert async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel
dns domain events fs http http2 https inspector module net os path perf_hooks process punycode querystring
readline repl stream string_decoder sys test timers tls trace_events tty url util v8 vm wasi worker_threads
zlib""".split())

_STR = r"""['"]([^'"\n]+)['"]"""
_REQUIRE = re.compile(r"\brequire\(\s*" + _STR + r"\s*\)")
_REQUIRE_NAMES = re.compile(r"\b(?:const|let|var)\s*\{([^}]*)\}\s*=\s*require\(\s*" + _STR + r"\s*\)")
_IMPORT_FROM = re.compile(r"^\s*(?:import|export)\s+([^'\";]*?)\s+from\s+" + _STR, re.M)
_IMPORT_BARE = re.compile(r"^\s*import\s+" + _STR, re.M)
_DYNAMIC = re.compile(r"\bimport\(\s*" + _STR + r"\s*\)")
_CJS_OBJ = re.compile(r"\bmodule\.exports\s*=\s*\{")
_CJS_PROP = re.compile(r"\b(?:module\.)?exports\.([A-Za-z_$][\w$]*)\s*=")
_CJS_ANY = re.compile(r"\bmodule\.exports\s*=(?!=)(?!\s*\{)")
_ESM_DECL = re.compile(r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:const|let|var|function\*?|class)\s+([A-Za-z_$][\w$]*)", re.M)
_ESM_LIST = re.compile(r"^\s*export\s*\{([^}]*)\}(?!\s*from)", re.M)
_ESM_STAR = re.compile(r"^\s*export\s*\*\s*from", re.M)
_ESM_DEFAULT = re.compile(r"^\s*export\s+default\b", re.M)
_PY_FROM = re.compile(r"^\s*from\s+(\.*[\w.]*)\s+import\s+\(?([^)\n#]+)", re.M)
_PY_DEF = re.compile(r"^(?:async\s+def|def|class)\s+([A-Za-z_]\w*)|^([A-Za-z_]\w*)\s*(?::[^=\n]+)?=", re.M)
_PY_IMPORTED = re.compile(r"^\s*(?:from\s+\S+\s+)?import\s+\(?([^)\n#]+)", re.M)
_COMMENT = re.compile(r"/\*.*?\*/|(?<![:'\"\\])//[^\n]*", re.S)


def _files(root):
    out = []
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("."))
        for n in sorted(names):
            if n.endswith(JS + PY):
                out.append(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"))
                if len(out) >= MAX_FILES:
                    return out
    return out


def _read(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
            return f.read(MAX_BYTES)
    except OSError:
        return ""


def _resolve_js(root, base, spec):
    """The file a relative import names, or None. Tries the path, its extensions and its index file."""
    p = os.path.normpath(os.path.join(os.path.dirname(base), spec)).replace(os.sep, "/")
    if p.startswith(".."):
        return None
    cands = [p] + [p + e for e in JS + (".json",)] + [p + "/index" + e for e in JS]
    if p.endswith(".js"):             # TypeScript sources imported with a .js ending
        cands += [p[:-3] + ".ts", p[:-3] + ".tsx"]
    for c in cands:
        if os.path.isfile(os.path.join(root, c)):
            return c
    return None


def js_exports(text):
    """The names a JavaScript file exports, or None when they can't be read (module.exports = something
    built at run time, a spread, `export *`)."""
    text = _COMMENT.sub("", text)
    names, unknown = set(), False
    for m in _CJS_OBJ.finditer(text):
        body, depth, i = "", 1, m.end()
        while i < len(text) and depth:
            c = text[i]
            depth += c == "{"
            depth -= c == "}"
            if depth:
                body += c
            i += 1
        if "..." in body:
            unknown = True
        flat = re.sub(r"\{[^{}]*\}|\([^()]*\)|\[[^\[\]]*\]", "", body)
        flat = re.sub(r"\{[^{}]*\}|\([^()]*\)", "", flat)
        for part in flat.split(","):
            key = re.match(r"\s*(?:async\s+)?['\"]?([A-Za-z_$][\w$]*)['\"]?", part)
            if key:
                names.add(key.group(1))
    names.update(_CJS_PROP.findall(text))
    if _CJS_ANY.search(text):
        unknown = True
    names.update(_ESM_DECL.findall(text))
    for m in _ESM_LIST.finditer(text):
        for part in m.group(1).split(","):
            bits = part.split(" as ")
            if bits[-1].strip():
                names.add(bits[-1].strip())
    if _ESM_DEFAULT.search(text):
        names.add("default")
    if _ESM_STAR.search(text):
        unknown = True
    if not names and not unknown:
        return None                    # exports nothing we can see (a script): don't judge its importers
    return None if unknown else names


def _names(spec):
    """`a, b: c, d = 1` -> [a, b, d] (the names taken from the module)."""
    out = []
    for part in spec.split(","):
        part = part.split("=")[0].strip()
        if not part or part.startswith("..."):
            continue
        name = re.split(r"\s*:\s*|\s+as\s+", part)[0].strip()
        if re.fullmatch(r"[A-Za-z_$][\w$]*", name):
            out.append(name)
    return out


def _pkg_name(spec):
    if spec.startswith("node:"):
        return None
    parts = spec.split("/")
    name = "/".join(parts[:2]) if spec.startswith("@") else parts[0]
    return None if name in NODE_BUILTINS else name


def _py_module(root, base, mod):
    """The file a Python import names inside the workspace, or None (an outside package)."""
    dots = len(mod) - len(mod.lstrip("."))
    rest = mod.lstrip(".").replace(".", "/")
    if dots:
        d = os.path.dirname(base)
        for _ in range(dots - 1):
            d = os.path.dirname(d)
        start = [d]
    else:
        start = [os.path.dirname(base), ""]
    for d in start:
        p = os.path.normpath(os.path.join(d, rest)).replace(os.sep, "/") if rest else d
        for c in (p + ".py", p + "/__init__.py"):
            if os.path.isfile(os.path.join(root, c)):
                return c
    if dots:
        return False                   # a relative import that names nothing here: a real problem
    return None


def py_defines(text):
    names = set()
    for a, b in _PY_DEF.findall(text):
        names.add(a or b)
    for m in _PY_IMPORTED.finditer(text):
        for part in m.group(1).split(","):
            bits = part.strip().split(" as ")
            if bits[-1].strip():
                names.add(bits[-1].strip().split(".")[0])
    return names


_SERVE_JS = re.compile(r"\b(sendFile|static|render)\s*\(")
_SERVE_PY = re.compile(r"\b(render_template|send_file|FileResponse|StaticFiles)\s*\(")
_LIT = re.compile(r"""(?<![\w$])(['"])([^'"\n]*)\1""")
_EXT = re.compile(r"\.[A-Za-z0-9]{2,5}$")
VIEW_EXTS = (".ejs", ".pug", ".hbs", ".handlebars", ".html", ".htm", ".njk", ".mustache", ".jinja", ".j2")


def _call_args(code, start):
    """The text between the parenthesis at code[start - 1] and the one that closes it (or "")."""
    depth, i = 1, start
    while i < len(code) and depth and i - start < 600:
        depth += code[i] == "("
        depth -= code[i] == ")"
        i += 1
    return code[start:i - 1] if depth == 0 else ""


def _first_arg(args):
    """The first argument of a call's argument text: up to the first comma outside brackets and quotes.
    express.static(path.join(__dirname, 'public'), { maxAge: '1h' }) gives path.join(__dirname, 'public'),
    so an option's value such as '1h' is never read as part of the path (the b36 booking run)."""
    depth, quote, i = 0, None, 0
    while i < len(args):
        ch = args[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "'\"`":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            return args[:i]
        i += 1
    return args


def _all_files(root, limit=3000):
    out = []
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("."))
        for n in names:
            out.append(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"))
            if len(out) >= limit:
                return out
    return out


def _exists(root, base, parts, want_dir=False):
    """Does the path made of parts exist next to the file base, or from the project's top folder?"""
    rel = "/".join(p.strip("/") for p in parts if p.strip("/") and p.strip() != ".")
    test = os.path.isdir if want_dir else os.path.isfile
    top_root = os.path.normpath(root)
    for top in (os.path.dirname(base), ""):
        full = os.path.normpath(os.path.join(root, top, rel))
        if (full == top_root or full.startswith(top_root + os.sep)) and test(full):
            return True
    return False


def served_problems(root, rel, code, everything=None):
    """Pages, templates and static folders that code in rel serves by a fixed name and that don't exist.
    Only names written out in full are judged: a path built from a variable is left alone."""
    out = []
    pattern = _SERVE_JS if rel.endswith(JS) else _SERVE_PY
    files = everything if everything is not None else None
    for m in pattern.finditer(code):
        kind, args = m.group(1), _call_args(code, m.end())
        if not args or "${" in args or "+" in args or "`" in args:
            continue
        lits = [v for _, v in _LIT.findall(args)]
        if not lits:
            continue
        before = code[max(0, m.start() - 14):m.start()]
        if kind == "render":
            if not re.match(r"\s*['\"]", args) or not re.search(r"\b(res|response|reply)\.$", before):
                continue
            name = lits[0].strip("/")
            if not name:
                continue
            files = files if files is not None else _all_files(root)
            stem = os.path.splitext(name)[0] if name.endswith(VIEW_EXTS) else name
            if not any(f == name or f.endswith("/" + name) or
                       (f.endswith(VIEW_EXTS) and (os.path.splitext(f)[0] == stem or
                                                   os.path.splitext(f)[0].endswith("/" + stem))) for f in files):
                out.append(f"{rel} renders the view {name}, which does not exist")
        elif kind == "render_template":
            name = lits[0]
            files = files if files is not None else _all_files(root)
            if not any(f.endswith("templates/" + name) for f in files):
                out.append(f"{rel} renders templates/{name}, which does not exist")
        elif kind in ("static", "StaticFiles"):
            if kind == "static" and not re.search(r"\b(express|serveStatic)\.?$", before):
                continue
            if kind == "StaticFiles":
                d = re.search(r"directory\s*=\s*['\"]([^'\"]+)['\"]", args)
                if not d:
                    continue
                parts = [d.group(1)]
            else:
                first = _first_arg(args)
                lits = [v for _, v in _LIT.findall(first)]
                if not lits or "${" in first or "+" in first:
                    continue
                parts = lits if ("__dirname" in first or "join" in first or "resolve" in first) else lits[:1]
            if not _exists(root, rel, parts, want_dir=True):
                out.append(f"{rel} serves the folder {'/'.join(p.strip('/') for p in parts)}, which does not exist")
        else:                                   # sendFile, send_file, FileResponse
            first = _first_arg(args)
            flits = [v for _, v in _LIT.findall(first)]
            if not flits:
                continue
            if kind == "sendFile":
                rest = args[len(first):]        # the options: only root: is part of the path, never maxAge etc.
                r = re.search(r"\broot\s*:", rest)
                root_lits = [v for _, v in _LIT.findall(_first_arg(rest[r.end():]))] if r else []
                parts = root_lits + flits
            else:
                parts = flits[:1]
            if not _EXT.search(parts[-1]):
                continue
            if not _exists(root, rel, parts):
                out.append(f"{rel} serves {'/'.join(p.strip('/') for p in parts)}, which does not exist")
    return out


def check(root):
    """Problems a start would trip on, as plain sentences, plus what was looked at."""
    problems, files = [], _files(root)
    if not files and not os.path.isfile(os.path.join(root, "package.json")):
        return {"files": 0, "problems": []}
    deps, pkg = None, None
    if os.path.isfile(os.path.join(root, "package.json")):
        try:
            pkg = json.loads(_read(root, "package.json") or "{}")
        except ValueError as e:
            problems.append(f"package.json is not valid JSON ({e})")
            pkg = None
    if isinstance(pkg, dict):
        deps = set()
        for k in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            deps.update((pkg.get(k) or {}).keys())
        main = pkg.get("main")
        if isinstance(main, str) and main and not _resolve_js(root, "package.json", "./" + main.lstrip("./")):
            problems.append(f'package.json "main" is {main}, which does not exist')
        start = ((pkg.get("scripts") or {}).get("start") or "")
        m = re.search(r"\bnode\s+(?:--\S+\s+)*([^\s&|;]+)", start)
        if m and not _resolve_js(root, "package.json", "./" + m.group(1).lstrip("./")):
            problems.append(f'the start script runs {m.group(1)}, which does not exist')
    exports_cache = {}

    def exports_of(rel):
        if rel not in exports_cache:
            exports_cache[rel] = js_exports(_read(root, rel)) if rel.endswith(JS) else None
        return exports_cache[rel]

    missing_pkgs = {}
    everything = _all_files(root)
    for rel in files:
        text = _read(root, rel)
        if rel.endswith(JS):
            code = _COMMENT.sub("", text)
            specs = set(_REQUIRE.findall(code)) | {s for _, s in _IMPORT_FROM.findall(code)} \
                | set(_IMPORT_BARE.findall(code)) | set(_DYNAMIC.findall(code))
            for spec in sorted(specs):
                if spec.startswith("."):
                    if not _resolve_js(root, rel, spec):
                        problems.append(f"{rel} imports {spec}, which does not exist")
                elif deps is not None:
                    name = _pkg_name(spec)
                    if name and name not in deps:
                        missing_pkgs.setdefault(name, rel)
            taken = [(n, s) for n, s in _REQUIRE_NAMES.findall(code)]
            for what, s in _IMPORT_FROM.findall(code):
                m = re.search(r"\{([^}]*)\}", what)
                if m and not what.strip().startswith("*"):
                    taken.append((m.group(1), s))
            problems.extend(served_problems(root, rel, code, everything))
            for names, spec in taken:
                if not spec.startswith("."):
                    continue
                target = _resolve_js(root, rel, spec)
                have = exports_of(target) if target else None
                if have is None:
                    continue
                for n in _names(names.replace(" as ", ":")):
                    if n not in have and n != "default":
                        problems.append(f"{rel} takes {n} from {spec}, but {target} does not export it")
        elif rel.endswith(PY):
            problems.extend(served_problems(root, rel, text, everything))
            for mod, names in _PY_FROM.findall(text):
                target = _py_module(root, rel, mod)
                if target is False:
                    problems.append(f"{rel} imports from {mod}, which does not exist")
                    continue
                if not target:
                    continue
                have = py_defines(_read(root, target))
                for n in [x.strip().split(" as ")[0].strip() for x in names.split(",")]:
                    if not n or n == "*" or not re.fullmatch(r"[A-Za-z_]\w*", n):
                        continue
                    sub = _py_module(root, target, "." + n) if target.endswith("__init__.py") else None
                    if n not in have and not sub:
                        problems.append(f"{rel} imports {n} from {mod}, but {target} does not define it")
    for name, rel in sorted(missing_pkgs.items()):
        problems.append(f"{rel} requires the package {name}, which package.json does not list")
    # Payment and message code (2.0.0b53): keys in code, unsigned webhooks, paid-from-return-page, own card fields.
    from . import appservices
    problems += appservices.scan(root)
    return {"files": len(files), "problems": problems}


def code_map(root, limit=60):
    """Each code file with the names it exports, so later tasks build on what exists. Short text."""
    lines = []
    if os.path.isfile(os.path.join(root, "package.json")):
        try:
            pkg = json.loads(_read(root, "package.json") or "{}")
            lines.append(f"package.json: main {pkg.get('main', '-')}; start: {(pkg.get('scripts') or {}).get('start', '-')}; "
                         f"dependencies: {', '.join(sorted((pkg.get('dependencies') or {}).keys())) or '-'}")
        except ValueError:
            lines.append("package.json: not valid JSON")
    for rel in _files(root)[:limit]:
        text = _read(root, rel)
        if rel.endswith(JS):
            have = js_exports(text)
            names = ", ".join(sorted(have)) if have else ("(exports built at run time)" if have is None and
                                                         re.search(r"module\.exports|export\s", text) else "(no exports)")
        else:
            top = sorted({a or b for a, b in _PY_DEF.findall(text) if not (a or b).startswith("_")})
            names = ", ".join(top[:20]) or "(no top-level names)"
        lines.append(f"{rel}: {names}")
    return "\n".join(lines)
