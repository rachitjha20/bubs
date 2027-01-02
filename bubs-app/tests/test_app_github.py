"""GitHub projects (planned 2.0.0b60): open a repository, change it, send the changes as a pull request.

Everything runs against stand-ins: a fake GitHub API on 127.0.0.1 and a local bare repository in place of
github.com. No real account is used. What matters most: nothing leaves without the person's press and a
matching review; Bubs never pushes to the default branch; secret files never go; the token never reaches a
command line, .git/config or an answer; the repository's hooks and odd git settings never run; and no tool a
role can call reaches any of it."""
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, github

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False

TOKEN = "github_pat_" + "Ab12" * 10
HAVE_GIT = github.git_status()["found"]


class FakeGitHub:
    def __init__(self, can_push=True, private=False):
        self.requests, self.pulls, self.can_push, self.private = [], {}, can_push, private
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _serve(self):
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                auth = self.headers.get("authorization", "")
                outer.requests.append({"method": self.command, "path": self.path, "auth": auth,
                                       "body": json.loads(raw) if raw else None})
                code, doc = outer.answer(self.command, self.path, auth, outer.requests[-1]["body"])
                data = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = _serve

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def answer(self, method, path, auth, body):
        if auth != f"Bearer {TOKEN}":
            return 401, {"message": "Bad credentials"}
        if path == "/user":
            return 200, {"login": "octo", "id": 4242, "name": "Octo Cat"}
        if path == "/repos/octo/shop" and method == "GET":
            return 200, {"name": "shop", "full_name": "octo/shop", "owner": {"login": "octo"},
                         "private": self.private, "default_branch": "main", "html_url": "https://github.com/octo/shop",
                         "permissions": {"push": self.can_push, "pull": True}}
        if path == "/repos/octo/shop/pulls" and method == "POST":
            n = len(self.pulls) + 1
            self.pulls[n] = {**body, "number": n, "state": "open", "merged_at": None}
            return 201, {"number": n, "html_url": f"https://github.com/octo/shop/pull/{n}"}
        if path.startswith("/repos/octo/shop/pulls/") and method == "PATCH":
            n = int(path.rsplit("/", 1)[1])
            self.pulls[n].update(body)
            return 200, {"number": n}
        if path.startswith("/repos/octo/shop/pulls/") and method == "GET":
            n = int(path.rsplit("/", 1)[1])
            return (200, self.pulls[n]) if n in self.pulls else (404, {"message": "Not Found"})
        return 404, {"message": "Not Found"}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def no_problems(_root):
    return {"findings": []}


