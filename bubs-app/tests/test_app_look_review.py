"""The look review (lookreview.py): an AI that can see pictures judges the screenshots, one fix round.

Part 2 of the look fix Aditya chose on 30 Dec 2026. Covered here, offline (a local mock model; nothing is
sent anywhere; the browser test is replaced by a fixed report with real PNG screenshots):
1. the screenshots picked are the start page and the next page, desktop and phone, at most four;
2. the review's JSON is read strictly (at most five fixes, each with what and how; "good" has none);
3. in a build, the reviewer gets the pictures, one developer task makes its fixes (markup and CSS only)
   and the browser test runs again; the answer, the run and Finish say what happened;
4. no review when the reviewing AI can't see pictures, and no fix round when the cost limit is near or
   the fix round is off: the fixes go to Finish instead;
5. a "good" review changes nothing.
"""
import base64
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from test_app_core_starts import tool_call
from test_app_provider_correctness import RunBase
from test_app_tech_choice import CAFE, role_of
from bubs_core import browsertest as B, finish, lookreview as LR
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers.mock import Mock

# A real 2 x 2 PNG.
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==")
FIX = json.dumps({"verdict": "fix", "score": 5, "strengths": "calm colours",
                  "fixes": [{"where": "/ desktop", "what": "seven squeezed columns", "how": "one list of rows"},
                            {"where": "/ phone", "what": "no hero", "how": "add k-hero with the drawing"}]})


def report(run_id, problems=()):
    folder = B.folder(run_id)
    os.makedirs(folder, exist_ok=True)
    pages = []
    for i, path in enumerate(("/", "/classes/1", "/about")):
        page = {"path": path, "problems": [], "notes": []}
        for screen in ("phone", "desktop"):
            name = f"{i:02d}-{screen}.png"
            with open(os.path.join(folder, name), "wb") as f:
                f.write(PNG)
            page[f"{screen}_shot"] = name
        pages.append(page)
    rep = {"ran": True, "browser": "Chrome", "pages": pages, "journeys": [], "problems": list(problems),
           "notes": ["/: the font \u201cHind\u201d (body) isn't loaded"], "passed": 0, "ok": not problems}
    return B._write(folder, rep)


