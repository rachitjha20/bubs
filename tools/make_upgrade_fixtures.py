#!/usr/bin/env python3
"""Make bubs-app/tests/fixtures/db-<version>.db: a database written by each EARLIER release's own code
(taken from git), so the upgrade tests open real old files, not hand-made imitations.

For each release: git archive that commit's bubs-app/ and bubs-v2/, then with that code and the offline
mock provider add two memories, set memory switches, run a one-task plan, and (where the release has it)
save a tool rule. The file is checkpointed into a single file (no -wal) and stored. Deterministic content,
not deterministic bytes (timestamps), so only re-run this when adding a release, naming it:
    python3 tools/make_upgrade_fixtures.py 2.0.0a7
"""
import io
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "bubs-app", "tests", "fixtures")
RELEASES = [("2.0.0a1", "f841330"), ("2.0.0a2", "77fb1c1"), ("2.0.0a3", "b374749"), ("2.0.0a7", "09ce98b")]

SCRIPT = r'''
import json, sys
from bubs_core.app import Bubs
b = Bubs(approver=lambda t: True)
b.store.add("We decided on Razorpay for payments", "decision", "global", "user")
b.store.add("Always answer in Hindi when the user writes Hindi: हिंदी में उत्तर दें", "preference", "global", "user")
if hasattr(b.store, "set_setting"):
    b.store.set_setting("learning", "false")
import inspect
kw = {"size": "solo"} if "size" in inspect.signature(b.run).parameters else {}
r = b.run("Check the pricing page", team="core", **kw)
if hasattr(b, "set_tool_settings"):
    b.set_tool_settings(rules={"write_file": "deny"})
print(json.dumps({"run": r["id"], "status": r["status"]}))
b.close()
'''


def main():
    os.makedirs(OUT, exist_ok=True)
    only = set(sys.argv[1:])          # e.g. 2.0.0a7: make just that one, leave the existing files as they are
    for version, commit in RELEASES:
        if only and version not in only:
            continue
        tmp = tempfile.mkdtemp(prefix=f"bubs-fixture-{version}-")
        try:
            data = subprocess.run(["git", "archive", "--format=tar", commit, "bubs-app", "bubs-v2"], cwd=REPO,
                                  capture_output=True, check=True).stdout
            with tarfile.open(fileobj=io.BytesIO(data)) as t:
                t.extractall(tmp, filter="data") if sys.version_info >= (3, 12) else t.extractall(tmp)
            home = os.path.join(tmp, "home")
            env = {k: v for k, v in os.environ.items() if not k.startswith("BUBS_")}
            env.update(BUBS_HOME=home, BUBS_SKILL_DIR=os.path.join(tmp, "bubs-v2"))
            p = subprocess.run([sys.executable, "-c", SCRIPT], cwd=os.path.join(tmp, "bubs-app"), env=env,
                               capture_output=True, encoding="utf-8", errors="replace", timeout=120)
            if p.returncode:
                sys.exit(f"{version}: {p.stderr[-2000:]}")
            db = os.path.join(home, "bubs.db")
            c = sqlite3.connect(db)
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            c.execute("PRAGMA journal_mode = DELETE")
            c.close()
            dest = os.path.join(OUT, f"db-{version}.db")
            shutil.copyfile(db, dest)
            print(f"{dest}  {p.stdout.strip()}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
