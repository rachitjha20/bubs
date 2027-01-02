"""Work on GitHub projects (planned 2.0.0b60): open a repository from the person's own GitHub account, let
the team change it like any project folder, then send the changes back as a pull request.

The rules this file keeps:

- Sending is the person's own press. Nothing here is a tool: no role, plan step, schedule or MCP call can
  reach it. Only the web app's and Bubs Desktop's "Send as pull request" button calls it, after a review.
  Opening (cloning) a repository and "Get latest" only read from GitHub and only change the project folder.
- The review shows exactly what goes: the repository and who can see it, the branch, the base, the title and
  description, every changed file with its lines added and removed, the files left out (secret files, local
  databases, Bubs' own files) and the security check on exactly the files that go. Send is refused when the
  files changed since the review. A "fix" finding locks Send; "Send anyway" must name every finding.
- Bubs never pushes to the repository's default branch and never force-pushes. Changes go on a branch of
  their own (bubs/...), and a pull request asks the repository's people to merge it.
- The GitHub token lives in the OS keyring or the private keys file (service.env), never in a run, an event,
  a log, the project folder, .git/config, the AI's context or a record. Git gets it only through its
  environment, for github.com only, for the one command that needs it.
- Git runs with the repository's hooks, filters and helpers switched off. A folder whose .git/config holds
  settings Bubs didn't expect (something that could run a program, or send the token elsewhere) is refused,
  because Bubs' own commit and push would otherwise run them.
"""
import base64
import hashlib
import json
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

from . import BubsError, keys
from .db import home

API = "https://api.github.com"          # tests point these at a stand-in
GIT_HOST = "https://github.com"
ENV_NAME = "BUBS_GITHUB_TOKEN"
KEYRING_SERVICE = "bubs-github"
KEYRING_USER = "token"
TOKEN_PAGE = "https://github.com/settings/personal-access-tokens/new"
TOKEN_HELP = ("Make a fine-grained token for only the repositories you want Bubs to work on, with "
              "\"Contents: Read and write\" and \"Pull requests: Read and write\".")
BRANCH_PREFIX = "bubs/"
MIN_GIT = (2, 31)                       # GIT_CONFIG_COUNT, so the token never appears in a command line
MAX_FILES = 2000
MAX_TITLE = 200
MAX_BODY = 20_000
REPO_PART = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
BRANCH = re.compile(r"^(?!.*\.\.)(?!.*//)(?!.*@\{)[A-Za-z0-9][A-Za-z0-9._/-]{0,99}(?<![./])$")

DB_EXT = (".db", ".sqlite", ".sqlite3", ".db-journal", ".db-wal", ".db-shm")
SECRET_GLOBS = ("*.pem", "*.key", "id_rsa", "id_ed25519", "*.p12", "*.pfx", ".npmrc", ".pypirc", ".netrc",
                "credentials.json", "service-account*.json", "*.kdbx")

# .git/config keys a normal clone has. Anything else (a hook folder, a filter, fsmonitor, an include, a
# credential helper, url rewriting, an ssh command...) is refused, because it could run a program when Bubs
# commits or send the token to another address.
SAFE_CONFIG = re.compile(r"^(core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|"
                         r"precomposeunicode|symlinks|autocrlf|eol|safecrlf)|remote\.[^.]+\.(url|fetch|pushurl)|"
                         r"branch\.[^.]+(\.[^.]+)*\.(remote|merge|rebase)|user\.(name|email)|pull\.(rebase|ff)|"
                         r"init\.defaultbranch|extensions\.(objectformat|worktreeconfig)|"
                         r"gc\.auto|fetch\.prune|push\.autosetupremote)$", re.I)

_lock = threading.RLock()


# ---------------------------------------------------------------- the token
def token(env=None):
    """The token, or None. Read at the moment it is needed and never kept anywhere else."""
    env = os.environ if env is None else env
    if env.get(ENV_NAME):
        return env[ENV_NAME]
    kr = keys._keyring()
    if kr is not None:
        try:
            return kr.get_password(KEYRING_SERVICE, KEYRING_USER)
        except Exception:
            return None
    return None


def where(env=None):
    env = os.environ if env is None else env
    if env.get(ENV_NAME):
        return "keys file" if ENV_NAME in _loaded else f"environment variable {ENV_NAME}"
    kr = keys._keyring()
    if kr is not None:
        try:
            if kr.get_password(KEYRING_SERVICE, KEYRING_USER):
                return "OS keyring"
        except Exception:
            pass
    return "missing"


