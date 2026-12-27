"""Offline self-test of the kit: every grader gives 10 to a correct answer and 0 to an empty one, the answer
keys match a fresh rebuild of the files, and the launch plan's best value is still 37."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_team_test as R  # noqa: E402


def block(lang, body):
    return f"Answer.\n\n```{lang}\n{body}\n```\n"


def perfect(job):
    d = os.path.join(HERE, "jobs", job)
    if job == "refund-audit":
        k = json.load(open(os.path.join(d, "key.json")))
        return block("json", json.dumps({"items": [{"invoice": i["invoice"], "line": i["line"], "overcharge": i["overcharge"]}
                                                   for i in k["items"]], "total_refund": k["total_refund"]}))
    if job == "pricing-engine":
        return block("python", open(os.path.join(d, "reference.py")).read())
    if job == "memo-check":
        k = json.load(open(os.path.join(d, "key.json")))
        return block("json", json.dumps({"wrong": [{"paragraph": i["paragraph"]} for i in k["wrong"]]}))
    if job in ("refund-audit-xl",):
        return block("json", json.dumps(
            {"items": json.load(open(os.path.join(d, "key.json")))["items"],
             "total_refund": json.load(open(os.path.join(d, "key.json")))["total_refund"]}))
    if job == "memo-check-xl":
        k = json.load(open(os.path.join(d, "key.json")))
        return block("json", json.dumps({"wrong": [{"paragraph": i["paragraph"]} for i in k["wrong"]]}))
    if job == "bank-reconcile":
        k = json.load(open(os.path.join(d, "key.json")))
        return block("json", json.dumps({"issues": k["issues"], "mismatch_total": k["mismatch_total"]}))
    if job == "pricing-engine-xl":
        return block("python", open(os.path.join(d, "reference.py")).read())
    if job == "launch-schedule-xl":
        return block("json", open(os.path.join(d, "best_plan.json")).read())
    if job == "launch-schedule":
        plan = [("T1", 1, "Asha"), ("T4", 1, "Ravi"), ("T8", 1, "Nisha"), ("T2", 2, "Asha"), ("T5", 2, "Ravi"),
                ("T16", 2, "Meera"), ("T3", 3, "Asha"), ("T9", 3, "Kabir"), ("T15", 3, "Nisha"), ("T14", 3, "Meera"),
                ("T12", 4, "Kabir"), ("T6", 5, "Ravi"), ("T13", 5, "Asha"), ("T7", 6, "Meera"), ("T11", 6, "Kabir"),
                ("T18", 7, "Kabir")]
        return block("json", json.dumps({"schedule": [{"task": t, "week": w, "owner": o} for t, w, o in plan],
                                         "total_cost": 360000}))


class KitTest(unittest.TestCase):
    def test_graders(self):
        for job in R.JOBS + R.JOBS_XL:
            with self.subTest(job=job):
                self.assertEqual(R.grade(job, perfect(job))["score"], 10.0)
                self.assertEqual(R.grade(job, "")["score"], 0.0)
                self.assertEqual(R.grade(job, "no block here")["score"], 0.0)

    def test_keys_match_a_fresh_build(self):
        for job in ("refund-audit", "memo-check", "refund-audit-xl", "memo-check-xl", "bank-reconcile"):
            d = os.path.join(HERE, "jobs", job)
            before = {n: open(os.path.join(d, "files", n)).read() for n in os.listdir(os.path.join(d, "files"))}
            key = open(os.path.join(d, "key.json")).read()
            subprocess.run([sys.executable, "make_files.py"], cwd=d, check=True, capture_output=True)
            after = {n: open(os.path.join(d, "files", n)).read() for n in os.listdir(os.path.join(d, "files"))}
            self.assertEqual(before, after, job)
            self.assertEqual(key, open(os.path.join(d, "key.json")).read(), job)

    def test_best_launch_value(self):
        sys.path.insert(0, os.path.join(HERE, "jobs", "launch-schedule"))
        try:
            import importlib
            g = importlib.import_module("grade")
            self.assertEqual(g.best_value(), g.BEST)
        finally:
            sys.path.pop(0)
            sys.modules.pop("grade", None)

    def test_xl_launch_plan_is_the_proved_best(self):
        sys.path.insert(0, os.path.join(HERE, "jobs", "launch-schedule-xl"))
        try:
            import importlib
            g = importlib.import_module("grade")
            plan = json.load(open(os.path.join(HERE, "jobs", "launch-schedule-xl", "best_plan.json")))
            self.assertEqual(plan["value"], g.BEST)       # optimality: solve_cpsat.py (needs OR-Tools)
        finally:
            sys.path.pop(0)
            sys.modules.pop("grade", None)

    def test_dry_run(self):
        out = tempfile.mkdtemp()
        p = subprocess.run([sys.executable, os.path.join(HERE, "run_team_test.py"), "--dry-run", "--runs", "1",
                            "--out", out], capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        self.assertIn("refund-audit", open(os.path.join(out + "-dry-run", "summary.md")).read())

    def test_a_real_run_needs_a_cap(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "run_team_test.py")], capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"})
        self.assertEqual(p.returncode, 2)
        self.assertIn("--cap-usd", p.stdout)


if __name__ == "__main__":
    unittest.main()