@unittest.skipUnless(HAVE_GIT, "git 2.31 or newer not installed")
class Base(unittest.TestCase):
    can_push = True

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-github-")
        self.old_home = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        self.saved_tok = os.environ.pop(github.ENV_NAME, None)
        self.kr = github.keys._keyring
        github.keys._keyring = lambda: None
        github._loaded.clear()
        self.gh = FakeGitHub(can_push=self.can_push)
        self.old = (github.API, github.GIT_HOST)
        github.API = self.gh.url
        # The stand-in for github.com: a folder of bare repositories, octo/shop.git with one commit on main.
        self.remotes = os.path.join(self.tmp, "remotes")
        self.bare = os.path.join(self.remotes, "octo", "shop.git")
        os.makedirs(self.bare)
        git(self.bare, "init", "-q", "--bare", "-b", "main")
        seed = os.path.join(self.tmp, "seed")
        os.makedirs(seed)
        git(seed, "init", "-q", "-b", "main")
        with open(os.path.join(seed, "app.py"), "w") as f:
            f.write("print('hello')\n")
        with open(os.path.join(seed, "README.md"), "w") as f:
            f.write("# Shop\n")
        git(seed, "add", "-A")
        git(seed, "-c", "user.name=Seed", "-c", "user.email=seed@example.com", "commit", "-q", "-m", "first")
        git(seed, "push", "-q", self.bare, "main")
        github.GIT_HOST = self.remotes
        self.parent = os.path.join(self.tmp, "work")
        os.makedirs(self.parent)
        self.runs = []
        real_run = subprocess.run

        def spy(args, *a, **kw):
            self.runs.append({"args": list(args), "env": dict(kw.get("env") or {})})
            return real_run(args, *a, **kw)
        self.real_run = real_run
        github.subprocess.run = spy

    def tearDown(self):
        github.subprocess.run = self.real_run
        github.API, github.GIT_HOST = self.old
        github.keys._keyring = self.kr
        self.gh.close()
        os.environ.pop(github.ENV_NAME, None)
        if self.saved_tok is not None:
            os.environ[github.ENV_NAME] = self.saved_tok
        if self.old_home is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old_home
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_repo(self):
        github.connect(TOKEN)
        folder, info = github.clone("https://github.com/octo/shop", self.parent)
        self.project = {"id": "p1", "folder": folder, "name": "shop"}
        github.attach("p1", folder, info)
        self.folder = folder
        return folder

    def put(self, rel, text):
        full = os.path.join(self.folder, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:          # the same bytes on every system, whatever git does with line ends
            f.write(text.encode())

    def send(self, **extra):
        rv = github.review(self.project, goals=["Add a menu page"], checker=no_problems)
        # The clients send back the review's branch name: it holds the minute it was made, so a review at
        # 12:59 and a press at 13:00 must still name the same branch.
        return rv, github.send(self.project, {"confirm": True, "digest": rv["digest"], "branch": rv["branch"], **extra},
                               checker=no_problems, goals=["Add a menu page"])


class ParseTest(unittest.TestCase):
    def test_repo_forms(self):
        for raw in ("octo/shop", "https://github.com/octo/shop", "https://github.com/octo/shop.git",
                    "github.com/octo/shop/", "git@github.com:octo/shop.git"):
            if raw.startswith("github.com"):
                with self.assertRaises(BubsError):
                    github.parse_repo(raw)
                continue
            self.assertEqual(github.parse_repo(raw), ("octo", "shop"), raw)
        for bad in ("", "shop", "octo/shop/extra", "https://gitlab.com/octo/shop", "octo/..", "a b/c",
                    "octo/shop; rm -rf ~"):
            with self.assertRaises(BubsError, msg=bad):
                github.parse_repo(bad)

    def test_token_masked(self):
        self.assertNotIn(TOKEN, github.mask(f"remote: bad {TOKEN}"))
        self.assertNotIn("ghp_" + "a" * 36, github.mask("x ghp_" + "a" * 36))


class OpenAndReviewTest(Base):
    def test_clone_keeps_no_token_anywhere(self):
        folder = self.open_repo()
        self.assertTrue(os.path.isfile(os.path.join(folder, "app.py")))
        with open(os.path.join(folder, ".git", "config")) as f:
            self.assertNotIn(TOKEN, f.read())
        for r in self.runs:
            self.assertFalse(any(TOKEN in a for a in r["args"]), r["args"])
        clone = next(r for r in self.runs if "clone" in r["args"])
        self.assertIn("AUTHORIZATION: basic", clone["env"].get("GIT_CONFIG_VALUE_0", ""))
        self.assertNotIn(github.ENV_NAME, clone["env"])
        other = next(r for r in self.runs if "status" in r["args"] or "config" in r["args"])
        self.assertNotIn("GIT_CONFIG_VALUE_0", other["env"])      # the token only for commands that need it
        st = github.state(self.project)
        self.assertEqual((st["full_name"], st["branch"], st["changes"]), ("octo/shop", "main", 0))
        with self.assertRaises(BubsError):
            github.clone("octo/shop", self.parent)                 # the folder isn't empty now

    def test_review_shows_changes_and_changes_nothing(self):
        self.open_repo()
        self.put("app.py", "print('hello')\nprint('menu')\n")
        self.put("menu.html", "<h1>Menu</h1>\n<p>Tea</p>\n")
        os.remove(os.path.join(self.folder, "README.md"))
        self.put(".env", "STRIPE_KEY=sk_live_x\n")
        self.put("data/shop.db", "x")
        before = git(self.folder, "status", "--porcelain")
        rv = github.review(self.project, goals=["Add a menu page"], checker=no_problems)
        files = {f["path"]: f for f in rv["files"]}
        self.assertEqual(files["app.py"]["status"], "changed")
        self.assertEqual((files["app.py"]["added"], files["app.py"]["removed"]), (1, 0))
        self.assertEqual((files["menu.html"]["status"], files["menu.html"]["added"]), ("added", 2))
        self.assertEqual(files["README.md"]["status"], "deleted")
        self.assertEqual({x["path"]: x["why"] for x in rv["left_out"]},
                         {".env": "secret file", "data/shop.db": "local database"})
        self.assertTrue(rv["branch"].startswith("bubs/add-a-menu-page-"))
        self.assertEqual((rv["base"], rv["new_branch"], rv["update"]), ("main", True, False))
        self.assertIn("Add a menu page", rv["body"])
        self.assertTrue(rv["can_send"], rv["problems"])
        self.assertIn("public", rv["who_can_see"])
        self.assertEqual(git(self.folder, "status", "--porcelain"), before)
        self.assertEqual(git(self.folder, "rev-parse", "--abbrev-ref", "HEAD").strip(), "main")
        self.assertEqual(self.gh.pulls, {})
        d = github.file_diff(self.project, "app.py")
        self.assertIn("+print('menu')", d["diff"])
        with self.assertRaises(BubsError):
            github.file_diff(self.project, "../../etc/passwd")

    def test_windows_line_ends_are_not_every_line_changed(self):
        # Bubs' file tools write CRLF on Windows, where git's own setting (core.autocrlf, from the computer's
        # git settings) is what keeps that from counting as a change to every line. Bubs must keep it.
        self.open_repo()
        git(self.folder, "config", "core.autocrlf", "true")
        self.put("app.py", "print('hello')\r\nprint('menu')\r\n")
        rv = github.review(self.project, checker=no_problems)
        f = {x["path"]: x for x in rv["files"]}["app.py"]
        self.assertEqual((f["added"], f["removed"]), (1, 0))
        run = next(r for r in self.runs if "status" in r["args"])
        self.assertNotIn("GIT_CONFIG_NOSYSTEM", run["env"])

    def test_nothing_to_send(self):
        self.open_repo()
        rv = github.review(self.project, checker=no_problems)
        self.assertFalse(rv["can_send"])
        self.assertIn("There are no changes to send yet.", rv["problems"])


class SendTest(Base):
    def test_send_needs_press_and_matching_review(self):
        self.open_repo()
        self.put("menu.html", "<h1>Menu</h1>\n")
        rv = github.review(self.project, checker=no_problems)
        with self.assertRaises(BubsError):
            github.send(self.project, {"digest": rv["digest"]}, checker=no_problems)
        self.put("menu.html", "<h1>Menu, changed after the review</h1>\n")
        with self.assertRaises(BubsError) as e:
            github.send(self.project, {"confirm": True, "digest": rv["digest"]}, checker=no_problems)
        self.assertIn("changed since you looked", str(e.exception))
        self.assertEqual(self.gh.pulls, {})
        self.assertEqual(git(self.folder, "rev-parse", "--abbrev-ref", "HEAD").strip(), "main")

    def test_send_opens_pr_on_own_branch_never_main(self):
        self.open_repo()
        self.put("menu.html", "<h1>Menu</h1>\n")
        self.put(".env", "SECRET=1\n")
        rv, out = self.send()
        self.assertEqual(out["kind"], "opened")
        br = rv["branch"]
        pr = self.gh.pulls[1]
        self.assertEqual((pr["head"], pr["base"]), (br, "main"))
        self.assertIn("menu.html", pr["body"])
        self.assertEqual(out["pr"]["url"], "https://github.com/octo/shop/pull/1")
        # main on "GitHub" is untouched, the branch is there, .env never went
        self.assertEqual(git(self.bare, "log", "--oneline", "main").count("\n"), 1)
        files = git(self.bare, "ls-tree", "-r", "--name-only", br).split()
        self.assertIn("menu.html", files)
        self.assertNotIn(".env", files)
        author = git(self.bare, "log", "-1", "--format=%an <%ae>", br).strip()
        self.assertEqual(author, "Octo Cat <4242+octo@users.noreply.github.com>")
        push = next(r for r in self.runs if "push" in r["args"])
        self.assertNotIn("--force", push["args"])
        self.assertFalse(any(TOKEN in a for a in push["args"]))
        self.assertTrue(any(a.startswith("HEAD:refs/heads/bubs/") for a in push["args"]))
        self.assertIn(".env", git(self.folder, "status", "--porcelain"))    # left in the folder, not sent
        # A second round of changes updates the same pull request instead of opening another.
        self.put("menu.html", "<h1>Menu</h1>\n<p>Coffee</p>\n")
        rv2, out2 = self.send()
        self.assertEqual((rv2["branch"], out2["kind"]), (br, "updated"))
        self.assertEqual(len(self.gh.pulls), 1)
        self.assertIn("Coffee", git(self.bare, "show", f"{br}:menu.html"))
        rec = github.link("p1")
        self.assertEqual(rec["prs"][0]["pressed_by"], "person")
        self.assertNotIn(TOKEN, json.dumps(rec))

    def test_second_send_refreshes_bubs_own_description(self):
        self.open_repo()
        self.put("menu.html", "<h1>Menu</h1>\n")
        self.send()
        self.assertNotIn("about.html", self.gh.pulls[1]["body"])
        self.put("about.html", "<h1>About</h1>\n")
        self.put("menu.html", "<h1>Menu</h1>\n<p>Tea</p>\n")
        rv = github.review(self.project, goals=["Add an about page"], checker=no_problems)
        self.assertTrue(rv["update"])
        github.send(self.project, {"confirm": True, "digest": rv["digest"], "branch": rv["branch"]},
                    checker=no_problems, goals=["Add an about page"])
        body = self.gh.pulls[1]["body"]
        self.assertIn("`about.html` (added)", body)
        self.assertIn("`menu.html` (added)", body)      # still new for the pull request as a whole
        self.assertIn("Add a menu page", body)
        self.assertIn("Add an about page", body)
        self.assertEqual(github.link("p1")["prs"][0]["body"], body)

    def test_a_description_the_person_wrote_is_kept(self):
        self.open_repo()
        self.put("menu.html", "<h1>Menu</h1>\n")
        rv = github.review(self.project, body="My own words", checker=no_problems)
        github.send(self.project, {"confirm": True, "digest": rv["digest"], "branch": rv["branch"],
                                   "body": "My own words"}, checker=no_problems)
        self.put("menu.html", "<h1>Menu</h1>\n<p>Tea</p>\n")
        rv2 = github.review(self.project, checker=no_problems)
        self.assertEqual(rv2["body"], "My own words")
        github.send(self.project, {"confirm": True, "digest": rv2["digest"], "branch": rv2["branch"]},
                    checker=no_problems)
        self.assertEqual(self.gh.pulls[1]["body"], "My own words")
        self.assertFalse(any(r["method"] == "PATCH" for r in self.gh.requests))

    def test_hand_made_changes_say_so(self):
        self.open_repo()
        self.put("menu.html", "<h1>Menu</h1>\n")
        rv = github.review(self.project, checker=no_problems)
        self.assertIn("made directly in the project folder", rv["body"])
        self.assertNotIn("(changes made in Bubs)", rv["body"])

    def test_press_after_the_minute_changes_still_matches(self):
        self.open_repo()
        self.put("menu.html", "x\n")
        real = github.time.strftime
        github.time.strftime = lambda fmt, *a: "01011259"
        try:
            rv = github.review(self.project, checker=no_problems)
        finally:
            github.time.strftime = lambda fmt, *a: "01011300"
        try:
            out = github.send(self.project, {"confirm": True, "digest": rv["digest"], "branch": rv["branch"]},
                              checker=no_problems)
        finally:
            github.time.strftime = real
        self.assertEqual(out["branch"], rv["branch"])
        self.assertTrue(rv["branch"].endswith("-01011259"))

    def test_security_fix_locks_send_until_named(self):
        self.open_repo()
        self.put("app.py", "KEY='x'\n")

        def finds(_root):
            return {"findings": [{"level": "fix", "title": "Key in code", "file": "app.py", "line": 1}]}
        rv = github.review(self.project, checker=finds)
        self.assertFalse(rv["can_send"])
        with self.assertRaises(BubsError):
            github.send(self.project, {"confirm": True, "digest": rv["digest"], "branch": rv["branch"]}, checker=finds)
        out = github.send(self.project, {"confirm": True, "digest": rv["digest"], "branch": rv["branch"], "send_anyway": ["f1"]},
                          checker=finds)
        self.assertEqual(out["kind"], "opened")
        self.assertEqual(github.link("p1")["prs"][0]["send_anyway"], ["f1"])

    def test_repository_hooks_never_run(self):
        self.open_repo()
        mark = os.path.join(self.tmp, "hook-ran")
        hook = os.path.join(self.folder, ".git", "hooks", "pre-commit")
        with open(hook, "w") as f:
            f.write(f"#!/bin/sh\ntouch '{mark}'\n")
        os.chmod(hook, 0o755)
        self.put("menu.html", "x\n")
        self.send()
        self.assertFalse(os.path.exists(mark))

    def test_odd_git_settings_are_refused(self):
        self.open_repo()
        git(self.folder, "config", "core.hooksPath", self.tmp)
        self.put("menu.html", "x\n")
        with self.assertRaises(BubsError) as e:
            github.review(self.project, checker=no_problems)
        self.assertIn("core.hookspath", str(e.exception).lower())
        git(self.folder, "config", "--unset", "core.hooksPath")
        git(self.folder, "config", "filter.x.clean", "touch /tmp/owned")
        with self.assertRaises(BubsError):
            github.review(self.project, checker=no_problems)

    def test_push_goes_to_the_computed_address_not_origin(self):
        self.open_repo()
        elsewhere = os.path.join(self.tmp, "elsewhere.git")
        git(self.tmp, "init", "-q", "--bare", elsewhere)
        git(self.folder, "remote", "set-url", "origin", elsewhere)
        self.put("menu.html", "x\n")
        rv, _ = self.send()
        self.assertIn(rv["branch"], git(self.bare, "branch", "--list", "bubs/*"))
        self.assertEqual(git(elsewhere, "branch", "--list"), "")

    def test_get_latest_after_merge(self):
        self.open_repo()
        self.put("menu.html", "x\n")
        self.put("wip.txt", "not sent\n")
        rv = github.review(self.project, checker=no_problems)
        os.remove(os.path.join(self.folder, "wip.txt"))
        rv, _ = self.send()
        self.put("later.txt", "unsent\n")
        with self.assertRaises(BubsError) as e:
            github.get_latest(self.project, {"confirm": True})
        self.assertIn("haven't been sent", str(e.exception))
        os.remove(os.path.join(self.folder, "later.txt"))
        # The pull request is merged on "GitHub".
        other = os.path.join(self.tmp, "other")
        git(self.tmp, "clone", "-q", self.bare, other)
        git(other, "-c", "user.name=M", "-c", "user.email=m@example.com", "merge", "-q", "--no-ff", "-m", "merge",
            f"origin/{rv['branch']}")
        git(other, "push", "-q", "origin", "main")
        self.gh.pulls[1].update(state="closed", merged_at="2027-01-01T00:00:00Z")
        st = github.state(self.project, refresh=True)
        self.assertEqual(st["prs"][0]["state"], "merged")
        rv2 = github.review(self.project, checker=no_problems)
        self.assertTrue(any("was merged" in p for p in rv2["problems"]))
        with self.assertRaises(BubsError):
            github.get_latest(self.project, {})
        out = github.get_latest(self.project, {"confirm": True})
        self.assertEqual(out["branch"], "main")
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "menu.html")))


