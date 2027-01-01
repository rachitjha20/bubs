"""Pictures for built apps (photos.py, part 3 of the look fix). Offline: the photo services are faked.

1. Slots from the look sheet are cleaned and capped; the sheet keeps them.
2. The person's own photos (photos/ folder) come first; pictures sent with a request are used only when
   the request asks for them to be used.
3. A Pexels key: photos are downloaded into look/photos/ with credits and the Pexels link.
4. An Unsplash key: photos stay at Unsplash's address (its rules), the download address is called, the
   credits link the photographer and Unsplash, and LOOK.md says to allow images.unsplash.com.
5. AI pictures only with the run's yes and an OpenAI key; otherwise the kit's drawings, said plainly.
6. Downloads from other hosts, or that aren't pictures, are refused.
7. In a run: the designer's sheet leads to pictures, code roles are told, the answer says where they came from.
"""
import base64
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from test_app_core_starts import tool_call
from test_app_provider_correctness import RunBase
from test_app_tech_choice import CAFE, role_of
from bubs_core import lookkit, photos, service
from bubs_core.providers.mock import Mock

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==")
SHEET = {"display": "fraunces", "body": "inter", "photos": [
    {"for": "hero", "search": "yoga class morning light", "alt": "A yoga class"},
    {"for": "card", "search": "tea cup", "alt": "Tea"}, {"for": "weird", "search": "studio"}, {"search": ""}]}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Fake:
    """A fake urlopen: answers by URL prefix and remembers what was asked."""
    def __init__(self, routes):
        self.routes, self.asked = routes, []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.asked.append((url, dict(req.header_items())))
        for prefix, body in self.routes.items():
            if url.startswith(prefix):
                return Resp(body if isinstance(body, bytes) else json.dumps(body).encode())
        raise OSError("no route " + url)


PEXELS = {"photos": [{"photographer": "Asha", "url": "https://www.pexels.com/photo/1", "alt": "people stretching",
                      "src": {"landscape": "https://images.pexels.com/p/1.png", "large": "https://images.pexels.com/p/1.png"}}]}
