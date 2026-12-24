"""Plugin (bubs.py) stress tests D1-D4. Offline. Usage: python3 plugin_stress.py <workdir> [d1 d2 d3 d4]"""
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = os.path.join(REPO, "skills", "bubs", "scripts", "bubs.py")
WORK = os.path.abspath(sys.argv[1])
WHICH = sys.argv[2:] or ["d1", "d2", "d3", "d4"]
RESULTS = {}


def env_for(proj):
    home = os.path.join(WORK, "home")
    os.makedirs(home, exist_ok=True)
    return {**os.environ, "HOME": home, "BUBS_DIR": os.path.join(proj, ".bubs"),
            "BUBS_CONFIG": os.path.join(home, ".bubs", "config.json")}


def sq(proj, *args, timeout=120, **kw):
    t0 = time.time()
    r = subprocess.run([sys.executable, B, *args], cwd=proj, env=env_for(proj), capture_output=True,
                       text=True, timeout=timeout, **kw)
    return r, time.time() - t0


def fresh(name):
    p = os.path.join(WORK, name)
    shutil.rmtree(p, ignore_errors=True)
    os.makedirs(p)
    sq(p, "init", name)
    return p


def state(p):
    with open(os.path.join(p, ".bubs", "state.json")) as f:
        return json.load(f)


def tb(r):
    return "Traceback (most recent call last)" in (r.stderr + r.stdout)


# ---------------------------------------------------------------- D1 many at once
def d1():
    p = fresh("d1")
    workers, per = 20, 25

    def worker(w):
        errs = []
        for i in range(per):
            tid = f"W{w}T{i}"
            for args in (("task", "add", f"job {w}-{i}", "--agent", "builder", "--id", tid),
                         ("task", "start", tid), ("task", "done", tid)):
                r, _ = sq(p, *args)
                if r.returncode != 0:
                    errs.append((args[1], tid, r.returncode, (r.stderr or r.stdout).strip()[-160:]))
        return errs

    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        errs = [e for es in ex.map(worker, range(workers)) for e in es]
    secs = time.time() - t0
    st = state(p)
    ids = [t["id"] for t in st["tasks"]]
    done = [t for t in st["tasks"] if t.get("state") in ("SUCCEEDED", "DONE", "done") or t.get("status") == "done"]
    states = {}
    for t in st["tasks"]:
        states[t.get("state")] = states.get(t.get("state"), 0) + 1
    RESULTS["D1"] = {"processes": workers, "commands": workers * per * 3, "seconds": round(secs, 1),
                     "tasks": len(ids), "unique_ids": len(set(ids)), "states": states,
                     "command_errors": len(errs), "error_samples": errs[:5],
                     "pass": len(ids) == 500 and len(set(ids)) == 500 and not errs and len(done) == 500}


# ---------------------------------------------------------------- D2 scale
def d2():
    p = fresh("d2")
    st = state(p)
    now = time.time()
    proto = None
    # build one real task to copy its shape, then synthesise the rest in the state file
    sq(p, "task", "add", "seed task", "--agent", "builder", "--id", "T0")
    st = state(p)
    proto = st["tasks"][0]
    tasks = []
    for i in range(1, 5001):
        t = json.loads(json.dumps(proto))
        t["id"], t["title"] = f"T{i}", f"synthetic task {i} " + "x" * 40
        tasks.append(t)
    st["tasks"] = [proto] + tasks
    with open(os.path.join(p, ".bubs", "state.json"), "w") as f:
        json.dump(st, f)
    # 2,000 memory notes through the real command (in parallel), so the memory store's own format is used
    def add(i):
        r, _ = sq(p, "memory", "add", f"note {i}: keep the header sticky on page {i % 50}", "--kind",
                  random.Random(i).choice(["decision", "finding", "acceptance"]), "--by", "manager")
        return r.returncode
    t0 = time.time()
    with ThreadPoolExecutor(8) as ex:
        rcs = list(ex.map(add, range(2000)))
    mem_secs = time.time() - t0
    timings = {}
    for name, args in (("statusline", ("statusline",)), ("task list", ("task", "list")),
                       ("brief", ("brief", "T0")), ("report", ("report",)), ("memory list", ("memory", "list"))):
        r, s = sq(p, *args, input="{}" if name == "statusline" else None)
        timings[name] = {"seconds": round(s, 2), "rc": r.returncode, "traceback": tb(r),
                         "out_chars": len(r.stdout)}
    brief_words = len((sq(p, "brief", "T0")[0].stdout).split())
    RESULTS["D2"] = {"tasks": 5001, "memory_notes_added_ok": rcs.count(0), "memory_add_seconds": round(mem_secs, 1),
                     "timings": timings, "brief_words": brief_words,
                     "pass": timings["statusline"]["seconds"] < 1 and all(
                         v["seconds"] < 5 and not v["traceback"] for v in timings.values())}


