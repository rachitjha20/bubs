"""Turn results/runs.csv into summary.md: per job and model, each arm's scores, mean, tokens and cost, and the
verdict under the rule in CRITERIA.md. python3 summarize.py results/runs.csv"""
import csv
import statistics
import sys
from collections import defaultdict


SCREEN_KEEP = 7.0   # CRITERIA.md: a job goes on to a team test only if solo's mean is at most this


def verdict(team, solo):
    """CRITERIA.md: the team wins a job on a model if its mean is at least 1.5 points higher (out of 10) and
    no team run scores below the worst solo run; it loses by the same rule reversed; else no clear difference."""
    if not team and len(solo) >= 2:      # a screening run: solo only
        return ("keep for the team test" if statistics.mean(solo) <= SCREEN_KEEP
                else "too easy for a team test")
    if len(team) < 2 or len(solo) < 2:
        return "too few runs"
    mt, ms = statistics.mean(team), statistics.mean(solo)
    if mt - ms >= 1.5 and min(team) >= min(solo):
        return "team better"
    if ms - mt >= 1.5 and min(solo) >= min(team):
        return "solo better"
    return "no clear difference"


def summarize(csv_path, out_path=None):
    rows = list(csv.DictReader(open(csv_path)))
    by = defaultdict(list)
    for r in rows:
        by[(r["job"], r["model"], r["arm"])].append(r)
    jobs = sorted({r["job"] for r in rows})
    models = sorted({r["model"] for r in rows})
    lines = ["# Full-team test: results", "",
             "Scores are out of 10, graded by script. Tokens and cost are means per run; cost is at list prices",
             "from provider-reported tokens, not a bill. \"Best task\" is the team's best single role output,",
             "graded the same way, to show whether the final answer lost something the team had made.", "",
             "| Job | Model | Solo scores | Team scores | Team best task | Solo tokens | Team tokens | Solo $ | Team $ | Verdict |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    tally = defaultdict(int)
    tot = defaultdict(float)
    for m in models:
        for j in jobs:
            s, t = by.get((j, m, "solo"), []), by.get((j, m, "team"), [])
            if not s and not t:
                continue
            sc = lambda rs, k="score": [float(r[k]) for r in rs]
            mean = lambda xs: f"{statistics.mean(xs):.1f}" if xs else "–"
            toks = lambda rs: f"{statistics.mean([int(r['input_tokens'] or 0) + int(r['output_tokens'] or 0) for r in rs]):,.0f}" if rs else "–"
            usd = lambda rs: f"{statistics.mean([float(r['cost_usd'] or 0) for r in rs]):.3f}" if rs else "–"
            v = verdict(sc(t), sc(s))
            tally[(m, v)] += 1
            for arm, rs in (("solo", s), ("team", t)):
                tot[(m, arm)] += sum(float(r["cost_usd"] or 0) for r in rs)
            lines.append(f"| {j} | {m} | {', '.join(f'{x:g}' for x in sc(s))} (mean {mean(sc(s))}) | "
                         f"{', '.join(f'{x:g}' for x in sc(t))} (mean {mean(sc(t))}) | "
                         f"{mean(sc(t, 'best_task_score'))} | {toks(s)} | {toks(t)} | {usd(s)} | {usd(t)} | {v} |")
    lines += ["", "## Per model", ""]
    for m in models:
        parts = [f"{n} {v}" for (mm, v), n in sorted(tally.items()) if mm == m]
        lines.append(f"- **{m}:** {', '.join(parts)}. Spent ${tot[(m, 'solo')]:.2f} solo, ${tot[(m, 'team')]:.2f} team.")
    errors = [r for r in rows if r["stop"] == "error"]
    if errors:
        lines += ["", "## Runs that failed", ""] + [f"- {r['job']} {r['model']} {r['arm']} {r['run']}: {r['note']}" for r in errors]
    text = "\n".join(lines) + "\n"
    if out_path:
        open(out_path, "w").write(text)
    return text


if __name__ == "__main__":
    print(summarize(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