_loaded = set()


def remember_loaded(names):
    if ENV_NAME in names:
        _loaded.add(ENV_NAME)


def _check_token(raw):
    if not isinstance(raw, str):
        raise BubsError("paste the token as text")
    t = raw.strip()
    if not t or len(t) > 400 or any(c.isspace() for c in t) or not t.isprintable():
        raise BubsError("that doesn't look like a GitHub token (one line, no spaces)")
    return t


def store_token(raw, environ=None):
    t = _check_token(raw)
    environ = os.environ if environ is None else environ
    kr = keys._keyring()
    if kr is not None:
        try:
            kr.set_password(KEYRING_SERVICE, KEYRING_USER, t)
            environ.pop(ENV_NAME, None)
            return "OS keyring"
        except Exception:
            pass
    from . import publish, service
    publish.write_env(service.env_file(), ENV_NAME, t)
    environ[ENV_NAME] = t
    _loaded.add(ENV_NAME)
    return "keys file"


def forget_token(environ=None):
    environ = os.environ if environ is None else environ
    environ.pop(ENV_NAME, None)
    kr = keys._keyring()
    if kr is not None:
        try:
            kr.delete_password(KEYRING_SERVICE, KEYRING_USER)
        except Exception:
            pass
    from . import publish, service
    if os.path.exists(service.env_file()):
        publish.write_env(service.env_file(), ENV_NAME, None)
    _loaded.discard(ENV_NAME)
    with _lock:
        if os.path.exists(_account_path()):
            os.remove(_account_path())


