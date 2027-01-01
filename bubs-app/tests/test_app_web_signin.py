"""How the web page signs in (2.0.0b41): no secret in the page, one-time codes, a signed cookie."""
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

import app_helpers  # noqa: F401

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False
try:
    import uvicorn  # noqa: F401
    HAVE_UVICORN = True
except ImportError:
    HAVE_UVICORN = False

WEB = {"x-bubs-web": "1"}


@unittest.skipUnless(HAVE_WEB, "needs fastapi")
class WebSignInTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-signin-")
        self.env = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        self.env.start()
        from bubs_app import server
        self.server = server
        self.app = server.create_app(token="t0k-" + "x" * 30, person="p3rson-" + "y" * 30)
        self.c = TestClient(self.app)

    def tearDown(self):
        self.app.state.bubs.close()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def code(self):
        r = self.c.post("/api/web/code", headers={"x-bubs-token": self.app.state.token,
                                                 "x-bubs-person": self.app.state.person})
        self.assertEqual(r.status_code, 200)
        return r.json()["code"]

    def test_page_holds_no_token_and_api_needs_sign_in(self):
        page = self.c.get("/").text
        self.assertNotIn(self.app.state.token, page)
        self.assertEqual(self.c.get("/api/status", headers=WEB).status_code, 401)
        self.assertEqual(self.c.post("/api/web/code").status_code, 401)     # minting a code needs the token

    def test_code_gives_a_cookie_once(self):
        code = self.code()
        r = self.c.post("/web/session", json={"code": code}, headers=WEB)
        self.assertEqual(r.status_code, 200)
        cookie = r.headers["set-cookie"].lower()
        for part in ("httponly", "samesite=strict", "path=/"):
            self.assertIn(part, cookie)
        self.assertEqual(self.c.get("/api/status", headers=WEB).status_code, 200)
        # the cookie alone, without the page's header, isn't enough (a form from another site can't add it)
        self.assertEqual(self.c.get("/api/status").status_code, 401)
        fresh = TestClient(self.app)
        self.assertEqual(fresh.post("/web/session", json={"code": code}, headers=WEB).status_code, 401)

    def test_code_expires(self):
        code = self.app.state.web_codes.mint(seconds=-1)
        self.assertEqual(self.c.post("/web/session", json={"code": code}, headers=WEB).status_code, 401)

    def test_pasted_token_and_wrong_token(self):
        self.assertEqual(self.c.post("/web/session", json={"token": "nope"}, headers=WEB).status_code, 401)
        self.assertEqual(self.c.post("/web/session", json={"token": self.app.state.token}).status_code, 400)
        r = self.c.post("/web/session", json={"token": " " + self.app.state.token + "\n"}, headers=WEB)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get("/api/status", headers=WEB).status_code, 200)

    def test_cookie_is_signed_by_the_token_and_ages_out(self):
        s, tok = self.server, self.app.state.token
        good = s.web_cookie(tok)
        self.assertTrue(s.web_cookie_ok(tok, good))
        self.assertFalse(s.web_cookie_ok("another-token", good))         # a rotated token ends every sign-in
        self.assertFalse(s.web_cookie_ok(tok, good[:-1] + ("0" if good[-1] != "0" else "1")))
        old = s.web_cookie(tok, time.time() - 31 * 86400)
        self.assertFalse(s.web_cookie_ok(tok, old))
        for junk in ("", "x", "1.", ".abc", None):
            self.assertFalse(s.web_cookie_ok(tok, junk))

    def test_sign_out(self):
        self.c.post("/web/session", json={"code": self.code()}, headers=WEB)
        self.assertEqual(self.c.post("/web/signout", headers=WEB).status_code, 200)
        self.assertEqual(self.c.get("/api/status", headers=WEB).status_code, 401)

    def test_token_header_still_works_for_scripts_desktop_and_mcp(self):
        self.assertEqual(self.c.get("/api/status", headers={"x-bubs-token": self.app.state.token}).status_code, 200)

    def test_codes_are_bounded(self):
        codes = self.app.state.web_codes
        for _ in range(80):
            codes.mint()
        self.assertLessEqual(len(codes.codes), 51)


@unittest.skipUnless(HAVE_WEB and HAVE_UVICORN, "needs fastapi and uvicorn")
class OpenSignsInTest(unittest.TestCase):
    """`bubs-app open` against a real running app: the browser gets a working one-time code."""

    def test_open_link_signs_in(self):
        import socket
        import uvicorn
        from bubs_app import server
        from bubs_core import cli
        from bubs_core import service as svc
        tmp = tempfile.mkdtemp(prefix="bubs-open-")
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}):
            app = server.create_app(token=svc.api_token(), person=svc.person_key())
            with socket.socket() as so:
                so.bind(("127.0.0.1", 0))
                port = so.getsockname()[1]
            srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
            t = threading.Thread(target=srv.run, daemon=True)
            t.start()
            self.addCleanup(app.state.bubs.close)
            try:
                for _ in range(100):
                    if cli.running(port, timeout=0.2):
                        break
                    time.sleep(0.05)
                opened = []
                import argparse
                self.assertEqual(cli._open(argparse.Namespace(port=port), lambda *_: None, opener=opened.append), 0)
                url = opened[0]
                self.assertIn("/#code=", url)
                code = url.split("#code=", 1)[1]
                c = TestClient(app)
                self.assertEqual(c.post("/web/session", json={"code": code}, headers=WEB).status_code, 200)
                self.assertEqual(c.get("/api/status", headers=WEB).status_code, 200)
            finally:
                srv.should_exit = True
                t.join(5)


if __name__ == "__main__":
    unittest.main()
