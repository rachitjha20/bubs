"""Cancel probe: python3 cancel_probe.py <seconds before cancel>. Planning takes 2 provider calls here."""
import os, sys, time, threading, json, tempfile
W = tempfile.mkdtemp(prefix="bubs-cancel-")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bubs-app")); os.environ["BUBS_HOME"] = os.path.join(W, "home"); os.environ["BUBS_NO_UPDATE_CHECK"] = "1"
from bubs_core.app import Bubs
from bubs_core.providers import make
calls = []
def r(req):
    calls.append((round(time.time() - T0, 2), "start"))
    time.sleep(2)
    return make("mock").default(req)
p = os.path.join(W, "b.db")
if os.path.exists(p): os.remove(p)
b = Bubs(cfg={"provider": "mock", "workspace": os.path.join(W, "ws"), "streaming": False, "task_timeout": 20},
         db_path=p, provider=make("mock", responder=r), approver=lambda *a, **k: True, tool_approver=lambda *a, **k: True)
ret = {}
def c():
    ret["accepted"] = b.orch.cancel(); ret["at"] = round(time.time() - T0, 2); ret["active"] = b.orch.active_run
T0 = time.time()
threading.Timer(float(sys.argv[1]) if len(sys.argv)>1 else 1.0, c).start()
res = b.run("Compare three note-taking apps for a small team and recommend one")
print(json.dumps({"status": res.get("status"), "keys": sorted(res)[:12], "cancel": ret, "calls": calls, "total": round(time.time() - T0, 2)}))
rid = res.get("run_id") or res.get("id")
print([dict(x) for x in b.db.q("SELECT task_id, role, status, reason FROM run_tasks WHERE run_id=?", (rid,))])
print([dict(x)["event"] for x in b.db.q("SELECT event FROM trace WHERE run_id=? ORDER BY rowid", (rid,))])
