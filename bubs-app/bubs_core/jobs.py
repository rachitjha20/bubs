"""Scheduled jobs: Bubs starts a request on its own at set times, such as a report every morning.

A job is a request in the person's own words, a schedule, and a cost limit. It runs on this computer, with the
person's own AI key, only while the Bubs app (Bubs Desktop's engine or `bubs-app serve`) is open. Nothing is
hosted. Only the person can make, change or start a job (the API token alone can read them).

Schedules (clock times are this computer's local time):
  {"kind": "daily",  "at": "08:00"}
  {"kind": "weekly", "days": [0, 3], "at": "08:00"}      0 = Monday ... 6 = Sunday
  {"kind": "hourly", "every": 4}                          every 1 to 24 hours, from when it was made
  {"kind": "once",   "on": "2027-01-05", "at": "09:00"}

Rules that keep a job from surprising anyone:
- Every job has its own cost limit per run (dollars, at Bubs' prices), and may have one per calendar month. A
  run of a job stops when its limit is reached, like any run with a cost limit. When every AI Bubs would call
  runs on this computer (the offline demo model, Ollama, LM Studio), nothing is billed and the limit is kept
  but can't be counted in dollars.
- A time that passed while Bubs was closed is MISSED, not made up: opening Bubs never starts a job because of
  the time that went by, unless the person chose "run it once when Bubs opens" for that job. Even then it waits
  STARTUP_WAIT seconds after Bubs opens, one run however many times were missed, and the jobs page says when.
- A due job waits while another run is going, up to BUSY_WAIT seconds, then that time is skipped.
- A job's run that is cut off (Bubs closed, the computer slept) is marked interrupted at the next start, like
  every run, and is never rerun on its own (recovery.py).
- After FAIL_PAUSE failures in a row (it couldn't start, or its run failed), Bubs pauses the job and says why.
- "Pause all jobs" stops every job at once; times that pass while paused are skipped.
"""
import datetime as dt
import json
import re
import threading
import time
import uuid

from . import BubsError
from .memory import now

KINDS = ("daily", "weekly", "hourly", "once")
IF_MISSED = ("skip", "once")
SIZES = ("auto", "small", "medium", "large")
MAX_JOBS = 30
MAX_GOAL = 4000
MAX_COST = 50.0               # dollars one run of a job may spend, at most
MAX_MONTH = 1000.0
HISTORY_KEEP = 60             # decisions kept per job
TICK = 20                     # seconds between checks
BUSY_WAIT = 30 * 60           # how long a due job waits for another run to end
STARTUP_WAIT = 120            # a "run once when Bubs opens" job waits this long after Bubs opens
FAIL_PAUSE = 3                # failures in a row before Bubs pauses a job
PAUSE_SETTING = "jobs_paused"
TIME = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


# ---------------------------------------------------------------- schedules
def _hm(v):
    m = TIME.fullmatch(v) if isinstance(v, str) else None
    if not m:
        raise BubsError('a time must look like 08:00 (24-hour clock)')
    return int(m.group(1)), int(m.group(2))


def check_schedule(s):
    """A clean copy of a schedule, or BubsError saying what's wrong with it."""
    if not isinstance(s, dict) or s.get("kind") not in KINDS:
        raise BubsError(f"schedule.kind must be one of {', '.join(KINDS)}")
    k = s["kind"]
    if k == "daily":
        _hm(s.get("at"))
        return {"kind": k, "at": s["at"]}
    if k == "weekly":
        days = s.get("days")
        if not isinstance(days, list) or not days or not all(isinstance(d, int) and not isinstance(d, bool)
                                                            and 0 <= d <= 6 for d in days):
            raise BubsError("schedule.days must list days from 0 (Monday) to 6 (Sunday)")
        _hm(s.get("at"))
        return {"kind": k, "days": sorted(set(days)), "at": s["at"]}
    if k == "hourly":
        n = s.get("every")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 24:
            raise BubsError("schedule.every must be a whole number of hours from 1 to 24")
        return {"kind": k, "every": n}
    try:
        dt.date.fromisoformat(s.get("on") or "")
    except (TypeError, ValueError):
        raise BubsError("schedule.on must be a date like 2027-01-05") from None
    _hm(s.get("at"))
    return {"kind": k, "on": s["on"], "at": s["at"]}


