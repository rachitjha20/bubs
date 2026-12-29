"""The event-driven dispatcher: runs a plan's tasks on the board as soon as each can run.

It replaces the old wave loop, where a task waited for every task of the previous dependency level. Here a
task starts the moment its own dependencies have ended, a worker that can do its role has room, and the
resource limits allow it. Each started task has its own deadline (and board lease), counted from its latest
progress (a model call, streamed text, a tool call), with a hard limit counted from when it really starts. A side-effect task asks for approval on a thread of its own, one question at a time, so the
rest of the plan keeps moving while the user decides.

When a critic finishes, its decisions are applied at once: approved work moves to Done, rejected work moves to
Rework and a linked correction task (<task>.fix<n>) goes through the same scheduling, followed by a second
review (<critic>.review<n>). Other tasks keep running meanwhile. ``max_rework`` correction rounds are allowed;
after that a person decides. The original output is kept (task_revisions and the board row); the run's view of
the task (run_tasks) carries the latest output, as before.

One task's execution (prompt, model call, tools, guards, usage) is the orchestrator's ``_work`` /
``_run_task``, unchanged. This module decides only who runs what, and when.
"""
import json
import threading
import time

from . import BubsError, board as B, scheduler as S, security
from .memory import now

FINISHED = ("done", "verified")
# Ended with an answer but not finished (2.0.0b31): later tasks build on what it wrote, a critic can send it
# back, and the run is partial.
ENDED = FINISHED + ("unfinished",)
REVIEW_ROLES = B.REVIEW_ROLES             # reviews still run on the part of the work that exists (see _ready)
BLOCKING = ("failed", "skipped", "needs-approval", "cancelled")


class Job:
    """One started task: a plan task (work or critic), a correction, or a second review."""

    def __init__(self, bid, kind, plan_task, exec_task, worker, row, deadline, group=None):
        self.id, self.kind, self.plan_task, self.exec_task = bid, kind, plan_task, exec_task
        self.worker, self.row, self.deadline, self.group = worker, row, deadline, group
        self.started = time.monotonic()
        self.ended = False
        self.handled = False
        self.abandoned = False
        self.outcome = None             # corrections and second reviews: ("ok", Result) or ("error", message)