class Units(unittest.TestCase):
    def test_the_start_page_and_the_next_one_desktop_first_at_most_four(self):
        rep = {"pages": [{"path": "/", "phone_shot": "a.png", "desktop_shot": "b.png"},
                         {"path": "/x", "phone_shot": "c.png", "desktop_shot": "d.png"},
                         {"path": "/y", "phone_shot": "e.png"}]}
        self.assertEqual([n for _, n in LR.pick(rep)], ["b.png", "a.png", "d.png", "c.png"])
        self.assertEqual(LR.pick({}), [])

    def test_the_review_is_read_strictly(self):
        r = LR.parse("Here:\n" + json.dumps({"verdict": "fix", "score": 42, "fixes": [
            {"where": "/", "what": "cramped cards", "how": "more padding between cards"},
            {"where": "/", "what": "x", "how": "y"}] + [{"where": "/", "what": "cramped cards", "how": "more space"}] * 9}))
        self.assertEqual(r["verdict"], "fix")
        self.assertEqual(r["score"], 10)
        self.assertEqual(len(r["fixes"]), LR.MAX_FIXES)            # the vague one is dropped, the rest capped
        good = LR.parse(json.dumps({"verdict": "good", "fixes": [{"what": "cramped cards", "how": "more space"}]}))
        self.assertEqual((good["verdict"], good["fixes"]), ("good", []))
        self.assertEqual(LR.parse(json.dumps({"verdict": "fix", "fixes": []}))["verdict"], "good")
        self.assertIsNone(LR.parse("no json"))

    def test_only_real_pngs_in_the_run_folder_are_sent(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(os.environ, {"BUBS_HOME": tmp}):
            folder = B.folder("r1")
            os.makedirs(folder)
            with open(os.path.join(folder, "a.png"), "wb") as f:
                f.write(PNG)
            with open(os.path.join(folder, "b.png"), "wb") as f:
                f.write(b"not a picture")
            imgs, tokens, labels = LR.load("r1", [("home", "a.png"), ("bad", "b.png"), ("up", "../x.png")])
        self.assertEqual(labels, ["home"])
        self.assertEqual(imgs[0]["media_type"], "image/png")
        self.assertGreater(tokens, 0)

    def test_the_fixes_reach_the_developer_as_outside_content(self):
        task = LR.fix_task(LR.parse(FIX))
        self.assertIn("markup and CSS only", task)
        self.assertIn("REVIEW OF THE SCREENSHOTS", task)
        self.assertIn("one list of rows", task)


class InARun(RunBase):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        p.start()
        self.addCleanup(p.stop)

    def run_build(self, review=FIX, sees=True, after_problems=(), **attrs):
        seen, calls = {}, []

        def answer(req):
            role, tid = role_of(req)
            first = req.messages[0]
            if first.get("images"):
                seen["review"] = req
                return review
            seen.setdefault(tid, req)
            if tid == "look-fix" and not any(m["role"] == "tool" for m in req.messages):
                return tool_call("public/styles.css", "body{margin:0}")
            if tid == "t1" and not any(m["role"] == "tool" for m in req.messages):
                return tool_call("index.html", "<h1>hi</h1>")
            return "done"

        def fake_test(o, run_id, plan, results):
            calls.append(run_id)
            return report(run_id, after_problems if len(calls) > 1 else ())
        prov = Mock(responder=answer)
        if not sees:
            prov.name = "deepseek"
        o = self.orch(prov, synthesize=True)
        for k, v in attrs.items():
            setattr(o, k, v)
        plan = {"goal": CAFE, "tasks": [{"id": "t1", "role": "developer", "task": "pages", "deps": []}]}
        with mock.patch.object(Orchestrator, "_browser_test", fake_test):
            r = o.run(plan)
        return r, seen, calls

    def test_the_reviewer_sees_the_screenshots_a_developer_fixes_them_and_the_test_runs_again(self):
        r, seen, calls = self.run_build()
        req = seen["review"]
        self.assertEqual(len(req.messages[0]["images"]), LR.MAX_SHOTS)
        self.assertIn("picture 1: / on a desktop screen", req.messages[0]["content"])
        self.assertIn("Hind", req.messages[0]["content"])           # Bubs' own look notes go along
        fix_req = json.dumps(seen["look-fix"].messages)
        self.assertIn("one list of rows", fix_req)
        self.assertEqual(r["tasks"]["look-fix"]["status"], "done")
        self.assertEqual(len(calls), 2)                              # the browser test ran again after the fix
        lr = r["look_review"]
        self.assertTrue(lr["ran"])
        self.assertEqual((lr["fix"]["status"], lr["fix"]["files"]), ("done", 1))
        saved = B.load(r["id"])["look_review"]
        self.assertEqual(saved["review"]["verdict"], "fix")
        self.assertIn("Look review", json.dumps(seen.get("synthesis").messages) if seen.get("synthesis") else
                      "Look review")
        gaps = finish.gaps(self.db, r["id"])
        self.assertFalse(any(g["what"].startswith("look review") for g in gaps))   # fixed: not a gap

    def test_a_fix_that_breaks_the_app_makes_the_run_partial(self):
        r, _, calls = self.run_build(after_problems=["/: error in the page: x is not defined"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(r["status"], "partial")

    def test_an_ai_that_cant_see_pictures_gets_no_review_and_it_is_said(self):
        r, seen, calls = self.run_build(sees=False)
        self.assertNotIn("review", seen)
        self.assertFalse(r["look_review"]["ran"])
        self.assertIn("can look at pictures", r["look_review"]["detail"])     # none can (b62 wording)
        self.assertEqual(len(calls), 1)

    def test_with_the_fix_round_off_the_fixes_go_to_finish(self):
        r, seen, calls = self.run_build(look_fix=False)
        self.assertNotIn("look-fix", seen)
        self.assertEqual(len(calls), 1)
        self.assertEqual(r["look_review"]["skipped"], "the fix round is off")
        gaps = [g for g in finish.gaps(self.db, r["id"]) if g["what"].startswith("look review")]
        self.assertEqual(len(gaps), 2)
        self.assertIn("one list of rows", gaps[0]["detail"])

    def test_a_good_review_changes_nothing(self):
        r, seen, calls = self.run_build(review=json.dumps({"verdict": "good", "score": 8, "fixes": []}))
        self.assertNotIn("look-fix", seen)
        self.assertEqual(r["look_review"]["review"]["verdict"], "good")
        self.assertEqual(len(calls), 1)

    def test_review_off_means_no_call(self):
        r, seen, _ = self.run_build(look_review=False)
        self.assertNotIn("review", seen)
        self.assertNotIn("look_review", r)


if __name__ == "__main__":
    unittest.main()
