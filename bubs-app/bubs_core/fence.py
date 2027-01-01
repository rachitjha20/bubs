"""The fence around code Bubs runs (app 2.0.0b54).

With Run code on, Bubs runs the build's own commands (npm install, npm test, npm start, pytest). That code
was written by an AI that may have read hostile text (a skill, a web page, a project file), so it must not
be able to act as the person. Hiding keys from its environment (runcheck.safe_env) is not enough: code
running as the person could still read Bubs' own folder, the keys files, other programs' memory details and
the desktop keyring. So every such command runs inside a fence:

- Linux: Landlock (kernel 5.13 and later, no admin rights) plus a seccomp filter, set up by fence_run.py
  just before the command starts. It may read the system folders and its own tools, change only its project,
  its scratch copy, temporary files and package caches. Bubs' folder, the home folder, ~/.ssh, other
  programs' /proc entries and new local sockets (the keyring's D-Bus) stay closed.
- macOS: the system sandbox (sandbox-exec) with a profile that closes Bubs' folder, keys and credential
  folders, the keychain and other programs, and allows writes only where the build needs them.
- Windows, or when the fence can't be set up: there is no fence, so Bubs asks the person before every
  command (tools.py and the server read ``available()``), whatever the Run code setting says.

``wrap(cmd, workspace, cwd, env)`` gives the command to run instead and the environment to use.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "fence_run.py")

_lock = threading.Lock()
_state = {"checked": False, "how": None, "why": ""}

LINUX_READ = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32", "/etc", "/opt", "/snap", "/nix",
              "/run/systemd/resolve", "/var/lib/snapd/snap", "/sys/devices/system/cpu", "/sys/fs/cgroup",
              "/proc/cpuinfo", "/proc/meminfo", "/proc/stat", "/proc/loadavg", "/proc/uptime", "/proc/version",
              "/proc/filesystems", "/proc/sys")
# Package caches in the home folder that installs and test runs write to (only those that exist are used).
HOME_CACHES = (".npm", ".cache/pip", ".cache/node-gyp", ".cache/yarn", ".cache/pnpm", ".cache/ms-playwright",
               ".local/share/pnpm", ".yarn", ".bun", ".deno", ".cache/uv")
# Read-only in the home folder: tool installs (version managers) that hold node, npm and python.
HOME_TOOLS = (".nvm", ".volta", ".fnm", ".asdf", ".pyenv", ".local/bin", ".local/lib", ".local/share/fnm",
              ".local/share/uv/python")
# Never opened, even if a tool lives there.
CLOSED_NAMES = (".ssh", ".aws", ".gnupg", ".config", ".kube", ".docker", ".netrc", ".npmrc", ".pypirc",
                ".git-credentials", ".mozilla", ".local/share/keyrings", "Library/Keychains")


def _home():
    return os.path.realpath(os.path.expanduser("~"))


def _bubs_home():
    from .db import home
    return os.path.realpath(home())


def _is_inside(p, root):
    p, root = os.path.realpath(p), os.path.realpath(root)
    return p == root or p.startswith(root.rstrip(os.sep) + os.sep)


def _safe_root(p):
    """A folder the fence may open: not /, not the home folder or a folder holding it or Bubs' own folder,
    not Bubs' folder itself (a project inside it, like the default workspace, is fine), and nothing in the
    home folder's credential folders."""
    if not p:
        return False
    p = os.path.realpath(p)
    if p == "/" or _is_inside(_home(), p) or _is_inside(_bubs_home(), p):
        return False
    return not any(_is_inside(p, os.path.join(_home(), n)) for n in CLOSED_NAMES)


def _shared_tmp_ok(t):
    """The shared temporary folder may be opened unless Bubs' folder or the home folder is inside it (tests,
    containers). Then only the command's own temporary folder is open."""
    return not (_is_inside(_bubs_home(), t) or _is_inside(_home(), t))


def _tool_root(exe):
    """The install folder of a program (two levels above its real path: .../node-v22/bin/node -> .../node-v22)."""
    if not exe:
        return None
    real = os.path.realpath(exe)
    for root in (os.path.dirname(os.path.dirname(real)), os.path.dirname(real)):
        if _safe_root(root):
            return root
    return None


def paths(workspace, cwd=None, extra_tools=()):
    """{"ro": [...], "rw": [...]} for a command that runs in cwd for this workspace."""
    home = _home()
    ro = [p for p in LINUX_READ if os.path.exists(p)]
    for name in HOME_TOOLS:
        p = os.path.join(home, name)
        if os.path.exists(p):
            ro.append(p)
    exes = [sys.executable, shutil.which("node"), shutil.which("npm"), shutil.which("npx"), *extra_tools]
    for root in {_tool_root(e) for e in exes if e} | {os.path.realpath(sys.prefix), os.path.realpath(sys.base_prefix)}:
        if root and _safe_root(root) and root not in ro:
            ro.append(root)
    for e in exes:     # the program itself, when its folder can't be opened (it sits beside Bubs' folder)
        real = os.path.realpath(e) if e else None
        if real and os.path.isfile(real) and not _is_inside(real, _bubs_home()) and real not in ro and \
                not any(_is_inside(real, os.path.join(home, n)) for n in CLOSED_NAMES):
            ro.append(real)
    rw = ["/dev"]
    if _shared_tmp_ok(tempfile.gettempdir()):
        rw.append(tempfile.gettempdir())
    for name in HOME_CACHES:
        p = os.path.join(home, name)
        if os.path.isdir(p):
            rw.append(p)
    for p in (workspace, cwd):
        if p and os.path.isdir(p) and _safe_root(p):
            rw.append(os.path.realpath(p))
    gitconfig = os.path.join(home, ".gitconfig")
    if os.path.isfile(gitconfig):
        ro.append(gitconfig)
    return {"ro": ro, "rw": rw}


