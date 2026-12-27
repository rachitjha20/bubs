"""The full-team test: does the Bubs team beat one assistant on big, multi-step jobs?

Runs each job in jobs/ with two arms on the same model, grades every answer by script, and writes a
results table. Nothing here reads, prints or saves an API key: the provider adapter reads it from the
environment variable (ANTHROPIC_API_KEY) at call time, as the Bubs app always does.

  solo  one plain request to the model: the job's prompt with its files pasted in, no system prompt.
  team  the Bubs app (Application Mode) from ../../bubs-app: the Captain plans a team, the roles work,
        a critic checks, the Captain writes the final answer. Same prompt, files attached with --file's
        mechanism. A fresh BUBS_HOME per run, so no run remembers another.

Usage (from this folder):
  python3 run_team_test.py --dry-run                      # offline, fake model, no key, no cost
  python3 run_team_test.py --estimate                     # the expected cost of the planned runs
  python3 run_team_test.py --cap-usd 12                   # the real test (needs ANTHROPIC_API_KEY)
  python3 run_team_test.py --models claude-haiku-5-5 --runs 1 --cap-usd 1    # a small pilot

Re-running the same command resumes: finished runs (their answer files) are kept and skipped.
"""
import argparse
import csv
import json
import os
import random
import shutil
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.normpath(os.path.join(HERE, "..", "..", "bubs-app"))
JOBS = ["refund-audit", "pricing-engine", "launch-schedule", "memo-check"]
# The harder set, built after the pilot showed one plain Haiku request scoring 10/10 on every job above.
JOBS_XL = ["bank-reconcile", "refund-audit-xl", "pricing-engine-xl", "launch-schedule-xl", "memo-check-xl"]
SETS = {"pilot": JOBS, "xl": JOBS_XL, "all": JOBS + JOBS_XL}
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-6"]
ARMS = ["solo", "team"]
MAX_TOKENS = 16000          # output cap for every call, both arms
BUDGET_TOKENS = 40000       # the team's per-task context budget (default 12000 is for small requests)
TASK_TIMEOUT = 600
# Most one team run may spend (the app's run_cost_limit); a solo run is bounded by MAX_TOKENS.
RUN_CAP_USD = {"claude-haiku-5-5": 0.15, "claude-sonnet-5-6": 2.50}
# Expected tokens per run, for --estimate: (input, output). Solo input is measured from the files; team
# numbers come from a dry run's prompt sizes plus a guess at output length (see README.md).
GUESS_OUTPUT = {"solo": 8000, "team_per_call": 2500}


def worst_case_usd(model, arm, job):
    """The most one run can cost: a team run stops at the app's own limit; a solo run is one call, bounded
    by its prompt and MAX_TOKENS of output."""
    if arm == "team":
        return RUN_CAP_USD.get(model, 1.0)
    sys.path.insert(0, APP)
    from bubs_core.context import estimate_tokens
    return price(model, int(estimate_tokens(solo_text(job)) * 1.3), MAX_TOKENS)


def job_files(job):
    d = os.path.join(HERE, "jobs", job, "files")
    return [(n, open(os.path.join(d, n), encoding="utf-8").read()) for n in sorted(os.listdir(d))]


def job_prompt(job):
    return open(os.path.join(HERE, "jobs", job, "prompt.md"), encoding="utf-8").read().strip()


def solo_text(job):
    parts = [job_prompt(job), "", "Attached files:"]
    for name, text in job_files(job):
        parts += ["", f"=== {name} ===", text.rstrip()]
    return "\n".join(parts)


JOB_MODULES = ("grade", "cases", "reference", "make_files")   # the names a job folder's grader imports


def grade(job, text):
    for m in JOB_MODULES:              # another job's module of the same name must not be reused
        sys.modules.pop(m, None)
    sys.path.insert(0, os.path.join(HERE, "jobs", job))
    try:
        import importlib
        return importlib.import_module("grade").grade(text or "")
    finally:
        sys.path.pop(0)
        for m in JOB_MODULES:
            sys.modules.pop(m, None)


def price(model, inp, out, cache_read=0, cache_write=0):
    sys.path.insert(0, APP)
    from bubs_core import prices
    p, _ = prices.lookup(model)
    if not p:
        return 0.0
    return (inp * p["input"] + out * p["output"] + cache_read * p.get("cache_read", 0)
            + cache_write * p.get("cache_write", 0)) / 1e6