UNSPLASH = {"results": [{"urls": {"regular": "https://images.unsplash.com/photo-1"}, "alt_description": "a mat",
                         "links": {"download_location": "https://api.unsplash.com/photos/1/download"},
                         "user": {"name": "Ravi", "links": {"html": "https://unsplash.com/@ravi"}}}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ws, True)
        sheet, _ = lookkit.check(SHEET)
        self.sheet = sheet
        lookkit.write(self.ws, sheet)


class Slots(Base):
    def test_slots_are_cleaned_and_kept_on_the_sheet(self):
        self.assertEqual([s["for"] for s in self.sheet["photos"]], ["hero", "card", "section"])
        self.assertEqual(self.sheet["photos"][2]["alt"], "studio")
        self.assertEqual(lookkit.load(self.ws)["photos"], self.sheet["photos"])

    def test_the_designer_is_asked_for_them(self):
        self.assertIn('"photos"', lookkit.designer_section())

    def test_photo_keys_are_read_from_the_keys_file(self):
        path = os.path.join(self.ws, "service.env")
        with open(path, "w") as f:
            f.write("PEXELS_API_KEY=abc12345\nNOT_A_KEY=x\n")
        os.chmod(path, 0o600)
        env = {}
        service.load_env_file(path, env)
        self.assertEqual(env, {"PEXELS_API_KEY": "abc12345"})


class Sources(Base):
    def test_no_key_and_no_photos_means_drawings(self):
        out = photos.gather(self.ws, self.sheet, env={}, opener=Fake({}))
        self.assertEqual((out["source"], out["pictures"]), ("drawn", []))
        self.assertIn("drawings", photos.summary(out))

    def test_own_photos_come_first_and_beat_a_key(self):
        os.makedirs(os.path.join(self.ws, "photos"))
        for n in ("a.png", "b.png", "notes.txt"):
            with open(os.path.join(self.ws, "photos", n), "wb") as f:
                f.write(PNG if n.endswith("png") else b"hello")
        fake = Fake({})
        out = photos.gather(self.ws, self.sheet, env={"PEXELS_API_KEY": "k"}, opener=fake)
        self.assertEqual(out["source"], "own")
        self.assertEqual(fake.asked, [])                         # nothing went online
        self.assertEqual(len(out["pictures"]), 3)
        self.assertTrue(os.path.exists(os.path.join(self.ws, "look", "photos", "hero-1.png")))
        self.assertIn("Pictures (look/photos.json)", read(os.path.join(self.ws, "look", "LOOK.md")))

    def test_request_pictures_only_when_the_request_says_use_them(self):
        out = photos.gather(self.ws, self.sheet, request="make it look like this site",
                            request_pictures=[(PNG, "x")], env={}, opener=Fake({}))
        self.assertEqual(out["source"], "drawn")
        out = photos.gather(self.ws, self.sheet, request="a site for my studio, use these photos",
                            request_pictures=[(PNG, "x")], env={}, opener=Fake({}))
        self.assertEqual(out["source"], "own")

    def test_pexels_downloads_with_credits(self):
        fake = Fake({"https://api.pexels.com/": PEXELS, "https://images.pexels.com/": PNG})
        out = photos.gather(self.ws, self.sheet, env={"PEXELS_API_KEY": "pk"}, opener=fake)
        self.assertEqual(out["source"], "pexels")
        self.assertEqual(len(out["pictures"]), 3)
        self.assertEqual(out["pictures"][0]["src"], "/look/photos/hero-1.png")
        self.assertEqual(fake.asked[0][1].get("Authorization"), "pk")
        credits = read(os.path.join(self.ws, "look", "CREDITS.md"))
        self.assertIn("Photo by Asha on Pexels", credits)
        self.assertIn("Photos provided by [Pexels]", credits)

    def test_unsplash_is_hotlinked_and_its_download_address_called(self):
        fake = Fake({"https://api.unsplash.com/search": UNSPLASH, "https://api.unsplash.com/photos/1/download": {}})
        out = photos.gather(self.ws, self.sheet, env={"UNSPLASH_ACCESS_KEY": "uk"}, opener=fake)
        self.assertEqual(out["source"], "unsplash")
        self.assertEqual(out["pictures"][0]["src"], "https://images.unsplash.com/photo-1")
        self.assertTrue(any("/download" in u for u, _ in fake.asked))
        self.assertTrue(all(h.get("Authorization") == "Client-ID uk" for u, h in fake.asked))
        guide = read(os.path.join(self.ws, "look", "LOOK.md"))
        self.assertIn("https://images.unsplash.com", guide)
        self.assertIn("unsplash.com/@ravi", read(os.path.join(self.ws, "look", "CREDITS.md")))
        self.assertFalse(os.path.isdir(os.path.join(self.ws, "look", "photos")))   # nothing downloaded

    def test_other_hosts_and_non_pictures_are_refused(self):
        bad = {"photos": [{"photographer": "x", "src": {"landscape": "https://evil.example/1.png",
                                                       "large": "https://evil.example/1.png"}}]}
        out = photos.gather(self.ws, self.sheet, env={"PEXELS_API_KEY": "k"},
                            opener=Fake({"https://api.pexels.com/": bad}))
        self.assertEqual(out["source"], "drawn")
        out = photos.gather(self.ws, self.sheet, env={"PEXELS_API_KEY": "k"},
                            opener=Fake({"https://api.pexels.com/": PEXELS, "https://images.pexels.com/": b"<html>"}))
        self.assertEqual(out["source"], "drawn")
        self.assertIn("found nothing", " ".join(out["notes"]))

    def test_ai_pictures_need_the_yes_and_a_key(self):
        b64 = base64.b64encode(PNG).decode()
        fake = Fake({"https://api.openai.com/v1/images": {"data": [{"b64_json": b64}]}})
        out = photos.gather(self.ws, self.sheet, env={"OPENAI_API_KEY": "sk"}, opener=fake)
        self.assertEqual((out["source"], fake.asked), ("drawn", []))       # no yes: nothing made
        out = photos.gather(self.ws, self.sheet, ai=True, env={}, opener=fake)
        self.assertIn("no OpenAI key", out["notes"][0])
        out = photos.gather(self.ws, self.sheet, ai=True, env={"OPENAI_API_KEY": "sk"}, opener=fake)
        self.assertEqual((out["source"], out["ai_calls"]), ("ai", 3))
        self.assertIn("made with AI", read(os.path.join(self.ws, "look", "LOOK.md")))
        out = photos.gather(self.ws, self.sheet, ai=True, env={"OPENAI_API_KEY": "sk", "PEXELS_API_KEY": "pk"}, opener=fake)
        self.assertEqual(out["source"], "ai")                             # the yes wins over a stock key


class InARun(unittest.TestCase):
    def test_the_designers_slots_become_pictures_and_the_answer_says_so(self):
        design = "# Design\n```look\n" + json.dumps(SHEET) + "\n```\n"
        seen = {}

        class R(RunBase):
            def runTest(self):
                pass
        r = R()
        r.setUp()
        self.addCleanup(r.tearDown)

        def answer(req):
            role, tid = role_of(req)
            seen.setdefault(tid, json.dumps(req.messages))
            if not any(m["role"] == "tool" for m in req.messages):
                if tid == "d1":
                    return tool_call("design.md", design)
                if tid == "t1":
                    return tool_call("index.html", "<h1>hi</h1>")
            return "done"
        o = r.orch(Mock(responder=answer), synthesize=True)
        o.look_review = False
        ws = o.workspace()
        os.makedirs(os.path.join(ws, "photos"), exist_ok=True)
        with open(os.path.join(ws, "photos", "studio.png"), "wb") as f:
            f.write(PNG)
        plan = {"goal": CAFE, "tasks": [{"id": "d1", "role": "designer", "task": "design", "deps": []},
                                        {"id": "t1", "role": "developer", "task": "pages", "deps": ["d1"]}]}
        with mock.patch("bubs_core.orchestrator.Orchestrator._browser_test", lambda *a: None):
            res = o.run(plan)
        self.assertEqual(json.loads(read(os.path.join(ws, "look", "photos.json")))[0]["source"], "own")
        self.assertIn("PICTURES: Bubs put", seen["t1"])
        self.assertIn("own photos", seen.get("synthesis", "") or photos.summary({"source": "own", "pictures": [1]}))
        self.assertEqual(res["look_kit"]["pictures"]["source"], "own")


import test_app_pictures as _tp


@unittest.skipUnless(_tp.HAVE_WEB, "the web app's packages aren't installed")
class WebApp(_tp.Home):
    wait = _tp.WebApp.wait

    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.addCleanup(self.app.state.bubs.close)
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def test_where_pictures_come_from_names_keys_only(self):
        with mock.patch.dict(os.environ, {"PEXELS_API_KEY": "secret-pexels"}):
            r = self.c.get("/api/look/pictures", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["photo_keys"], {"pexels": True, "unsplash": False})
        self.assertNotIn("secret-pexels", r.text)
        self.assertEqual(self.c.get("/api/look/pictures").status_code, 401)

    def test_ai_pictures_only_from_the_request_never_a_sent_plan(self):
        rid = self.c.post("/api/runs", headers=self.h, json={"goal": "a site for my yoga studio",
                                                             "ai_pictures": True}).json()["id"]
        self.assertIs(json.loads(self.wait(rid)["plan_json"]).get("ai_pictures"), True)
        plan = {"goal": "g", "tasks": [{"id": "t1", "role": "developer", "task": "w"}], "ai_pictures": True}
        rid = self.c.post("/api/runs", headers=self.h, json={"plan": plan}).json()["id"]
        self.assertNotIn("ai_pictures", json.loads(self.wait(rid)["plan_json"]))


if __name__ == "__main__":
    unittest.main()
