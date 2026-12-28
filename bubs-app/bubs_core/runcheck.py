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
import shutil
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request

from . import security
from .tools import Tool

INSTALL_SECONDS = 300
START_SECONDS = 15
TAIL = 40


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
    env = dict(os.environ, CI="1", NODE_ENV="development")
    try:
        inst = subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=workspace, env=env,
                              capture_output=True, text=True, timeout=install_seconds)
    except subprocess.TimeoutExpired:
        return {"ran": True, "started": False, "step": "install",
                "detail": f"npm install took longer than {install_seconds} s"}
    if inst.returncode != 0:
        return {"ran": True, "started": False, "step": "install", "detail": f"npm install failed (exit {inst.returncode})",
                "output": _tail(inst.stdout + "\n" + inst.stderr)}
    port = _free_port()
    env["PORT"] = str(port)
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    log_path = os.path.join(workspace, ".bubs-start.log")
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.Popen([npm, "start"], cwd=workspace, env=env, stdout=log, stderr=subprocess.STDOUT, **kw)
        answered, end = None, time.monotonic() + start_seconds
        try:
            while time.monotonic() < end and proc.poll() is None:
                time.sleep(0.5)
                if answered is None:
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1) as r:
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
    registry.register(tool)
    return tool
