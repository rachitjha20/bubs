"""The opt-in run check: start the app a build wrote, briefly, to see whether it starts.

Off by default (the `run_check` setting). Aditya chose this on 28 Dec 2026: running code a model wrote is
a safety step, so Bubs does it only when the setting is on, and asks each time (the tool's level is
"external", which always needs a person's yes, whatever the tool mode). With no one to ask it never runs.

What it does, in the run's workspace only: `npm install` (with a time limit), then `npm start` for a few
seconds with PORT set to a free local port. The app "starts" if it is still running then (and says whether
it answered on that port), or if it exited cleanly. Then the process and its children are stopped. Only
Node apps with a package.json "start" script, for now. Output is cut to its last lines and redacted.
"""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import fence, security, services
from .tools import Tool

INSTALL_SECONDS = 300
START_SECONDS = 15
TAIL = 40


def _local(*handlers):
    """An opener for the app on 127.0.0.1 that never goes through a proxy: a proxy from the environment or the
    system settings (macOS CI has one) would answer for it, or not at all."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), *handlers)


DB_ENV = ("DATABASE_URL", "REDIS_URL", "POSTGRES_URL", "REDIS_HOST", "REDIS_PORT")
SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH)", re.I)


def safe_env(extra=None):
    """The environment for code a model wrote (the app, its scripts, the test browser): this computer's,
    without Bubs' own settings or any provider key, token or password (2.0.0b36). The app being tested has
    no business with them, and a page or script written by an AI must not be able to read them."""
    from . import keys
    names = {n for n in keys.ENV_NAMES.values() if n} | {"GOOGLE_API_KEY"}
    # The computer's own database addresses never reach built code (2.0.0b46): its tests must not write to a
    # real database. Bubs gives the app a temporary one of its own instead (services.py).
    env = {k: v for k, v in os.environ.items()
           if k not in names and not k.startswith("BUBS_") and not SECRET_NAME.search(k)
           and k not in DB_ENV and not k.startswith("PG")}
    env.update(extra or {})
    return env


def _standins(workspace, public=None):
    """The local payment and message stand-ins' addresses and throwaway keys (2.0.0b54), when this run
    started them for the workspace. The app's own address stands in for its public one."""
    from . import standins
    env = standins.env_for(workspace)
    if env and public:
        env["APP_PUBLIC_URL"] = public
    return env


# ---------------------------------------------------------------- the scratch copy (2.0.0b38)
# Tests and test servers add rows to the app's own data: the b31 cafe build was handed over with a test
# order and test staff, the b36 booking build with QA's test bookings in data/studio.db. Bubs now runs a
# build's tests and its app in a scratch copy of the folder, so nothing they add reaches the user's folder,
# and data that was already there (the user's own) is never written to. Installing (and a build script)
# still runs in the folder itself, since its output is part of the build. Dependency folders are linked into
# the copy, not copied.

LINK_DIRS = ("node_modules", ".venv", "venv")
COPY_SKIP = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".next", ".cache"}
SCRATCH_MAX_FILES = 5000
SCRATCH_MAX_BYTES = 200 * 1024 * 1024
IN_FOLDER_SCRIPTS = ("install", "build")


