"""2.0.0b30: projects (chats that share a folder, permissions and one knowledge base), replies to one
teammate's message, and voice input (speech to text on this computer or through the provider)."""
import base64
import io
import json
import os
import shutil
import tempfile
import time
import unittest
import wave
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import BubsError
from bubs_core import projects as P
from bubs_core import voice as V

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):
    HAVE_WEB = False


def wav(seconds=1.0, rate=16000, width=2, channels=1):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(b"\0" * int(seconds * rate) * width * channels)
    return base64.b64encode(buf.getvalue()).decode()


class PermissionsTest(unittest.TestCase):
    def test_known_keys_only(self):
        self.assertEqual(P.check_permissions(None), {})
        self.assertEqual(P.check_permissions({"save_files": True, "run_check": False, "run_check_ask": "run"}),
                         {"save_files": True, "run_check": False, "run_check_ask": "run"})
        for bad in [[], {"delete_files": True}, {"save_files": "yes"}, {"run_check_ask": "always"}]:
            with self.subTest(bad=bad), self.assertRaises(BubsError):
                P.check_permissions(bad)


class VoiceAudioTest(unittest.TestCase):
    def test_wav_checks(self):
        self.assertTrue(V.check_wav(wav(1.0)))
        self.assertTrue(V.check_wav(wav(1.0, channels=2)))
        for bad, why in [("", "no audio"), ("not base64!", "WAV"), (base64.b64encode(b"hello").decode(), "WAV"),
                         (wav(1.0, rate=44100), "16 kHz"), (wav(1.0, width=1), "16 kHz"), (wav(0.1), "too short"),
                         (wav(V.MAX_SECONDS + 5), "too long")]:
            with self.subTest(why=why), self.assertRaises(BubsError) as cm:
                V.check_wav(bad)
            self.assertIn(why, str(cm.exception))

    def test_provider_needs_a_key(self):
        with mock.patch.object(V.keys, "get", return_value=None), self.assertRaises(BubsError) as cm:
            V.transcribe({"voice": "provider", "voice_provider": "openai"}, wav())
        self.assertIn("needs a openai key", str(cm.exception))

    def test_openai_request(self):
        seen = {}

        class R:
            def __init__(self, req, timeout):
                seen.update(url=req.full_url, headers=dict(req.headers), body=req.data)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"text": " hello there "}).encode()
        with mock.patch.object(V.keys, "get", return_value="sk-test"):
            out = V.transcribe({"voice": "provider", "voice_provider": "openai"}, wav(), opener=R)
        self.assertEqual(out, {"text": "hello there", "mode": "provider"})
        self.assertTrue(seen["url"].endswith("/audio/transcriptions"))
        self.assertIn(b"gpt-4o-mini-transcribe", seen["body"])
        self.assertEqual(seen["headers"]["Authorization"], "Bearer sk-test")

    def test_gemini_request(self):
        seen = {}

        class R:
            def __init__(self, req, timeout):
                seen.update(url=req.full_url, body=json.loads(req.data))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"candidates": [{"content": {"parts": [{"text": "namaste"}]}}]}).encode()
        with mock.patch.object(V.keys, "get", return_value="g-test"):
            out = V.transcribe({"voice": "provider", "voice_provider": "gemini"}, wav(), opener=R)
        self.assertEqual(out["text"], "namaste")
        self.assertIn(":generateContent", seen["url"])
        self.assertEqual(seen["body"]["contents"][0]["parts"][1]["inline_data"]["mime_type"], "audio/wav")

    def test_local_without_the_model_says_so(self):
        tmp = tempfile.mkdtemp()
        try:
            with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}), mock.patch.object(V, "local_available", return_value=True), \
                    self.assertRaises(BubsError) as cm:
                V.transcribe({"voice": "local"}, wav())
            self.assertIn("isn't downloaded", str(cm.exception))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_download_checks_the_checksum(self):
        tmp = tempfile.mkdtemp()

        class R:
            def __init__(self, req, timeout):
                self.left = [b"x" * 1000]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return self.left.pop() if self.left else b""
        try:
            with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}):
                V.download(opener=R)
                for _ in range(100):
                    if not V.status({})["local"]["downloading"]:
                        break
                    time.sleep(0.02)
                st = V.status({})
                self.assertFalse(st["local"]["model_ready"])
                self.assertIn("checksum", st["local"]["error"])
                self.assertEqual([f for f in os.listdir(os.path.join(tmp, "models"))], [])   # no partial file left
        finally:
            V._state.update(downloading=False, done=0, error=None)
            shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class ProjectsAppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-proj-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def tearDown(self):
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, method, path, status=200, **kw):
        r = getattr(self.c, method)(path, headers=self.h, **kw)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def wait(self, rid):
        for _ in range(200):
            if not self.b.orch.run_lock.locked() and self.call("get", f"/api/runs/{rid}").get("status") not in ("running", "starting"):
                return
            time.sleep(0.05)

    def test_project_setup_and_knowledge(self):
        folder = os.path.join(self.tmp, "cafe")
        p = self.call("post", "/api/projects", json={"name": "Cafe", "folder": folder,
                                                       "permissions": {"save_files": True, "run_check": True, "run_check_ask": "never"}})
        self.assertEqual(p["folder"], os.path.realpath(folder))
        self.assertEqual(p["permissions"]["run_check_ask"], "never")
        self.call("post", "/api/projects", 400, json={"name": ""})
        self.call("post", "/api/projects", 400, json={"name": "x", "folder": "/"})
        self.call("post", "/api/projects", 400, json={"name": "x", "permissions": {"delete": True}})
        k = self.call("post", f"/api/projects/{p['id']}/knowledge", json={"kind": "note", "body": "Opening hours 8 to 6\nClosed Mondays"})
        self.assertEqual(k["title"], "Opening hours 8 to 6")
        self.call("post", f"/api/projects/{p['id']}/knowledge", 400, json={"kind": "note", "body": "  "})
        got = self.call("get", f"/api/projects/{p['id']}")
        self.assertEqual(len(got["knowledge"]), 1)
        lst = self.call("get", "/api/projects")
        self.assertEqual(lst[0]["items"], 1)
        u = self.call("patch", f"/api/projects/{p['id']}", json={"name": "Cafe Two", "permissions": {"save_files": False}})
        self.assertEqual(u["name"], "Cafe Two")
        self.assertEqual(u["permissions"], {"save_files": False, "run_check": True, "run_check_ask": "never"})
        self.call("delete", f"/api/projects/{p['id']}/knowledge/{k['id']}")
        self.call("delete", f"/api/projects/{p['id']}/knowledge/{k['id']}", 400)
        self.call("delete", f"/api/projects/{p['id']}")
        self.call("get", f"/api/projects/{p['id']}", 400)

    def test_a_chat_in_a_project_uses_its_folder_knowledge_and_saves(self):
        folder = os.path.join(self.tmp, "shop")
        p = self.call("post", "/api/projects", json={"name": "Shop", "folder": folder, "permissions": {"save_files": True}})
        self.call("post", f"/api/projects/{p['id']}/knowledge", json={"kind": "note", "body": "Brand colour is teal"})
        seen = {}
        real = self.b.orch.plan

        def spy(goal, **kw):
            seen["docs"] = kw.get("docs")
            return real(goal, **kw)
        with mock.patch.object(self.b.orch, "plan", side_effect=spy):
            rid = self.call("post", "/api/runs", json={"goal": "Make a price list", "project": p["id"]})["id"]
        self.wait(rid)
        self.assertEqual(seen["docs"][0]["name"], "Project knowledge - Shop.md")
        self.assertIn("Brand colour is teal", seen["docs"][0]["text"])
        self.assertEqual(self.b.tools.workspace, os.path.realpath(folder))
        runs = self.call("get", "/api/runs")
        self.assertEqual(runs[0]["project"], p["id"])
        self.assertEqual(runs[0]["workspace"], os.path.realpath(folder))
        self.call("post", "/api/runs", 400, json={"goal": "x", "project": "0" * 12})

    def test_a_reply_is_about_one_message(self):
        rid = self.call("post", "/api/runs", json={"goal": "Write a menu"})["id"]
        self.wait(rid)
        run = self.call("get", f"/api/runs/{rid}")
        task = json.loads(run["plan_json"])["tasks"][0]["id"]
        seen = {}
        real = self.b.orch.plan

        def spy(goal, **kw):
            seen.update(docs=kw.get("docs"), after=kw.get("after"))
            return real(goal, **kw)
        with mock.patch.object(self.b.orch, "plan", side_effect=spy):
            rid2 = self.call("post", "/api/runs", json={"goal": "Make it shorter", "reply_to": {"run": rid, "task": task}})["id"]
        self.wait(rid2)
        self.assertEqual(seen["after"], rid)
        self.assertEqual(seen["docs"][0]["name"], "The part this reply is about.md")
        mine = next(r for r in self.call("get", "/api/runs") if r["id"] == rid2)
        self.assertEqual((mine["reply_run"], mine["reply_task"]), (rid, task))
        self.call("post", "/api/runs", 400, json={"goal": "x", "reply_to": {"run": rid}})
        self.call("post", "/api/runs", 400, json={"goal": "x", "reply_to": {"run": rid, "task": "nope"}})

    def test_voice_endpoints(self):
        st = self.call("get", "/api/voice")
        self.assertEqual(st["mode"], "local")
        self.assertIn("model_mb", st["local"])
        self.assertNotIn("sk-", json.dumps(st))
        self.call("post", "/api/transcribe", 400, json={"audio": "", "mode": "local"})
        self.call("post", "/api/transcribe", 400, json={"audio": wav(), "mode": "elsewhere"})
        self.call("put", "/api/settings", 400, json={"voice": "cloud"})
        self.call("put", "/api/settings", json={"voice": "provider", "voice_provider": "gemini"})
        self.assertEqual(self.call("get", "/api/voice")["provider"]["name"], "gemini")


if __name__ == "__main__":
    unittest.main()