def mask(text, extra=()):
    from . import security
    out = security.redact(str(text or ""))
    t = token()
    if t:
        out = out.replace(t, "[token hidden]")
        out = out.replace(base64.b64encode(f"x-access-token:{t}".encode()).decode(), "[token hidden]")
    for x in extra:
        if x and len(x) >= 6:
            out = out.replace(x, "[token hidden]")
    out = re.sub(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", "[token hidden]", out)
    out = re.sub(r"(?i)(authorization:\s*\w+\s+)[A-Za-z0-9._~+/=-]{8,}", r"\1[token hidden]", out)
    return out


# ---------------------------------------------------------------- records (no secrets)
def _dir():
    d = os.path.join(home(), "github")
    os.makedirs(d, exist_ok=True)
    return d


def _account_path():
    return os.path.join(_dir(), "account.json")


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def record_path(pid):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", pid or ""):
        raise BubsError("bad project id")
    return os.path.join(_dir(), f"{pid}.json")


def link(pid):
    """The project's GitHub link ({owner, repo, ...}), or None when it isn't a GitHub project."""
    return _read_json(record_path(pid), None)


def _save_link(pid, rec):
    with _lock:
        rec["prs"] = (rec.get("prs") or [])[:50]
        _write_json(record_path(pid), rec)


def unlink(pid):
    """Forget the link. The folder and its git history stay as they are."""
    with _lock:
        p = record_path(pid)
        if os.path.exists(p):
            os.remove(p)


# ---------------------------------------------------------------- GitHub's API
class GitHubError(BubsError):
    pass


def _api(method, path, body=None, tok=None, ok=(200,), timeout=30):
    tok = tok or token()
    if not tok:
        raise BubsError("connect GitHub in Settings first")
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
         "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "bubs-app"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    except (urllib.error.URLError, OSError) as e:
        raise GitHubError(f"couldn't reach GitHub: {mask(getattr(e, 'reason', e))}")
    try:
        doc = json.loads(raw or b"{}")
    except ValueError:
        doc = {"message": raw[:300].decode("utf-8", "replace")}
    if code not in ok:
        msg = doc.get("message") if isinstance(doc, dict) else None
        errs = doc.get("errors") if isinstance(doc, dict) else None
        if errs and isinstance(errs, list):
            msg = (msg or "") + ": " + "; ".join(str(e.get("message") or e.get("code") or e) if isinstance(e, dict)
                                                 else str(e) for e in errs[:3])
        hint = {401: " (the token is wrong or has expired: save a new one in Settings)",
                403: " (the token isn't allowed to do this: check its permissions for this repository)",
                404: " (GitHub can't find it, or the token can't see it)"}.get(code, "")
        raise GitHubError(f"GitHub said {code}: {mask(msg or '')}{hint}")
    return doc


def connect(raw_token=None):
    """Save a token (when given) and check it with one read-only call. Returns who it belongs to."""
    if raw_token is not None:
        store_token(raw_token)
    if not token():
        raise BubsError("no GitHub token yet")
    u = _api("GET", "/user")
    acc = {"login": u.get("login"), "id": u.get("id"), "name": u.get("name") or u.get("login"),
           "checked_at": time.time()}
    with _lock:
        _write_json(_account_path(), acc)
    return {"account": acc["login"], "token": where()}


def account():
    """Settings view: connected or not, and as whom. Never the token."""
    w = where()
    acc = _read_json(_account_path(), {}) if w != "missing" else {}
    return {"connected": w != "missing", "token": w, "account": acc.get("login"), "token_page": TOKEN_PAGE,
            "token_help": TOKEN_HELP, "git": git_status()}


def _identity():
    """Who Bubs' commits are by: the person's own GitHub name and their private no-reply address."""
    acc = _read_json(_account_path(), {})
    if not acc.get("login") or not acc.get("id"):
        connect()
        acc = _read_json(_account_path(), {})
    login, uid = acc.get("login"), acc.get("id")
    if not login or not uid:
        raise BubsError("Bubs couldn't tell which GitHub account this is: save the token again in Settings")
    return acc.get("name") or login, f"{uid}+{login}@users.noreply.github.com"


def parse_repo(raw):
    """owner/repo from 'owner/repo' or a github.com address. Anything else is refused."""
    if not isinstance(raw, str) or not raw.strip():
        raise BubsError("give the repository as owner/name or its GitHub address")
    s = raw.strip()
    m = re.match(r"^(?:https?://(?:www\.)?github\.com/|git@github\.com:)?([^/\s]+)/([^/\s#?]+?)(?:\.git)?/?(?:[#?].*)?$", s)
    if not m or not REPO_PART.match(m.group(1)) or not REPO_PART.match(m.group(2)) or m.group(2) in (".", ".."):
        raise BubsError("that isn't a GitHub repository: use owner/name, such as octocat/hello-world")
    return m.group(1), m.group(2)


def repo_info(owner, repo):
    d = _api("GET", f"/repos/{owner}/{repo}")
    perms = d.get("permissions") or {}
    return {"owner": (d.get("owner") or {}).get("login") or owner, "repo": d.get("name") or repo,
            "full_name": d.get("full_name") or f"{owner}/{repo}", "private": bool(d.get("private")),
            "default_branch": d.get("default_branch") or "main", "html_url": d.get("html_url"),
            "can_push": bool(perms.get("push") or perms.get("admin") or perms.get("maintain")),
            "archived": bool(d.get("archived")), "size_kb": d.get("size") or 0}


# ---------------------------------------------------------------- git, run safely
def git_status():
    exe = shutil.which("git")
    if not exe:
        return {"found": False, "text": "Git isn't installed on this computer. Install it to work on GitHub projects."}
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return {"found": False, "text": "Git didn't start."}
    m = re.search(r"(\d+)\.(\d+)", out)
    ver = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    if ver < MIN_GIT:
        return {"found": False, "version": out.strip(), "text": f"Git {MIN_GIT[0]}.{MIN_GIT[1]} or newer is needed."}
    return {"found": True, "version": out.strip()}


def _no_hooks_dir():
    d = os.path.join(_dir(), "no-hooks")
    os.makedirs(d, exist_ok=True)
    return d


def _remote(owner, repo):
    return f"{GIT_HOST.rstrip('/')}/{owner}/{repo}.git"


def _git(args, cwd=None, auth=False, timeout=300, ok=(0,), what="git"):
    """Run one git command with the repository's hooks, filters and helpers off. With auth, the token goes
    to github.com only, through the environment (never the command line or a file)."""
    st = git_status()
    if not st["found"]:
        raise BubsError(st["text"])
    safe = ["-c", f"core.hooksPath={_no_hooks_dir()}", "-c", "core.fsmonitor=false", "-c", "credential.helper=",
            "-c", "core.askPass=", "-c", "protocol.ext.allow=never", "-c", "commit.gpgSign=false",
            "-c", "tag.gpgSign=false", "-c", "core.sshCommand=false", "-c", "submodule.recurse=false"]
    if not GIT_HOST.startswith("https://"):
        safe += ["-c", "protocol.file.allow=always"]      # the test stand-in only
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != ENV_NAME}
    # The computer's own git settings stay (on Windows they hold core.autocrlf, so a file Bubs saved with
    # CRLF line ends isn't every line changed); what could run a program or ask for a password is off above.
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": "", "GCM_INTERACTIVE": "never",
                "LC_ALL": "C"})
    secret = None
    if auth:
        tok = token()
        if not tok:
            raise BubsError("connect GitHub in Settings first")
        secret = base64.b64encode(f"x-access-token:{tok}".encode()).decode()
        env.update({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"http.{GIT_HOST.rstrip('/')}/.extraheader",
                    "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {secret}"})
    try:
        p = subprocess.run(["git", *safe, *args], cwd=cwd, env=env, capture_output=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise BubsError(f"{what} took too long and was stopped")
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    if p.returncode not in ok:
        raise BubsError(f"{what} failed: {mask((err or out).strip()[-600:], [secret] if secret else ())}")
    return out


def check_config(root):
    """Refuse a repository whose .git/config could run a program or redirect the token."""
    out = _git(["config", "--local", "--list", "--name-only"], cwd=root, ok=(0, 1), what="reading git settings")
    bad = sorted({k for k in out.split() if k and not SAFE_CONFIG.match(k)})
    if bad:
        raise BubsError("this folder's git settings (.git/config) have entries Bubs doesn't use and won't run: "
                        + ", ".join(bad[:6]) + ". Remove them, then try again.")


def _git_root(folder):
    if not folder or not os.path.isdir(os.path.join(folder, ".git")):
        return None
    return os.path.realpath(folder)


def detect(folder):
    """owner/repo when the folder is a clone of a github.com repository, else None."""
    root = _git_root(folder)
    if not root:
        return None
    try:
        url = _git(["remote", "get-url", "origin"], cwd=root, what="reading the remote").strip()
    except BubsError:
        return None
    try:
        return parse_repo(url)
    except BubsError:
        base = GIT_HOST.rstrip("/") + "/"
        if url.startswith(base):
            return parse_repo(url[len(base):])
        return None


def current_branch(root):
    return _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=root, what="reading the branch").strip()


