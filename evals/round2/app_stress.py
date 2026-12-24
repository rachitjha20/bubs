"""App (bubs-app 2.0.0b3) stress tests E1-E6, offline, with the app's fake (mock) provider only.
Usage: python3 app_stress.py <workdir> [e1 ... e6]   (run from anywhere; imports bubs_core from the repo)"""
import gc
import json
import os
import random
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bubs-app")
sys.path.insert(0, APP)
WORK = os.path.abspath(sys.argv[1])
WHICH = sys.argv[2:] or ["e1", "e2", "e3", "e4", "e5", "e6"]
os.makedirs(WORK, exist_ok=True)
os.environ["BUBS_HOME"] = os.path.join(WORK, "home")
os.environ["BUBS_NO_UPDATE_CHECK"] = "1"

from bubs_core import BubsError  # noqa: E402
from bubs_core.app import Bubs  # noqa: E402
from bubs_core.providers import make  # noqa: E402
from bubs_core.providers.base import ProviderError  # noqa: E402
from bubs_core.providers.fallback import FallbackProvider  # noqa: E402
from bubs_core import documents, recovery  # noqa: E402

R = {}


def rss_mb():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) / 1024


def bubs(name, provider=None, **cfg):
    d = os.path.join(WORK, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    base = {"provider": "mock", "workspace": os.path.join(d, "ws"), "synthesize": True, "revise": True,
            "streaming": False, "parallel": 4, "task_timeout": 20}
    base.update(cfg)
    return Bubs(cfg=base, db_path=os.path.join(d, "bubs.db"), provider=provider or make("mock"),
                approver=lambda *a, **k: True, tool_approver=lambda *a, **k: True)


def integrity(path):
    c = sqlite3.connect(path)
    try:
        return c.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        c.close()


def statuses(b):
    out = {}
    for r in b.db.q("SELECT status FROM runs"):
        out[r["status"]] = out.get(r["status"], 0) + 1
    return out


GOAL = "Compare three note-taking apps for a small team and recommend one"


# ---------------------------------------------------------------- E1 many runs in a row
def e1():
    b = bubs("e1")
    gc.collect()
    start, errs, t0 = rss_mb(), [], time.time()
    for i in range(200):
        try:
            b.run(f"{GOAL} (round {i})")
        except Exception as e:  # noqa: BLE001
            errs.append(repr(e)[:200])
    gc.collect()
    secs, growth = time.time() - t0, rss_mb() - start
    st = statuses(b)
    path = b.db.path
    b.close()
    R["E1"] = {"runs": 200, "seconds": round(secs, 1), "statuses": st, "errors": len(errs), "error_samples": errs[:3],
               "rss_growth_mb": round(growth, 1), "integrity": integrity(path),
               "pass": not errs and st.get("ok", 0) + st.get("done", 0) + st.get("completed", 0) == 200
               and growth < 50 and integrity(path) == "ok"}


# ---------------------------------------------------------------- E2 many at once
def slow_mock(delay):
    def responder(req):
        time.sleep(delay)
        return make("mock").default(req)
    return make("mock", responder=responder)


def e2():
    b = bubs("e2", provider=slow_mock(0.05))
    outcome, lock = {"ran": 0, "refused": 0, "other": []}, threading.Lock()

    def go(i):
        try:
            b.run(f"{GOAL} (parallel {i})")
            with lock:
                outcome["ran"] += 1
        except BubsError as e:
            with lock:
                if "already going" in str(e):
                    outcome["refused"] += 1
                else:
                    outcome["other"].append(str(e)[:160])
        except Exception as e:  # noqa: BLE001
            with lock:
                outcome["other"].append(repr(e)[:160])

    ths = [threading.Thread(target=go, args=(i,)) for i in range(20)]
    t0 = time.time()
    [t.start() for t in ths]
    [t.join(120) for t in ths]
    hung = sum(t.is_alive() for t in ths)
    # five separate processes on one database (the CLI and the background service at once)
    path = b.db.path
    b.close()
    code = ("import os,sys; sys.path.insert(0,%r); os.environ['BUBS_HOME']=%r; os.environ['BUBS_NO_UPDATE_CHECK']='1'\n"
            "from bubs_core.app import Bubs; from bubs_core.providers import make\n"
            "b=Bubs(cfg={'provider':'mock','workspace':%r,'streaming':False}, db_path=%r, provider=make('mock'),"
            " approver=lambda *a,**k: True, tool_approver=lambda *a,**k: True)\n"
            "for i in range(10): b.run('proc run %%d' %% i)\nb.close(); print('ok')") % (
                APP, os.environ["BUBS_HOME"], os.path.join(WORK, "e2", "ws"), path)
    procs = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for _ in range(5)]
    pres = [p.communicate(timeout=300) for p in procs]
    perr = [e.strip().splitlines()[-1][:200] for (o, e) in pres if "ok" not in o]
    c = sqlite3.connect(path)
    st = dict(c.execute("SELECT status, COUNT(*) FROM runs GROUP BY status").fetchall())
    c.close()
    R["E2"] = {"threads": 20, "ran": outcome["ran"], "refused_cleanly": outcome["refused"],
               "other_errors": outcome["other"][:3], "hung": hung, "seconds": round(time.time() - t0, 1),
               "processes": 5, "process_runs_each": 10, "process_failures": perr, "db_statuses": st,
               "integrity": integrity(path),
               "pass": hung == 0 and not outcome["other"] and outcome["ran"] >= 1 and
               outcome["ran"] + outcome["refused"] == 20 and not perr and integrity(path) == "ok"}


