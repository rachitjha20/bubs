"""Run lifecycle: plan -> validate -> schedule waves -> brief -> call -> tools -> verify -> record.

Task states: queued, running, done, verified, failed, skipped, needs-approval, cancelled.
'done' means the role finished; 'verified' only when a separate critic task returned VERDICT: PASS.
"""
import concurrent.futures
import hashlib
import json
import re
import threading
import time
import uuid

from . import BubsError, context, planning, security
from .memory import now
from .providers.base import ProviderError, Request

VERDICT = re.compile(r"^\W*VERDICT:\s*(PASS|FIX|FAIL)\b", re.M)
FINISHED = ("done", "verified")
BLOCKING = ("failed", "skipped", "needs-approval", "cancelled")


class Orchestrator:
    def __init__(self, catalog, provider, db, store=None, ledger=None, tools=None, approver=None,
                 budget_tokens=12000, max_tokens=2048, task_timeout=180, task_retries=1, parallel=4,
                 max_tool_steps=6, scope="global", web_search=False):
        self.catalog, self.provider, self.db = catalog, provider, db
        self.store, self.ledger, self.tools = store, ledger, tools
        self.approver = approver or (lambda task: False)
        self.budget, self.max_tokens = budget_tokens, max_tokens
        self.task_timeout, self.task_retries, self.parallel = task_timeout, task_retries, parallel
        self.max_tool_steps, self.scope = max_tool_steps, scope
        self.web_search = web_search   # off unless the user turns it on: provider-side search costs money
        self.cache = context.ContextCache()
        self.cancelled = threading.Event()
        self.abandoned = set()        # (run_id, task_id) the run stopped waiting for: they may start nothing new
        self.abandon_lock = threading.Lock()
        # One run at a time per orchestrator: they share the cancel event, cache and provider.
        self.run_lock = threading.Lock()
        self.state_lock = threading.Lock()    # guards active_run / pending_cancel / the cancel event
        self.active_run = None
        self.pending_cancel = None            # a cancel for a run that has been reserved but not started yet
        self.last_context = {}
        self._windows = {}                    # (provider, model, budget, max_tokens) -> plan_window result
        if store is not None:   # any memory change invalidates cached memory context, from any caller
            store.listeners.append(lambda action, mid: self.cache.bump("memory"))

    # ------------------------------------------------------------ tracing
    def trace(self, run_id, event, detail=None):
        self.db.x("INSERT INTO trace(run_id, at, event, detail) VALUES (?,?,?,?)",
                  (run_id, now(), event, json.dumps(security.redact(detail), ensure_ascii=False)[:4000] if detail else None))

    def cancel(self, run_id=None):
        """Ask a run to stop. With run_id, only that run: a cancel for any other run is ignored, and a cancel
        that arrives before that run starts is kept and applied when it does. Returns True if accepted.

        Cooperative: nothing new starts after the cancel is seen, but a provider request or tool call that
        is already under way is not interrupted and may still finish."""
        with self.state_lock:
            if run_id is None or run_id == self.active_run:
                if self.active_run is None and run_id is None:
                    return False
                self.cancelled.set()
                return True
            self.pending_cancel = run_id
            return True

    # ------------------------------------------------------------ context window
    def window(self):
        """The provider's view of how budget + output fit its context (see Provider.plan_window). Asked once
        per provider, model and setting; a provider without the hook keeps the configured numbers."""
        p = self.provider
        key = (id(p), getattr(p, "model", None), self.budget, self.max_tokens)
        if key not in self._windows:
            fn = getattr(p, "plan_window", None)
            w = fn(self.budget, self.max_tokens) if fn else None
            self._windows[key] = w or {"budget": self.budget, "max_tokens": self.max_tokens, "window": 0,
                                       "limit": None, "source": "not checked for this provider", "notes": []}
        return self._windows[key]

    # ------------------------------------------------------------ planning
    def plan(self, goal, team=None, size="auto"):
        roles = self.catalog.roles()
        if size not in planning.SIZES and size != "auto":
            raise BubsError(f"size must be auto, {', '.join(planning.SIZES)}")
        size = planning.triage(goal) if size == "auto" else size
        if team:
            return planning.team_plan(goal, self.catalog.team(team)["roles"], roles, size)
        system = self.catalog.security_policy() + "\n\n" + self.catalog.captain()
        cap = planning.SIZES[size] or len(roles)
        rules = planning.PLAN_RULES.replace("{roles}", ", ".join(sorted(roles))).replace("{max_roles}", str(cap))
        w = self.window()
        req = Request([{"role": "user", "content": security.untrusted("REQUEST", goal)}], system=rules,
                      cache_prefix=system, max_tokens=w["max_tokens"], timeout=self.task_timeout,
                      context_window=w["window"])
        res = self.provider.generate(req)
        if self.ledger:
            self.ledger.record(res, task_id="plan")
        plan = planning.extract_json(res.text)
        planning.validate(plan, roles)
        plan.setdefault("goal", goal)
        plan["size"] = size
        workers = [t for t in plan["tasks"] if t["role"] != "critic"]
        if len(workers) > cap:
            plan["warning"] = f"the Captain used {len(workers)} roles where {size} allows {cap}"
        return plan

    # ------------------------------------------------------------ context for one task
    def sections(self, task, plan, results):
        rid = task["role"]
        policy = self.cache.get_or_build("policy", ["policy"], self.catalog.security_policy)
        role_text = self.cache.get_or_build(f"role:{rid}", [f"role:{rid}"], lambda: self.catalog.role(rid)["text"])
        secs = [
            context.Section("Security policy", policy, "security", stable=True, required=True, compressible=False),
            context.Section(f"Role: {rid}", role_text, "role", stable=True, required=True),
            context.Section("Task", f"ROLE: {task['role']}  TASK: {task['id']}  MODE: independent\n"
                            f"GOAL: {plan.get('goal', '')}\nDO: {task['task']}\nCHECK: {task.get('check', '')}\n"
                            "RETURN: as your role card says; be brief.", "task", required=True, compressible=False),
        ]
        if self.store is not None and self.store.enabled():
            query = task["task"] + " " + plan.get("goal", "")
            key = f"memory:{self.scope}:{hashlib.sha256(query.encode()).hexdigest()[:16]}"
            mems = self.cache.get_or_build(key, ["memory"],
                                           lambda: self.store.search(query, scope=self.scope, limit=6))
            if mems:
                body = "\n".join(f"- [{m['category']}#{m['id']}] {m['content']}" for m in mems)
                secs.append(context.Section("Memory", security.untrusted("MEMORY", body), "memory",
                                            meta={"ids": [m["id"] for m in mems]}))
        for d in task["deps"]:
            out = results[d].get("output", "")
            if out:
                secs.append(context.Section(f"Output of {d} ({results[d]['role']})",
                                            security.untrusted(f"OUTPUT {d}", out), "dependencies"))
        return secs

    def reload_catalog(self):
        """Call after editing role cards or the policy: cached copies are dropped."""
        self.catalog._roles = None
        self.cache.bump("policy")
        for rid in list(self.catalog.roles()):
            self.cache.bump(f"role:{rid}")

    def request_for(self, task, plan, results, run_id=None):
        tools = self.tools.specs() if self.tools else []
        # The budget is an ESTIMATE of input content. Tool definitions are sent too, so they come off it first.
        tool_tokens = context.estimate_tokens(json.dumps(tools)) if tools else 0
        w = self.window()      # a model with a smaller context window lowers the budget, never raises it
        secs = self.sections(task, plan, results)
        kept, report = context.fit(secs, max(0, w["budget"] - tool_tokens))
        report["tool_schema_tokens_est"] = tool_tokens
        report["budget_total"] = w["budget"]
        report["budget_configured"] = self.budget
        report["context_window"] = {k: w[k] for k in ("window", "limit", "source", "max_tokens", "notes")}
        if run_id and w["budget"] < self.budget:
            self.trace(run_id, "context_window", {"task": task["id"], "budget": w["budget"], "configured": self.budget,
                                                  "limit": w["limit"], "max_tokens": w["max_tokens"]})
        prefix, suffix, prefix_hash = context.split_for_cache(kept)
        self.last_context[task["id"]] = {"sections": [{"name": s.name, "kind": s.kind, "stable": s.stable,
                                                       "tokens_est": s.tokens} for s in kept],
                                         "report": report, "prefix_hash": prefix_hash,
                                         "cache": {"hits": self.cache.hits, "misses": self.cache.misses}}
        if not report["fits"] and run_id:
            self.trace(run_id, "over_budget", {"task": task["id"], "after_est": report["after"],
                                               "budget": self.budget, "tools_est": tool_tokens})
        return Request([{"role": "user", "content": suffix}], cache_prefix=prefix, max_tokens=w["max_tokens"],
                       tools=tools, timeout=self.task_timeout, context_window=w["window"],
                       web_search=self.web_search_on())

    def web_search_on(self):
        """Provider-side web search only when the user turned it on AND this provider offers it."""
        return bool(self.web_search and (getattr(self.provider, "capabilities", {}) or {}).get("web_search"))

    # ------------------------------------------------------------ one task
    def stop_reason(self, run_id, task_id):
        """Why this task must not start anything new: 'cancelled', 'timed out', or None."""
        if self.cancelled.is_set():
            return "cancelled"
        with self.abandon_lock:
            if (run_id, task_id) in self.abandoned:
                return "timed out"
        return None

    def _guard(self, run_id, task, where):
        why = self.stop_reason(run_id, task["id"])
        if why:
            self.trace(run_id, "stopped", {"task": task["id"], "why": why, "at": where})
            raise BubsError(why)

    def _call(self, run_id, task, req):
        """Model call plus a bounded tool loop. Returns the final Result.

        A cancel or timeout can arrive while the provider call is in flight (a Python thread can't be killed),
        so the guard runs again after every response, before every tool call and after every approval wait:
        a late response can be recorded, but it can never start an action."""
        steps = 0
        should_stop = lambda: self.stop_reason(run_id, task["id"]) is not None  # noqa: E731
        while True:
            self._guard(run_id, task, "before provider call")
            res = self.provider.generate(req)
            if self.ledger:
                self.ledger.record(res, run_id, task["id"])   # the tokens were spent either way
            self._guard(run_id, task, "after provider response")
            found = (res.provider_data or {}).get("grounding")
            if found and run_id:   # what was searched and which pages the answer rests on (no page content)
                self.trace(run_id, "web_search", {"task": task["id"], "queries": found["queries"],
                                                  "sources": found["sources"]})
            if not res.tool_calls or not self.tools:
                return res
            steps += 1
            if steps > self.max_tool_steps:
                raise BubsError(f"stopped after {self.max_tool_steps} tool steps")
            turn = {"role": "assistant", "content": res.text, "tool_calls": res.tool_calls}
            if res.provider_data:     # opaque replay data (signatures, reasoning): in memory only, never traced
                turn["provider_data"] = res.provider_data
            req.messages.append(turn)
            for c in res.tool_calls:
                self._guard(run_id, task, f"before tool {c['name']}")
                self.trace(run_id, "tool_call", {"task": task["id"], "tool": c["name"], "args": c["arguments"]})
                out = self.tools.call(c["name"], c["arguments"], actor=f"{task['role']}:{task['id']}",
                                      should_stop=should_stop)
                req.messages.append({"role": "tool", "tool_call_id": c["id"], "name": c["name"],
                                     "content": security.untrusted(f"TOOL {c['name']}", json.dumps(out, ensure_ascii=False)[:8000])})

    def _run_task(self, run_id, task, plan, results):
        r = results[task["id"]]
        last = None
        for attempt in range(self.task_retries + 1):
            r["attempts"] = attempt + 1
            try:
                req = self.request_for(task, plan, results, run_id)
                return self._call(run_id, task, req)
            except ProviderError as e:
                last = e
                self.trace(run_id, "task_error", {"task": task["id"], "kind": e.kind, "error": str(e)})
                if e.kind in ("auth", "config", "refusal", "bad_request"):
                    break
            except BubsError as e:
                last = e
                break
        raise last

    # ------------------------------------------------------------ whole run
    def run(self, plan, run_id=None):
        """Run a plan. Refuses (BubsError) while another run is going on this orchestrator."""
        if not self.run_lock.acquire(blocking=False):
            raise BubsError("a run is already going; cancel it or wait")
        try:
            roles = self.catalog.roles()
            planning.validate(plan, roles)
            run_id = run_id or uuid.uuid4().hex[:12]
            with self.state_lock:
                self.active_run = run_id
                self.cancelled.clear()
                if self.pending_cancel == run_id:
                    self.cancelled.set()
                self.pending_cancel = None
            return self._run(plan, run_id, roles)
        finally:
            with self.state_lock:
                self.active_run = None
            self.run_lock.release()

    def _run(self, plan, run_id, roles):
        tasks = {t["id"]: t for t in plan["tasks"]}
        results = {i: {"role": t["role"], "status": "queued", "attempts": 0} for i, t in tasks.items()}
        self.db.x("INSERT INTO runs(id, goal, provider, model, status, started_at, plan_json) VALUES (?,?,?,?,?,?,?)",
                  (run_id, security.redact(plan.get("goal", "")), self.provider.name, getattr(self.provider, "model", ""), "running",
                   now(), json.dumps(security.redact(plan), ensure_ascii=False)))
        self.trace(run_id, "run_start", {"tasks": len(tasks)})
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=max(1, self.parallel))
        try:
            for wave in planning.waves(plan):
                if self.cancelled.is_set():
                    break
                batch = []
                for i in wave:
                    t = tasks[i]
                    if any(results[d]["status"] in BLOCKING for d in t["deps"]):
                        results[i].update(status="skipped", reason="a dependency did not finish")
                        continue
                    if self.cancelled.is_set():
                        results[i].update(status="cancelled")
                        continue
                    if t.get("side_effect"):
                        ok = self.approver(t) is True
                        if self.cancelled.is_set():       # cancelled while waiting for the yes
                            results[i].update(status="cancelled", reason="cancelled while waiting for approval")
                            continue
                        if self.tools:
                            self.tools.audit("user", "approve-task", f"{run_id}:{i}", "allow" if ok else "deny", t["task"])
                        if not ok:
                            results[i].update(status="needs-approval", reason="the user did not approve this side effect")
                            continue
                        results[i]["approved"] = True
                    results[i]["status"] = "running"
                    results[i]["started_at"] = now()
                    batch.append(i)
                futures = {pool.submit(self._run_task, run_id, tasks[i], plan, results): i for i in batch}
                deadline = time.monotonic() + self.task_timeout * (self.task_retries + 1) + min(5, self.task_timeout)
                pending = set(futures)
                while pending:
                    done, pending = concurrent.futures.wait(pending, timeout=0.2)
                    for f in done:
                        i = futures[f]
                        try:
                            res = f.result()
                            results[i].update(status="done", output=res.text, usage=res.usage.as_dict())
                        except BubsError as e:
                            status = "cancelled" if str(e) == "cancelled" else "failed"
                            results[i].update(status=status, reason=str(e))
                        results[i]["ended_at"] = now()
                        self.trace(run_id, "task_end", {"task": i, "status": results[i]["status"]})
                    stop = "cancelled" if self.cancelled.is_set() else (
                        "timed out" if time.monotonic() >= deadline else None)
                    if stop and pending:
                        # Stop waiting. The threads may still be inside a provider call; marking them abandoned
                        # means anything they return can't start a tool or an approval.
                        for f in pending:
                            i = futures[f]
                            with self.abandon_lock:
                                self.abandoned.add((run_id, i))
                            results[i].update(status="cancelled" if stop == "cancelled" else "failed", reason=stop,
                                              ended_at=now())
                            if self.ledger:
                                self.ledger.record_unknown(self.provider.name, getattr(self.provider, "model", ""), run_id, i)
                            self.trace(run_id, "task_end", {"task": i, "status": results[i]["status"], "why": stop})
                        pending = set()
        finally:
            pool.shutdown(wait=False, cancel_futures=True)  # a hung provider call can't hold the run open
        for i in tasks:
            if results[i]["status"] == "queued":
                results[i].update(status="cancelled" if self.cancelled.is_set() else "skipped")
        self._verify(tasks, results)
        status = "cancelled" if self.cancelled.is_set() else (
            "ok" if all(r["status"] in FINISHED for r in results.values()) else "partial")
        for i, r in results.items():
            self.db.x("INSERT INTO run_tasks(run_id, task_id, role, status, attempts, output, reason, verified_by,"
                      " started_at, ended_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (run_id, i, r["role"], r["status"], r["attempts"], security.redact(r.get("output")),
                       r.get("reason"), r.get("verified_by"), r.get("started_at"), r.get("ended_at")))
        self.db.x("UPDATE runs SET status = ?, ended_at = ? WHERE id = ?", (status, now(), run_id))
        self.trace(run_id, "run_end", {"status": status})
        out = {"id": run_id, "goal": security.redact(plan.get("goal", "")), "status": status, "tasks": results,
               "size": plan.get("size"), "trimmed": plan.get("trimmed", [])}
        if self.store is not None:
            self.store.summarize_run(out, self.scope)
        return out

    @staticmethod
    def _verify(tasks, results):
        """A critic's PASS verifies the tasks it depended on: someone other than the author checked them."""
        for i, t in tasks.items():
            r = results[i]
            if t["role"] != "critic" or r["status"] != "done":
                continue
            m = VERDICT.search(r.get("output", ""))
            r["verdict"] = m.group(1) if m else None
            if r["verdict"] == "PASS":
                for d in t["deps"]:
                    if results[d]["status"] == "done":
                        results[d].update(status="verified", verified_by=i)


