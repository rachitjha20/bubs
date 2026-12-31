"""PostgreSQL and Redis for the apps Bubs builds (2.0.0b46).

SQLite stays the default: it needs nothing installed. A person can choose PostgreSQL, and Redis as a cache,
for an app (tech.py: the data part of the technology question). Then Bubs has to run and test that app
with a real PostgreSQL and Redis, and many computers have neither. What Bubs does, in this order:

1. PostgreSQL or Redis programs already installed on this computer (on PATH, or where the usual installers
   put them): Bubs starts a TEMPORARY server of its own, in a new temporary folder, on a free local port,
   listening on 127.0.0.1 only, and deletes it when the run ends. The computer's own database server, if it
   has one, is never used or touched.
2. Docker with a postgres or redis image ALREADY on the computer: a temporary container, removed at the end.
   Bubs never downloads an image (that would be installing something without asking).
3. Neither: Bubs does NOT install anything. For PostgreSQL the app isn't started or tested, and Bubs says
   so plainly ("not tested: no PostgreSQL on this computer") instead of calling it tested. Redis is
   optional, so the app runs without it (REDIS_URL unset: its no-cache path), and Bubs says that Redis itself
   wasn't tried.

What the app needs is read from its own files (package.json, requirements.txt, pyproject.toml, .env.example),
so the start check, the team's run tools and the browser test all get the same servers. The app is given
DATABASE_URL and REDIS_URL; any DATABASE_URL or REDIS_URL already set on this computer is never passed on,
so code a model wrote can't reach a real database.
"""
import atexit
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

WAIT_SECONDS = 40
DB_NAME = "app"
DB_USER = "bubs"
ENV_NAMES = ("DATABASE_URL", "REDIS_URL")

POSTGRES = "postgres"
REDIS = "redis"
LABEL = {POSTGRES: "PostgreSQL", REDIS: "Redis"}

# Dependency names that mean the app talks to PostgreSQL or Redis.
_NODE = {POSTGRES: {"pg", "postgres", "pg-promise", "@neondatabase/serverless", "@vercel/postgres", "slonik"},
         REDIS: {"redis", "ioredis", "@redis/client", "connect-redis", "bullmq", "bull", "rate-limit-redis"}}
_PY = {POSTGRES: re.compile(r"(?im)^\s*[\"']?(psycopg2?(-binary)?|psycopg\[[^\]]*\]|asyncpg|pg8000)\b"),
       REDIS: re.compile(r"(?im)^\s*[\"']?(redis|django-redis|aioredis|rq|celery\[redis\])\b")}
_ENV = {POSTGRES: re.compile(r"(?im)^\s*DATABASE_URL\s*=\s*['\"]?postgres(ql)?://"),
        REDIS: re.compile(r"(?im)^\s*REDIS_URL\s*=")}


def _read(path, limit=200_000):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def needs(workspace):
    """The servers the app in workspace talks to, from its own files: a set of POSTGRES / REDIS."""
    out = set()
    if not workspace or not os.path.isdir(workspace):
        return out
    try:
        pkg = json.loads(_read(os.path.join(workspace, "package.json")) or "{}")
    except ValueError:
        pkg = {}
    if isinstance(pkg, dict):
        deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
        for kind, names in _NODE.items():
            if names & set(deps):
                out.add(kind)
        if "@prisma/client" in deps or "prisma" in deps:
            if re.search(r'provider\s*=\s*"postgres(ql)?"', _read(os.path.join(workspace, "prisma", "schema.prisma"))):
                out.add(POSTGRES)
    py = _read(os.path.join(workspace, "requirements.txt")) + "\n" + _read(os.path.join(workspace, "pyproject.toml"))
    for kind, rx in _PY.items():
        if rx.search(py):
            out.add(kind)
    env = _read(os.path.join(workspace, ".env.example"))
    for kind, rx in _ENV.items():
        if rx.search(env):
            out.add(kind)
    return out


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _answers(port, payload=None, expect=None):
    """True when something on 127.0.0.1:port accepts a connection (and, with payload, answers expect)."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1) as s:
            if payload is None:
                return True
            s.sendall(payload)
            return (expect or b"") in s.recv(64)
    except OSError:
        return False


def _run(cmd, timeout=60, env=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout + "\n" + p.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return -1, str(e)


def _tool_env():
    """The environment for the database programs themselves: this computer's, without any provider key or
    the computer's own database settings (PG* variables would point them at another server)."""
    from .runcheck import safe_env
    return {k: v for k, v in safe_env().items() if not k.startswith("PG")}