def _local(naive):
    """A naive local clock time as an aware one (the computer's own time zone, daylight saving included)."""
    return naive.astimezone()


def next_time(s, after, anchor=None, tz=None):
    """The first time strictly after `after` (aware) that schedule s is due, as an aware UTC datetime, or None
    when it is never due again (a "once" in the past). anchor: when an hourly job was made (aware). tz: a
    tzinfo to read clock times in, for tests; default the computer's own."""
    def at_clock(day, hh, mm):
        naive = dt.datetime.combine(day, dt.time(hh, mm))
        return naive.replace(tzinfo=tz) if tz else _local(naive)
    k = s["kind"]
    here = after.astimezone(tz) if tz else after.astimezone()
    if k == "hourly":
        step = dt.timedelta(hours=s["every"])
        base = anchor or after
        if base > after:
            return base.astimezone(dt.timezone.utc)
        n = int((after - base) / step) + 1
        return (base + n * step).astimezone(dt.timezone.utc)
    hh, mm = _hm(s["at"])
    if k == "once":
        t = at_clock(dt.date.fromisoformat(s["on"]), hh, mm)
        return t.astimezone(dt.timezone.utc) if t > after else None
    for i in range(0, 9):
        day = here.date() + dt.timedelta(days=i)
        if k == "weekly" and day.weekday() not in s["days"]:
            continue
        t = at_clock(day, hh, mm)
        if t > after:
            return t.astimezone(dt.timezone.utc)
    return None


def describe(s):
    """A schedule in words: "Every day at 08:00"."""
    k = s["kind"]
    if k == "daily":
        return f"Every day at {s['at']}"
    if k == "weekly":
        days = s["days"]
        if days == [0, 1, 2, 3, 4]:
            return f"Weekdays at {s['at']}"
        return f"Every {', '.join(DAY_NAMES[d] for d in days)} at {s['at']}"
    if k == "hourly":
        return "Every hour" if s["every"] == 1 else f"Every {s['every']} hours"
    return f"Once, on {s['on']} at {s['at']}"


def _iso(t):
    return t.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat() if t else None


def _parse(stamp):
    try:
        t = dt.datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _money(v, name, top):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.01 <= float(v) <= top:
        raise BubsError(f"{name} must be dollars from 0.01 to {top:g}")
    return round(float(v), 2)


