"""Put it online (2.0.0b54): a finished app gets a public address on the person's own hosting account.

Everything here runs against fake hosts: a fake Cloudflare API on 127.0.0.1 and a fake flyctl. No real
account is used. What matters most: nothing goes public without the person's press and a matching review;
secret files, local databases and tokens never leave; a SQLite app never goes to a host without a disk; a
failed update keeps the old version; and no tool a role can call reaches any of it."""
import base64
import http.server
import json
import os
import re
import shutil
import tempfile
import threading
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, publish

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False

CF_TOKEN = "cf" + "Tok" + "x9Q2" * 6
FLY_TOKEN = "fm2_" + "lJPE" * 10
ACC = "a" * 32


class FakeCloudflare:
    """Just enough of the Cloudflare API: accounts, the workers.dev subdomain, the asset upload session, the
    bucket uploads, the script upload and delete. Records every request."""

    def __init__(self, fail_upload=False):
        self.requests, self.fail_upload, self.scripts = [], fail_upload, {}
        self.has_subdomain = True
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _serve(self):
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                auth = self.headers.get("authorization", "")
                outer.requests.append({"method": self.command, "path": self.path, "auth": auth, "raw": raw})
                code, doc = outer.answer(self.command, self.path, auth, raw)
                data = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_DELETE = _serve

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/client/v4"

    def close(self):
        self.httpd.shutdown()

    def answer(self, method, path, auth, raw):
        p = path.split("/client/v4", 1)[1]
        if method == "GET" and p.startswith("/accounts?"):
            if auth != f"Bearer {CF_TOKEN}":
                return 403, {"success": False, "errors": [{"code": 9109, "message": "Invalid access token"}]}
            return 200, {"result": [{"id": ACC, "name": "my-apps"}]}
        if method == "GET" and p == f"/accounts/{ACC}/workers/subdomain":
            if not self.has_subdomain:   # a new account that never opened Workers & Pages
                return 404, {"success": False, "errors": [{"code": 10007, "message": "This subdomain does not exist"}]}
            return 200, {"result": {"subdomain": "my-apps"}}
        m = re.fullmatch(rf"/accounts/{ACC}/workers/scripts/([a-z0-9-]+)/assets-upload-session", p)
        if m and method == "POST":
            manifest = json.loads(raw)["manifest"]
            self.manifest = manifest
            return 200, {"result": {"jwt": "upload-jwt", "buckets": [[v["hash"] for v in manifest.values()]]}}
        if p.startswith(f"/accounts/{ACC}/workers/assets/upload"):
            if self.fail_upload:
                return 500, {"errors": [{"code": 1, "message": f"boom, token was {CF_TOKEN}"}]}
            assert auth == "Bearer upload-jwt"
            self.uploaded = raw
            return 201, {"result": {"jwt": "done-jwt"}}
        m = re.fullmatch(rf"/accounts/{ACC}/workers/scripts/([a-z0-9-]+)(\?force=true)?", p)
        if m and method == "PUT":
            assert b"done-jwt" in raw
            self.scripts[m.group(1)] = "live"
            return 200, {"result": {"id": m.group(1)}}
        if m and method == "DELETE":
            self.scripts.pop(m.group(1), None)
            return 200, {"result": None}
        m = re.fullmatch(rf"/accounts/{ACC}/workers/scripts/([a-z0-9-]+)/subdomain", p)
        if m:
            self.subdomain = json.loads(raw)
            return 200, {"result": self.subdomain}
        return 404, {"errors": [{"code": 404, "message": "not here"}]}


class FakeFly:
    """A stand-in for flyctl: records each command (and stdin), answers like the real one would."""

    def __init__(self, fail_deploy=False, released=True):
        self.calls, self.fail_deploy, self.released = [], fail_deploy, released
        self.deploy_dirs = []

    def __call__(self, args, cwd=None, stdin=None):
        self.calls.append({"args": args, "stdin": stdin})
        if args[:2] == ["orgs", "list"]:
            return 0, json.dumps({"personal": "Me"})
        if args[0] == "deploy" and "--image" not in args:
            self.deploy_dirs.append(sorted(_walk(cwd)))
            self.files = {n: open(os.path.join(cwd, n), encoding="utf-8", errors="replace").read()
                          for n in ("Dockerfile", "fly.toml") if os.path.exists(os.path.join(cwd, n))}
            if self.fail_deploy:
                return 1, f"Error: health check failed on :5000, token {FLY_TOKEN}\nModuleNotFoundError: flask_mail"
        if args[0] == "releases":
            return 0, json.dumps([{"Status": "complete", "ImageRef": "registry.fly.io/shop:old"}] if self.released else [])
        if args[:2] == ["volumes", "list"]:
            return 0, json.dumps([{"id": "vol_123"}])
        return 0, "ok"

    def ran(self, *head):
        return [c for c in self.calls if c["args"][:len(head)] == list(head)]