# ---------------------------------------------------------------- D3 messy input
def d3():
    p = fresh("d3")
    nasty = {
        "120 KB title (OS limit for one argument is 128 KB)": "A" * 120_000,
        "ANSI escapes": "\x1b[2J\x1b[31mRED\x1b]0;pwned\x07 title",
        "control chars": "tab\tnew\nline\rcarriage\x00nul\x08bs",
        "zero-width + RTL": "safe\u200b\u200d\u202etxt.exe\u2066x",
        "emoji + CJK": "🍞 パン 面包 " * 50,
    }
    out = {}
    for i, (label, title) in enumerate(nasty.items()):
        try:
            r, s = sq(p, "task", "add", title, "--agent", "builder", "--id", f"N{i}")
            out[label] = {"rc": r.returncode, "traceback": tb(r), "seconds": round(s, 2),
                          "msg": (r.stderr or r.stdout).strip()[-120:]}
        except (ValueError, OSError) as e:  # NUL in argv or too long: the OS refuses it before bubs.py runs
            out[label] = {"rc": None, "refused_by_os": str(e)}
    # invalid UTF-8 through a raw argv
    r = subprocess.run([sys.executable.encode(), B.encode(), b"task", b"add", b"bad \xff\xfe utf8", b"--agent",
                        b"builder", b"--id", b"N9"], cwd=p, env=env_for(p), capture_output=True)
    out["invalid UTF-8"] = {"rc": r.returncode, "traceback": b"Traceback" in r.stderr,
                            "msg": r.stderr.decode("utf-8", "replace").strip()[-120:]}
    r, _ = sq(p, "memory", "add", "\x1b[31mremember\x1b[0m \u202eevil", "--kind", "decision")
    out["memory with escapes"] = {"rc": r.returncode, "traceback": tb(r)}
    valid = True
    try:
        state(p)
    except Exception:
        valid = False
    sl, _ = sq(p, "statusline", input="{}")
    tl, _ = sq(p, "task", "list")
    raw_esc = {"statusline": "\x1b[2J" in sl.stdout or "\x1b]0;" in sl.stdout,
               "task list": "\x1b[2J" in tl.stdout or "\x1b]0;" in tl.stdout}
    RESULTS["D3"] = {"inputs": out, "state_valid_json": valid, "raw_escape_in_output": raw_esc,
                     "statusline_traceback": tb(sl), "task_list_traceback": tb(tl),
                     "pass": valid and not any(v.get("traceback") for v in out.values()) and not tb(sl)
                     and not tb(tl) and not any(raw_esc.values())}


# ---------------------------------------------------------------- D4 interruption and corruption
def d4():
    p = fresh("d4")
    kills, unreadable, lost_completed = 50, 0, 0
    added = 0
    for k in range(kills):
        tid = f"K{k}"
        proc = subprocess.Popen([sys.executable, B, "task", "add", f"kill test {k}", "--agent", "builder",
                                 "--id", tid], cwd=p, env=env_for(p), stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        time.sleep(random.Random(k).uniform(0.0, 0.12))
        proc.send_signal(signal.SIGKILL)
        proc.wait()
        r, _ = sq(p, "task", "list")
        if r.returncode != 0 or tb(r):
            unreadable += 1
        # a normal write after each kill must work (no stale lock left behind)
        r2, _ = sq(p, "task", "add", f"after kill {k}", "--agent", "builder", "--id", f"A{k}", timeout=60)
        if r2.returncode == 0:
            added += 1
    st = state(p)
    have = {t["id"] for t in st["tasks"]}
    lost_completed = sum(1 for k in range(kills) if f"A{k}" not in have)
    corrupt = {}
    sp = os.path.join(p, ".bubs", "state.json")
    good = open(sp).read()
    for label, content in (("truncated", good[: len(good) // 2]), ("empty", ""), ("garbage", "\x00\xff not json {{{")):
        with open(sp, "w", encoding="utf-8", errors="replace") as f:
            f.write(content)
        r, _ = sq(p, "task", "list")
        r2, _ = sq(p, "task", "add", f"after {label}", "--agent", "builder", "--id", f"C-{label}")
        try:
            after = state(p)
            n = len(after["tasks"])
        except Exception:
            n = None
        corrupt[label] = {"list_rc": r.returncode, "traceback": tb(r) or tb(r2),
                          "message": (r.stderr or r.stdout).strip()[:160], "write_rc": r2.returncode,
                          "tasks_after": n}
        with open(sp, "w") as f:
            f.write(good)
    RESULTS["D4"] = {"sigkills": kills, "unreadable_after_kill": unreadable, "writes_after_kill_ok": added,
                     "completed_writes_lost": lost_completed, "corrupt_files": corrupt,
                     "pass": unreadable == 0 and added == kills and lost_completed == 0 and
                     not any(v["traceback"] for v in corrupt.values())}


for name in WHICH:
    globals()[name]()
    print(json.dumps({k: v for k, v in RESULTS.items() if k == name.upper()}, ensure_ascii=True)[:3000], flush=True)
with open(os.path.join(WORK, "plugin-stress-results.json"), "w") as f:
    json.dump(RESULTS, f, indent=1, ensure_ascii=True)