# ---------------------------------------------------------------- the jobs table
class Jobs:
    def __init__(self, db, projects=None, clock=None):
        self.db = db
        self.projects = projects
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))

    def _row(self, r):
        j = dict(r)
        j["schedule"] = json.loads(j["schedule"])
        j["enabled"] = bool(j["enabled"])
        j["when"] = describe(j["schedule"])
        return j

    def list(self):
        return [self._row(r) for r in self.db.q("SELECT * FROM jobs ORDER BY created_at")]

    def get(self, jid):
        if not isinstance(jid, str) or not re.fullmatch(r"[0-9a-f]{12}", jid):
            raise BubsError("no such job")
        rows = self.db.q("SELECT * FROM jobs WHERE id = ?", (jid,))
        if not rows:
            raise BubsError("no such job")
        return self._row(rows[0])

    def _clean(self, body, cur=None):
        cur = cur or {}
        if not isinstance(body, dict):
            raise BubsError("send the job as an object")
        bad = set(body) - {"name", "goal", "project", "size", "schedule", "cost_limit", "month_limit", "if_missed", "enabled"}
        if bad:
            raise BubsError(f"unknown fields: {', '.join(sorted(bad))}")
        out = {}
        goal = body.get("goal", cur.get("goal"))
        if not isinstance(goal, str):
            raise BubsError("say what the team should do each time: goal is empty")
        goal = "".join(ch for ch in goal if ch in "\n\t" or ord(ch) >= 32).strip()
        if not goal:
            raise BubsError("say what the team should do each time: goal is empty")
        if len(goal) > MAX_GOAL:
            raise BubsError(f"goal is over {MAX_GOAL:,} characters")
        out["goal"] = goal
        name = body.get("name", cur.get("name")) or goal.splitlines()[0]
        if not isinstance(name, str):
            raise BubsError("name must be text")
        out["name"] = " ".join(name.split())[:80] or "Job"
        project = body.get("project", cur.get("project"))
        if project:
            if not self.projects:
                raise BubsError("no such project")
            self.projects.get(project)            # BubsError("no such project") when it isn't one
        out["project"] = project or None
        size = body.get("size", cur.get("size")) or "auto"
        if size not in SIZES:
            raise BubsError(f"size must be one of {', '.join(SIZES)}")
        out["size"] = size
        if "schedule" not in body and not cur:
            raise BubsError("say when it runs: schedule is missing")
        out["schedule"] = check_schedule(body.get("schedule", cur.get("schedule")))
        if "cost_limit" not in body and not cur:
            raise BubsError("a job needs a cost limit per run (dollars), so it can't spend more than you chose")
        out["cost_limit"] = _money(body.get("cost_limit", cur.get("cost_limit")), "cost_limit", MAX_COST)
        month = body.get("month_limit", cur.get("month_limit"))
        out["month_limit"] = None if month in (None, 0, "") else _money(month, "month_limit", MAX_MONTH)
        if out["month_limit"] is not None and out["month_limit"] < out["cost_limit"]:
            raise BubsError("the month's limit is less than one run's limit, so the job could never run")
        miss = body.get("if_missed", cur.get("if_missed")) or "skip"
        if miss not in IF_MISSED:
            raise BubsError("if_missed must be skip or once")
        out["if_missed"] = miss
        en = body.get("enabled", cur.get("enabled", True))
        if not isinstance(en, bool):
            raise BubsError("enabled must be true or false")
        out["enabled"] = en
        return out

    def create(self, body):
        if len(self.db.q("SELECT id FROM jobs")) >= MAX_JOBS:
            raise BubsError(f"at most {MAX_JOBS} jobs")
        j = self._clean(body)
        jid, at = uuid.uuid4().hex[:12], now()
        t = self.clock()
        nxt = next_time(j["schedule"], t, anchor=t) if j["enabled"] else None
        if j["schedule"]["kind"] == "once" and nxt is None:
            raise BubsError("that time has already passed")
        self.db.x("INSERT INTO jobs(id, name, goal, project, size, schedule, cost_limit, month_limit, if_missed,"
                  " enabled, next_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (jid, j["name"], j["goal"], j["project"], j["size"], json.dumps(j["schedule"]), j["cost_limit"],
                   j["month_limit"], j["if_missed"], int(j["enabled"]), _iso(nxt), at, at))
        return self.get(jid)

    def update(self, jid, body):
        cur = self.get(jid)
        j = self._clean(body, cur)
        t = self.clock()
        same = j["schedule"] == cur["schedule"] and cur["enabled"]
        if not j["enabled"]:
            nxt = None
        elif same and cur["next_at"]:
            nxt = _parse(cur["next_at"])        # unchanged schedule: keep the time it was waiting for
        else:
            nxt = next_time(j["schedule"], t, anchor=t)
            if j["schedule"]["kind"] == "once" and nxt is None:
                raise BubsError("that time has already passed")
        self.db.x("UPDATE jobs SET name = ?, goal = ?, project = ?, size = ?, schedule = ?, cost_limit = ?,"
                  " month_limit = ?, if_missed = ?, enabled = ?, paused_reason = ?, next_at = ?, updated_at = ?"
                  " WHERE id = ?",
                  (j["name"], j["goal"], j["project"], j["size"], json.dumps(j["schedule"]), j["cost_limit"],
                   j["month_limit"], j["if_missed"], int(j["enabled"]),
                   None if j["enabled"] else cur["paused_reason"], _iso(nxt), now(), jid))
        return self.get(jid)

    def delete(self, jid):
        self.get(jid)
        self.db.x("DELETE FROM jobs WHERE id = ?", (jid,))

    def note(self, jid, outcome, due=None, run_id=None, detail=None):
        self.db.x("INSERT INTO job_runs(job_id, due_at, at, outcome, run_id, detail) VALUES (?,?,?,?,?,?)",
                  (jid, _iso(due), now(), outcome, run_id, detail))
        self.db.x("DELETE FROM job_runs WHERE job_id = ? AND id NOT IN (SELECT id FROM job_runs WHERE job_id = ?"
                  " ORDER BY id DESC LIMIT ?)", (jid, jid, HISTORY_KEEP))

    def history(self, jid, limit=20):
        self.get(jid)
        rows = self.db.q("SELECT h.*, r.status AS run_status, r.ended_at AS run_ended_at FROM job_runs h"
                         " LEFT JOIN runs r ON r.id = h.run_id WHERE h.job_id = ? ORDER BY h.id DESC LIMIT ?",
                         (jid, int(limit)))
        return [dict(r) for r in rows]

    def run_ids(self, jid, since=None):
        sql, args = "SELECT run_id FROM job_runs WHERE job_id = ? AND run_id IS NOT NULL", [jid]
        if since:
            sql += " AND at >= ?"
            args.append(_iso(since))
        return [r[0] for r in self.db.q(sql, args)]

    def set_next(self, jid, t):
        self.db.x("UPDATE jobs SET next_at = ? WHERE id = ?", (_iso(t), jid))

    def pause(self, jid, why):
        self.db.x("UPDATE jobs SET enabled = 0, paused_reason = ?, next_at = NULL, updated_at = ? WHERE id = ?",
                  (why, now(), jid))