# ---------------------------------------------------------------- macOS profile

def _sb_quote(p):
    return '"' + p.replace("\\", "\\\\").replace('"', '\\"') + '"'


def mac_profile(workspace, cwd=None, extra_rw=()):
    home = _home()
    closed = [_bubs_home()] + [os.path.join(home, n) for n in CLOSED_NAMES] + [
        os.path.join(home, "Library", "Application Support"), os.path.join(home, "Library", "Cookies"),
        os.path.join(home, "Library", "Mail"), os.path.join(home, "Library", "Messages")]
    writable = [p for p in (workspace, cwd) if p and _safe_root(p)] + [
        os.path.join(home, n) for n in HOME_CACHES] + [os.path.join(home, "Library", "Caches")] + [
        t for t in (tempfile.gettempdir(), "/private/tmp", "/private/var/folders") if _shared_tmp_ok(t)]
    lines = ["(version 1)", "(allow default)",
             "(deny file-write* (subpath " + _sb_quote(home) + "))",
             "(allow file-write* " + " ".join(f"(subpath {_sb_quote(os.path.realpath(p))})" for p in writable) + ")",
             "(deny file-read* file-write* " + " ".join(f"(subpath {_sb_quote(p)})" for p in closed) + ")",
             '(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc")'
             ' (global-name "com.apple.security.agent"))',
             "(deny process-info* (target others))",
             "(deny signal (target others))"]
    own = [p for p in (workspace, cwd) if p and _safe_root(p)] + list(extra_rw)
    if own:      # the project itself may sit in Bubs' folder (the default workspace): later rules win
        lines.append("(allow file-read* file-write* " + " ".join(f"(subpath {_sb_quote(os.path.realpath(p))})"
                                                               for p in own) + ")")
    return "\n".join(lines)


# ---------------------------------------------------------------- set up and use

def _probe():
    if os.environ.get("BUBS_FENCE") == "off":
        return None, "the BUBS_FENCE=off setting turned the fence off on this computer"
    if sys.platform.startswith("linux"):
        spec = json.dumps({"probe": True, **paths(tempfile.gettempdir())})
        try:
            p = subprocess.run([sys.executable, "-I", RUNNER, spec], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as e:
            return None, f"the fence couldn't start ({type(e).__name__})"
        if p.returncode == 0 and '"ok": true' in p.stdout:
            return "landlock", ""
        why = (p.stderr.strip().splitlines() or ["unknown"])[-1].replace("bubs fence: ", "")
        return None, f"this Linux computer can't set up the fence ({why})"
    if sys.platform == "darwin":
        sb = shutil.which("sandbox-exec") or "/usr/bin/sandbox-exec"
        if not os.path.exists(sb):
            return None, "this Mac has no system sandbox tool"
        try:
            p = subprocess.run([sb, "-p", mac_profile(tempfile.gettempdir()), "/usr/bin/true"],
                               capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as e:
            return None, f"the system sandbox couldn't start ({type(e).__name__})"
        if p.returncode == 0:
            return "macos", ""
        return None, "the system sandbox refused Bubs' fence on this Mac"
    return None, "Bubs has no fence for this system yet"


def status(refresh=False):
    """{"fenced": bool, "how": "landlock"|"macos"|None, "why": text when not fenced}. Checked once."""
    with _lock:
        if refresh or not _state["checked"]:
            how, why = _probe()
            _state.update(checked=True, how=how, why=why)
        return {"fenced": bool(_state["how"]), "how": _state["how"], "why": _state["why"]}


def available():
    return status()["fenced"]


NOT_FENCED_NOTE = ("Bubs can't fence off the code it runs on this computer, so it asks before every command, "
                   "whatever the Run code setting says.")


def wrap(cmd, workspace, cwd=None, env=None):
    """(command, env) to run cmd inside the fence. Without a fence, the command comes back as it was: the
    caller only gets here after the person said yes to this very command (tools.py)."""
    env = dict(env if env is not None else os.environ)
    how = status()["how"]
    if how is None:
        return list(cmd), env
    priv_tmp = tempfile.mkdtemp(prefix="bubs-fence-tmp-")
    env.update(TMPDIR=priv_tmp, TEMP=priv_tmp, TMP=priv_tmp)
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    env.pop("SSH_AUTH_SOCK", None)
    env.pop("GNOME_KEYRING_CONTROL", None)
    if how == "landlock":
        spec = paths(workspace, cwd, extra_tools=[cmd[0]])
        spec["rw"].append(priv_tmp)
        return [sys.executable, "-I", RUNNER, json.dumps(spec), "--", *cmd], env
    sb = shutil.which("sandbox-exec") or "/usr/bin/sandbox-exec"
    return [sb, "-p", mac_profile(workspace, cwd, extra_rw=[priv_tmp]), *cmd], env