# ------------------------------------------------------------------ the two arms
def run_solo(job, model, provider):
    from bubs_core.providers.base import Request
    t0 = time.time()
    res = provider.generate(Request([{"role": "user", "content": solo_text(job)}], model=model,
                                    max_tokens=MAX_TOKENS, timeout=TASK_TIMEOUT))
    u = res.usage
    inp, out = u.input_tokens or 0, u.output_tokens or 0
    cr, cw = u.cache_read_tokens or 0, u.cache_write_tokens or 0
    return {"answer": res.text, "best_task_answer": res.text, "calls": 1, "input_tokens": inp + cr + cw,
            "output_tokens": out, "usage_kind": u.kind, "cost_usd": price(model, inp, out, cr, cw),
            "seconds": round(time.time() - t0, 1), "roles": "", "stop": res.stop_reason, "note": ""}


def run_team(job, model, provider, home):
    os.environ["BUBS_HOME"] = home
    from bubs_core import config
    from bubs_core.app import Bubs
    cfg = dict(config.DEFAULTS)
    cfg.update({"mode": "app", "provider": provider.name, "model": model, "max_tokens": MAX_TOKENS,
                "budget_tokens": BUDGET_TOKENS, "task_timeout": TASK_TIMEOUT, "update_check": False,
                "run_cost_limit": RUN_CAP_USD.get(model, 0) if provider.name != "mock" else 0,
                "workspace": os.path.join(home, "workspace")})
    b = Bubs(cfg=cfg, db_path=os.path.join(home, "bubs.db"), approver=lambda t: False, provider=provider)
    try:
        t0 = time.time()
        docs = [{"name": n, "text": t} for n, t in job_files(job)]
        r = b.run(job_prompt(job), size="auto", docs=docs)
        secs = round(time.time() - t0, 1)
        final = (r.get("final") or {}).get("output") or ""
        tasks = r.get("tasks") or {}
        # The best single task's own output: the last worker (not the critic) whose output the grader can read,
        # so a final answer that dropped the deliverable can be told apart from a team that never made it.
        best, best_score = "", -1
        for i, t in tasks.items():
            if t.get("role") == "critic" or not t.get("output"):
                continue
            s = grade(job, t["output"])["score"]
            if s >= best_score:
                best, best_score = t["output"], s
        try:      # the whole run (plan, every role's output, the critic's notes), kept for diagnosis
            from bubs_core import report
            trace = report.run_markdown(b.db, r["id"], details=True)
        except Exception as e:
            trace = f"(could not export the run: {e})"
        summ = b.ledger.summary(r["id"])
        tot = summ["totals"]
        inp = sum((tot[k]["input_tokens"] or 0) for k in ("actual", "estimated"))
        out = sum((tot[k]["output_tokens"] or 0) for k in ("actual", "estimated"))
        cache = sum(g.get("cache_read_tokens") or 0 for g in summ["groups"]) + \
            sum(g.get("cache_write_tokens") or 0 for g in summ["groups"])
        kind = "actual" if tot["actual"]["calls"] and not tot["estimated"]["calls"] else \
            ("estimated" if not tot["actual"]["calls"] else "mixed")
        calls = sum(tot[k]["calls"] for k in tot)
        cost = b.orch.spent_usd(r["id"])
        roles = ",".join(t.get("role", "") for t in tasks.values())
        note = "; ".join(x for x in [r.get("plan_note") or "", (r.get("final") or {}).get("reason") or "",
                                     "" if r.get("status") == "ok" else f"run status {r.get('status')}"] if x)
        if not final:
            final = best
            note = (note + "; " if note else "") + "no final answer: graded the best task output"
        return {"answer": final, "best_task_answer": best, "trace": trace, "calls": calls, "input_tokens": inp + cache,
                "output_tokens": out, "usage_kind": kind, "cost_usd": cost, "seconds": secs, "roles": roles,
                "stop": r.get("status", ""), "note": note}
    finally:
        b.close()