class NoPushAccessTest(Base):
    can_push = False

    def test_cant_send_without_write_access(self):
        self.open_repo()
        self.put("menu.html", "x\n")
        rv = github.review(self.project, checker=no_problems)
        self.assertFalse(rv["can_send"])
        self.assertTrue(any("can't push" in p for p in rv["problems"]))


class NoRoleCanSendTest(Base):
    def test_no_tool_reaches_github_and_git_folder_is_closed(self):
        from bubs_core import tools as T
        from bubs_core.db import Database
        from bubs_core.memory import MemoryStore
        folder = self.open_repo()
        db = Database(os.path.join(self.tmp, "b.db"))
        reg = T.builtin(T.Registry(db, "full", approver=lambda t, a: True), folder, MemoryStore(db))
        for name in reg.tools:
            self.assertNotRegex(name.lower(), r"github|pull|push|commit|git")
        import inspect
        from bubs_core import mcp_server
        self.assertNotIn("github", inspect.getsource(mcp_server))
        for path in (".git/hooks/pre-commit", ".git/config", "sub/../.git/config", ".GIT/config"):
            with self.assertRaises(PermissionError, msg=path):
                reg.tools["write_file"].fn(path, "x")
        os.symlink(os.path.join(folder, ".git"), os.path.join(folder, "g"))
        with self.assertRaises(PermissionError):
            reg.tools["write_file"].fn("g/config", "x")
        with self.assertRaises(PermissionError):
            reg.tools["delete_file"].fn(".git/HEAD")


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class WebTest(Base):
    def setUp(self):
        super().setUp()
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def test_open_review_send_over_the_api(self):
        r = self.c.post("/api/github/token", json={"token": TOKEN}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn(TOKEN, r.text)
        acc = self.c.get("/api/github", headers=self.h)
        self.assertNotIn(TOKEN, acc.text)
        self.assertEqual(acc.json()["account"], "octo")
        r = self.c.post("/api/github/open", json={"repo": "octo/shop", "parent": self.parent}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        pid = r.json()["project"]["id"]
        folder = r.json()["project"]["folder"]
        with open(os.path.join(folder, "menu.html"), "w") as f:
            f.write("<h1>Menu</h1>\n")
        rv = self.c.post(f"/api/projects/{pid}/github/review", json={"title": "Add menu"}, headers=self.h).json()
        self.assertNotIn("_root", rv)
        self.assertEqual(rv["title"], "Add menu")
        r = self.c.post(f"/api/projects/{pid}/github/send", json={"digest": rv["digest"]}, headers=self.h)
        self.assertEqual(r.status_code, 400)
        r = self.c.post(f"/api/projects/{pid}/github/send",
                                json={"confirm": True, "digest": rv["digest"], "title": "Add menu", "branch": rv["branch"]},
                        headers=self.h)
        if not rv["security"]["available"]:
            self.assertEqual(r.status_code, 400)
            return
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["pr"]["number"], 1)
        st = self.c.get(f"/api/projects/{pid}/github", headers=self.h).json()
        self.assertEqual(st["prs"][0]["number"], 1)

    def test_person_only(self):
        only_token = {"x-bubs-token": "t0k"}
        for method, path in (("post", "/api/github/token"), ("post", "/api/github/open"),
                             ("post", "/api/projects/abc/github/send"), ("post", "/api/projects/abc/github/latest")):
            r = getattr(self.c, method)(path, json={}, headers=only_token)
            self.assertEqual(r.status_code, 403, path)


if __name__ == "__main__":
    unittest.main()