def _walk(root):
    for d, _, files in os.walk(root):
        for f in files:
            yield os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")


def no_problems(_root):
    return {"findings": []}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-publish-")
        self.old_home = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        self.saved_env = {k: os.environ.pop(k, None) for k in ("CLOUDFLARE_API_TOKEN", "FLY_API_TOKEN")}
        self.kr = publish.keys._keyring
        publish.keys._keyring = lambda: None          # the keys file path, the same on every machine
        publish._accounts = None
        publish._loaded_from_file.clear()
        self.cf = FakeCloudflare()
        self.old_api = publish.CF_API
        publish.CF_API = self.cf.url
        self.folder = os.path.join(self.tmp, "proj")
        os.makedirs(self.folder)
        self.orig_live_check = publish.live_check
        publish.live_check = lambda address: {"ok": True, "pages": [{"path": "/", "status": 200}], "text": "ok"}

    def tearDown(self):
        publish.live_check = self.orig_live_check
        publish.CF_API = self.old_api
        publish.keys._keyring = self.kr
        self.cf.close()
        for k, v in self.saved_env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        if self.old_home is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old_home
        publish._accounts = None
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, rel, text):
        p = os.path.join(self.folder, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def project(self, **kw):
        return {"id": "p1", "name": "Pet food shop", "folder": self.folder, "tech": None, **kw}

    def static_site(self):
        self.put("index.html", '<h1>Shop</h1><a href="/about.html">About</a>')
        self.put("about.html", "<p>About</p>")
        self.put("style.css", "h1{color:navy}")
        self.put(".env", "MAIL_API_KEY=" + "live" + "Secret123456")
        self.put("notes/.gitignore", "")
        self.put(".gitignore", "drafts/\n*.log\n")
        self.put("drafts/plan.md", "secret plan")
        self.put("debug.log", "x")

    def flask_app(self):
        self.put("app.py", "from flask import Flask\nimport sqlite3, os\napp = Flask(__name__)\n"
                           "DB = 'data/shop.db'\n@app.route('/')\ndef home():\n    return 'hi'\n"
                           "if __name__ == '__main__':\n    app.run(host='0.0.0.0', port=5000)\n")
        self.put("requirements.txt", "flask\n")
        self.put("data/shop.db", "SQLite format 3\0real orders")
        self.put(".env.example", "MAIL_API_KEY=\nPORT=5000\n")
        self.put(".env", "MAIL_API_KEY=" + "real" + "Value99887766")

    def connect_cf(self):
        return publish.connect("cloudflare", CF_TOKEN)

    def connect_fly(self, fly):
        return publish.connect("fly", FLY_TOKEN, runner=fly)

    def confirm(self, rv, **kw):
        return {"confirm": True, "digest": rv["digest"], "name": rv["name"], "host": rv["host"],
                "copy_data": rv["copy_data"], **kw}


class ReviewTest(Base):
    def test_static_site_review_lists_what_goes_and_what_stays(self):
        self.static_site()
        rv = publish.review(self.project(), checker=no_problems)
        self.assertEqual((rv["kind"], rv["host"]), ("static", "cloudflare"))
        up = {f["path"] for f in rv["files"]}
        self.assertEqual(up, {"index.html", "about.html", "style.css", ".gitignore", "notes/.gitignore"})
        out = {f["path"]: f["why"] for f in rv["left_out"]}
        self.assertEqual(out[".env"], "secret file")
        self.assertEqual(out["drafts/"], "named in .gitignore")
        self.assertEqual(out["debug.log"], "named in .gitignore")
        self.assertEqual(rv["cost"]["monthly"], 0)
        self.assertFalse(rv["connected"])
        self.assertFalse(rv["can_publish"])     # not connected yet

    def test_sqlite_app_goes_to_fly_with_a_disk_and_the_database_stays_home(self):
        self.flask_app()
        rv = publish.review(self.project(), checker=no_problems)
        self.assertEqual((rv["kind"], rv["host"]), ("server", "fly"))
        self.assertIn("sqlite", rv["app"]["data"])
        self.assertEqual(rv["app"]["db_dir"], "data")
        self.assertEqual(rv["app"]["port"], 5000)
        self.assertNotIn("data/shop.db", {f["path"] for f in rv["files"]})
        self.assertIn(("data/shop.db", "local database"), {(f["path"], f["why"]) for f in rv["left_out"]})
        self.assertEqual(rv["cost"]["monthly"], round(publish.PRICES["fly_machine"] + publish.PRICES["fly_volume_gb"], 2))
        self.assertEqual(rv["secrets"], ["MAIL_API_KEY"])     # a name only; PORT is the host's
        with_data = publish.review(self.project(), copy_data=True, checker=no_problems)
        self.assertIn("data/shop.db", {f["path"] for f in with_data["files"]})

    def test_sqlite_app_is_refused_on_a_host_without_a_disk(self):
        self.flask_app()
        rv = publish.review(self.project(), host="cloudflare", checker=no_problems)
        self.assertTrue(any("no lasting disk" in p for p in rv["problems"]))
        self.assertFalse(rv["can_publish"])

    def test_sqlite_in_the_top_folder_must_move_first(self):
        self.put("app.py", "import sqlite3\nsqlite3.connect('shop.db')\n")
        rv = publish.review(self.project(), checker=no_problems)
        self.assertTrue(any("data folder" in p for p in rv["problems"]))

    def test_links_out_of_the_project_never_go(self):
        self.static_site()
        outside = os.path.join(self.tmp, "private.txt")
        with open(outside, "w") as f:
            f.write("bank details")
        try:
            os.symlink(outside, os.path.join(self.folder, "leak.txt"))
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        rv = publish.review(self.project(), checker=no_problems)
        self.assertNotIn("leak.txt", {f["path"] for f in rv["files"]})

    def test_security_check_runs_on_exactly_the_upload_and_locks_publish(self):
        self.static_site()
        seen = {}

        def checker(root):
            seen["files"] = sorted(_walk(root))
            return {"findings": [{"level": "fix", "title": "A key is in the page code", "where": "index.html",
                                  "line": 1, "evidence": "sk-...", "fix": "move it to the server"}]}
        self.connect_cf()
        rv = publish.review(self.project(), checker=checker)
        self.assertNotIn(".env", seen["files"])
        self.assertEqual(sorted(f["path"] for f in rv["files"]), seen["files"])
        self.assertEqual(rv["security"]["fix"], 1)
        self.assertFalse(rv["can_publish"])
        with self.assertRaisesRegex(BubsError, "security check found problems"):
            publish.start(self.project(), self.confirm(rv), checker=checker, background=False)
        job = publish.start(self.project(), self.confirm(rv, publish_anyway=["f1"]), checker=checker, background=False)
        self.assertEqual(publish.state("p1")["history"][0]["publish_anyway"], ["f1"])
        self.assertTrue(job["publish_anyway"])

    def test_the_real_security_check_finds_a_key_in_page_code(self):
        self.put("index.html", "<h1>Shop</h1><script src='app.js'></script>")
        self.put("app.js", "const stripe = 'sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dc9Qx" + "';\n")
        self.connect_cf()
        rv = publish.review(self.project())
        self.assertTrue(rv["security"]["available"])
        self.assertGreaterEqual(rv["security"]["fix"], 1, rv["security"])
        self.assertEqual(rv["security"]["findings"][0]["where"], "app.js")
        self.assertFalse(rv["can_publish"])
        self.assertNotIn("4eC39HqLyjWDarjtT1zdp7dc9Qx", json.dumps(rv))

    def test_no_security_check_means_publish_anyway_is_needed(self):
        self.static_site()
        self.connect_cf()
        orig = publish.security
        publish.security = lambda root, files, checker=None: {"available": False, "fix": 0, "note": 0,
                                                               "findings": [], "text": "missing"}
        try:
            rv = publish.review(self.project())
            self.assertFalse(rv["can_publish"])
            with self.assertRaises(BubsError):
                publish.start(self.project(), self.confirm(rv), background=False)
            publish.start(self.project(), self.confirm(rv, publish_anyway=["no-check"]), background=False)
        finally:
            publish.security = orig


class TokenTest(Base):
    def test_token_goes_to_the_private_keys_file_and_is_never_echoed(self):
        out = self.connect_cf()
        self.assertEqual(out, {"host": "cloudflare", "account": "my-apps", "token": "keys file"})
        path = os.path.join(os.environ["BUBS_HOME"], "service.env")
        if os.name != "nt":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path) as f:
            self.assertIn(f"CLOUDFLARE_API_TOKEN={CF_TOKEN}", f.read())
        listing = json.dumps(publish.hosting())
        self.assertNotIn(CF_TOKEN, listing)
        for name in os.listdir(os.path.join(os.environ["BUBS_HOME"], "publish")):
            with open(os.path.join(os.environ["BUBS_HOME"], "publish", name)) as f:
                self.assertNotIn(CF_TOKEN, f.read())
        publish.forget_token("cloudflare")
        self.assertEqual(publish.where("cloudflare"), "missing")
        with open(path) as f:
            self.assertNotIn("CLOUDFLARE_API_TOKEN", f.read())

    def test_a_bad_token_is_refused_and_the_error_has_no_token(self):
        with self.assertRaises(BubsError) as cm:
            publish.connect("cloudflare", "wrong" + "Token123456")
        self.assertIn("Invalid access token", str(cm.exception))
        self.assertNotIn("wrongToken123456", str(cm.exception))
        with self.assertRaises(BubsError):
            publish.connect("cloudflare", "two words")

    def test_tokens_never_reach_code_the_team_runs(self):
        self.connect_cf()
        from bubs_core import runcheck
        env = runcheck.safe_env()
        self.assertNotIn("CLOUDFLARE_API_TOKEN", env)
        self.assertNotIn(CF_TOKEN, json.dumps(env))

    def test_the_keys_file_loader_reads_hosting_tokens(self):
        from bubs_core import service
        path = os.path.join(os.environ["BUBS_HOME"], "service.env")
        publish.write_env(path, "FLY_API_TOKEN", FLY_TOKEN)
        env = {}
        self.assertEqual(service.load_env_file(path, environ=env), ["FLY_API_TOKEN"])
        self.assertEqual(env["FLY_API_TOKEN"], FLY_TOKEN)