# ------------------------------------------------------------------ the fake model for --dry-run
def fake_provider():
    """A stand-in model: plans a 3-role team plus critic and answers with ~1,500 tokens of filler. It shows the
    pipeline works and how big the team's prompts are. Every score will be 0: the filler answers nothing."""
    from bubs_core.providers.mock import Mock
    roles = {"refund-audit": ["finance", "data-analyst", "legal"],
             "pricing-engine": ["developer", "qa-tester", "architect"],
             "launch-schedule": ["product-manager", "operations-manager", "finance"],
             "memo-check": ["finance", "data-analyst", "researcher"]}
    state = {"job": None}

    def respond(req):
        last = req.messages[-1]["content"] if req.messages else ""
        if "You are planning only" in (req.system or ""):
            rs = roles.get(state["job"], ["researcher", "finance", "developer"])
            tasks = [{"id": f"t{i + 1}", "role": r, "task": f"do the {r} part", "deps": [], "check": "complete"}
                     for i, r in enumerate(rs)]
            tasks.append({"id": "t9", "role": "critic", "task": "check all", "deps": [t["id"] for t in tasks],
                          "check": "every rule"})
            return json.dumps({"goal": "the job", "tasks": tasks})
        if "ROLE: critic" in last:
            return "PASS t1: ok\nPASS t2: ok\nPASS t3: ok\nVERDICT: PASS"
        return "Working notes. " * 700
    p = Mock(responder=respond)
    p.capabilities = dict(p.capabilities, plans=True)
    return p, state


# ------------------------------------------------------------------ main
def planned(args):
    rng = random.Random(20261227)
    runs = [(j, m, a, n) for j in args.jobs for m in args.models for a in args.arms for n in range(1, args.runs + 1)]
    rng.shuffle(runs)     # interleave, so a slow or bad hour of the API doesn't land on one arm
    return runs


