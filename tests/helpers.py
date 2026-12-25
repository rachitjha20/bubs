"""Shared test harness: runs bubs.py as a subprocess in an isolated temp HOME / state dir / config.

No network, no API keys, no LLM calls. Each test gets its own sandbox.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(REPO, "skills", "bubs", "scripts")
BUBS = os.path.join(SCRIPTS, "bubs.py")


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-test-")
        self.home = os.path.join(self.tmp, "home")
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.home)
        os.makedirs(self.proj)
        self.state_dir = os.path.join(self.proj, ".bubs")
        self.env = {**os.environ, "HOME": self.home, "BUBS_DIR": self.state_dir,
                    "BUBS_CONFIG": os.path.join(self.home, ".bubs", "config.json")}
        for k in ("SQUAD_DIR", "SQUAD_CONFIG", "CLAUDE_PROJECT_DIR"):
            self.env.pop(k, None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_bubs(self, *args, stdin=None, env=None, script=BUBS, check=True, timeout=30, cwd=None):
        r = subprocess.run([sys.executable, script, *args], input=stdin, capture_output=True,
                           text=True, cwd=cwd or self.proj, env=env or self.env, timeout=timeout)
        if check and r.returncode != 0:
            self.fail(f"bubs {' '.join(args)} exited {r.returncode}\nstdout: {r.stdout}\nstderr: {r.stderr}")
        return r

    def state(self):
        with open(os.path.join(self.state_dir, "state.json")) as f:
            return json.load(f)

    def hook(self, payload, **kw):
        return self.run_bubs("hook", stdin=json.dumps(payload), **kw)
