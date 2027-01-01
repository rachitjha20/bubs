"""Run Bubs as a background service that starts at login, and the API token integrations use.

`service install` registers the web app and its API (127.0.0.1 only) with the system's own service manager:

- Linux: a systemd user unit, ~/.config/systemd/user/bubs-app.service (`systemctl --user`)
- macOS: a launchd agent, ~/Library/LaunchAgents/dev.bubs.app.plist (`launchctl`)
- Windows: a Task Scheduler task "Bubs app" that starts at logon (`schtasks`)

A service doesn't see the keys set in your terminal. It reads them from the OS keyring (`key set`), or from
an env file you write yourself (BUBS_HOME/service.env, lines like ANTHROPIC_API_KEY=...). On macOS and
Linux that file must be readable by you alone (chmod 600), or the service refuses to read it. Bubs never
writes a key into it or anywhere else.

The API token is kept in BUBS_HOME/api-token (mode 600), so scripts and other programs can call the API
across restarts: send it as the X-Bubs-Token header. `token --rotate` makes a new one.
"""
import os
import secrets
import shutil
import stat
import subprocess
import sys
from xml.sax.saxutils import escape

from . import BubsError, keys
from .db import home

LABEL = "dev.bubs.app"
UNIT = "bubs-app.service"
TASK = "Bubs app"


# ---------------------------------------------------------------- API token
def token_path():
    return os.path.join(home(), "api-token")


PROVIDER_KEY_PREFIXES = ("sk-", "AIza", "gsk_", "xai-")


def looks_like_provider_key(text):
    """OpenAI, Anthropic, DeepSeek and OpenRouter keys start with sk-, Google's with AIza, Groq's with gsk_,
    xAI's with xai-. A token Bubs makes never does (see api_token)."""
    return (text or "").strip().startswith(PROVIDER_KEY_PREFIXES)


def api_token(rotate=False):
    """The persistent API token, made on first use (exclusive create, mode 600)."""
    p = token_path()
    os.makedirs(home(), exist_ok=True)
    if rotate and os.path.exists(p):
        os.remove(p)
    try:
        with open(p, encoding="utf-8") as f:
            tok = f.read().strip()
        if looks_like_provider_key(tok):
            # People paste an AI key here by mistake. Using it as the app's password would hand the key to
            # every client of the API; replacing it would lose the key. Stop and say what to do instead.
            raise BubsError(f"{p} holds what looks like an AI provider key, but that file is the Bubs app's own "
                            f"API token. Move the key: run `bubs-app key set <provider>`, or put a NAME=value line "
                            f"in {env_file()} (chmod 600). Then delete {p} and start the app again.")
        if len(tok) >= 24:
            return tok
        os.remove(p)
    except FileNotFoundError:
        pass
    tok = secrets.token_urlsafe(32)
    while looks_like_provider_key(tok):
        tok = secrets.token_urlsafe(32)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(tok + "\n")
    return tok


def person_key_path():
    return os.path.join(home(), "person-key")


def person_key(rotate=False):
    """The person key (2.0.0b54), made on first use (exclusive create, mode 600). The API token lets a program
    read Bubs and start or stop runs; actions only the person may take (Publish, Go live, installing skills,
    answering approvals, changing settings) also need this key, or the web page's own sign-in. Bubs Desktop
    and `bubs-app open` read it; code Bubs runs can't, because the fence (fence.py) closes Bubs' folder."""
    p = person_key_path()
    os.makedirs(home(), exist_ok=True)
    if rotate and os.path.exists(p):
        os.remove(p)
    try:
        with open(p, encoding="utf-8") as f:
            key = f.read().strip()
        if len(key) >= 32 and not looks_like_provider_key(key):
            return key
        os.remove(p)
    except FileNotFoundError:
        pass
    key = secrets.token_urlsafe(32)
    while looks_like_provider_key(key):
        key = secrets.token_urlsafe(32)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key + "\n")
    return key


# ---------------------------------------------------------------- env file
def env_file():
    return os.path.join(home(), "service.env")


def load_env_file(path=None, environ=None, override=False):
    """Read KEY=VALUE lines for the known key variables only. Returns the names it set (never values).
    override: replace a value already set (a key changed in the file while the app runs; see App.reload_keys)."""
    path = path or env_file()
    environ = os.environ if environ is None else environ
    if not os.path.exists(path):
        return []
    if os.name != "nt":
        mode = os.stat(path).st_mode
        if mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise BubsError(f"{path} can be read by other users; run: chmod 600 {path}")
    from . import photos
    allowed = {n for n in keys.ENV_NAMES.values() if n} | {"GOOGLE_API_KEY", "BUBS_HOME"} | set(photos.PHOTO_KEYS.values()) | {
        f"BUBS_{p.upper().replace('-', '_')}_BASE_URL" for p in keys.ENV_NAMES} | {
        "CLOUDFLARE_API_TOKEN", "FLY_API_TOKEN",   # hosting tokens for Put it online (2.0.0b54)
        "BUBS_GITHUB_TOKEN"}                       # GitHub projects (planned 2.0.0b59)
    done = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = (x.strip() for x in line.split("=", 1))
            if name.startswith("export "):
                name = name[7:].strip()
            value = value.strip('"').strip("'")
            if name in allowed and value and (override or not environ.get(name)):
                environ[name] = value
                done.append(name)
    from . import publish
    publish.remember_loaded(done)
    from . import github
    github.remember_loaded(done)
    return done


# ---------------------------------------------------------------- service manager
def platform():
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "macos"
    if os.name == "nt":
        return "windows"
    return "other"