class Dispatcher:
    def __init__(self, orch, plan, run_id, tasks, results, todo):
        self.o, self.plan, self.run_id, self.tasks, self.results, self.todo = orch, plan, run_id, tasks, results, todo
        self.s = orch.sched
        self.board = orch.board
        self.max_concurrent = int(self.s["max_concurrent"] or 0) or max(1, int(orch.parallel))
        self.gov = S.Governor(self.s, self.max_concurrent, probe=orch.telemetry)
        self.catalog = orch.catalog.roles()
        self.unblocks = S.downstream(plan)
        self.order = {t["id"]: n for n, t in enumerate(plan["tasks"])}
        self.jobs = {}                   # board id -> Job, while it runs
        self.extra = {}                  # board id -> spec of a correction / second review not started yet
        self.groups = {}                 # critic plan task -> its current correction round
        self.approvals = {}              # plan task -> {"answer": None | True | False}
        self.applied = set()             # critics whose decisions were applied
        self.unapproved = set()          # plan tasks a critic checked and did not (or not yet) approve
        self.corrected = {}              # plan task -> correction rounds used (across critics)
        self.in_rework = set()           # plan tasks with a correction pending or running
        self.current = {}                # plan task -> board id holding its latest output
        self.ready_at = {}
        self.hist = {}
        self.limit_traced = False
        self.revision_limit_traced = False
        self.last_lease_check = 0.0
        self.sub = self.board.notifier.subscribe(run_id)
        self._setup()

    # ------------------------------------------------------------ setup
    def _row_spec(self, t, kind="work"):
        card = self.catalog.get(t["role"]) or {}
        return dict(kind=kind, role=t["role"], complexity=S.complexity(self.s, t, card, kind),
                    resource_class=t.get("resource_class") if t.get("resource_class") in S.CLASSES[:3]
                    else S.resource_class(self.s, t["role"], self.catalog, self.plan),
                    local_ai=S.is_local(self.o.provider_for(t["role"])))

    def _setup(self):
        b, rid = self.board, self.run_id
        for t in self.plan["tasks"]:
            i = t["id"]
            kind = "review" if t["role"] == "critic" else "work"
            spec = self._row_spec(t, kind)
            pr = S.priority(self.s, t, self.unblocks.get(i, 0), kind=kind)
            existing = b.get(rid, i)
            if i in self.todo:
                if existing is None:
                    b.add_task(rid, i, plan_task=i, deps=t["deps"], priority=pr, **spec)
                else:
                    b.reset(rid, [i])
            elif existing is None:          # a reused task of a run from before the board existed
                state, decision = mirror_state(self.results[i])
                b.add_task(rid, i, plan_task=i, deps=t["deps"], priority=pr, state=state,
                           reason=self.results[i].get("reason"), **spec)
                if decision:
                    self.db_decision(i, decision)
            self.current[i] = i
        roles = sorted({self.tasks[i]["role"] for i in self.todo} | (
            {"critic"} if any(t["role"] == "critic" for t in self.plan["tasks"]) else set()))
        self.workers = S.build_workers(self.s, roles, self.max_concurrent)
        for w in self.workers:
            b.add_worker(rid, w["id"], w["roles"], w["max_active"])
            self.hist[w["id"]] = {"completed": 0, "failed": 0, "busy_seconds": 0.0}

    def db_decision(self, task_id, decision):
        self.o.db.x("UPDATE board_tasks SET decision = ? WHERE run_id = ? AND task_id = ?", (decision, self.run_id, task_id))

    # ------------------------------------------------------------ main loop
    def run(self):
        try:
            while True:
                self._collect()
                self._expire()
                started = self._schedule()
                if not self.jobs and not self._asking() and not started and not self._startable():
                    break
                self._wait()
        finally:
            self.board.notifier.unsubscribe(self.sub)

    def _wait(self):
        """Sleep until a board event for this run arrives (a task ended, an approval was answered) or the
        scheduling interval passes, then drain what else arrived."""
        q = self.sub["queue"]
        try:
            q.get(timeout=float(self.s["scheduling_interval"]))
        except Exception:
            return
        while True:
            try:
                q.get_nowait()
            except Exception:
                return

    def _asking(self):
        """An approval is still open, or answered but not applied yet."""
        return any(a["answer"] is None or not a.get("applied") for a in self.approvals.values())

    def _startable(self):
        """Is there work that could still start (so the loop must not end yet)?"""
        if self.o.cancelled.is_set():
            return False
        if self.extra:
            return True
        for i in self.todo:
            r = self.results[i]
            if r["status"] == "queued" and i not in self.approvals:
                deps = self.tasks[i]["deps"]
                if all(self.results[d]["status"] in ENDED or self.results[d]["status"] in BLOCKING for d in deps):
                    return True      # ready (or about to be skipped) on the next pass
                if any(self.results[d]["status"] in ("queued", "running") for d in deps):
                    return True
            if r["status"] == "queued" and self.approvals.get(i, {}).get("answer") is True:
                return True
        return False

    def _something_to_check(self, t):
        """True if a task this review waits on (directly or not) finished, or left files when it failed."""
        for d in self.o.upstream(t, self.plan):
            r = self.results.get(d) or {}
            if r.get("status") in ENDED or r.get("files"):
                return True
        return False

    # ------------------------------------------------------------ choosing and starting
    def _ready(self):
        """Plan tasks and extra tasks that may start now, best first. Skips the ones that never can."""
        o, rid, out = self.o, self.run_id, []
        for i in sorted(self.todo, key=lambda k: self.order[k]):
            r, t = self.results[i], self.tasks[i]
            if r["status"] != "queued" or (i in self.approvals and self.approvals[i]["answer"] is not True):
                continue
            blocked = [d for d in t["deps"] if self.results[d]["status"] in BLOCKING]
            # A critic or security review still checks what did finish (a failed stage must not leave the
            # rest unchecked), also when its own inputs failed but work before them, or files they left, exist.
            # Any other task needs all of its inputs.
            if blocked and not (t["role"] in REVIEW_ROLES and self._something_to_check(t)):
                r.update(status="skipped", reason="a dependency did not finish")
                o._end(rid, i, r)
                self._board_block(i, r["reason"])
                continue
            if not all(self.results[d]["status"] in ENDED + BLOCKING for d in t["deps"]):
                continue
            if self.board.move(rid, i, "pending", expect=("backlog", "blocked")):
                self.board.emit(rid, "task.available", i, role=t["role"], state="pending")
            self.ready_at.setdefault(i, time.monotonic())
            out.append(("plan", i))
        for bid, spec in self.extra.items():
            if all(self._extra_dep_done(d) for d in spec["deps"]):
                self.ready_at.setdefault(bid, time.monotonic())
                out.append(("extra", bid))

        def key(item):
            kind, i = item
            pt = i if kind == "plan" else self.extra[i]["plan_task"]
            k = "work" if kind == "plan" else self.extra[i]["kind"]
            waited = time.monotonic() - self.ready_at.get(i, time.monotonic())
            return (-S.priority(self.s, self.tasks[pt], self.unblocks.get(pt, 0), waited,
                                "correction" if k == "correction" else "work"), self.order.get(pt, 0), i)
        return sorted(out, key=key)

    def _extra_dep_done(self, bid):
        row = self.board.get(self.run_id, bid)
        return row is not None and row["state"] in B.DEP_OK

    def _schedule(self):
        """One scheduling pass. Returns how many tasks it started."""
        if self.o.cancelled.is_set():
            return 0
        o, rid, started = self.o, self.run_id, 0
        for kind, i in self._ready():
            if o.cancelled.is_set():
                break
            if kind == "plan":
                r, t = self.results[i], self.tasks[i]
                if not r.get("approved"):
                    limit = o.over_limit(rid, t["role"])
                    if limit:
                        if not self.limit_traced:
                            o.trace(rid, "token_limit", {"task": i, "why": limit})
                            self.limit_traced = True
                        r.update(status="skipped", reason=limit)
                        o._end(rid, i, r)
                        self._board_block(i, limit)
                        continue
                    if t.get("side_effect"):
                        self._ask(i)
                        continue
            row = self.board.get(rid, i)
            if row is None or row["state"] != "pending":
                continue
            running = [j.row for j in self.jobs.values()]
            why = self.gov.allows(row, running)
            if why:
                if len(running) >= self.max_concurrent:
                    break
                continue
            w = self._pick(row)
            if w is None or not self.board.claim(rid, i, w["id"], self._lease()):
                continue
            self._start(kind, i, w, row)
            started += 1
        return started

    def _pick(self, row):
        cands = []
        authors = self.board.authors(self.run_id, row["deps"]) if row["kind"] in B.REVIEW_KINDS else set()
        same_role = [w["id"] for w in self.workers if row["role"] in w["roles"]]
        done = [self.hist[x] for x in same_role if self.hist[x]["completed"] + self.hist[x]["failed"]]
        role_avg = (sum(h["busy_seconds"] for h in done) / sum(h["completed"] + h["failed"] for h in done)) if done else None
        for w in self.workers:
            if row["role"] not in w["roles"] or w["id"] in authors:
                continue
            mine = [j.row["complexity"] for j in self.jobs.values() if j.worker == w["id"]]
            if len(mine) >= w["max_active"]:
                continue
            lv = S.load(self.s, w, mine, (), self.hist[w["id"]], role_avg)
            cands.append((w, lv, len(mine)))
        return S.choose(self.s, row, cands)

    def _deadline(self):
        o = self.o
        backoff = sum(min(30.0, float(self.s["retry_backoff_seconds"] or 0) * 2 ** k) for k in range(o.task_retries))
        return o.task_timeout * (o.task_retries + 1) + min(5, o.task_timeout) + backoff

    def _lease(self):
        return self._deadline() + float(self.s["lease_grace_seconds"] or 0)

    def _hard_limit(self):
        """The most one task may take however steadily it works: every tool step at the full call limit."""
        o = self.o
        steps = o.max_steps() if hasattr(o, "max_steps") else int(getattr(o, "max_tool_steps", 20) or 20)
        return o.task_timeout * (steps + 3) + min(5, o.task_timeout)

    def _due(self, job):
        """When the job times out. The limit counts from its latest progress (a call, streamed text, a tool),
        not from its start: a developer writing files one by one on a slower model makes many calls, and the
        old limit for the whole task (one call's limit x tries, about 6 minutes) stopped it mid-build. A call
        that hangs with no progress still times out after the same limit, and no task runs past the hard limit."""
        key = (self.run_id, job.exec_task.get("id", job.id))
        since, waited = (getattr(self.o, "waiting", {}).get(key) or [None, 0.0])
        if since is not None:          # waiting for a person: their time is not the task's
            return float("inf")
        last = getattr(self.o, "touched", {}).get(key)
        due = job.deadline if last is None else max(job.deadline, last + self._deadline())
        return min(due, job.started + waited + self._hard_limit())

    def _start(self, kind, i, w, row):
        o, rid = self.o, self.run_id
        deadline = time.monotonic() + self._deadline()
        if kind == "plan":
            r, t = self.results[i], self.tasks[i]
            r["status"] = "running"
            r["started_at"] = now()
            r.pop("reason", None)
            r["worker"] = w["id"]
            o._save(rid, i, r)
            o.events.publish(rid, "task_start", task=i, role=t["role"], phase="task", worker=w["id"])
            job = Job(i, "plan", i, t, w["id"], row, deadline)
        else:
            spec = self.extra.pop(i)
            job = Job(i, spec["kind"], spec["plan_task"], spec["exec_task"], w["id"], row, deadline, spec["group"])
            self._begin_extra(job)
        self.ready_at.pop(i, None)
        self.board.emit(rid, "task.started", i, w["id"], role=row["role"], state="in_progress")
        self.jobs[i] = job
        threading.Thread(target=self._thread, args=(job,), daemon=True, name=f"bubs-{rid}-{i}").start()

    def _thread(self, job):
        o, rid = self.o, self.run_id
        try:
            if job.kind == "plan":
                o._work(rid, job.exec_task, self.plan, self.results)
            else:
                try:
                    job.outcome = ("ok", o._run_task(rid, job.exec_task, self.plan, self.results))
                except BubsError as e:
                    job.outcome = ("error", str(e))
                except Exception as e:    # a bug must not leave the job running forever
                    job.outcome = ("error", f"{type(e).__name__}: {e}")
        finally:
            job.ended = True
            try:
                self.board.emit(rid, "task.completed", job.id, job.worker)
            except Exception:
                pass

    # ------------------------------------------------------------ approvals
    def _ask(self, i):
        """Ask for approval of a side-effect task on its own thread; one question at a time."""
        if i in self.approvals:
            return
        o, rid, t = self.o, self.run_id, self.tasks[i]
        self.approvals[i] = {"answer": None}
        self.board.move(rid, i, "blocked", expect=("pending",), reason="waiting for your approval")
        self.board.emit(rid, "task.blocked", i, role=t["role"], state="blocked", reason="waiting for approval")
        o.events.publish(rid, "approval_wanted", task=i, role=t["role"], what=t["task"])

        def ask():
            ok = False
            try:
                with o.approval_lock:
                    if not o.cancelled.is_set():
                        ok = o.approver(t) is True
            except Exception:
                ok = False
            self.approvals[i]["answer"] = ok
            try:
                self.board.emit(rid, "task.unblocked" if ok else "task.blocked", i, role=t["role"])
            except Exception:
                pass
        threading.Thread(target=ask, daemon=True, name=f"bubs-approval-{rid}-{i}").start()

    def _collect(self):
        """Apply what finished since the last look: approvals answered, jobs ended."""
        o, rid = self.o, self.run_id
        for i, a in list(self.approvals.items()):
            if a["answer"] is None or a.get("applied"):
                continue
            a["applied"] = True
            r = self.results[i]
            if o.cancelled.is_set():
                r.update(status="cancelled", reason="cancelled while waiting for approval")
                o._end(rid, i, r)
                self._board_fail(i, r["reason"])
                continue
            if o.tools:
                o.tools.audit("user", "approve-task", f"{rid}:{i}", "allow" if a["answer"] else "deny", self.tasks[i]["task"])
            if not a["answer"]:
                r.update(status="needs-approval", reason="the user did not approve this side effect")
                o._end(rid, i, r)
                self.board.move(rid, i, "blocked", reason=r["reason"])
                continue
            r["approved"] = True
            self.board.move(rid, i, "pending", expect=("blocked",), reason=None)
        if o.cancelled.is_set():
            for i, a in self.approvals.items():
                if a["answer"] is None and not a.get("applied"):
                    a["applied"] = True
                    a["answer"] = False
                    r = self.results[i]
                    r.update(status="cancelled", reason="cancelled while waiting for approval")
                    o._end(rid, i, r)
                    self._board_fail(i, r["reason"])
        for bid, job in list(self.jobs.items()):
            if job.ended and not job.handled:
                job.handled = True
                del self.jobs[bid]
                if not job.abandoned:
                    self._ended(job)

    # ------------------------------------------------------------ deadlines, cancel, leases
    def _expire(self):
        o, rid = self.o, self.run_id
        stop_all = "cancelled" if o.cancelled.is_set() else None
        for bid, job in list(self.jobs.items()):
            if job.ended:
                continue
            stop = stop_all or ("timed out" if time.monotonic() >= self._due(job) else None)
            if not stop:
                continue
            job.abandoned = True
            job.handled = True
            del self.jobs[bid]
            key = job.plan_task if job.kind != "re-review" else job.exec_task["id"]
            if job.kind == "plan":
                i = job.id
                with o.save_lock:
                    with o.abandon_lock:
                        o.abandoned.add((rid, i))
                    r = self.results[i]
                    finished_now = r["status"] != "running"
                    if not finished_now:
                        r.update(status="cancelled" if stop == "cancelled" else "failed", reason=stop, ended_at=now())
                        o._save(rid, i, r)
                        o.events.publish(rid, "task_end", task=i, role=self.tasks[i]["role"], status=r["status"], reason=stop)
                o._unknown(rid, i)
                o.trace(rid, "task_end", {"task": i, "status": self.results[i]["status"], "why": stop})
                if finished_now:          # it finished just now and was saved: keep that
                    job.abandoned = False
                    self._after_plan_task(job)
                    continue
                self._account(job, ok=False)
                self.board.finish(rid, bid, job.worker, "failed", time.monotonic() - job.started, ok=False, reason=stop)
                self.board.emit(rid, "task.failed", bid, role=self.tasks[i]["role"], state="failed", reason=stop)
                if stop == "timed out":
                    self.board.emit(rid, "worker.failed", bid, job.worker, reason="its task ran past the deadline")
            else:
                with o.abandon_lock:
                    o.abandoned.add((rid, key))
                o._unknown(rid, key)
                job.outcome = ("stopped", stop)
                self._extra_ended(job)
        if time.monotonic() - self.last_lease_check >= float(self.s["heartbeat_seconds"]):
            self.last_lease_check = time.monotonic()
            for bid, job in list(self.jobs.items()):     # a task still working keeps its lease
                if not job.ended:
                    try:
                        self.board.renew(rid, bid, job.worker, self.board.clock() + self._lease())
                    except Exception:
                        pass
            for row in self.board.expired(rid):
                if row["task_id"] not in self.jobs:      # held by a worker that is gone (another process)
                    self.board.requeue(rid, row["task_id"], "its lease expired: the worker holding it stopped")

    # ------------------------------------------------------------ results
    def _account(self, job, ok):
        h = self.hist[job.worker]
        h["completed" if ok else "failed"] += 1
        h["busy_seconds"] += time.monotonic() - job.started

    def _ended(self, job):
        if job.kind == "plan":
            i = job.id
            st = self.results[i]["status"]
            self.o.trace(self.run_id, "task_end", {"task": i, "status": st})
            self._after_plan_task(job)
        else:
            self._extra_ended(job)
        self.board.emit(self.run_id, "worker.available", worker_id=job.worker)

    def _after_plan_task(self, job):
        rid, i = self.run_id, job.id
        r = self.results[i]
        ok = r["status"] in ("done", "unfinished")
        if not job.abandoned:
            self._account(job, ok)
        secs = time.monotonic() - job.started
        if not ok:
            if not job.abandoned:
                self.board.finish(rid, i, job.worker, "failed", secs, ok=False, reason=r.get("reason"))
            self.board.emit(rid, "task.failed", i, role=r["role"], state="failed", reason=r.get("reason"))
            return
        if self.tasks[i]["role"] == "critic":
            if not job.abandoned:
                self.board.finish(rid, i, job.worker, "done", secs, submitted_at=self.board.clock())
            self._apply_review(i)
        else:
            if not job.abandoned:
                self.board.finish(rid, i, job.worker, "review", secs, submitted_at=self.board.clock())
            self.board.emit(rid, "task.submitted_for_review", i, role=r["role"], state="review")

    # ------------------------------------------------------------ critic decisions
    def _apply_review(self, cid):
        """A critic finished: verify what it passed and send what it flagged to correction, now."""
        o, rid = self.o, self.run_id
        ct, cr = self.tasks[cid], self.results[cid]
        self.applied.add(cid)
        out = cr.get("output", "")
        m = o.VERDICT_RE.search(out)
        cr["verdict"] = m.group(1) if m else None
        per = {tid: v for v, tid in o.TASK_VERDICT_RE.findall(out) if tid in ct["deps"]}
        flagged = set(o.flagged(ct, out, self.results)) if cr["verdict"] == "FIX" else set()
        targets = []
        for d in ct["deps"]:
            rd = self.results[d]
            if rd["status"] not in ENDED:
                continue
            passed = per.get(d) == "PASS" or (cr["verdict"] == "PASS" and per.get(d) in (None, "PASS"))
            if passed and rd["status"] == "done":
                rd.update(status="verified", verified_by=cid)
                o._save(rid, d, rd)
            if passed:
                self._approve(d, cid, cr["verdict"], 0)
                continue
            self.unapproved.add(d)
            if d in flagged:
                targets.append(d)
            else:
                decision = "needs_clarification" if cr["verdict"] is None else "human_review"
                self.board.record_review(rid, self.current[d], cid, decision, per.get(d) or cr["verdict"], _excerpt(out), 0)
        if targets:
            self._send_to_correction(cid, targets, out, round_no=1)

    def _approve(self, d, critic_bid, verdict, round_no):
        self.unapproved.discard(d)
        rid, bid = self.run_id, self.current[d]
        row = self.board.get(rid, bid)
        if row is None or row["state"] != "review":
            return
        self.board.record_review(rid, bid, critic_bid, "approved", verdict, None, round_no)
        self.board.move(rid, bid, "done", decision="approved", reviewed_at=self.board.clock())
        self.board.emit(rid, "task.approved", bid, role=row["role"], state="done", decision="approved")

    def _send_to_correction(self, cid, targets, feedback, round_no):
        o, rid = self.o, self.run_id
        reasons = _excerpt(feedback)
        go = []
        for d in targets:
            bid = self.current[d]
            if self.tasks[d].get("side_effect"):
                self.results[d]["revision"] = {"critic": cid, "feedback": feedback, "status": "not-revised",
                                               "reason": "has side effects; rerunning it could repeat them"}
                o._save_revision(rid, d, self.results[d]["revision"])
                self.board.record_review(rid, bid, cid, "human_review", "FIX", reasons, round_no - 1)
                continue
            if d in self.in_rework or self.corrected.get(d, 0) >= int(self.s["max_rework"]):
                self.board.record_review(rid, bid, cid, "human_review" if self.corrected.get(d, 0) else "rejected",
                                         "FIX", reasons, round_no - 1)
                continue
            go.append(d)
        if not go:
            return
        if not o.revise or o.cancelled.is_set():
            for d in go:
                self.board.record_review(rid, self.current[d], cid, "rejected", "FIX", reasons, round_no - 1)
            return
        limit = o.over_limit(rid, self.tasks[go[0]]["role"])
        if limit:
            if not self.revision_limit_traced:
                o.trace(rid, "token_limit", {"task": "revision", "why": limit})
                self.revision_limit_traced = True
            for d in go:
                self.board.record_review(rid, self.current[d], cid, "rejected", "FIX", reasons, round_no - 1)
            return
        group = {"critic": cid, "round": round_no, "feedback": feedback, "targets": go, "open": set(), "revised": []}
        self.groups[cid] = group
        for d in go:
            old = self.current[d]
            fid = self._new_id(f"{d}.fix")
            self.corrected[d] = self.corrected.get(d, 0) + 1
            self.in_rework.add(d)
            self.board.record_review(rid, old, cid, "rejected", "FIX", reasons, round_no - 1)
            self.board.move(rid, old, "rework", expect=("review",), superseded_by=fid, decision="rejected")
            self.board.emit(rid, "task.rejected", old, role=self.tasks[d]["role"], state="rework", reason=reasons)
            spec = self._row_spec(self.tasks[d], "correction")
            self.board.add_task(rid, fid, plan_task=d, parent_id=d, deps=[], state="pending",
                                priority=S.priority(self.s, self.tasks[d], self.unblocks.get(d, 0), kind="correction"),
                                reason=f"correction {self.corrected[d]} after review by {cid}: {reasons}"[:B.MAX_DETAIL],
                                **{**spec, "kind": "correction"})
            self.o.db.x("UPDATE board_tasks SET retry_count = ? WHERE run_id = ? AND task_id = ?",
                        (self.corrected[d], rid, fid))
            self.board.emit(rid, "task.rework_created", fid, role=self.tasks[d]["role"], parent=d, state="pending")
            self.board.emit(rid, "task.available", fid, role=self.tasks[d]["role"], state="pending")
            exec_task = dict(self.tasks[d], revision={"critic": cid, "feedback": feedback,
                                                      "original": self.results[d].get("output", "")})
            self.extra[fid] = {"kind": "correction", "plan_task": d, "exec_task": exec_task, "deps": [], "group": cid}
            group["open"].add(fid)

    def _new_id(self, prefix):
        """prefix + the next free number on this run's board (a retry keeps earlier rounds' rows)."""
        n = 1
        while self.board.get(self.run_id, f"{prefix}{n}") is not None:
            n += 1
        return f"{prefix}{n}"

    def _begin_extra(self, job):
        o, rid = self.o, self.run_id
        if job.kind == "correction":
            d = job.plan_task
            r = self.results[d]
            g = self.groups[job.group]
            rev = {"critic": job.group, "feedback": g["feedback"], "original_output": r.get("output", ""), "status": "running"}
            r["revision"] = rev
            job.rev = rev
            o.trace(rid, "revision_start", {"task": d, "critic": job.group})
            o.events.publish(rid, "task_start", task=d, role=self.tasks[d]["role"], phase="revision", critic=job.group,
                             worker=job.worker, board_task=job.id)
            job.before, r["attempts"] = r["attempts"], 0      # _run_task counts this round's tries from 0
        else:
            cid = job.plan_task
            cr = self.results[cid]
            cr["first_verdict"], cr["first_output"] = cr.get("verdict"), cr.get("output", "")
            o.trace(rid, "review_start", {"critic": cid})
            o.events.publish(rid, "task_start", task=cid, role="critic", phase="review", worker=job.worker, board_task=job.id)
            job.before, cr["attempts"] = cr["attempts"], 0

    def _extra_ended(self, job):
        o, rid = self.o, self.run_id
        kind, value = job.outcome or ("error", "ended without a result")
        secs = time.monotonic() - job.started
        ok = kind == "ok"
        self._account(job, ok and not job.abandoned)
        if job.kind == "correction":
            d, rev, r = job.plan_task, job.rev, self.results[job.plan_task]
            g = self.groups[job.group]
            rev["attempts"] = r["attempts"]
            r["attempts"] = job.before + rev["attempts"]
            g["open"].discard(job.id)
            self.in_rework.discard(d)
            if ok:
                rev.update(status="revised", revised_output=value.text)
                r.update(output=value.text, revised=True)
                left = o.unfinished.pop((rid, d), None) if hasattr(o, "unfinished") else None
                if left:
                    r.update(status="unfinished", reason=left)
                elif r["status"] == "unfinished":      # the correction finished the work
                    r["status"] = "done"
                    r.pop("reason", None)
                self.board.finish(rid, job.id, job.worker, "review", secs, submitted_at=self.board.clock())
                self.board.emit(rid, "task.submitted_for_review", job.id, role=r["role"], state="review")
                self.current[d] = job.id
                g["revised"].append((d, job.id))
            else:
                rev.update(status="failed", reason=value)      # the original output stays the task's output
                self.board.finish(rid, job.id, job.worker, "failed", secs, ok=False, reason=value)
                self.board.emit(rid, "task.failed", job.id, role=r["role"], state="failed", reason=value)
                old = self.current[d]
                self.board.move(rid, old, "review", expect=("rework",), decision="human_review",
                                reason=f"its correction {job.id} did not finish: {value}")
            o._save(rid, d, r)
            o._save_revision(rid, d, rev)
            o.trace(rid, "revision_end", {"task": d, "status": rev["status"]})
            o.events.publish(rid, "task_end", task=d, role=self.tasks[d]["role"], phase="revision",
                             status=rev["status"], reason=rev.get("reason"), output=r.get("output"), board_task=job.id)
            if not g["open"]:
                self._second_review(g)
        else:
            self._second_review_ended(job, ok, value, secs)

    def _second_review(self, g):
        cid = g["critic"]
        if not g["revised"] or self.o.cancelled.is_set():
            return
        n = g["round"]
        rv_id = self._new_id(f"{cid}.review")
        ct = self.tasks[cid]
        last = n >= int(self.s["max_rework"])
        exec_task = dict(ct, second_review=True, review_round=n, last_review=last)
        spec = self._row_spec(ct, "re-review")
        deps = [bid for _, bid in g["revised"]]
        self.board.add_task(self.run_id, rv_id, plan_task=cid, parent_id=cid, deps=deps, state="pending",
                            priority=S.priority(self.s, ct, self.unblocks.get(cid, 0), kind="correction"),
                            **{**spec, "kind": "re-review"})
        self.board.emit(self.run_id, "task.available", rv_id, role="critic", state="pending")
        self.extra[rv_id] = {"kind": "re-review", "plan_task": cid, "exec_task": exec_task, "deps": deps, "group": cid}

    def _second_review_ended(self, job, ok, value, secs):
        o, rid = self.o, self.run_id
        cid, g = job.plan_task, self.groups[job.group]
        ct, cr = self.tasks[cid], self.results[cid]
        cr["attempts"] = job.before + cr["attempts"]
        targets = [d for d, _ in g["revised"]]
        if not ok:
            cr["second_review"] = {"status": "failed", "reason": value}
            for d in targets:
                self.results[d]["revision"]["review_verdict"] = None
                self.board.record_review(rid, self.current[d], job.id, "human_review", None,
                                         f"the second review did not finish: {value}", g["round"])
            self.board.finish(rid, job.id, job.worker, "failed", secs, ok=False, reason=value)
            self.board.emit(rid, "task.failed", job.id, role="critic", state="failed", reason=value)
            o.trace(rid, "review_end", {"critic": cid, "status": "failed"})
            o.events.publish(rid, "task_end", task=cid, role="critic", phase="review", status="failed", reason=value,
                             board_task=job.id)
            return
        out = value.text
        m = o.VERDICT_RE.search(out)
        cr.update(output=out, verdict=m.group(1) if m else None, second_review={"status": "done"})
        per = {tid: v for v, tid in o.TASK_VERDICT_RE.findall(out) if tid in ct["deps"]}
        self.board.finish(rid, job.id, job.worker, "done", secs, submitted_at=self.board.clock())
        again = []
        for d in targets:
            rv = self.results[d]["revision"]
            if rv["status"] != "revised":
                continue
            verdict = per.get(d) or cr["verdict"]
            rv["review_verdict"] = verdict
            if verdict == "PASS" and self.results[d]["status"] == "done":
                self.results[d].update(status="verified", verified_by=cid)
            if verdict == "PASS":
                self._approve(d, job.id, verdict, g["round"])
            elif verdict in ("FIX", "FAIL") and self.corrected.get(d, 0) < int(self.s["max_rework"]) and verdict == "FIX":
                again.append(d)
            else:
                decision = "needs_clarification" if verdict is None else "human_review"
                self.board.record_review(rid, self.current[d], job.id, decision, verdict, _excerpt(out), g["round"])
                if verdict is not None:
                    self.board.emit(rid, "task.rejected", self.current[d], role=self.results[d]["role"],
                                    decision=decision, reason="the correction limit is reached: a person decides")
            o._save(rid, d, self.results[d])
            if rv.get("saved_id"):
                o.db.x("UPDATE task_revisions SET review_verdict = ? WHERE id = ?", (verdict, rv["saved_id"]))
        o._save(rid, cid, cr)
        o.trace(rid, "review_end", {"critic": cid, "verdict": cr["verdict"]})
        o.events.publish(rid, "task_end", task=cid, role="critic", phase="review", status="done",
                         verdict=cr["verdict"], output=out, board_task=job.id)
        if again:
            self._send_to_correction(cid, again, out, round_no=g["round"] + 1)

    # ------------------------------------------------------------ board mirror for tasks that never ran
    def _board_block(self, i, reason):
        if not self.board.move(self.run_id, i, "blocked", expect=("backlog", "pending"), reason=reason):
            return
        self.board.emit(self.run_id, "task.blocked", i, role=self.tasks[i]["role"], state="blocked", reason=reason)

    def _board_fail(self, i, reason):
        if self.board.move(self.run_id, i, "failed", expect=("backlog", "pending", "blocked"), reason=reason):
            self.board.emit(self.run_id, "task.failed", i, role=self.tasks[i]["role"], state="failed", reason=reason)

    def finalize(self):
        """After the run: tasks that never started get their board state, and work no critic will look at is
        marked for a person to review (it stays in Review, never Done)."""
        rid = self.run_id
        for i in self.tasks:
            r = self.results[i]
            if i not in self.todo:
                continue
            if r["status"] == "cancelled":
                self._board_fail(i, r.get("reason") or "cancelled")
            elif r["status"] in ("skipped", "needs-approval"):
                self._board_block(i, r.get("reason") or r["status"])
        for i in self.tasks:              # critics reused by a retry, applied at the end by _verify
            if self.results[i]["status"] == "verified":
                bid = self.current.get(i, i)
                row = self.board.get(rid, bid)
                if row and row["state"] == "review":
                    self._approve(i, self.results[i].get("verified_by") or "critic", "PASS", 0)
        critics = {d: c for c, t in self.tasks.items() if t["role"] == "critic" for d in t["deps"]}
        for row in self.board.tasks(rid):
            if row["state"] != "review" or row["decision"]:
                continue
            c = critics.get(row["plan_task"])
            if c is None:
                why = "no critic in this plan checks it"
            elif self.results[c]["status"] not in ENDED:
                why = f"its critic {c} did not finish"
            else:
                why = "the critic gave no decision for it"
            self.board.record_review(rid, row["task_id"], c or "none", "human_review", None, why, 0)
        self.board.close_run(rid)


def mirror_state(r):
    """Board state (and decision) for a task result that is reused without running."""
    st = r.get("status")
    if st == "verified":
        return "done", "approved"
    if st in ("done", "unfinished"):
        return "review", None
    if st in ("failed", "cancelled", "interrupted"):
        return "failed", None
    if st in ("skipped", "needs-approval"):
        return "blocked", None
    return "backlog", None


def _excerpt(text, n=600):
    t = security.redact(" ".join(str(text or "").split()))
    return t[:n] + ("…" if len(t) > n else "")


__all__ = ["Dispatcher", "mirror_state", "json"]