# ---------------------------------------------------------------- open a repository
def clone(spec, parent, name=None):
    """Clone owner/repo into parent/<name>. Returns (folder, repo_info). Reads only from GitHub."""
    owner, repo = parse_repo(spec)
    info = repo_info(owner, repo)
    from .tools import check_workspace
    parent = check_workspace(parent)
    if not os.path.isdir(parent):
        raise BubsError("the folder to put it in doesn't exist")
    nm = name or info["repo"]
    if not REPO_PART.match(nm) or nm in (".", ".."):
        raise BubsError("the folder name can use letters, digits, dot, dash and underscore")
    dest = os.path.join(parent, nm)
    if os.path.exists(dest) and (not os.path.isdir(dest) or os.listdir(dest)):
        raise BubsError(f"{dest} already exists and isn't empty: pick another folder name")
    _git(["clone", "--no-recurse-submodules", "--", _remote(info["owner"], info["repo"]), dest], auth=True,
         timeout=900, what="cloning")
    return dest, info


def attach(pid, folder, info=None):
    """Link a project whose folder is a github.com clone. Checks the repository on GitHub."""
    root = _git_root(folder)
    if not root:
        raise BubsError("this project's folder isn't a git repository")
    check_config(root)
    if info is None:
        found = detect(root)
        if not found:
            raise BubsError("this folder's git remote (origin) isn't a GitHub repository")
        info = repo_info(*found)
    rec = link(pid) or {}
    rec.update({"project": pid, "owner": info["owner"], "repo": info["repo"], "full_name": info["full_name"],
                "private": info["private"], "default_branch": info["default_branch"], "html_url": info["html_url"],
                "can_push": info["can_push"], "linked_at": rec.get("linked_at") or time.time()})
    rec.setdefault("prs", [])
    _save_link(pid, rec)
    return rec


# ---------------------------------------------------------------- what would go
def _secret_name(name):
    import fnmatch
    if name == ".env" or (name.startswith(".env.") and name not in (".env.example", ".env.sample", ".env.template")):
        return True
    return any(fnmatch.fnmatch(name, p) for p in SECRET_GLOBS)