def command(port=None):
    """How the service starts Bubs: this Python, this package, serve with the env file."""
    py = sys.executable
    if platform() == "windows":
        w = os.path.join(os.path.dirname(py), "pythonw.exe")
        py = w if os.path.exists(w) else py
    cmd = [py, "-m", "bubs_core", "serve", "--service"]
    if port:
        cmd += ["--port", str(int(port))]
    return cmd


def _app_dir():
    """The folder that holds bubs_core, so `python -m bubs_core` works from a release folder too."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def unit_text(port=None):
    cmd = " ".join(_quote(c) for c in command(port))
    return (f"[Unit]\nDescription=Bubs app (local AI team, web app and API on 127.0.0.1)\nAfter=network-online.target\n\n"
            f"[Service]\nType=simple\nWorkingDirectory={_app_dir()}\nEnvironment=BUBS_HOME={home()}\n"
            f"Environment=PYTHONUNBUFFERED=1\nExecStart={cmd}\nRestart=on-failure\nRestartSec=5\n\n"
            f"[Install]\nWantedBy=default.target\n")


def plist_text(port=None):
    args = "".join(f"<string>{escape(c)}</string>" for c in command(port))
    log = escape(os.path.join(home(), "service.log"))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            f'<plist version="1.0"><dict><key>Label</key><string>{LABEL}</string>'
            f"<key>ProgramArguments</key><array>{args}</array>"
            f"<key>WorkingDirectory</key><string>{escape(_app_dir())}</string>"
            f"<key>EnvironmentVariables</key><dict><key>BUBS_HOME</key><string>{escape(home())}</string></dict>"
            "<key>RunAtLoad</key><true/><key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>"
            f"<key>StandardOutPath</key><string>{log}</string><key>StandardErrorPath</key><string>{log}</string>"
            "</dict></plist>\n")


def _quote(s):
    return f'"{s}"' if any(c in s for c in ' "\\') else s


def paths():
    h = os.path.expanduser("~")
    return {"linux": os.path.join(h, ".config", "systemd", "user", UNIT),
            "macos": os.path.join(h, "Library", "LaunchAgents", LABEL + ".plist")}


def _run(cmd, check=True):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        raise BubsError(f"{cmd[0]} isn't available on this system") from None
    if check and p.returncode != 0:
        raise BubsError(f"{' '.join(cmd)} failed: {(p.stderr or p.stdout).strip()[:300]}")
    return p


def install(port=None, run=_run):
    """Register and start the service. Returns what was done, as lines."""
    plat = platform()
    api_token()      # so integrations have a token before the first start
    if plat == "linux":
        if not shutil.which("systemctl"):
            raise BubsError("systemd isn't available here; start Bubs with `serve` from your own init system instead")
        p = paths()["linux"]
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(unit_text(port))
        run(["systemctl", "--user", "daemon-reload"])
        run(["systemctl", "--user", "enable", "--now", UNIT])
        return [f"Wrote {p}", "Started it and set it to start at login (systemctl --user)",
                "To keep it running while you're logged out: loginctl enable-linger $USER"]
    if plat == "macos":
        p = paths()["macos"]
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.exists(p):
            run(["launchctl", "unload", p], check=False)
        with open(p, "w", encoding="utf-8") as f:
            f.write(plist_text(port))
        run(["launchctl", "load", "-w", p])
        return [f"Wrote {p}", "Started it and set it to start at login (launchctl)"]
    if plat == "windows":
        cmd = subprocess.list2cmdline(command(port))
        run(["schtasks", "/Create", "/F", "/SC", "ONLOGON", "/RL", "LIMITED", "/TN", TASK, "/TR", cmd])
        run(["schtasks", "/Run", "/TN", TASK], check=False)
        return [f'Created the Task Scheduler task "{TASK}" (starts at logon) and started it']
    raise BubsError("this system has no supported service manager; run `serve` yourself")


def uninstall(run=_run):
    plat = platform()
    if plat == "linux":
        p = paths()["linux"]
        run(["systemctl", "--user", "disable", "--now", UNIT], check=False)
        if os.path.exists(p):
            os.remove(p)
        run(["systemctl", "--user", "daemon-reload"], check=False)
        return [f"Stopped it and removed {p}"]
    if plat == "macos":
        p = paths()["macos"]
        if os.path.exists(p):
            run(["launchctl", "unload", "-w", p], check=False)
            os.remove(p)
        return [f"Stopped it and removed {p}"]
    if plat == "windows":
        run(["schtasks", "/End", "/TN", TASK], check=False)
        run(["schtasks", "/Delete", "/F", "/TN", TASK], check=False)
        return [f'Removed the task "{TASK}"']
    raise BubsError("no supported service manager here")


def status(run=_run):
    plat = platform()
    if plat == "linux":
        p = run(["systemctl", "--user", "is-active", UNIT], check=False)
        return {"platform": plat, "installed": os.path.exists(paths()["linux"]), "state": (p.stdout or "").strip() or "unknown"}
    if plat == "macos":
        p = run(["launchctl", "list", LABEL], check=False)
        return {"platform": plat, "installed": os.path.exists(paths()["macos"]),
                "state": "running" if p.returncode == 0 else "not running"}
    if plat == "windows":
        p = run(["schtasks", "/Query", "/TN", TASK], check=False)
        return {"platform": plat, "installed": p.returncode == 0, "state": "registered" if p.returncode == 0 else "not installed"}
    return {"platform": plat, "installed": False, "state": "unsupported"}