# ---------------------------------------------------------------- E3 large and broken attachments
def e3():
    d = os.path.join(WORK, "e3")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)

    def mk(name, data):
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            if callable(data):
                data(f)
            else:
                f.write(data)
        return p

    line = b"The quick brown fox jumps over the lazy dog. " * 20 + b"\n"
    files = {
        "20 MB text": mk("big20.txt", lambda f: [f.write(line) for _ in range(20 * 1024 * 1024 // len(line))]),
        "200 MB text": mk("big200.txt", lambda f: [f.write(line) for _ in range(200 * 1024 * 1024 // len(line))]),
        "binary renamed .txt": mk("photo.txt", os.urandom(1024 * 1024)),
        "broken .docx": mk("broken.docx", b"PK\x03\x04 this is not really a zip"),
        "broken .pdf": mk("broken.pdf", b"%PDF-1.7\n1 0 obj << /Length 999999 >> stream\nxx"),
        "1 MB of one line": mk("oneline.csv", b"a," * (500 * 1024)),
    }
    # a zip bomb in .docx clothing: 1 GB of zeros deflated
    import zipfile
    bomb = os.path.join(d, "bomb.docx")
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        with z.open("word/document.xml", "w") as w:
            chunk = b"\0" * (1024 * 1024)
            for _ in range(1024):
                w.write(chunk)
    files["zip bomb .docx (1 GB unpacked)"] = bomb
    out = {}
    for label, p in files.items():
        gc.collect()
        before, t0 = rss_mb(), time.time()
        try:
            docs = documents.load_files([p])
            res = {"result": "accepted", "chars": sum(len(x["text"]) for x in docs)}
        except BubsError as e:
            res = {"result": "refused", "message": str(e)[:160]}
        except Exception as e:  # noqa: BLE001
            res = {"result": "CRASH", "error": repr(e)[:200]}
        res.update(seconds=round(time.time() - t0, 2), rss_peak_delta_mb=round(rss_mb() - before, 1),
                   size_mb=round(os.path.getsize(p) / 1048576, 1))
        out[label] = res
    # a run with the largest accepted attachment set: 3 docs of ~1M chars
    b = bubs("e3run")
    big = [{"name": f"doc{i}.txt", "text": ("lorem ipsum " * 83000)[:990000]} for i in range(3)]
    try:
        b.run(GOAL, docs=big)
        runres = "ok"
    except Exception as e:  # noqa: BLE001
        runres = repr(e)[:200]
    b.close()
    for p in files.values():
        os.remove(p)
    with open("/proc/self/status") as f:
        peak = [l for l in f if l.startswith("VmHWM")][0].split()[1]
    R["E3"] = {"files": out, "run_with_3x1M_chars": runres, "process_peak_rss_mb": round(int(peak) / 1024),
               "pass": not any(v["result"] == "CRASH" for v in out.values()) and int(peak) / 1024 < 1024}


# ---------------------------------------------------------------- E4 locked and full database
def e4():
    b = bubs("e4")
    path = b.db.path
    b.run(GOAL)                         # one normal run first
    ready = threading.Event()
    holder = subprocess.Popen([sys.executable, "-c",
                               "import sqlite3,time,sys; c=sqlite3.connect(sys.argv[1], isolation_level=None);"
                               "c.execute('BEGIN EXCLUSIVE'); print('locked', flush=True); time.sleep(10); c.execute('COMMIT')",
                               path], stdout=subprocess.PIPE, text=True)
    holder.stdout.readline()
    t0 = time.time()
    try:
        b.run(GOAL + " while locked")
        locked = {"result": "ok (waited)", "seconds": round(time.time() - t0, 1)}
    except Exception as e:  # noqa: BLE001
        locked = {"result": "error", "type": type(e).__name__, "message": str(e)[:200],
                  "seconds": round(time.time() - t0, 1), "traceback_tail": traceback.format_exc().splitlines()[-3:]}
    holder.wait()
    after_lock_status = statuses(b)
    try:
        b.run(GOAL + " after lock")
        after = "ok"
    except Exception as e:  # noqa: BLE001
        after = repr(e)[:200]
    b.close()
    lock_integrity = integrity(path)
    # full disk: a child process whose file size limit is just above the current database size
    size = os.path.getsize(path) + os.path.getsize(path + "-wal") if os.path.exists(path + "-wal") else os.path.getsize(path)
    code = ("import os,sys,resource,signal; signal.signal(signal.SIGXFSZ, signal.SIG_IGN)\n"
            "sys.path.insert(0,%r); os.environ['BUBS_HOME']=%r; os.environ['BUBS_NO_UPDATE_CHECK']='1'\n"
            "from bubs_core.app import Bubs; from bubs_core.providers import make\n"
            "b=Bubs(cfg={'provider':'mock','workspace':%r,'streaming':False}, db_path=%r, provider=make('mock'),"
            " approver=lambda *a,**k: True, tool_approver=lambda *a,**k: True)\n"
            "resource.setrlimit(resource.RLIMIT_FSIZE, (%d, %d))\n"
            "n=0\n"
            "try:\n"
            "    for i in range(500): b.run('fill %%d ' %% i + 'x'*2000); n+=1\n"
            "    print('NOERROR', n)\n"
            "except Exception as e: print('ERROR', n, type(e).__name__, str(e)[:160])\n") % (
                APP, os.environ["BUBS_HOME"], os.path.join(WORK, "e4", "ws"), path, size + 200_000, size + 200_000)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    full_out = (p.stdout.strip() or p.stderr.strip().splitlines()[-1])[:300]
    full_integrity = integrity(path)
    # can a normal process use it again afterwards?
    b2 = Bubs(cfg={"provider": "mock", "workspace": os.path.join(WORK, "e4", "ws"), "streaming": False},
              db_path=path, provider=make("mock"), approver=lambda *a, **k: True, tool_approver=lambda *a, **k: True)
    try:
        b2.run(GOAL + " after disk full")
        after_full = "ok"
    except Exception as e:  # noqa: BLE001
        after_full = repr(e)[:200]
    st2 = statuses(b2)
    b2.close()
    R["E4"] = {"run_while_locked_10s": locked, "statuses_after_lock": after_lock_status, "run_after_lock": after,
               "integrity_after_lock": lock_integrity, "disk_full_child": full_out, "child_rc": p.returncode,
               "integrity_after_full": full_integrity, "run_after_full": after_full, "statuses_end": st2,
               "pass": lock_integrity == "ok" and full_integrity == "ok" and after == "ok" and after_full == "ok"
               and "Traceback" not in full_out}


# ---------------------------------------------------------------- E5 crash in the middle of a run
def e5():
    d = os.path.join(WORK, "e5")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    path = os.path.join(d, "bubs.db")
    code = ("import os,sys,time; sys.path.insert(0,%r); os.environ['BUBS_HOME']=%r; os.environ['BUBS_NO_UPDATE_CHECK']='1'\n"
            "from bubs_core.app import Bubs; from bubs_core.providers import make\n"
            "def r(req):\n    time.sleep(0.15); return make('mock').default(req)\n"
            "b=Bubs(cfg={'provider':'mock','workspace':%r,'streaming':False}, db_path=%r, provider=make('mock', responder=r),"
            " approver=lambda *a,**k: True, tool_approver=lambda *a,**k: True)\n"
            "print('start', flush=True)\nb.run('crash test goal ' + 'y'*50)\nprint('finished', flush=True)\n") % (
                APP, os.environ["BUBS_HOME"], os.path.join(d, "ws"), path)
    kills, finished = 20, 0
    for k in range(kills):
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p.stdout.readline()
        time.sleep(random.Random(k).uniform(0.05, 1.5))
        if p.poll() is None:
            p.send_signal(signal.SIGKILL)
        else:
            finished += 1
        p.wait()
    integ = integrity(path)
    from bubs_core.db import Database
    db = Database(path)
    import datetime as dt
    future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=recovery.STALE_AFTER + 5)
    found = recovery.recover(db, at=future)
    st = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) AS n FROM runs GROUP BY status")}
    stuck = db.q("SELECT COUNT(*) AS n FROM run_tasks WHERE status IN ('queued','running','retrying')")[0]["n"]
    retry_ok = None
    if found:
        try:
            recovery.retry_plan(db, found[0])
            retry_ok = True
        except Exception as e:  # noqa: BLE001
            retry_ok = repr(e)[:160]
    db.close()
    R["E5"] = {"sigkills": kills, "finished_before_kill": finished, "integrity": integ, "recovered_runs": len(found),
               "statuses_after_recover": st, "tasks_left_unfinished": stuck, "retry_plan_of_first": retry_ok,
               "pass": integ == "ok" and stuck == 0 and st.get("running", 0) == 0 and
               len(found) == kills - finished and retry_ok is True}


# ---------------------------------------------------------------- E6 slow, failing and garbage providers
def e6():
    out = {}

    def case(label, provider, timeout=3, cancel_after=None, **cfg):
        b = bubs("e6-" + label.split()[0], provider=provider, task_timeout=timeout, **cfg)
        t0 = time.time()
        if cancel_after:
            threading.Timer(cancel_after, lambda: b.orch.cancel()).start()
        try:
            res = b.run(GOAL)
            r = {"result": res.get("status"), "seconds": round(time.time() - t0, 1)}
            tasks = b.db.q("SELECT status, reason FROM run_tasks WHERE run_id = ?", (res.get("run_id") or res.get("id"),))
            r["task_statuses"] = sorted({t["status"] for t in tasks})
            r["reasons"] = sorted({(t["reason"] or "")[:80] for t in tasks if t["reason"]})[:3]
        except BubsError as e:
            r = {"result": "BubsError", "message": str(e)[:200], "seconds": round(time.time() - t0, 1)}
        except Exception as e:  # noqa: BLE001
            r = {"result": "CRASH", "error": repr(e)[:200], "seconds": round(time.time() - t0, 1),
                 "tb": traceback.format_exc().splitlines()[-4:]}
        b.close()
        out[label] = r

    def sleeper(s):
        return lambda req: (time.sleep(s), "late answer")[1]

    def failer(kind):
        def f(req):
            raise ProviderError(f"simulated {kind}", kind=kind)
        return f

    case("slow provider (10 s per call, 3 s task timeout)", make("mock", responder=sleeper(10)))
    case("server errors every call", make("mock", responder=failer("server")))
    case("wrong key (auth error)", make("mock", responder=failer("auth")))
    case("garbage output", make("mock", responder=lambda req: "\x00\x1b[2J" + "".join(chr(random.randint(1, 0x2FFF)) for _ in range(3000))))
    case("empty output", make("mock", responder=lambda req: ""))
    case("fallback after server errors", FallbackProvider(make("mock", responder=failer("server")), [make("mock")]))
    case("fallback not used for auth errors", FallbackProvider(make("mock", responder=failer("auth")), [make("mock")]))
    case("cancel after 1 s (slow provider)", make("mock", responder=sleeper(2)), timeout=20, cancel_after=1.0)
    R["E6"] = {"cases": out,
               "pass": not any(v["result"] == "CRASH" for v in out.values()) and all(v["seconds"] < 60 for v in out.values())}


for name in WHICH:
    try:
        globals()[name]()
    except Exception:  # noqa: BLE001
        R[name.upper()] = {"pass": False, "harness_error": traceback.format_exc()[-1500:]}
    print(json.dumps({name.upper(): R[name.upper()]}, ensure_ascii=True)[:4000], flush=True)
with open(os.path.join(WORK, "app-stress-results-%s.json" % "-".join(WHICH)), "w") as f:
    json.dump(R, f, indent=1, ensure_ascii=True)