# ---------------------------------------------------------------- finding the programs
def _search_dirs(kind):
    if kind == POSTGRES:
        pats = ["/usr/lib/postgresql/*/bin", "/usr/pgsql-*/bin", "/usr/local/pgsql/bin", "/opt/homebrew/opt/postgresql*/bin",
                "/usr/local/opt/postgresql*/bin", "/Applications/Postgres.app/Contents/Versions/*/bin",
                os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "PostgreSQL", "*", "bin")]
    else:
        pats = ["/opt/homebrew/bin", "/usr/local/bin", "/opt/homebrew/opt/redis/bin",
                os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Redis")]
    dirs = []
    for p in pats:
        # newest version first: "16" before "9" needs a number sort
        found = glob.glob(p)
        found.sort(key=lambda d: [int(n) for n in re.findall(r"\d+", d)] or [0], reverse=True)
        dirs += found
    return dirs


def _which(name, kind):
    exe = shutil.which(name)
    if exe:
        return exe
    for d in _search_dirs(kind):
        for n in (name, name + ".exe"):
            p = os.path.join(d, n)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return None


def _docker_image(name):
    """A postgres / redis image already on this computer, or None. Never pulls one."""
    docker = shutil.which("docker")
    if not docker:
        return None, None
    code, out = _run([docker, "images", "--format", "{{.Repository}}:{{.Tag}}", name], timeout=20)
    if code != 0:
        return docker, None
    tags = [line.strip() for line in out.splitlines() if line.strip() and "<none>" not in line]
    return docker, (tags[0] if tags else None)


def is_root():
    return hasattr(os, "geteuid") and os.geteuid() == 0


def available():
    """What Bubs could start on this computer now, without installing anything: for each of POSTGRES and
    REDIS, {"how": "installed" | "docker" | None, "detail"}. For Settings and the technology question."""
    out = {}
    initdb = _which("initdb", POSTGRES)
    if initdb and not is_root():
        out[POSTGRES] = {"how": "installed", "detail": "PostgreSQL is installed: Bubs starts a temporary one for tests"}
    else:
        _, img = _docker_image("postgres")
        out[POSTGRES] = ({"how": "docker", "detail": f"Docker has the {img} image: Bubs starts a temporary container"}
                         if img else {"how": None, "detail": NO_POSTGRES})
    if _which("redis-server", REDIS):
        out[REDIS] = {"how": "installed", "detail": "Redis is installed: Bubs starts a temporary one for tests"}
    else:
        _, img = _docker_image("redis")
        out[REDIS] = ({"how": "docker", "detail": f"Docker has the {img} image: Bubs starts a temporary container"}
                      if img else {"how": None, "detail": NO_REDIS})
    return out


NO_POSTGRES = ("there is no PostgreSQL on this computer that Bubs can start (it needs PostgreSQL installed, or Docker "
               "with the postgres image), and Bubs doesn't install one without asking")
NO_REDIS = ("there is no Redis on this computer that Bubs can start (it needs Redis installed, or Docker with the "
            "redis image)")


# ---------------------------------------------------------------- one temporary server
class Server:
    """One temporary PostgreSQL or Redis for one workspace. url is None when it couldn't start (detail says why)."""

    def __init__(self, kind):
        self.kind, self.url, self.how, self.detail = kind, None, None, ""
        self.dir = self.proc = self.container = self.docker = None
        self.pg_ctl = None

    # -- PostgreSQL
    def _postgres_installed(self):
        initdb = _which("initdb", POSTGRES)
        if not initdb:
            return False
        if is_root():
            self.detail = "PostgreSQL is installed but won't run as the root user"
            return False
        bindir = os.path.dirname(initdb)
        self.pg_ctl = _which_in(bindir, "pg_ctl")
        if not self.pg_ctl:
            return False
        env = _tool_env()
        self.dir = tempfile.mkdtemp(prefix="bubs-pg-")
        data = os.path.join(self.dir, "data")
        code, out = _run([initdb, "-D", data, "-U", DB_USER, "--auth=trust", "-E", "UTF8"], timeout=120, env=env)
        if code != 0:
            self.detail = "PostgreSQL's initdb failed: " + out[-300:]
            return False
        port = _free_port()
        opts = f"-p {port} -c listen_addresses=127.0.0.1 -F"
        if os.name != "nt":
            opts += f" -k {self.dir}"
        code, out = _run([self.pg_ctl, "-D", data, "-o", opts, "-l", os.path.join(self.dir, "log"), "-w", "-t",
                          str(WAIT_SECONDS), "start"], timeout=WAIT_SECONDS + 20, env=env)
        if code != 0:
            self.detail = "the temporary PostgreSQL didn't start: " + (_read(os.path.join(self.dir, "log"))[-300:] or out[-300:])
            return False
        createdb = _which_in(bindir, "createdb")
        code, out = _run([createdb, "-h", "127.0.0.1", "-p", str(port), "-U", DB_USER, DB_NAME], timeout=60, env=env) \
            if createdb else (-1, "createdb is missing")
        if code != 0:
            self.detail = "the temporary PostgreSQL started, but making its database failed: " + out[-300:]
            return False
        m = re.search(r"\d+(\.\d+)?", _run([_which_in(bindir, "postgres") or initdb, "--version"], timeout=20, env=env)[1])
        self.url = f"postgresql://{DB_USER}@127.0.0.1:{port}/{DB_NAME}"
        self.how = ("a temporary PostgreSQL " + (m.group(0) + " " if m else "")
                    + "that Bubs started from the one installed on this computer")
        return True

    def _postgres_docker(self):
        docker, img = _docker_image("postgres")
        if not img:
            return False
        port = _free_port()
        code, out = _run([docker, "run", "-d", "--rm", "--pull=never", "-p", f"127.0.0.1:{port}:5432",
                          "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-e", f"POSTGRES_USER={DB_USER}",
                          "-e", f"POSTGRES_DB={DB_NAME}", img], timeout=60)
        if code != 0:
            self.detail = f"Docker couldn't start {img}: " + out[-300:]
            return False
        self.docker, self.container = docker, out.strip().splitlines()[-1]
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            # the image's first start runs its set-up and restarts once; ready = it answers on the published port
            if _run([docker, "exec", self.container, "pg_isready", "-h", "127.0.0.1", "-U", DB_USER, "-d", DB_NAME],
                    timeout=10)[0] == 0 and _answers(port):
                self.url = f"postgresql://{DB_USER}@127.0.0.1:{port}/{DB_NAME}"
                self.how = f"a temporary Docker container from the {img} image already on this computer"
                return True
            time.sleep(1)
        self.detail = f"the {img} container didn't get ready in {WAIT_SECONDS} s"
        return False

    # -- Redis
    def _redis_installed(self):
        exe = _which("redis-server", REDIS)
        if not exe:
            return False
        self.dir = tempfile.mkdtemp(prefix="bubs-redis-")
        port = _free_port()
        try:
            self.proc = subprocess.Popen([exe, "--port", str(port), "--bind", "127.0.0.1", "--save", "",
                                          "--appendonly", "no", "--dir", self.dir], cwd=self.dir, env=_tool_env(),
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            self.detail = f"Redis didn't start ({e})"
            return False
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end and self.proc.poll() is None:
            if _answers(port, b"PING\r\n", b"PONG"):
                self.url = f"redis://127.0.0.1:{port}/0"
                ver = _run([exe, "--version"], timeout=10)[1]
                m = re.search(r"v=([\d.]+)", ver)
                self.how = ("a temporary Redis " + (m.group(1) + " " if m else "")
                            + "that Bubs started from the one installed on this computer")
                return True
            time.sleep(0.3)
        self.detail = "the temporary Redis didn't answer"
        return False

    def _redis_docker(self):
        docker, img = _docker_image("redis")
        if not img:
            return False
        port = _free_port()
        code, out = _run([docker, "run", "-d", "--rm", "--pull=never", "-p", f"127.0.0.1:{port}:6379", img,
                          "redis-server", "--save", "", "--appendonly", "no"], timeout=60)
        if code != 0:
            self.detail = f"Docker couldn't start {img}: " + out[-300:]
            return False
        self.docker, self.container = docker, out.strip().splitlines()[-1]
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            if _answers(port, b"PING\r\n", b"PONG"):
                self.url = f"redis://127.0.0.1:{port}/0"
                self.how = f"a temporary Docker container from the {img} image already on this computer"
                return True
            time.sleep(0.5)
        self.detail = f"the {img} container didn't answer in {WAIT_SECONDS} s"
        return False

    def start(self):
        ways = (self._postgres_installed, self._postgres_docker) if self.kind == POSTGRES else \
               (self._redis_installed, self._redis_docker)
        for way in ways:
            try:
                if way():
                    return True
            except Exception as e:          # a broken install must not break the run: try the next way
                self.detail = f"{type(e).__name__}: {e}"
            self.stop()
        if not self.detail:
            self.detail = NO_POSTGRES if self.kind == POSTGRES else NO_REDIS
        return False

    def stop(self):
        """Stop the server and delete everything it stored. Safe to call more than once."""
        if self.pg_ctl and self.dir and os.path.isdir(os.path.join(self.dir, "data")):
            _run([self.pg_ctl, "-D", os.path.join(self.dir, "data"), "-m", "immediate", "-w", "stop"], timeout=60,
                 env=_tool_env())
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.container:
            _run([self.docker, "rm", "-f", "-v", self.container], timeout=60)
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)
        self.dir = self.proc = self.container = self.pg_ctl = None


def _which_in(bindir, name):
    for n in (name, name + ".exe"):
        p = os.path.join(bindir, n)
        if os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------- per workspace, for one run
class Services:
    """The temporary servers for one workspace. Started the first time the app is run or tested, kept for the
    rest of the run (so the tester sees what the developer's start made), stopped by release()."""

    def __init__(self, workspace):
        self.workspace = workspace
        self.servers = {}
        self.lock = threading.Lock()

    def prepare(self, want=None):
        """Start what the app needs. Returns {"env": {...}, "missing": [labels], "notes": [lines], "used": {...}}.
        missing lists what the app NEEDS but couldn't get (PostgreSQL); Redis is optional and only noted."""
        kinds = needs(self.workspace) | set(want or ())
        env, missing, notes, used = {}, [], [], {}
        with self.lock:
            for kind in (POSTGRES, REDIS):
                if kind not in kinds:
                    continue
                srv = self.servers.get(kind)
                if srv is None:
                    srv = Server(kind)
                    srv.start()
                    self.servers[kind] = srv
                if srv.url:
                    env["DATABASE_URL" if kind == POSTGRES else "REDIS_URL"] = srv.url
                    used[kind] = srv.how
                    notes.append(f"{LABEL[kind]}: {srv.how}; it is deleted when the run ends.")
                elif kind == POSTGRES:
                    missing.append(LABEL[kind])
                    notes.append(f"PostgreSQL: not available, because {srv.detail}.")
                else:
                    notes.append(f"Redis: not available ({srv.detail}), so the app ran WITHOUT Redis (REDIS_URL not "
                                 "set: its no-cache path). Redis itself was not tried.")
        return {"env": env, "missing": missing, "notes": notes, "used": used}

    def release(self):
        with self.lock:
            for srv in self.servers.values():
                srv.stop()
            self.servers = {}


_POOL = {}
_POOL_LOCK = threading.Lock()


def _key(workspace):
    return os.path.normcase(os.path.realpath(workspace)) if workspace else ""


def for_workspace(workspace):
    with _POOL_LOCK:
        k = _key(workspace)
        if k not in _POOL:
            _POOL[k] = Services(workspace)
        return _POOL[k]


def prepare(workspace, want=None):
    """Start what the app in workspace needs (see Services.prepare). Nothing to do: empty env, no notes."""
    if not workspace:
        return {"env": {}, "missing": [], "notes": [], "used": {}}
    return for_workspace(workspace).prepare(want)


def release(workspace=None):
    """Stop and delete the temporary servers of one workspace, or of all."""
    with _POOL_LOCK:
        if workspace is None:
            items = list(_POOL.values())
            _POOL.clear()
        else:
            s = _POOL.pop(_key(workspace), None)
            items = [s] if s else []
    for s in items:
        s.release()


def not_tested(missing):
    """The plain sentence for an app Bubs could not run because a server it needs is missing."""
    return (f"Not tested: this app needs {', '.join(missing)}, and {NO_POSTGRES}. Nothing was started, so nobody "
            "can say yet whether it works. To test it here, install PostgreSQL (or Docker with the postgres image) "
            "and run the check again.")


atexit.register(release)


if __name__ == "__main__":                      # python -m bubs_core.services: what this computer has
    json.dump(available(), sys.stdout, indent=2)
    print()
