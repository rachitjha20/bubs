"""App 2.0.0b54: the fence around code Bubs runs, and person-only actions.

Code the AI wrote must not act as the person: inside the fence it can't read Bubs' folder (the API token, the
person key, the keys files), other programs' /proc entries or open local sockets (the keyring); and every
write to the API needs the person, unless the route is one of the few listed for programs."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import app_helpers  # noqa: F401

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except ImportError:
    HAVE_WEB = False

from bubs_core import fence, runcheck, tools

PROBE = r'''
import json, os, socket, sys
out = {}
def t(name, f):
    try:
        f(); out[name] = "open"
    except OSError as e:
        out[name] = "closed"
t("token", lambda: open(sys.argv[1]).read())
t("own_write", lambda: open("made-by-test.txt", "w").write("x"))
t("environ_of_pid_1", lambda: open("/proc/1/environ", "rb").read())
t("unix_socket", lambda: socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
t("etc", lambda: open("/etc/hostname" if os.path.exists("/etc/hostname") else "/etc/hosts").read())
print(json.dumps(out))
'''


class Home(unittest.TestCase):
    def setUp(self):
        # Bubs' folder in a home-like place outside the temp folder (the fence may write to temp files).
        base = os.path.join(os.path.expanduser("~"), ".bubs-fence-test-" + os.urandom(4).hex())
        self.tmp = base
        os.makedirs(os.path.join(base, "home"))
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(base, "home")})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(shutil.rmtree, base, True)
        self.ws = tempfile.mkdtemp(prefix="bubs-fence-ws-")
        self.addCleanup(shutil.rmtree, self.ws, True)


class FenceTest(Home):
    def test_windows_or_no_fence_asks_every_command(self):
        """With no fence, a run tool asks even when the person's setting is "never"; with one, it doesn't."""
        asked = []
        reg = tools.Registry(mock.MagicMock(), mode="full", approver=lambda t, a: asked.append(t.name) or True)
        t = tools.Tool("run_project_script", "x", {"type": "object", "properties": {}}, "external", lambda: {"ok": 1})
        t.run_tool = True
        reg.register(t)
        with mock.patch.object(fence, "available", return_value=False):
            self.assertEqual(reg.call("run_project_script", {}, ask_mode="never"), {"result": {"ok": 1}})
        self.assertEqual(asked, ["run_project_script"])
        with mock.patch.object(fence, "available", return_value=True):
            reg.call("run_project_script", {}, ask_mode="never")
        self.assertEqual(asked, ["run_project_script"])

    def test_wrap_without_a_fence_returns_the_command(self):
        with mock.patch.object(fence, "status", return_value={"fenced": False, "how": None, "why": "x"}):
            cmd, env = fence.wrap(["npm", "test"], self.ws, self.ws, {"A": "1"})
        self.assertEqual(cmd, ["npm", "test"])
        self.assertEqual(env, {"A": "1"})

    def test_never_opens_home_or_bubs_folder(self):
        home = os.path.realpath(os.path.expanduser("~"))
        spec = fence.paths(self.ws, self.ws)
        for p in spec["ro"] + spec["rw"]:
            rp = os.path.realpath(p)
            self.assertNotEqual(rp, home)
            self.assertNotEqual(rp, "/")
            self.assertFalse(fence._is_inside(os.environ["BUBS_HOME"], rp), p)
            for n in fence.CLOSED_NAMES:
                self.assertFalse(fence._is_inside(rp, os.path.join(home, n)), p)
        self.assertFalse(fence._safe_root(home))
        self.assertFalse(fence._safe_root(os.environ["BUBS_HOME"]))
        self.assertTrue(fence._safe_root(os.path.join(os.environ["BUBS_HOME"], "workspace")))

    def test_mac_profile_closes_bubs_and_the_keychain(self):
        prof = fence.mac_profile(self.ws)
        self.assertIn(json.dumps(os.path.realpath(os.environ["BUBS_HOME"])), prof)
        self.assertIn("com.apple.SecurityServer", prof)
        self.assertIn("(deny process-info* (target others))", prof)
        self.assertTrue(prof.rstrip().endswith(")"))

    def test_fence_closes_bubs_folder_but_not_the_project(self):
        st = fence.status(refresh=True)
        if not st["fenced"]:
            self.skipTest("no fence on this computer: " + st["why"])
        token = os.path.join(os.environ["BUBS_HOME"], "api-token")
        with open(token, "w") as f:
            f.write("not-for-built-code")
        script = os.path.join(self.ws, "probe.py")
        with open(script, "w") as f:
            f.write(PROBE)
        cmd, env = fence.wrap([sys.executable, "-I", script, token], self.ws, self.ws, runcheck.safe_env())
        p = subprocess.run(cmd, cwd=self.ws, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        got = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(got["token"], "closed")
        self.assertEqual(got["own_write"], "open")
        self.assertEqual(got["etc"], "open")
        if st["how"] == "landlock":
            self.assertEqual(got["environ_of_pid_1"], "closed")
            self.assertEqual(got["unix_socket"], "closed")
        self.assertTrue(os.path.exists(os.path.join(self.ws, "made-by-test.txt")))

    def test_project_scripts_run_inside_the_fence(self):
        st = fence.status(refresh=True)
        if not st["fenced"] or not shutil.which("npm"):
            self.skipTest("needs the fence and npm")
        with open(os.path.join(self.ws, "package.json"), "w") as f:
            json.dump({"name": "t", "version": "1.0.0", "scripts": {"test": "node t.js"}}, f)
        with open(os.path.join(self.ws, "t.js"), "w") as f:
            f.write("const fs=require('fs');let r='closed';try{fs.readFileSync(process.argv[2]||"
                    + json.dumps(os.path.join(os.environ["BUBS_HOME"], "api-token")) + ");r='open'}catch(e){}"
                    "console.log('bubsfolder='+r)\n")
        with open(os.path.join(os.environ["BUBS_HOME"], "api-token"), "w") as f:
            f.write("x")
        out = runcheck.Runner(self.ws).run_script("test")
        self.assertTrue(out.get("ok"), out)
        self.assertIn("bubsfolder=closed", out["output"])


@unittest.skipUnless(HAVE_WEB, "needs fastapi")
class LockTest(Home):
    def setUp(self):
        super().setUp()
        from bubs_app import server
        self.server = server
        self.app = server.create_app(token="t0k-" + "x" * 30, person="p3r-" + "y" * 30)
        self.addCleanup(self.app.state.bubs.close)
        self.c = TestClient(self.app)
        self.tok = {"x-bubs-token": self.app.state.token}
        self.both = {**self.tok, "x-bubs-person": self.app.state.person}

    def test_every_write_route_is_person_only_unless_listed(self):
        writes = set()
        for r in self.app.router.routes:
            for m in (getattr(r, "methods", None) or ()):
                if m in self.server.WRITE_METHODS and getattr(r, "path", "").startswith("/api/"):
                    writes.add((m, r.path))
        self.assertGreater(len(writes), 40)
        self.assertEqual(self.server.TOKEN_WRITES, {("POST", "/api/runs"), ("POST", "/api/runs/{rid}/cancel")})
        self.assertTrue(self.server.TOKEN_WRITES <= writes)
        # A route added later, without a decision, is person-only.
        @self.app.post("/api/brand-new-thing")
        def brand_new():
            return {"ok": True}
        self.assertEqual(self.c.post("/api/brand-new-thing", headers=self.tok, json={}).status_code, 403)
        self.assertEqual(self.c.post("/api/brand-new-thing", headers=self.both, json={}).status_code, 200)

    def test_every_write_route_answers_the_lock(self):
        """Each change (Put it online, payments and messages, skill install, pictures, settings...) is refused
        with the token alone, and gets past the lock with the person key and with the person's web sign-in."""
        import re as _re
        code = self.c.post("/api/web/code", headers=self.both).json()["code"]
        web = TestClient(self.app)
        self.assertTrue(web.post("/web/session", json={"code": code}, headers={"x-bubs-web": "1"}).json()["person"])
        from starlette.requests import Request
        cookie = web.cookies.get("bubs_web")
        self.assertTrue(cookie)
        checked = 0
        for r in list(self.app.router.routes):
            path = getattr(r, "path", "")
            if not path.startswith("/api/"):
                continue
            for m in sorted(set(getattr(r, "methods", None) or ()) & set(self.server.WRITE_METHODS)):
                if (m, path) in self.server.TOKEN_WRITES:
                    continue
                url = _re.sub(r"\{[^}]+\}", "zzzzzzzzzzzz", path)
                got = self.c.request(m, url, headers=self.tok, json={})
                self.assertEqual(got.status_code, 403, (m, path))
                self.assertTrue(got.json().get("person_only"), (m, path))
                # With the person, the lock lets it through (checked on the lock itself, so nothing really runs).
                for h in ({**self.both}, {"x-bubs-web": "1", "cookie": f"bubs_web={cookie}"}):
                    req = Request({"type": "http", "method": m, "path": url, "query_string": b"", "root_path": "",
                                   "headers": [(k.encode(), v.encode()) for k, v in h.items()]})
                    self.assertTrue(self.app.state.needs_person(req), (m, path))
                    self.assertTrue(self.app.state.is_person(req), (m, path, h))
                checked += 1
        self.assertGreater(checked, 40)

    def test_token_reads_but_cant_change_settings(self):
        self.assertEqual(self.c.get("/api/tools", headers=self.tok).status_code, 200)
        r = self.c.put("/api/tools", headers=self.tok, json={"mode": "full"})
        self.assertEqual(r.status_code, 403)
        self.assertTrue(r.json()["person_only"])
        self.assertEqual(self.c.put("/api/tools", headers=self.both, json={"mode": "full"}).status_code, 200)
        wrong = {**self.tok, "x-bubs-person": "nope"}
        self.assertEqual(self.c.put("/api/tools", headers=wrong, json={"mode": "full"}).status_code, 403)

    def test_token_run_takes_only_a_goal_and_its_staffing(self):
        for extra in ({"workspace": "/"}, {"permissions": {"save_files": True}}, {"save_files": True},
                      {"project": "x"}, {"plan": {"goal": "g", "tasks": []}}):
            r = self.c.post("/api/runs", headers=self.tok, json={"goal": "hello", **extra})
            self.assertEqual(r.status_code, 403, extra)
        r = self.c.post("/api/runs/aaaaaaaaaaaa/cancel", headers=self.tok, json={})
        self.assertNotEqual(r.status_code, 403)

    def test_web_code_needs_the_person_and_signs_in_as_person(self):
        self.assertEqual(self.c.post("/api/web/code", headers=self.tok).status_code, 403)
        code = self.c.post("/api/web/code", headers=self.both).json()["code"]
        web = {"x-bubs-web": "1"}
        r = self.c.post("/web/session", json={"code": code}, headers=web)
        self.assertTrue(r.json()["person"])
        self.assertEqual(self.c.put("/api/tools", headers=web, json={"mode": "restricted"}).status_code, 200)

    def test_pasted_token_signs_in_to_look_only(self):
        web = {"x-bubs-web": "1"}
        r = self.c.post("/web/session", json={"token": self.app.state.token}, headers=web)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["person"])
        self.assertEqual(self.c.get("/api/tools", headers=web).status_code, 200)
        self.assertEqual(self.c.put("/api/tools", headers=web, json={"mode": "full"}).status_code, 403)
        r = self.c.post("/web/session", json={"token": self.app.state.person}, headers=web)
        self.assertTrue(r.json()["person"])
        self.assertEqual(self.c.put("/api/tools", headers=web, json={"mode": "restricted"}).status_code, 200)

    def test_person_key_must_differ_from_the_token(self):
        with self.assertRaises(ValueError):
            self.server.create_app(token="same-" + "z" * 30, person="same-" + "z" * 30)

    def test_person_key_file(self):
        from bubs_core import service as svc
        k = svc.person_key()
        self.assertEqual(k, svc.person_key())
        self.assertNotEqual(k, svc.api_token())
        if os.name != "nt":
            self.assertEqual(os.stat(svc.person_key_path()).st_mode & 0o777, 0o600)


class DefaultsTest(unittest.TestCase):
    def test_run_code_asks_once_per_run_by_default(self):
        from bubs_core import config
        self.assertEqual(config.DEFAULTS["run_check_ask"], "run")


if __name__ == "__main__":
    unittest.main()
