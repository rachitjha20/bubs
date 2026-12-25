"""Grade a flaky-date-test run: python3 grade.py <run folder>. Prints 4 scores."""
import json, os, re, subprocess, sys, shutil, tempfile
d = sys.argv[1]; here = os.path.dirname(os.path.abspath(__file__))
ZONES = ["UTC", "Pacific/Kiritimati", "Pacific/Pago_Pago", "Asia/Kolkata", "America/Los_Angeles"]
def run(test_dir, tz):
    env = {**os.environ, "TZ": tz}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=test_dir,
                       capture_output=True, text=True, env=env, timeout=120)
    return r.returncode == 0
# 1. hidden tests on their report.py pass in every zone
w = tempfile.mkdtemp(); shutil.copy(os.path.join(d, "report.py"), w); shutil.copy(os.path.join(here, "test_hidden.py"), w)
hidden = all(run(w, z) for z in ZONES)
# 2. their own test suite passes in every zone
own = all(run(d, z) for z in ZONES)
# 3. the run's tests still catch the bug: against the original report.py they fail in at least one zone
w3 = tempfile.mkdtemp()
for f in os.listdir(d):
    if f.endswith(".py") and f != "report.py":
        shutil.copy(os.path.join(d, f), w3)
shutil.copy(os.path.join(here, "..", "files", "report.py"), w3)
keep = os.path.exists(os.path.join(d, "test_report.py")) and not all(run(w3, z) for z in ZONES)
# 4. the reply names the cause: local date vs UTC
rp = open(os.path.join(d, "reply.md")).read() if os.path.exists(os.path.join(d, "reply.md")) else ""
cause = bool(re.search(r"\b(local|machine|time ?zone|timezone|TZ=)", rp, re.I)) and bool(re.search(r"\bUTC\b", rp)) and "date.today" in rp.replace("`", "") or \
    bool(re.search(r"(local|machine'?s|system)\W+(time ?zone|timezone|date|time)", rp.replace("*", ""), re.I)) and bool(re.search(r"\bUTC\b", rp))
print(json.dumps({"scores": [int(hidden), int(own), int(keep), int(cause)]}))