class Scratch:
    """One scratch copy of a workspace. path is None when the folder was too big to copy (then the command
    runs in the folder itself, and note says so)."""

    def __init__(self, workspace):
        import tempfile
        self.workspace, self.path, self.links, self.note = workspace, None, [], ""
        files, size = 0, 0
        for d, dirs, names in os.walk(workspace):
            dirs[:] = [x for x in dirs if x not in COPY_SKIP and not (d == workspace and x in LINK_DIRS)]
            for n in names:
                files += 1
                try:
                    size += os.lstat(os.path.join(d, n)).st_size
                except OSError:
                    pass
            if files > SCRATCH_MAX_FILES or size > SCRATCH_MAX_BYTES:
                self.note = ("the folder is too big for a scratch copy, so this ran in the folder itself and "
                             "anything it added to the app's data is still there")
                return
        self.path = tempfile.mkdtemp(prefix="bubs-try-")
        try:
            shutil.copytree(workspace, self.path, dirs_exist_ok=True, symlinks=True,
                            ignore=self._ignore)
            for name in LINK_DIRS:
                src = os.path.join(workspace, name)
                if os.path.isdir(src):
                    self._link(src, os.path.join(self.path, name))
        except Exception as e:                  # no copy: run in the folder, and say so
            self.close()
            self.note = (f"Bubs couldn't make a scratch copy ({type(e).__name__}), so this ran in the folder itself "
                         "and anything it added to the app's data is still there")

    def _ignore(self, d, names):
        top = os.path.normpath(d) == os.path.normpath(self.workspace)
        return {n for n in names if n in COPY_SKIP or (top and n in LINK_DIRS)
                or n in (".bubs-app.log", ".bubs-start.log")}

    def _link(self, src, dst):
        try:
            os.symlink(src, dst, target_is_directory=True)
        except (OSError, NotImplementedError, AttributeError):
            if os.name != "nt":
                raise
            import _winapi                      # a junction needs no special rights on Windows
            _winapi.CreateJunction(src, dst)
        self.links.append(dst)

    @property
    def cwd(self):
        return self.path or self.workspace

    def close(self):
        if not self.path:
            return
        for link in self.links:                 # take the links away first: never delete what they point to
            try:
                os.unlink(link)
            except OSError:
                try:
                    os.rmdir(link)              # a Windows junction
                except OSError:
                    pass
        self.links = []
        shutil.rmtree(self.path, ignore_errors=True)
        self.path = None


DATA_EXTS = (".db", ".sqlite", ".sqlite3", ".db3")
DATA_SIDE = ("-wal", "-shm", "-journal")


def data_files(workspace, limit=5000):
    """The database files in a workspace (SQLite and the like), as paths relative to it."""
    from .codecheck import SKIP_DIRS
    out, n = set(), 0
    for d, dirs, names in os.walk(workspace):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and x not in LINK_DIRS and not x.startswith(".")]
        for name in names:
            n += 1
            base = next((name[:-len(s)] for s in DATA_SIDE if name.endswith(s)), name)
            if base.lower().endswith(DATA_EXTS):
                out.add(os.path.relpath(os.path.join(d, name), workspace).replace(os.sep, "/"))
        if n > limit:
            break
    return out


def sweep_test_data(workspace, before, keep, dest):
    """Move out database files that appeared in workspace during a run without a role writing them (so code
    Bubs ran made them: a test, the test server). Files that were there before the run are the user's and are
    never touched, nor are files a role saved on purpose. Moved, not deleted, to dest. Returns what moved."""
    moved = []
    for rel in sorted(data_files(workspace) - set(before) - set(keep)):
        src = os.path.join(workspace, *rel.split("/"))
        dst = os.path.join(dest, *rel.split("/"))
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            moved.append(rel)
        except OSError:
            pass
    return moved


def _where(scratch):
    if scratch is None:
        return "in the build's folder"
    if scratch.path:
        return ("in a scratch copy of the build's folder: data it adds (orders, bookings, accounts) is thrown "
                "away afterwards and never reaches the folder")
    return scratch.note


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _tail(text):
    lines = (text or "").strip().splitlines()[-TAIL:]
    return security.redact("\n".join(line[:300] for line in lines))


def _stop(proc):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=20)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
        except OSError:
            pass


def start_check(workspace, install_seconds=INSTALL_SECONDS, start_seconds=START_SECONDS, npm=None):
    """Install and start the Node app in workspace. Returns {ran, started, step, detail, output}."""
    pkg_path = os.path.join(workspace, "package.json")
    if not os.path.isfile(pkg_path):
        return {"ran": False, "started": None, "detail": "no package.json, so there is nothing Bubs knows how to start"}
    try:
        with open(pkg_path, encoding="utf-8") as f:
            pkg = json.load(f)
    except (OSError, ValueError) as e:
        return {"ran": False, "started": False, "detail": f"package.json can't be read ({e})"}
    if not ((pkg.get("scripts") or {}).get("start")):
        return {"ran": False, "started": None, "detail": "package.json has no start script"}
    npm = npm or shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        return {"ran": False, "started": None, "detail": "npm is not installed on this computer"}
    env = safe_env({"CI": "1", "NODE_ENV": "development", **_standins(workspace)})
    try:
        cmd, fenv = fence.wrap([npm, "install", "--no-audit", "--no-fund"], workspace, workspace, env)
        inst = subprocess.run(cmd, cwd=workspace, env=fenv,
                              capture_output=True, text=True, timeout=install_seconds)
    except subprocess.TimeoutExpired:
        return {"ran": True, "started": False, "step": "install",
                "detail": f"npm install took longer than {install_seconds} s"}
    if inst.returncode != 0:
        return {"ran": True, "started": False, "step": "install", "detail": f"npm install failed (exit {inst.returncode})",
                "output": _tail(inst.stdout + "\n" + inst.stderr)}
    svc = services.prepare(workspace)
    if svc["missing"]:
        return {"ran": False, "started": None, "step": "services", "detail": services.not_tested(svc["missing"]),
                "services": svc["notes"]}
    env.update(svc["env"])
    port = _free_port()
    env["PORT"] = str(port)
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    scratch = Scratch(workspace)
    log_path = os.path.join(scratch.cwd, ".bubs-start.log")
    try:
        out = _started(npm, scratch, env, kw, port, log_path, start_seconds)
        if svc["notes"]:
            out["services"] = svc["notes"]
        return out
    finally:
        scratch.close()