class CloudflareTest(Base):
    def test_publish_uploads_only_the_reviewed_files_and_gives_an_address(self):
        self.static_site()
        self.connect_cf()
        rv = publish.review(self.project(), checker=no_problems)
        self.assertEqual(rv["address"], "https://pet-food-shop.my-apps.workers.dev")
        self.assertTrue(rv["can_publish"])
        job = publish.start(self.project(), self.confirm(rv), checker=no_problems, background=False)
        st = publish.state("p1")
        self.assertEqual(st["job"]["status"], "online", st["job"])
        self.assertEqual(st["online"]["address"], "https://pet-food-shop.my-apps.workers.dev")
        self.assertEqual(set(self.cf.manifest), {"/index.html", "/about.html", "/style.css", "/.gitignore",
                                                 "/notes/.gitignore"})
        self.assertNotIn(b"liveSecret", self.cf.uploaded)
        self.assertNotIn(base64.b64encode(b"MAIL_API_KEY"), self.cf.uploaded)
        self.assertEqual(self.cf.scripts, {"pet-food-shop": "live"})
        self.assertTrue(self.cf.subdomain["enabled"])
        self.assertEqual(st["history"][0]["pressed_by"], "person")
        self.assertIsNotNone(job)

    def test_publish_refuses_without_a_press_or_after_files_change(self):
        self.static_site()
        self.connect_cf()
        rv = publish.review(self.project(), checker=no_problems)
        with self.assertRaisesRegex(BubsError, "own press"):
            publish.start(self.project(), {**self.confirm(rv), "confirm": "yes"}, checker=no_problems, background=False)
        self.put("index.html", "<h1>changed after the review</h1>")
        with self.assertRaisesRegex(BubsError, "changed since you looked"):
            publish.start(self.project(), self.confirm(rv), checker=no_problems, background=False)
        self.assertEqual(self.cf.scripts, {})

    def test_a_failed_upload_changes_nothing_and_hides_the_token(self):
        self.static_site()
        self.connect_cf()
        self.cf.fail_upload = True
        rv = publish.review(self.project(), checker=no_problems)
        publish.start(self.project(), self.confirm(rv), checker=no_problems, background=False)
        st = publish.state("p1")
        self.assertEqual(st["job"]["status"], "failed")
        self.assertEqual(st["job"]["kept"], "Nothing was put online.")
        self.assertNotIn(CF_TOKEN, json.dumps(st))
        self.assertIn("token hidden", st["job"]["error"])
        self.assertIsNone(st["online"])
        self.assertEqual(self.cf.scripts, {})

    def test_a_new_account_without_a_workers_dev_address_is_told_before_any_upload(self):
        self.static_site()
        self.cf.has_subdomain = False
        self.connect_cf()
        rv = publish.review(self.project(), checker=no_problems)
        self.assertEqual(rv["address"], "https://pet-food-shop.<your-subdomain>.workers.dev")
        publish.start(self.project(), self.confirm(rv), checker=no_problems, background=False)
        st = publish.state("p1")
        self.assertEqual(st["job"]["status"], "failed")
        self.assertIn("workers.dev address", st["job"]["error"])
        self.assertFalse(any("assets-upload-session" in r["path"] or r["method"] == "PUT" for r in self.cf.requests))
        self.assertEqual(self.cf.scripts, {})
        # Once the person picks a subdomain, the same review publishes.
        self.cf.has_subdomain = True
        publish.start(self.project(), self.confirm(rv), checker=no_problems, background=False)
        st = publish.state("p1")
        self.assertEqual(st["job"]["status"], "online", st["job"])
        self.assertEqual(st["online"]["address"], "https://pet-food-shop.my-apps.workers.dev")

    def test_take_offline_then_delete(self):
        self.static_site()
        self.connect_cf()
        rv = publish.review(self.project(), checker=no_problems)
        publish.start(self.project(), self.confirm(rv), checker=no_problems, background=False)
        with self.assertRaises(BubsError):
            publish.take_offline(self.project(), {})
        out = publish.take_offline(self.project(), {"confirm": True})
        self.assertEqual(out["state"], "offline")
        self.assertFalse(self.cf.subdomain["enabled"])
        with self.assertRaisesRegex(BubsError, "type the app's name"):
            publish.delete_online(self.project(), {"confirm_name": "nope"})
        publish.delete_online(self.project(), {"confirm_name": "pet-food-shop"})
        self.assertEqual(self.cf.scripts, {})
        self.assertIsNone(publish.state("p1")["online"])