def _why_left_out(rel):
    name = rel.rsplit("/", 1)[-1]
    if _secret_name(name):
        return "secret file"
    if name.lower().endswith(DB_EXT):
        return "local database"
    if rel.startswith(".bubs/") or rel == ".bubs" or name == "bubs-notes.md":
        return "Bubs' own file"
    return None


def changed_files(root):
    """Every change git sees in the folder (the .gitignore is respected), as [{path, status}]."""
    out = _git(["status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"], cwd=root,
               what="reading the changes")
    items = []
    for entry in out.split("\0"):
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        st = "deleted" if "D" in code else "added" if code == "??" or "A" in code else "changed"
        items.append({"path": path, "status": st})
    return items


def _numstat(root, paths):
    """Lines added and removed per tracked file, against HEAD. New files count their lines."""
    stats = {}
    try:
        out = _git(["diff", "--no-ext-diff", "--no-textconv", "--numstat", "HEAD", "--"], cwd=root, what="counting lines")
    except BubsError:
        out = ""
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            stats[parts[2]] = (None if parts[0] == "-" else int(parts[0]), None if parts[1] == "-" else int(parts[1]))
    for p in paths:
        if p["path"] not in stats and p["status"] == "added":
            try:
                with open(os.path.join(root, p["path"]), "rb") as f:
                    data = f.read(2_000_000)
                stats[p["path"]] = (None, None) if b"\0" in data[:8000] else (data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1), 0)
            except OSError:
                stats[p["path"]] = (None, None)
    return stats


def file_diff(project, path):
    """One file's change, as a unified diff, for the card's "see the change". Read only."""
    root = _project_root(project)
    if not isinstance(path, str) or "\0" in path or path.startswith("/") or ".." in path.split("/"):
        raise BubsError("bad path")
    known = {c["path"] for c in changed_files(root)}
    if path not in known:
        raise BubsError("that file hasn't changed")
    out = _git(["diff", "--no-ext-diff", "--no-textconv", "HEAD", "--", path], cwd=root, what="reading the change")
    if not out:
        out = _git(["diff", "--no-ext-diff", "--no-textconv", "--no-index", "--", os.devnull, path], cwd=root,
                   ok=(0, 1), what="reading the change")
    return {"path": path, "diff": out[:200_000], "cut": len(out) > 200_000}


def _project_root(project):
    root = _git_root(project.get("folder"))
    if not root:
        raise BubsError("this project's folder isn't a git repository")
    return root


def _digest(root, files, extra):
    h = hashlib.sha256(extra.encode())
    for f in files:
        h.update(f["path"].encode() + b"\0" + f["status"].encode())
        full = os.path.join(root, f["path"])
        if f["status"] != "deleted" and os.path.isfile(full):
            with open(full, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 16), b""):
                    h.update(chunk)
        h.update(b"\0")
    return h.hexdigest()[:24]


def branch_name(title):
    s = re.sub(r"[^a-z0-9-]+", "-", (title or "").lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:40].strip("-") or "changes"
    return f"{BRANCH_PREFIX}{s}-{time.strftime('%m%d%H%M')}"


def _open_pr(rec, branch):
    for pr in rec.get("prs") or []:
        if pr.get("branch") == branch and pr.get("state") == "open":
            return pr
    return None


def default_body(goals, files, sec):
    lines = ["## What was asked", ""]
    lines += [f"- {g.strip()[:300]}" for g in goals[:10]] or \
        ["- Nothing was asked in Bubs: these changes were made directly in the project folder."]
    lines += ["", "## What changed", ""]
    lines += [f"- `{f['path']}` ({f['status']})" for f in files[:40]]
    if len(files) > 40:
        lines.append(f"- and {len(files) - 40} more")
    lines += ["", "## Checks", ""]
    if not sec.get("available"):
        lines.append("- Bubs' security check wasn't available in this version.")
    elif not sec.get("findings"):
        lines.append("- Bubs' security check found no problems in the changed files (a check, not a guarantee).")
    else:
        lines.append(f"- Bubs' security check: {sec.get('text')}.")
    lines += ["", "Made with Bubs. Please review before merging."]
    return "\n".join(lines)