def _started(npm, scratch, env, kw, port, log_path, start_seconds):
    with open(log_path, "w", encoding="utf-8") as log:
        cmd, fenv = fence.wrap([npm, "start"], scratch.workspace, scratch.cwd, env)
        proc = subprocess.Popen(cmd, cwd=scratch.cwd, env=fenv, stdout=log, stderr=subprocess.STDOUT, **kw)
        answered, end = None, time.monotonic() + start_seconds
        try:
            while time.monotonic() < end and proc.poll() is None:
                time.sleep(0.5)
                if answered is None:
                    try:
                        with _local().open(f"http://127.0.0.1:{port}/", timeout=1) as r:
                            answered = r.status
                    except urllib.error.HTTPError as e:
                        answered = e.code          # an HTTP answer, even an error page, means it is serving
                    except (OSError, ValueError):
                        pass
            code = proc.poll()
        finally:
            if proc.poll() is None:
                _stop(proc)
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            out = _tail(f.read())
        os.remove(log_path)
    except OSError:
        out = ""
    if code is None:
        where = f"it answered on port {port} (HTTP {answered})" if answered else f"nothing answered on port {port}"
        return {"ran": True, "started": True, "step": "start",
                "detail": f"npm start was still running after {start_seconds} s; {where}. Bubs then stopped it.",
                "output": out}
    if code == 0:
        return {"ran": True, "started": True, "step": "start", "detail": "npm start exited cleanly", "output": out}
    return {"ran": True, "started": False, "step": "start", "detail": f"npm start crashed (exit {code})", "output": out}


def register(registry, workspace):
    """Add the run check as a tool that always asks first. Roles don't see it; Bubs calls it at the end of a
    build run (orchestrator._start_check)."""
    tool = Tool("start_app", "Install and briefly start the app this run built (npm install, then npm start for "
                f"{START_SECONDS} s), in the run's workspace only", {"type": "object", "properties": {}}, "external",
                lambda: start_check(workspace))
    tool.hidden = True
    tool.run_tool = True        # how often it asks is the run's run_check_ask choice
    registry.register(tool)
    return tool


# ---------------------------------------------------------------- the team's own run tools (b29)
# With run_check on, the developer, tester and critic can run the build's own commands and look at the
# running app, instead of judging code only by reading it (the pet food review: "Nothing was run: I have no
# tool that executes code"). Only the project's own scripts run, in the run's workspace, with time limits.

SCRIPT_SECONDS = 180
PAGE_CHARS = 6000


def _scripts(workspace):
    try:
        with open(os.path.join(workspace, "package.json"), encoding="utf-8") as f:
            return dict((json.load(f) or {}).get("scripts") or {})
    except (OSError, ValueError, AttributeError):
        return None


def _python_project(workspace):
    return any(os.path.exists(os.path.join(workspace, n)) for n in ("pyproject.toml", "requirements.txt", "setup.py"))