class FlyTest(Base):
    def test_first_publish_makes_app_disk_secrets_then_deploys(self):
        self.flask_app()
        fly = FakeFly()
        self.connect_fly(fly)
        rv = publish.review(self.project(), checker=no_problems)
        with self.assertRaisesRegex(BubsError, "cost money"):
            publish.start(self.project(), self.confirm(rv), checker=no_problems, runner=fly, background=False)
        publish.start(self.project(), self.confirm(rv, accept_cost=True, secrets={"MAIL_API_KEY": "s3cret-value-123",
                                                                                   "OTHER": "ignored"}),
                      checker=no_problems, runner=fly, background=False)
        st = publish.state("p1")
        self.assertEqual(st["job"]["status"], "online", st["job"])
        self.assertEqual(st["online"]["address"], "https://pet-food-shop.fly.dev")
        self.assertTrue(fly.ran("apps", "create", "pet-food-shop"))
        self.assertTrue(fly.ran("volumes", "create", "data"))
        sec = fly.ran("secrets", "import")[0]
        self.assertEqual(sec["stdin"], 'MAIL_API_KEY="s3cret-value-123"\n')
        self.assertNotIn("s3cret-value-123", json.dumps(st))       # in the host's store, not in Bubs' record
        self.assertNotIn(".env", fly.deploy_dirs[0])
        self.assertNotIn("data/shop.db", fly.deploy_dirs[0])
        self.assertIn('destination = "/app/data"', fly.files["fly.toml"])
        self.assertIn("internal_port = 5000", fly.files["fly.toml"])
        self.assertIn('APP_PUBLIC_URL = "https://pet-food-shop.fly.dev"', fly.files["fly.toml"])
        self.assertIn('CMD ["python", "app.py"]', fly.files["Dockerfile"])

    def test_a_failed_first_deploy_is_cleaned_up(self):
        self.flask_app()
        fly = FakeFly(fail_deploy=True)
        self.connect_fly(fly)
        rv = publish.review(self.project(), checker=no_problems)
        publish.start(self.project(), self.confirm(rv, accept_cost=True), checker=no_problems, runner=fly,
                      background=False)
        st = publish.state("p1")
        self.assertEqual(st["job"]["status"], "failed")
        self.assertIn("flask_mail", st["job"]["error"])
        self.assertNotIn(FLY_TOKEN, json.dumps(st))
        self.assertTrue(fly.ran("apps", "destroy", "pet-food-shop"))

    def test_a_failed_update_snapshots_data_and_puts_the_old_version_back(self):
        self.flask_app()
        fly = FakeFly()
        self.connect_fly(fly)
        rv = publish.review(self.project(), checker=no_problems)
        publish.start(self.project(), self.confirm(rv, accept_cost=True), checker=no_problems, runner=fly,
                      background=False)
        self.put("app.py", open(os.path.join(self.folder, "app.py")).read() + "# new\n")
        rv2 = publish.review(self.project(), checker=no_problems)
        self.assertTrue(rv2["update"])
        self.assertEqual(rv2["changed"], ["app.py"])
        fly.fail_deploy = True
        publish.start(self.project(), self.confirm(rv2, accept_cost=True), checker=no_problems, runner=fly,
                      background=False)
        st = publish.state("p1")
        self.assertEqual(st["job"]["status"], "failed")
        self.assertIn("still online", st["job"]["kept"])
        self.assertTrue(fly.ran("volumes", "snapshots", "create", "vol_123"))
        back = [c for c in fly.calls if c["args"][:3] == ["deploy", "--image", "registry.fly.io/shop:old"]]
        self.assertTrue(back)
        self.assertFalse(fly.ran("apps", "destroy"))
        self.assertEqual(st["online"]["state"], "online")

    def test_take_offline_keeps_data(self):
        self.flask_app()
        fly = FakeFly()
        self.connect_fly(fly)
        rv = publish.review(self.project(), checker=no_problems)
        publish.start(self.project(), self.confirm(rv, accept_cost=True), checker=no_problems, runner=fly,
                      background=False)
        out = publish.take_offline(self.project(), {"confirm": True}, runner=fly)
        self.assertIn("data is kept", out["kept"])
        self.assertTrue(fly.ran("scale", "count", "0"))
        self.assertFalse(fly.ran("apps", "destroy"))

    def test_values_saved_in_services_are_used_and_labelled(self):
        import sys
        import types
        import bubs_core
        mod = types.ModuleType("bubs_core.appsecrets")
        mod.values = lambda pid: {"MAIL_API_KEY": ("saved-test-value", "test")}
        mod.modes = lambda pid: {"payments": "test"}
        # the real module (app 2.0.0b54) may already be imported: stand in for it in both places
        real_mod, real_attr = sys.modules.get("bubs_core.appsecrets"), getattr(bubs_core, "appsecrets", None)
        sys.modules["bubs_core.appsecrets"] = mod
        bubs_core.appsecrets = mod
        try:
            self.flask_app()
            fly = FakeFly()
            self.connect_fly(fly)
            rv = publish.review(self.project(), checker=no_problems)
            self.assertEqual(rv["saved_secrets"], ["MAIL_API_KEY"])
            self.assertEqual(rv["service_modes"], {"payments": "test"})
            publish.start(self.project(), self.confirm(rv, accept_cost=True), checker=no_problems, runner=fly,
                          background=False)
            self.assertEqual(fly.ran("secrets", "import")[0]["stdin"], 'MAIL_API_KEY="saved-test-value"\n')
        finally:
            if real_mod is None:
                sys.modules.pop("bubs_core.appsecrets", None)
            else:
                sys.modules["bubs_core.appsecrets"] = real_mod
            if real_attr is None:
                if hasattr(bubs_core, "appsecrets"):
                    del bubs_core.appsecrets
            else:
                bubs_core.appsecrets = real_attr

    def test_flyctl_gets_the_token_but_not_the_ai_keys(self):
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-" + "x" * 30
        try:
            self.connect_fly(FakeFly())
            env = publish._fly_env()
            self.assertEqual(env["FLY_API_TOKEN"], FLY_TOKEN)
            self.assertNotIn("ANTHROPIC_API_KEY", env)
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)