def _branch_files(root, base):
    """What the branch already changed against the base, as [{path, status}] (for a pull request's body)."""
    try:
        out = _git(["diff", "--name-status", "--no-renames", "-z", f"origin/{base}...HEAD"], cwd=root,
                   what="reading the branch's changes")
    except BubsError:
        return []
    parts, items = out.split("\0"), []
    for code, path in zip(parts[0::2], parts[1::2]):
        if path:
            items.append({"path": path, "status": {"A": "added", "D": "deleted"}.get(code[:1], "changed")})
    return items


def _whole_pr(committed, files):
    """The branch's committed changes plus the new ones, one entry per path (a file deleted now wins)."""
    seen = {f["path"]: dict(f) for f in committed}
    for f in files:
        old = seen.get(f["path"])
        if old and old["status"] == "added" and f["status"] != "deleted":
            continue          # added by the pull request and changed again: still "added" for the PR
        if old and old["status"] == "added" and f["status"] == "deleted":
            seen.pop(f["path"])
            continue
        seen[f["path"]] = {"path": f["path"], "status": f["status"]}
    return sorted(seen.values(), key=lambda f: f["path"])


def review(project, title=None, body=None, branch=None, goals=(), checker=None):
    """Everything the person sees before Send. Changes nothing anywhere."""
    pid = project["id"]
    rec = link(pid)
    if not rec:
        raise BubsError("this project isn't linked to a GitHub repository")
    root = _project_root(project)
    check_config(root)
    connected = token() is not None
    cur = current_branch(root)
    base = rec.get("default_branch") or "main"
    all_changes = changed_files(root)
    files, left_out = [], []
    for c in all_changes:
        why = _why_left_out(c["path"])
        (left_out.append({**c, "why": why}) if why else files.append(c))
    stats = _numstat(root, files)
    for f in files:
        a, d = stats.get(f["path"], (None, None))
        f["added"], f["removed"] = a, d
    problems = []
    if len(files) > MAX_FILES:
        problems.append(f"That's more than {MAX_FILES} changed files: Bubs won't send that many in one pull request.")
    on_bubs_branch = cur.startswith(BRANCH_PREFIX)
    existing = _open_pr(rec, cur) if on_bubs_branch else None
    if cur == "HEAD":
        problems.append("The folder isn't on a branch (a detached HEAD). Press Get latest first.")
    elif not on_bubs_branch and cur != base:
        problems.append(f"The folder is on the branch {cur}, which Bubs didn't make. Bubs sends only from its own "
                        f"bubs/ branches or from {base}.")
    done_pr = next((p for p in rec.get("prs") or [] if p.get("branch") == cur and p.get("state") in ("merged", "closed")),
                   None) if on_bubs_branch and existing is None else None
    if done_pr:
        problems.append(f"The pull request for this branch was {done_pr['state']} on GitHub. Press Get latest to "
                        f"start the next change from an up-to-date {base}.")
    if not files and not (existing is None and on_bubs_branch and _ahead(root, base)):
        problems.append("There are no changes to send yet.")
    if not rec.get("can_push"):
        problems.append(f"Your GitHub account can't push to {rec['full_name']}. Ask its owner for write access "
                        "(Bubs doesn't make forks yet).")
    title = " ".join((title or "").split())[:MAX_TITLE] or (existing or {}).get("title") or \
        (" ".join(goals[0].split())[:80] if goals else "Changes made in Bubs")
    if on_bubs_branch:
        br = cur
    else:
        br = branch.strip() if isinstance(branch, str) and branch.strip() else branch_name(title)
        if not br.startswith(BRANCH_PREFIX):
            br = BRANCH_PREFIX + br
    if not BRANCH.match(br) or br == base:
        raise BubsError("the branch name can use letters, digits, dot, dash, underscore and slashes")
    from .publish import security as sec_check
    sec_files = [{"path": f["path"], "size": 0} for f in files if f["status"] != "deleted"
                 and os.path.isfile(os.path.join(root, f["path"]))]
    sec = sec_check(root, sec_files, checker) if sec_files else {"available": True, "fix": 0, "note": 0,
                                                                  "findings": [], "text": "Nothing to check"}
    if not sec["available"]:
        problems.append("The security check isn't available, so Send needs \"Send anyway\".")
    # Bubs' own description covers the whole pull request, so a second send refreshes it; a description the
    # person wrote is kept as it is.
    all_goals = list(dict.fromkeys([*((existing or {}).get("goals") or []), *[g for g in goals if g.strip()]]))
    pr_files = _whole_pr(_branch_files(root, base), files) if existing else files
    auto = default_body(all_goals, pr_files, sec)[:MAX_BODY]
    if body is None or not str(body).strip():
        kept = existing and not existing.get("body_auto", str(existing.get("body") or "").startswith("## What was asked"))
        body = existing["body"] if kept and existing.get("body") else auto
    body = str(body)[:MAX_BODY]
    digest = _digest(root, files, f"{br}|{base}|{title}|{hashlib.sha256(body.encode()).hexdigest()[:12]}")
    return {
        "project": pid, "repo": rec["full_name"], "html_url": rec.get("html_url"), "private": rec.get("private"),
        "who_can_see": ("People who can see the private repository " if rec.get("private") else
                        "Anyone (it's a public repository): ") + rec["full_name"],
        "connected": connected, "account": account().get("account") if connected else None,
        "branch": br, "new_branch": not on_bubs_branch, "base": base, "current_branch": cur,
        "update": existing is not None, "pr": existing,
        "title": title, "body": body, "body_auto": body == auto, "goals": all_goals[:20], "files": files, "file_count": len(files), "left_out": left_out,
        "security": sec, "problems": problems, "digest": digest,
        "can_send": connected and not problems and sec["available"] and sec["fix"] == 0,
        "_root": root,
    }