# ---------------------------------------------------------------- the clock that starts them
class Scheduler:
    """Decides, every TICK seconds, which jobs start. It never starts a run itself: start(job, due) does (the
    web app's own start path, so every rule of a normal run holds) and returns the run id or raises BubsError.

    busy() says whether another run is going. spent(run_ids) says what those runs cost in dollars. paused()
    says whether the person paused every job. opened_at: when this Bubs process started."""

    def __init__(self, jobs, start, busy, spent, paused, opened_at=None, run_status=None):
        self.jobs, self.start, self.busy, self.spent, self.paused = jobs, start, busy, spent, paused
        self.run_status = run_status or (lambda rid: None)
        self.opened_at = opened_at or jobs.clock()
        self.lock = threading.Lock()
        self._stop = threading.Event()
        self.thread = None

    # A run counts as failed when it ended with one of these.
    FAILED = ("failed", "error")

    def _fails_in_a_row(self, jid):
        n = 0
        for h in self.jobs.history(jid, limit=FAIL_PAUSE + 2):
            if h["outcome"] == "failed" or (h["outcome"] == "started" and h["run_status"] in self.FAILED):
                n += 1
            elif h["outcome"] == "started" and h["run_status"] in (None, "running"):
                continue             # still going or unknown: neither a failure nor a success yet
            else:
                break
        return n

    def _month_spent(self, j, t):
        start = t.astimezone().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return self.spent(self.jobs.run_ids(j["id"], since=start))

    def _go(self, j, due, t):
        """Start job j now. Returns the outcome it noted."""
        if j["month_limit"] is not None:
            used = self._month_spent(j, t)
            if used + j["cost_limit"] > j["month_limit"] + 1e-9:
                self.jobs.note(j["id"], "skipped", due, detail=(f"this month's limit: ${used:.2f} of "
                               f"${j['month_limit']:.2f} spent, and one more run may cost up to ${j['cost_limit']:.2f}"))
                return "skipped"
        try:
            rid = self.start(j, due)
        except Exception as e:     # BubsError, or anything unexpected: noted, never raised into the clock
            from .security import redact
            self.jobs.note(j["id"], "failed", due, detail=f"it couldn't start: {redact(str(e))[:400]}")
            if self._fails_in_a_row(j["id"]) >= FAIL_PAUSE:
                self.jobs.pause(j["id"], f"Bubs paused it after {FAIL_PAUSE} failures in a row. Fix what the "
                                         "last one says, then turn it back on.")
            return "failed"
        self.jobs.note(j["id"], "started", due, run_id=rid)
        return "started"

    def tick(self, t=None):
        """One check. Returns [(job id, outcome)] for what it decided, for tests and logs."""
        if not self.lock.acquire(blocking=False):
            return []
        try:
            return self._tick(t or self.jobs.clock())
        finally:
            self.lock.release()

    def _tick(self, t):
        done = []
        paused = self.paused()
        busy = self.busy()
        for j in self.jobs.list():
            if not j["enabled"]:
                continue
            # Runs of this job that ended failed count toward pausing it, like starts that failed.
            if self._fails_in_a_row(j["id"]) >= FAIL_PAUSE:
                self.jobs.pause(j["id"], f"Bubs paused it after {FAIL_PAUSE} failures in a row. Look at the "
                                         "last run, fix what went wrong, then turn it back on.")
                done.append((j["id"], "paused"))
                continue
            due = _parse(j["next_at"])
            if not due or due > t:
                continue
            after = next_time(j["schedule"], t, anchor=due)
            waited = (t - max(due, self.opened_at)).total_seconds()
            missed = due < self.opened_at       # the time passed while Bubs was closed
            if missed and j["if_missed"] != "once":
                out, why = "missed", "Bubs wasn't open at that time"
            elif missed and (t - self.opened_at).total_seconds() < STARTUP_WAIT:
                continue                        # "run it once when Bubs opens": not in Bubs' first minutes
            elif paused:
                out, why = "skipped", "all jobs are paused"
            elif busy:
                if waited < BUSY_WAIT:
                    continue
                out, why = "skipped", f"another run was going for {BUSY_WAIT // 60} minutes"
            else:
                out, why = self._go(j, due, t), None
                busy = out == "started"
            if why:
                self.jobs.note(j["id"], out, due, detail=why)
            self.jobs.set_next(j["id"], after)
            done.append((j["id"], out))
        return done

    def run_now(self, jid):
        """The person's "Run now": starts at once (not counted as a missed or due time). Refused while busy."""
        j = self.jobs.get(jid)
        if self.busy():
            raise BubsError("a run is already going; try again when it ends")
        with self.lock:
            out = self._go(j, None, self.jobs.clock())
        last = self.jobs.history(jid, limit=1)[0]
        if out != "started":
            raise BubsError(last["detail"] or "it didn't start")
        return last["run_id"]

    def upcoming(self, t=None):
        """What the jobs page shows at the top: whether a missed job will run soon after Bubs opened."""
        t = t or self.jobs.clock()
        out = []
        for j in self.jobs.list():
            due = _parse(j["next_at"])
            if j["enabled"] and due and due < self.opened_at and j["if_missed"] == "once":
                out.append({"id": j["id"], "name": j["name"],
                            "at": _iso(self.opened_at + dt.timedelta(seconds=STARTUP_WAIT))})
        return out

    def start_thread(self):
        def loop():
            while not self._stop.wait(TICK):
                try:
                    self.tick()
                except Exception:      # a closed database at shutdown, a bad row: never kill the server
                    pass
        self.thread = threading.Thread(target=loop, daemon=True, name="bubs-jobs")
        self.thread.start()

    def stop(self):
        self._stop.set()