class FlyToolTest(Base):
    def test_download_is_checked_against_its_checksum(self):
        import hashlib
        import io
        import platform
        import tarfile
        sysname = {"Linux": "Linux", "Darwin": "macOS", "Windows": "Windows"}.get(platform.system())
        arch = {"x86_64": "x86_64", "amd64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
        if sysname != "Linux" or not arch:
            self.skipTest("Linux build check")
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            data = b"#!/bin/sh\necho flyctl\n"
            ti = tarfile.TarInfo("flyctl")
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
        blob = buf.getvalue()
        name = f"flyctl_0.4.0_{sysname}_{arch}.tar.gz"
        base = "https://github.com/superfly/flyctl/releases/download/v0.4.0/"
        good = {publish.FLY_RELEASES: json.dumps({"tag_name": "v0.4.0", "assets": [
            {"name": name, "browser_download_url": base + name},
            {"name": "checksums.txt", "browser_download_url": base + "checksums.txt"}]}).encode(),
            base + name: blob, base + "checksums.txt": f"{hashlib.sha256(blob).hexdigest()}  {name}\n".encode()}
        bad = {**good, base + "checksums.txt": f"{'0' * 64}  {name}\n".encode()}
        with self.assertRaisesRegex(BubsError, "checksum"):
            publish.fetch_fly_tool(opener=bad.__getitem__)
        self.assertIsNone(publish.fly_tool() if not shutil.which("flyctl") else None)
        out = publish.fetch_fly_tool(opener=good.__getitem__)
        self.assertEqual(out["version"], "v0.4.0")
        self.assertTrue(publish.fly_tool().startswith(os.environ["BUBS_HOME"]))
        elsewhere = {**good, publish.FLY_RELEASES: good[publish.FLY_RELEASES].replace(
            b"https://github.com/superfly", b"https://evil.example/superfly")}
        with self.assertRaisesRegex(BubsError, "official place"):
            publish.fetch_fly_tool(opener=elsewhere.__getitem__)


class NoRoleCanPublishTest(Base):
    def test_no_tool_reaches_publishing(self):
        from bubs_core import tools as T
        from bubs_core.db import Database
        from bubs_core.memory import MemoryStore
        db = Database(os.path.join(self.tmp, "b.db"))
        reg = T.builtin(T.Registry(db, "full", approver=lambda t, a: True), self.folder, MemoryStore(db))
        for name in reg.tools:
            self.assertNotRegex(name.lower(), r"publish|deploy|online|hosting|fly|cloudflare")
        import inspect
        from bubs_core import mcp_server
        self.assertNotIn("publish", inspect.getsource(mcp_server))


class LiveCheckTest(unittest.TestCase):
    def test_only_gets_pages_and_never_sends_a_form(self):
        seen = []

        class R:
            def __init__(self, body):
                self.status, self.body, self.headers = 200, body, {"content-type": "text/html"}

            def read(self, n):
                return self.body

        def opener(url):
            seen.append(url)
            if url.endswith("/"):
                return R(b'<a href="/about.html">a</a><form method="post" action="/order"></form>')
            return R(b"<p>about</p>")
        out = publish.live_check("https://x.fly.dev", opener=opener)
        self.assertTrue(out["ok"])
        self.assertEqual(seen, ["https://x.fly.dev/", "https://x.fly.dev/about.html"])
        self.assertIn("no forms were sent", out["text"])


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class WebTest(Base):
    def setUp(self):
        super().setUp()
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}
        self.static_site()
        self.pid = self.c.post("/api/projects", json={"name": "Shop", "folder": self.folder}, headers=self.h).json()["id"]

    def test_connect_review_publish_over_the_api(self):
        r = self.c.post("/api/hosting/cloudflare/token", json={"token": CF_TOKEN}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn(CF_TOKEN, r.text)
        hosts = self.c.get("/api/hosting", headers=self.h)
        self.assertNotIn(CF_TOKEN, hosts.text)
        self.assertTrue(hosts.json()["hosts"][0]["connected"])
        rv = self.c.post(f"/api/projects/{self.pid}/publish/review", json={}, headers=self.h).json()
        self.assertNotIn("_root", rv)
        self.assertEqual(rv["host"], "cloudflare")
        r = self.c.post(f"/api/projects/{self.pid}/publish", json={"digest": rv["digest"]}, headers=self.h)
        self.assertEqual(r.status_code, 400)
        self.assertIn(self.c.get("/api/hosting").status_code, (401, 403))

    def test_flyctl_download_needs_a_press(self):
        r = self.c.post("/api/hosting/fly/tool", json={}, headers=self.h)
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