def estimate(args):
    """Expected cost from measured prompt sizes (solo: exact; team: a dry run's prompt sizes)."""
    sys.path.insert(0, APP)
    from bubs_core.context import estimate_tokens
    dry = args.dry_stats or {}
    rows, total = [], 0.0
    for j in args.jobs:
        for m in args.models:
            s_in = estimate_tokens(solo_text(j))
            s = price(m, s_in, GUESS_OUTPUT["solo"])
            t = dry.get(j, {})
            # The fake model's answers are ~2,100 tokens of filler; real ones run longer and a critic's FIX
            # adds a revision and a second review, so add 40% to the input and 2 calls.
            t_in = int(t.get("input_tokens", 30000) * 1.4)
            t_calls = t.get("calls", 6) + 2
            team = price(m, t_in, GUESS_OUTPUT["team_per_call"] * t_calls)
            rows.append((j, m, s_in, s, t_in, t_calls, team))
            total += args.runs * (s * ("solo" in args.arms) + team * ("team" in args.arms))
    return rows, total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--set", choices=sorted(SETS), default="pilot",
                    help="which jobs: pilot (the first four), xl (the harder five) or all")
    ap.add_argument("--jobs", default="", help="a comma-separated list of jobs instead of --set")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--cap-usd", type=float, default=0, help="stop starting runs once this much is spent")
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--dry-run", action="store_true", help="fake model, no key, no cost")
    ap.add_argument("--estimate", action="store_true", help="print the expected cost and stop")
    args = ap.parse_args()
    args.jobs = args.jobs or ",".join(SETS[args.set])
    args.models, args.jobs, args.arms = (x.split(",") for x in (args.models, args.jobs, args.arms))
    args.dry_stats = None
    sys.path.insert(0, APP)

    if args.estimate:
        stats_file = os.path.join(HERE, "kit", "dry-run-sizes.json")
        if os.path.exists(stats_file):
            args.dry_stats = json.load(open(stats_file))
        rows, total = estimate(args)
        print(f"{'job':16} {'model':18} {'solo in':>8} {'solo $':>7} {'team in':>8} {'calls':>5} {'team $':>7}")
        for j, m, si, s, ti, tc, t in rows:
            print(f"{j:16} {m:18} {si:8,} {s:7.3f} {ti:8,} {tc:5} {t:7.3f}")
        print(f"\nExpected total for {args.runs} run(s) of each: ${total:.2f} at list prices "
              f"(output lengths are guesses: {GUESS_OUTPUT}).")
        return 0

    if args.dry_run:
        args.out = args.out + "-dry-run"
        args.models = ["mock-1"]
    elif not args.cap_usd:
        print("Give --cap-usd for a real run (the most this test may spend). Nothing was run.")
        return 2
    elif not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY isn't set in this terminal. Set it here (never in a file), then run again.")
        return 2
    os.makedirs(os.path.join(args.out, "answers"), exist_ok=True)
    csv_path = os.path.join(args.out, "runs.csv")
    fields = ["job", "model", "arm", "run", "score", "best_task_score", "calls", "input_tokens", "output_tokens",
              "usage_kind", "cost_usd", "seconds", "roles", "stop", "note", "grade_detail"]
    done = set()
    spent = 0.0
    if os.path.exists(csv_path):
        for r in csv.DictReader(open(csv_path)):
            done.add((r["job"], r["model"], r["arm"], int(r["run"])))
            spent += float(r["cost_usd"] or 0)
    new_file = not os.path.exists(csv_path)
    f = open(csv_path, "a", newline="")
    w = csv.DictWriter(f, fieldnames=fields)
    if new_file:
        w.writeheader()
    from bubs_core.providers import make
    from bubs_core import security
    fake, fake_state = fake_provider() if args.dry_run else (None, None)
    sizes = {}
    for job, model, arm, n in planned(args):
        if (job, model, arm, n) in done:
            continue
        if args.cap_usd and spent + worst_case_usd(model, arm, job) > args.cap_usd:
            print(f"Stopping: ${spent:.2f} spent, and the next run could pass the ${args.cap_usd:.2f} cap.")
            break
        tag = f"{job}__{model}__{arm}__{n}"
        print(f"{tag} ...", flush=True)
        provider = fake if args.dry_run else make("anthropic", model=model)
        if fake_state is not None:
            fake_state["job"] = job
        home = tempfile.mkdtemp(prefix="bubs-teamtest-")
        try:
            r = run_solo(job, model, provider) if arm == "solo" else run_team(job, model, provider, home)
        except Exception as e:      # one failed run is a result, not the end of the test
            r = {"answer": "", "best_task_answer": "", "calls": 0, "input_tokens": 0, "output_tokens": 0,
                 "usage_kind": "", "cost_usd": 0.0, "seconds": 0, "roles": "", "stop": "error",
                 "note": security.redact(f"{type(e).__name__}: {e}")[:300]}
            traceback.print_exc(limit=1)
        finally:
            shutil.rmtree(home, ignore_errors=True)
        g = grade(job, r["answer"])
        bg = grade(job, r["best_task_answer"])["score"] if arm == "team" else g["score"]
        with open(os.path.join(args.out, "answers", tag + ".md"), "w", encoding="utf-8") as af:
            af.write(r["answer"] or "")
        if r.get("trace"):
            with open(os.path.join(args.out, "answers", tag + ".run.md"), "w", encoding="utf-8") as af:
                af.write(r["trace"])
        if arm == "team" and r["best_task_answer"] and r["best_task_answer"] != r["answer"]:
            with open(os.path.join(args.out, "answers", tag + ".best-task.md"), "w", encoding="utf-8") as af:
                af.write(r["best_task_answer"])
        spent += r["cost_usd"] or 0
        row = {k: r.get(k) for k in fields if k in r}
        row.update({"job": job, "model": model, "arm": arm, "run": n, "score": g["score"], "best_task_score": bg,
                    "cost_usd": round(r["cost_usd"] or 0, 5),
                    "grade_detail": json.dumps({k: v for k, v in g.items() if k not in ("score", "max")})})
        w.writerow(row)
        f.flush()
        if arm == "team":
            sizes[job] = {"input_tokens": r["input_tokens"], "calls": r["calls"]}
        print(f"   score {g['score']}/10, ${r['cost_usd'] or 0:.4f}, {r['seconds']}s, total spent ${spent:.2f}",
              flush=True)
    f.close()
    if args.dry_run and sizes and args.out == os.path.join(HERE, "results") + "-dry-run":   # not from test_kit
        json.dump(sizes, open(os.path.join(HERE, "kit", "dry-run-sizes.json"), "w"), indent=1)
    from summarize import summarize
    print("\n" + summarize(csv_path, os.path.join(args.out, "summary.md")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