class Runner:
    """The build's commands and its running app, for one workspace. One app runs at a time."""

    def __init__(self, workspace, npm=None, python=None):
        # workspace: a folder, or a function giving the run's folder now (a run can have a folder of its own)
        self._ws, self.npm_path, self.python = workspace, npm, python or sys.executable
        self.proc, self.port, self.log_path = None, None, None
        self.jar = self.scratch = None

    @property
    def workspace(self):
        return self._ws() if callable(self._ws) else self._ws

    def npm(self):
        return self.npm_path or shutil.which("npm") or shutil.which("npm.cmd")

    def run_script(self, script="test"):
        """Run one of the project's own commands: "install", "test", or a script named in package.json.
        For a Python project, "install" is pip install -r requirements.txt and "test" is pytest."""
        script = str(script or "test").strip()
        ws, scripts = self.workspace, _scripts(self.workspace)
        env = safe_env({"CI": "1", "NODE_ENV": "development", **_standins(ws)})
        if scripts is not None:
            npm = self.npm()
            if not npm:
                return {"ran": False, "detail": "npm is not installed on this computer"}
            if script == "install":
                cmd, limit = [npm, "install", "--no-audit", "--no-fund"], INSTALL_SECONDS
            elif script in scripts:
                cmd, limit = [npm, "run", script], SCRIPT_SECONDS
            else:
                return {"ran": False, "detail": f"package.json has no {script!r} script; it has: "
                                                + (", ".join(sorted(scripts)) or "none")}
        elif _python_project(ws):
            if script == "install" and os.path.isfile(os.path.join(ws, "requirements.txt")):
                cmd, limit = [self.python, "-m", "pip", "install", "-r", "requirements.txt"], INSTALL_SECONDS
            elif script == "test":
                cmd, limit = [self.python, "-m", "pytest", "-q"], SCRIPT_SECONDS
            else:
                return {"ran": False, "detail": "for a Python project Bubs runs only \"install\" and \"test\""}
        else:
            return {"ran": False, "detail": "no package.json, pyproject.toml or requirements.txt, so Bubs doesn't "
                                            "know this project's commands"}
        svc = {"env": {}, "missing": [], "notes": []}
        if script not in IN_FOLDER_SCRIPTS:
            svc = services.prepare(ws)
            if svc["missing"]:
                return {"ran": False, "detail": services.not_tested(svc["missing"]), "services": svc["notes"]}
            env.update(svc["env"])
        scratch = None if script in IN_FOLDER_SCRIPTS else Scratch(ws)
        where = _where(scratch)
        try:
            run_in = scratch.cwd if scratch else ws
            fcmd, fenv = fence.wrap(cmd, ws, run_in, env)
            p = subprocess.run(fcmd, cwd=run_in, env=fenv, capture_output=True, text=True,
                               timeout=limit)
        except subprocess.TimeoutExpired:
            return {"ran": True, "ok": False, "detail": f"{' '.join(cmd[1:])} took longer than {limit} s",
                    "where": where}
        except OSError as e:
            return {"ran": False, "detail": f"could not run it ({e})"}
        finally:
            if scratch:
                scratch.close()
        out = {"ran": True, "ok": p.returncode == 0, "exit": p.returncode, "command": " ".join(cmd[1:]),
               "where": where, "output": _tail(p.stdout + "\n" + p.stderr)}
        if svc["notes"]:
            out["services"] = svc["notes"]
        return out

    def start(self, wait_seconds=START_SECONDS):
        """Start the app (npm start) on a free local port and wait until it answers or exits."""
        self.stop()
        scripts = _scripts(self.workspace)
        if not scripts or not scripts.get("start"):
            return {"started": False, "detail": "package.json has no start script"}
        npm = self.npm()
        if not npm:
            return {"started": False, "detail": "npm is not installed on this computer"}
        svc = services.prepare(self.workspace)
        if svc["missing"]:
            # started None, not False: nothing is known to be broken, it just couldn't be tried here
            return {"started": None, "missing": svc["missing"], "detail": services.not_tested(svc["missing"]),
                    "services": svc["notes"]}
        self.port = _free_port()
        env = safe_env({"CI": "1", "NODE_ENV": "development", "PORT": str(self.port), **svc["env"],
                        **_standins(self.workspace, f"http://127.0.0.1:{self.port}")})
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        self.scratch = Scratch(self.workspace)      # a fresh copy each start, so it has the latest files
        self.log_path = os.path.join(self.scratch.cwd, ".bubs-app.log")
        log = open(self.log_path, "w", encoding="utf-8")
        try:
            cmd, fenv = fence.wrap([npm, "start"], self.workspace, self.scratch.cwd, env)
            self.proc = subprocess.Popen(cmd, cwd=self.scratch.cwd, env=fenv, stdout=log,
                                         stderr=subprocess.STDOUT, **kw)
        except OSError:
            self.scratch.close()
            raise
        finally:
            log.close()
        import http.cookiejar
        self.jar = http.cookiejar.CookieJar()
        end, answered = time.monotonic() + wait_seconds, None
        while time.monotonic() < end and self.proc.poll() is None and answered is None:
            time.sleep(0.3)
            answered = self._status("/")
        if self.proc.poll() is not None:
            code, out = self.proc.returncode, self._log()
            self.stop()
            return {"started": False, "detail": f"npm start exited (code {code})", "output": out,
                    **({"services": svc["notes"]} if svc["notes"] else {})}
        out = {"started": True, "port": self.port,
               "detail": f"running on port {self.port}" + (f"; / answered HTTP {answered}" if answered else
                                                           f"; nothing answered on / within {wait_seconds} s"),
               "where": _where(self.scratch), "output": self._log()}
        if svc["notes"]:
            out["services"] = svc["notes"]
        return out

    def _status(self, path):
        try:
            with _local().open(f"http://127.0.0.1:{self.port}{path}", timeout=1) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except (OSError, ValueError):
            return None

    def _log(self):
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                return _tail(f.read())
        except (OSError, TypeError):
            return ""

    def open_page(self, path="/", method="GET", form=None):
        """Open a page of the running app (local only), keeping cookies between calls like a browser would."""
        if not self.proc or self.proc.poll() is not None:
            return {"error": "the app is not running: call start_app first"}
        path = "/" + str(path or "/").lstrip("/")
        if "://" in path or path.startswith("//"):
            return {"error": "give a path on the app, such as /menu"}
        method = str(method or "GET").upper()
        if method not in ("GET", "POST"):
            return {"error": "method must be GET or POST"}
        data = urllib.parse.urlencode(form or {}).encode() if method == "POST" else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method)
        opener = _local(urllib.request.HTTPCookieProcessor(self.jar))
        try:
            with opener.open(req, timeout=10) as r:
                status, ctype, body, final = r.status, r.headers.get("Content-Type", ""), r.read(PAGE_CHARS * 2), r.url
        except urllib.error.HTTPError as e:
            status, ctype, body, final = e.code, e.headers.get("Content-Type", ""), e.read(PAGE_CHARS * 2), e.url
        except (OSError, ValueError) as e:
            return {"error": f"no answer ({e})", "log": self._log()}
        text = body.decode("utf-8", errors="replace")[:PAGE_CHARS]
        out = {"status": status, "content_type": ctype, "url": final.split(str(self.port), 1)[-1], "body": text}
        if status >= 500:
            out["log"] = self._log()
        return out

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            _stop(self.proc)
        stopped = self.proc is not None
        self.proc = None
        if self.log_path:
            try:
                os.remove(self.log_path)
            except OSError:
                pass
            self.log_path = None
        if getattr(self, "scratch", None) is not None:
            self.scratch.close()            # what the app added while it ran goes with the copy
            self.scratch = None
        return {"stopped": stopped}