def _ahead(root, base):
    try:
        out = _git(["rev-list", "--count", f"origin/{base}..HEAD"], cwd=root, what="counting commits")
        return int(out.strip() or 0) > 0
    except (BubsError, ValueError):
        return False


def public(rv):
    return {k: v for k, v in rv.items() if not k.startswith("_")}


# ---------------------------------------------------------------- send (the person's press)
def send(project, body, checker=None, goals=()):
    """Check the person's confirmations against a fresh review, then commit, push the branch and open (or
    update) the pull request. Returns the pull request."""
    body = body or {}
    if body.get("confirm") is not True:
        raise BubsError("sending needs the person's own press of Send")
    rv = review(project, title=body.get("title"), body=body.get("body"), branch=body.get("branch"), goals=goals,
                checker=checker)
    if body.get("digest") != rv["digest"]:
        raise BubsError("the files changed since you looked: check the review again")
    if not rv["connected"]:
        raise BubsError("connect GitHub in Settings first")
    blocking = [p for p in rv["problems"] if not p.startswith("The security check isn't available")]
    if blocking:
        raise BubsError(blocking[0])
    sec = rv["security"]
    if not sec["available"] or sec["fix"]:
        want = sorted(f["id"] for f in sec["findings"] if f["level"] == "fix") or ["no-check"]
        if sorted(body.get("send_anyway") or []) != want:
            raise BubsError("the security check found problems: fix them, or confirm \"Send anyway\" for each one")
    pid, root = project["id"], rv["_root"]
    rec = link(pid)
    with _lock:
        name, email = _identity()
        if rv["new_branch"]:
            _git(["switch", "-c", rv["branch"]], cwd=root, what="making the branch")
        if rv["files"]:
            paths = [f["path"] for f in rv["files"]]
            for i in range(0, len(paths), 200):
                _git(["add", "-A", "--", *paths[i:i + 200]], cwd=root, what="adding the files")
            _git(["-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "--no-verify", "-q",
                  "-m", rv["title"], "-m", "Made with Bubs."], cwd=root, what="saving the commit")
        # Never a force push, never the default branch.
        if rv["branch"] == rv["base"]:
            raise BubsError("Bubs doesn't push to the default branch")
        try:
            _git(["push", "--porcelain", _remote(rec["owner"], rec["repo"]),
                  f"HEAD:refs/heads/{rv['branch']}"], cwd=root, auth=True, timeout=600, what="sending to GitHub")
        except BubsError as e:
            raise BubsError(f"{e}. Your changes are saved in the folder on the branch {rv['branch']}; "
                            "nothing was changed on GitHub.")
        sha = _git(["rev-parse", "HEAD"], cwd=root, what="reading the commit").strip()
        if rv["update"] and rv["pr"]:
            pr = dict(rv["pr"])
            if rv["body"] != pr.get("body") or rv["title"] != pr.get("title"):
                try:
                    _api("PATCH", f"/repos/{rec['owner']}/{rec['repo']}/pulls/{int(pr['number'])}",
                         {"title": rv["title"], "body": rv["body"]})
                    pr.update({"title": rv["title"], "body": rv["body"]})
                except BubsError:
                    pass      # the commits went; an old description isn't worth failing the send for
            pr.update({"head_sha": sha, "updated_at": time.time(), "state": "open",
                       "body_auto": rv["body_auto"], "goals": rv["goals"]})
            kind = "updated"
        else:
            d = _api("POST", f"/repos/{rec['owner']}/{rec['repo']}/pulls",
                     {"title": rv["title"], "head": rv["branch"], "base": rv["base"], "body": rv["body"],
                      "maintainer_can_modify": True}, ok=(201,))
            pr = {"number": d.get("number"), "url": d.get("html_url"), "title": rv["title"], "body": rv["body"],
                  "branch": rv["branch"], "base": rv["base"], "state": "open", "head_sha": sha,
                  "body_auto": rv["body_auto"], "goals": rv["goals"],
                  "opened_at": time.time(), "updated_at": time.time()}
            kind = "opened"
        rec = link(pid)
        prs = [p for p in rec.get("prs") or [] if p.get("number") != pr.get("number")]
        rec["prs"] = [{**pr, "pressed_by": "person", "send_anyway": body.get("send_anyway") or []}] + prs
        rec["last_sent_at"] = time.time()
        _save_link(pid, rec)
    return {"kind": kind, "pr": pr, "files": rv["file_count"], "branch": rv["branch"]}


