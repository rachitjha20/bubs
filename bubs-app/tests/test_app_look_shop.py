"""What kept the 1 Jan 2027 plant shop basic, beyond the skipped look fix (2.0.0b64).

Aditya on the shop Bubs built on app b59: "too basic ... not up to the par with current generation". Besides the
request being read as a document (fixed in b61), the run showed: the designer's file was never saved but the
task still showed as done; the designer got five design packs at once; the reviewers ran on an AI that can't
see pictures; the colours were stock Material swatches; and every product card had the same picture.

Covered here, offline (a local mock model; nothing is sent anywhere):
1. a build's designer task that saves no design.md is unfinished, not done;
2. a designer gets at most two topic packs, the best matches first;
3. the look review uses another AI already set up in Bubs when the reviewer's own can't see pictures, keeps
   the cost limit, and says plainly when none can;
4. stock framework swatches are deepened and the change is said;
5. the kit draws six different product pictures in the look's colours.
"""
import json
import os
import re
import unittest
from unittest import mock

from test_app_look_review import report
from test_app_provider_correctness import RunBase
from test_app_tech_choice import CAFE, role_of
from bubs_core import lookkit as L
from bubs_core.catalog import Catalog
from bubs_core.orchestrator import MAX_TOPIC_PACKS, Orchestrator, _pick_packs
from bubs_core.providers.mock import Mock

SHOP = ("Build a small online shop for Pip's Plant Corner, a plant shop in Pune. Four plants with a photo, name, "
        "price in rupees and an Add to cart button. A cart page and checkout. An admin page at /admin lists orders "
        "with their paid status.")


def blind(responder=None):
    """A mock AI that Bubs knows can't look at pictures."""
    m = Mock(responder=responder or (lambda req: "done"))
    m.name = "deepseek"
    return m


class Packs(unittest.TestCase):
    def test_a_designer_gets_at_most_two_packs_best_first(self):
        extras = Catalog().expertise_extras("designer")
        words = set(re.findall(r"[a-z0-9]+", (SHOP + " design the screens").lower()))
        every = [t for t, _ in _pick_packs("developer-x", extras, words)]       # no limit for this role id
        self.assertGreater(len(every), 2, every)
        picked = [t for t, _ in _pick_packs("designer", extras, words)]
        self.assertEqual(len(picked), MAX_TOPIC_PACKS["designer"])
        self.assertEqual(picked[0], "shop")

    def test_a_pack_turned_off_is_never_picked(self):
        extras = Catalog().expertise_extras("designer")
        words = set(re.findall(r"[a-z0-9]+", SHOP.lower()))
        picked = [t for t, _ in _pick_packs("designer", extras, words, off={"designer-shop"})]
        self.assertNotIn("shop", picked)


class Colours(unittest.TestCase):
    def test_stock_swatches_are_deepened_and_said(self):
        sheet, notes = L.check({"colors": {"primary": "#4CAF50", "accent": "#FFC107", "background": "#FFFFFF"}})
        self.assertNotEqual(sheet["colors"]["primary"], "#4CAF50")
        self.assertNotEqual(sheet["colors"]["accent"], "#FFC107")
        self.assertTrue(any("stock framework swatch" in n for n in notes), notes)
        self.assertIn("never a stock Material", L.SHEET_RULE)

    def test_the_looks_own_defaults_and_chosen_colours_are_kept(self):
        for style in L.DEFAULTS:
            sheet, notes = L.check({}, style)
            self.assertFalse(any("swatch" in n for n in notes), (style, notes))
        sheet, _ = L.check({"colors": {"primary": "#2F5D3A"}})
        self.assertEqual(sheet["colors"]["primary"], "#2F5D3A")


class ProductPictures(unittest.TestCase):
    def test_six_different_product_drawings_in_the_looks_colours(self):
        for art in L.ART:
            sheet, _ = L.check({"art": art})
            files = L._product_art(sheet)
            self.assertEqual(len(files), L.PRODUCT_ART)
            self.assertEqual(len(set(files.values())), L.PRODUCT_ART, art)       # all different
            for text in files.values():
                self.assertTrue(text.startswith("<svg"))
            every = "".join(files.values()).upper()
            self.assertIn(sheet["colors"]["primary"], every)           # in the look's own colours
            self.assertIn(sheet["colors"]["accent"], every)
        self.assertIn("product-N.svg", L.guide(L.check({})[0]))


class InARun(RunBase):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        p.start()
        self.addCleanup(p.stop)

    def test_a_designer_that_saves_no_design_is_unfinished(self):
        r = self.orch(Mock(responder=lambda req: "Here is the design: primary green.")).run({"goal": CAFE, "tasks": [
            {"id": "t1", "role": "designer", "task": "the look", "deps": []}]})
        self.assertEqual(r["tasks"]["t1"]["status"], "unfinished", r["tasks"]["t1"])
        self.assertIn("no design.md", r["tasks"]["t1"]["reason"])
        self.assertEqual(r["look_kit"]["from"], "defaults")          # the kit is still written

    def run_review(self, main_sees=True, fix_round=False, **attrs):
        seen = {}

        def answer(req):
            if req.messages[0].get("images"):
                seen["review"] = req
                return json.dumps({"verdict": "good", "score": 8, "fixes": []})
            return "done"

        def fake_test(o, run_id, plan, results):
            return report(run_id)
        main = Mock(responder=answer) if main_sees else blind(answer)
        o = self.orch(main, synthesize=True)
        o.role_providers = {"design-critic": blind(answer), "critic": blind(answer)}
        for k, v in attrs.items():
            setattr(o, k, v)
        plan = {"goal": CAFE, "tasks": [{"id": "t1", "role": "developer", "task": "pages", "deps": []}]}
        with mock.patch.object(Orchestrator, "_browser_test", fake_test):
            r = o.run(plan)
        return r, seen

    def test_the_review_uses_a_saved_ai_that_can_see_when_the_reviewers_cant(self):
        r, seen = self.run_review()
        self.assertIn("review", seen)
        lr = r["look_review"]
        self.assertTrue(lr["ran"], lr)
        self.assertIn("the main AI", lr["ai"])
        self.assertIn("can't look at pictures", lr["ai"])

    def test_when_no_saved_ai_can_see_it_says_so(self):
        r, seen = self.run_review(main_sees=False)
        self.assertNotIn("review", seen)
        self.assertFalse(r["look_review"]["ran"])
        self.assertIn("none of the AIs set up in Bubs can look at pictures", r["look_review"]["detail"])

    def test_the_review_keeps_the_cost_limit(self):
        with mock.patch.object(Orchestrator, "_limited", return_value=True), \
                mock.patch.object(Orchestrator, "over_limit", return_value="cost limit of $0.01 is near"):
            r, seen = self.run_review()
        self.assertNotIn("review", seen)
        self.assertIn("cost limit", r["look_review"]["detail"])


if __name__ == "__main__":
    unittest.main()