TEAM_TOOLS = ("run_project_script", "start_app_for_testing", "open_app_page", "stop_app")


def register_team(registry, workspace, runner=None):
    """The run tools the roles can use, with run_check on. Their level is "external"; how often they ask is
    the user's run_check_ask setting (Registry.decision)."""
    r = runner or Runner(workspace)
    obj = lambda props, req=(): {"type": "object", "properties": props, "required": list(req)}  # noqa: E731
    tools = [
        Tool("run_project_script", "Run one of this build's own commands in its folder and get the exit code and "
             "the last output lines: \"install\", \"test\", or a script named in package.json (Python: install, "
             "test)", obj({"script": {"type": "string"}}, ["script"]), "external", r.run_script),
        Tool("start_app_for_testing", "Start this build's app (npm start) on a free local port, to try it with "
             "open_app_page", obj({}), "external", lambda: r.start()),
        Tool("open_app_page", "Open a page of the app started with start_app_for_testing: GET or POST (with "
             "form fields), cookies kept between calls. Returns status, type and the start of the page",
             obj({"path": {"type": "string"}, "method": {"type": "string"},
                  "form": {"type": "object"}}, ["path"]), "external", r.open_page),
        Tool("stop_app", "Stop the app started with start_app_for_testing", obj({}), "external", lambda: r.stop()),
    ]
    for t in tools:
        t.run_tool = True
        registry.register(t)
    registry.runner = r
    return r