def card(run, ledger=None):
    """The Bubs Card for a run: statuses as they happened, usage only as the ledger labels it."""
    icon = {"verified": "✓ verified", "done": "✓ done (not independently checked)", "failed": "✗ failed",
            "skipped": "⊘ skipped", "needs-approval": "⏸ needs approval", "cancelled": "■ cancelled"}
    lines = [f"Bubs run {run['id']}: {run['goal']}", f"Status: {run['status']}"]
    if run.get("size"):
        lines.append(f"Team size: {run['size']}" + (f" (left out of the preset: {', '.join(run['trimmed'])};"
                                                     " use size full to include them)" if run.get("trimmed") else ""))
    for i, r in run["tasks"].items():
        extra = f" ({r['reason']})" if r.get("reason") else ""
        lines.append(f"  {i} {r['role']}: {icon.get(r['status'], r['status'])}{extra}")
    if ledger is not None:
        s = ledger.summary(run["id"])["totals"]
        if s["actual"]["calls"]:
            lines.append(f"Tokens (actual, from the provider): {s['actual']['input_tokens']} in, {s['actual']['output_tokens']} out")
        if s["estimated"]["calls"]:
            lines.append(f"Tokens (estimated by Bubs, the provider gave none): ~{s['estimated']['input_tokens']} in, "
                         f"~{s['estimated']['output_tokens']} out")
        if s["unknown"]["calls"]:
            lines.append(f"Calls with unknown usage: {s['unknown']['calls']}")
    return "\n".join(lines)