# ---------------------------------------------------------------- state and "Get latest"
def state(project, refresh=False):
    """The link, the folder's branch and changes count, and the pull requests (their GitHub state when
    refresh is set: open, merged or closed)."""
    rec = link(project["id"])
    if not rec:
        found = None
        try:
            found = detect(project.get("folder"))
        except BubsError:
            pass
        return {"linked": False, "can_link": bool(found), "found": "/".join(found) if found else None}
    root = _git_root(project.get("folder"))
    out = {"linked": True, **{k: rec.get(k) for k in ("full_name", "html_url", "private", "default_branch",
                                                      "can_push")},
           "prs": rec.get("prs") or [], "folder_ok": bool(root)}
    if root:
        try:
            out["branch"] = current_branch(root)
            out["changes"] = len(changed_files(root))
        except BubsError as e:
            out["folder_error"] = str(e)
    if refresh and token():
        changed = False
        for pr in out["prs"][:10]:
            if pr.get("state") != "open" or not pr.get("number"):
                continue
            try:
                d = _api("GET", f"/repos/{rec['owner']}/{rec['repo']}/pulls/{int(pr['number'])}")
            except BubsError:
                continue
            new = "merged" if d.get("merged_at") else d.get("state") or "open"
            if new != pr.get("state"):
                pr["state"] = new
                changed = True
        if changed:
            rec["prs"] = out["prs"]
            _save_link(project["id"], rec)
    return out


def get_latest(project, body=None):
    """Go back to the default branch and bring it up to date from GitHub, for the next piece of work.
    Refused while the folder holds changes that haven't been sent, so nothing is lost."""
    body = body or {}
    if body.get("confirm") is not True:
        raise BubsError("getting the latest needs the person's own press")
    rec = link(project["id"])
    if not rec:
        raise BubsError("this project isn't linked to a GitHub repository")
    root = _project_root(project)
    check_config(root)
    pending = [c for c in changed_files(root) if not _why_left_out(c["path"])]
    if pending:
        raise BubsError(f"{len(pending)} changed file(s) haven't been sent yet. Send them as a pull request "
                        "first, or undo them, so nothing is lost.")
    base = rec.get("default_branch") or "main"
    _git(["fetch", "--no-recurse-submodules", _remote(rec["owner"], rec["repo"]),
          f"+refs/heads/{base}:refs/remotes/origin/{base}"], cwd=root, auth=True, timeout=600, what="getting the latest")
    _git(["switch", base], cwd=root, what="switching to " + base)
    _git(["merge", "--ff-only", f"origin/{base}"], cwd=root, what="bringing it up to date")
    return {"branch": base, "head": _git(["rev-parse", "--short", "HEAD"], cwd=root).strip()}
