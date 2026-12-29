"""Start an installed Bubs Desktop and check that it really runs its own Bubs engine on this system.

Used by CI on Windows and macOS, where nobody on the team can try the installer by hand:

1. starts the installed program with an empty Bubs folder (BUBS_HOME),
2. waits for Desktop to start the engine shipped inside it (its log names the port),
3. asks the engine's /health over loopback,
4. kills Desktop outright, as a crash would, and checks the engine stops by itself.

    python smoke_installed.py <path to bubs-desktop or bubs-desktop.exe>
"""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

START_WAIT = 180  # a first start on a fresh CI machine is slow (virus scan, Gatekeeper, cold disk)


OUT = os.path.join(tempfile.gettempdir(), "bubs-smoke-desktop-output.txt")


def fail(msg, home=None):
    print(f"FAIL: {msg}", flush=True)
    if os.path.exists(OUT):
        print("--- Bubs Desktop's own output ---")
        print(open(OUT, encoding="utf-8", errors="replace").read()[-4000:])
    if home:
        print("--- files in BUBS_HOME ---", os.listdir(home))
        try:
            ps = subprocess.run(["tasklist"] if os.name == "nt" else ["ps", "-axo", "pid,ppid,command"],
                                capture_output=True, text=True, timeout=20).stdout
            print("--- processes mentioning bubs or python ---")
            print("\n".join(l for l in ps.splitlines() if "bubs" in l.lower() or "python" in l.lower()))
        except Exception as e:
            print("no process list:", e)
        log = os.path.join(home, "desktop-engine.log")
        if os.path.exists(log):
            print("--- desktop-engine.log ---")
            print(open(log, encoding="utf-8", errors="replace").read()[-4000:])
    sys.exit(1)


def answers(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def main():
    exe = sys.argv[1]
    if not os.path.isfile(exe):
        fail(f"{exe} isn't there")
    home = tempfile.mkdtemp(prefix="bubs-smoke-")
    env = dict(os.environ, BUBS_HOME=home)
    out = open(OUT, "w")
    app = subprocess.Popen([exe], env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
    print(f"started {exe} (pid {app.pid}), BUBS_HOME={home}", flush=True)
    log = os.path.join(home, "desktop-engine.log")
    port, t = None, time.time()
    while time.time() - t < START_WAIT:
        if app.poll() is not None:
            fail(f"Bubs Desktop quit by itself (exit code {app.returncode})", home)
        if os.path.exists(log):
            m = re.search(r"running at http://127\.0\.0\.1:(\d+)/", open(log, encoding="utf-8", errors="replace").read())
            if m:
                port = int(m.group(1))
                break
        time.sleep(0.5)
    if port is None:
        if sys.platform == "darwin":
            # Where Desktop is stuck: a few seconds of stack samples from every thread.
            r = subprocess.run(["sample", str(app.pid), "3"], capture_output=True, text=True, timeout=60)
            lines = [l for l in r.stdout.splitlines() if l.strip()]
            print("--- sample of Bubs Desktop ---")
            print("\n".join(lines[:400]))
        app.kill()
        fail(f"no engine started within {START_WAIT} s", home)
    print(f"engine started after {time.time() - t:.1f} s on port {port}")
    health, t = None, time.time()
    while time.time() - t < 60:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                health = json.loads(r.read().decode())
                break
        except Exception:
            time.sleep(0.5)
    if health is None:
        app.kill()
        fail("the engine never answered /health", home)
    print("engine /health:", json.dumps(health))
    # A crash, not a clean quit: TerminateProcess on Windows, SIGKILL on macOS.
    app.kill()
    app.wait()
    t = time.time()
    while answers(port) and time.time() - t < 30:
        time.sleep(0.25)
    if answers(port):
        fail("the engine kept running after Bubs Desktop was killed", home)
    print(f"engine stopped {time.time() - t:.1f} s after Bubs Desktop was killed")
    print("PASS")


if __name__ == "__main__":
    main()
