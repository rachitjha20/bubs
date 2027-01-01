"""The look kit (lookkit.py): the design becomes real files, and the browser test checks the look.

30 Dec 2026, Aditya: "the product created by bubs looks average". On the 0.15.1 yoga build the designer chose
Cormorant Garamond and Hind; the page showed Georgia and the system font, because no font files were added
and the app's security policy (fonts from 'self') would block a font service anyway. Nothing compared the
page with the design.

Covered here, offline (a local mock model; nothing is sent anywhere):
1. the LOOK SHEET is read, fixed where it is out of range (contrast, unknown fonts) and each fix is said;
2. Bubs writes look/ (fonts with their licences, theme, components, drawings, icons, LOOK.md), and the run's
   change list sees every file, so undo covers them;
3. every bundled font is under the SIL Open Font License with its licence file, and the list matches the files;
4. in a build the designer is told the sheet and fonts, the kit is written after its task, the developer and
   critic get the kit, and the run reports it; no kit for a run that isn't a build;
5. the browser test's look check: a font that isn't loaded, squeezed titles, a kit that isn't linked and a
   start page with no picture become notes, and a page built with the kit gets none.
"""
import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from test_app_core_starts import tool_call
from test_app_provider_correctness import RunBase
from test_app_tech_choice import CAFE, role_of
from bubs_core import browsertest as B, lookkit as L
from bubs_core.changes import Recorder
from bubs_core.db import Database
from bubs_core.providers.mock import Mock

SHEET = {"display": "cormorant-garamond", "body": "hind", "radius": 12, "density": "regular", "art": "arch",
         "signature": "a block-print band along the header",
         "colors": {"background": "#FBF4EC", "surface": "#FFFFFF", "text": "#1B2F52", "muted": "#8A93A5",
                    "primary": "#2A5CAA", "on_primary": "#FFFFFF", "accent": "#E8A317", "border": "#F3D9C8"}}
DESIGN = "# Design\n\nScreens...\n\n```look\n" + json.dumps(SHEET) + "\n```\n"


class Sheet(unittest.TestCase):
    def test_the_last_look_block_is_read_and_a_broken_one_is_skipped(self):
        text = "```look\n{\"display\": \"lora\"}\n```\nlater\n```look\nnot json\n```"
        self.assertEqual(L.parse(text), {"display": "lora"})
        self.assertIsNone(L.parse("no sheet here"))

    def test_text_that_fails_contrast_is_moved_until_it_passes_and_the_change_is_said(self):
        sheet, notes = L.check(SHEET)
        self.assertGreaterEqual(L.contrast(sheet["colors"]["muted"], "#FBF4EC"), 4.5)
        self.assertTrue(any(n.startswith("muted #8A93A5 was 2.83:1") for n in notes), notes)
        self.assertEqual(sheet["colors"]["text"], "#1B2F52")           # what passed is kept as it was
        self.assertEqual((sheet["display"], sheet["body"]), ("cormorant-garamond", "hind"))

    def test_yellow_buttons_get_dark_text_and_unknown_fonts_a_bundled_one(self):
        sheet, notes = L.check({"display": "Comic Sans", "colors": {"primary": "#FFDD00", "on_primary": "#FFFFFF",
                                                                  "text": "red"}})
        c = sheet["colors"]
        self.assertGreaterEqual(L.contrast(c["on_primary"], c["primary"]), 4.5)
        self.assertGreaterEqual(L.contrast(c["primary"], c["background"]), 3)
        self.assertEqual(sheet["display"], "fraunces")
        text = " ".join(notes)
        self.assertIn("isn't one Bubs ships", text)
        self.assertIn("isn't a #RRGGBB value", text)

    def test_the_persons_chosen_look_gives_the_starting_values_when_there_is_no_sheet(self):
        apple, _ = L.check(None, "apple")
        self.assertEqual((apple["display"], apple["body"], apple["style"]), ("system", "system", "apple"))
        self.assertIn("system-ui", L.theme_css(apple))
        self.assertNotIn("@font-face", L.theme_css(apple))       # nothing to bundle for the device's own font
        self.assertEqual(L.check({}, "nonsense")[0]["style"], "custom")


class Fonts(unittest.TestCase):
    def test_every_bundled_family_is_open_licensed_and_its_licence_ships_with_it(self):
        dirs = sorted(os.listdir(L.FONT_DIR))
        self.assertEqual(dirs, sorted(L.FONTS))                  # the list the designer sees is what ships
        for fid in dirs:
            files = L.font_files(fid)
            self.assertTrue(files, fid)
            with open(os.path.join(L.FONT_DIR, fid, "OFL.txt"), encoding="utf-8") as f:
                lic = f.read()
            self.assertIn("SIL Open Font License", lic, fid)
            self.assertIn("Copyright", lic, fid)
            for _, _, n in files:
                with open(os.path.join(L.FONT_DIR, fid, n), "rb") as f:
                    self.assertEqual(f.read(4), b"wOF2", n)
        catalogue = L.catalogue()
        for fid in L.FONTS:
            self.assertIn(f"- {fid}:", catalogue)

    def test_the_fonts_stay_small(self):
        total = sum(os.path.getsize(os.path.join(d, n)) for d, _, ns in os.walk(L.FONT_DIR) for n in ns)
        self.assertLess(total, 2_000_000)


class Write(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-look-")
        self.ws = os.path.join(self.tmp, "ws")
        os.makedirs(self.ws)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_the_kit_has_fonts_licences_theme_components_drawings_and_a_guide(self):
        out = L.apply(self.ws, [DESIGN])
        self.assertEqual(out["from"], "design")
        root = os.path.join(self.ws, "look")
        for rel in ("theme.css", "kit.css", "LOOK.md", "look.json", "tailwind-theme.css", "tailwind-preset.cjs",
                    "art/hero.svg", "art/empty.svg", "icons/phone.svg", "fonts/OFL-hind.txt",
                    "fonts/OFL-cormorant-garamond.txt", "fonts/hind-400-normal.woff2"):
            self.assertTrue(os.path.isfile(os.path.join(root, rel)), rel)
        with open(os.path.join(root, "theme.css"), encoding="utf-8") as f:
            theme = f.read()
        self.assertIn("font-family: 'Cormorant Garamond'; font-weight: 600", theme)
        self.assertIn("src: url('fonts/hind-400-normal.woff2')", theme)
        self.assertNotRegex(theme, r"https?://")                  # nothing from another site
        self.assertIn("--primary: var(--k-primary)", theme)       # shadcn/ui and Tailwind read the same tokens
        for name in re.findall(r"url\('fonts/([^']+)'\)", theme):
            self.assertTrue(os.path.isfile(os.path.join(root, "fonts", name)), name)
        self.assertEqual(L.load(self.ws)["colors"]["primary"], "#2A5CAA")
        with open(os.path.join(root, "art", "hero.svg"), encoding="utf-8") as f:
            self.assertIn("#E8A317", f.read())                    # the drawing wears the sheet's colours
        with open(os.path.join(root, "LOOK.md"), encoding="utf-8") as f:
            guide = f.read()
        self.assertIn("/look/theme.css", guide)
        self.assertIn("k-hero-title", guide)

    def test_the_runs_change_list_sees_every_kit_file_so_undo_covers_them(self):
        db = Database(os.path.join(self.tmp, "bubs.db"))
        self.addCleanup(db.close)
        rec = Recorder(db)
        rec.begin("r1", self.ws)
        files = L.apply(self.ws, [DESIGN], recorder=rec)["files"]
        rec.end("r1")
        rows = {r[0] for r in db.q("SELECT path FROM file_changes WHERE set_id = ?", ("r1",))}
        for f in files:
            self.assertIn(f, rows)

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "needs symlinks")
    def test_undo_covers_the_kit_when_the_folder_is_reached_another_way(self):
        # Windows hands out short names (RUNNER~1) for temp folders; a link here does the same: the path
        # Bubs is given isn't the one the recorder resolves. Every kit file must still be in the list.
        link = self.ws + "-link"
        os.symlink(self.ws, link)
        self.addCleanup(os.unlink, link)
        db = Database(os.path.join(self.tmp, "bubs2.db"))
        self.addCleanup(db.close)
        rec = Recorder(db)
        rec.begin("r2", link)
        files = L.apply(link, [DESIGN], recorder=rec)["files"]
        rec.end("r2")
        rows = {r[0] for r in db.q("SELECT path FROM file_changes WHERE set_id = ?", ("r2",))}
        self.assertEqual(set(files) - rows, set())

    def test_the_kit_has_shop_parts(self):
        # 2.0.0b61: the 1 Jan plant shop was bordered boxes with full-width buttons; the kit had no shop parts
        guide = L.guide(L.check(SHEET)[0])
        for cls in ("k-product", "k-product-media", "k-price", "k-cart-count", "k-qty", "k-line", "k-summary"):
            self.assertIn(cls, guide)
            self.assertIn("." + cls + " ", L.KIT_CSS)

    def test_a_kit_class_used_in_the_guide_exists_in_kit_css(self):
        guide = L.guide(L.check(SHEET)[0])
        for cls in set(re.findall(r"`(?:[a-z]+\.)?(k-[a-z0-9-]+)", guide)):
            self.assertIn("." + cls, L.KIT_CSS, cls)


class InARun(RunBase):
    def run_build(self, design=DESIGN, goal=CAFE):
        seen = {}

        def answer(req):
            role, tid = role_of(req)
            seen[tid] = req.cache_prefix + req.system + json.dumps(req.messages, ensure_ascii=False)
            if tid == "t1" and not any(m["role"] == "tool" for m in req.messages):
                return tool_call("design.md", design)
            return "done"
        plan = {"goal": goal, "tasks": [
            {"id": "t1", "role": "designer", "task": "screens and theme", "deps": []},
            {"id": "t2", "role": "developer", "task": "pages", "deps": ["t1"]},
            {"id": "t3", "role": "critic", "task": "check", "deps": ["t2"]}]}
        return self.orch(Mock(responder=answer)).run(plan), seen

    def test_the_design_becomes_the_kit_and_the_developer_and_critic_build_with_it(self):
        r, seen = self.run_build()
        self.assertIn("LOOK SHEET", seen["t1"])
        self.assertIn("cormorant-garamond: Cormorant Garamond", seen["t1"])      # the font list
        self.assertIn("FIRST IMPRESSION", seen["t1"])
        ws = os.path.join(self.tmp, "ws")
        self.assertEqual(L.load(ws)["display"], "cormorant-garamond")
        for tid in ("t2", "t3"):
            self.assertIn("Look kit (look/LOOK.md, included here)", seen[tid])
            self.assertIn("LOOK KIT: Bubs wrote the designer's look into look/", seen[tid])
        self.assertEqual(r["look_kit"]["from"], "design")
        self.assertTrue(any("muted" in n for n in r["look_kit"]["notes"]))

    def test_a_design_without_a_sheet_still_gets_a_kit_and_says_so(self):
        r, _ = self.run_build(design="# Design\nno sheet")
        self.assertEqual(r["look_kit"]["from"], "defaults")
        self.assertIn("had no LOOK SHEET", r["look_kit"]["notes"][0])
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "ws", "look", "theme.css")))

    def test_a_run_that_isnt_a_build_gets_no_kit(self):
        r, seen = self.run_build(goal="write a short note about our opening hours")
        self.assertNotIn("look_kit", r)
        self.assertNotIn("LOOK SHEET", seen["t1"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "ws", "look")))


class Notes(unittest.TestCase):
    def test_what_the_probe_finds_becomes_plain_notes_said_once(self):
        found = {"missing": [{"fam": "Hind", "where": "body"}], "failed": [], "kit": False, "pictures": 0,
                 "squeezed": [{"text": "Gentle Sunday Yoga", "lines": 3}]}
        phone = L.notes(found, "phone", "/", SHEET)
        desk = L.notes(found, "desktop", "/", SHEET)
        self.assertIn("\u201cHind\u201d (body) isn't loaded", " ".join(phone))
        self.assertIn("doesn't link the look kit", " ".join(phone))
        self.assertFalse(any("isn't loaded" in n for n in desk))          # fonts are said once, not per screen
        self.assertIn("squeezed over 3 lines", " ".join(desk))
        self.assertIn("no picture or drawing", " ".join(desk))
        self.assertFalse(any("picture" in n for n in L.notes(found, "desktop", "/menu", SHEET)))
        self.assertEqual(L.notes(None, "phone"), [])


_FOUND = B.find_browser()


def _starts():
    if not _FOUND:
        return False
    try:
        with B.Browser(_FOUND):
            return True
    except B.BrowserError:
        return False


PLAIN = """<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font-family:'Hind',system-ui,sans-serif} h1{font-family:'Cormorant Garamond',Georgia,serif}
.grid{display:grid;grid-template-columns:repeat(7,1fr);gap:8px} .grid h3{font-size:20px}</style>
<title>Studio</title></head><body><h1>This week's classes</h1>
<div class="grid"><h3>Gentle Sunday Yoga</h3><h3>Breath and Meditation</h3></div></body></html>"""

KIT = """<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/look/theme.css"><link rel="stylesheet" href="/look/kit.css"><title>Studio</title></head>
<body><section class="k-hero"><div class="k-wrap k-hero-grid"><div><h1 class="k-hero-title">Slow down</h1>
<p class="k-lede">Small classes.</p><a class="k-btn k-btn-primary" href="#t">See classes</a></div>
<figure class="k-art"><img src="/look/art/hero.svg" alt="" width="400" height="460"></figure></div></section>
<section id="t" class="k-section"><div class="k-wrap"><ul class="k-list"><li><a class="k-row" href="#t">
<span class="k-row-lead">7:00 am</span><span class="k-row-main"><span class="k-row-title">Gentle Sunday Yoga</span>
</span></a></li></ul></div></section></body></html>"""


@unittest.skipUnless(_starts(), "no browser on this computer that starts headless")
class LookCheckInTheBrowser(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-look-bt-")
        p = mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def site(self, html, kit=False):
        ws = os.path.join(self.tmp, "ws")
        os.makedirs(ws, exist_ok=True)
        with open(os.path.join(ws, "index.html"), "w", encoding="utf-8") as f:
            f.write(html)
        if kit:
            L.apply(ws, [DESIGN])
        return ws

    def notes(self, rep):
        return " ".join(n for p in rep["pages"] for n in p["notes"])

    def test_the_yoga_mistakes_are_found_fonts_never_loaded_squeezed_titles_and_no_picture(self):
        rep = B.test_workspace(self.site(PLAIN), "r1")
        self.assertTrue(rep["ran"], rep)
        text = self.notes(rep)
        self.assertIn("\u201cHind\u201d (body) isn't loaded", text)
        self.assertIn("\u201cCormorant Garamond\u201d (h1) isn't loaded", text)
        self.assertIn("is squeezed over", text)
        self.assertIn("no picture or drawing", text)
        self.assertFalse(rep["problems"])            # look notes never fail the app itself

    def test_a_page_built_with_the_kit_has_its_fonts_and_gets_no_look_notes(self):
        rep = B.test_workspace(self.site(KIT, kit=True), "r2")
        self.assertTrue(rep["ran"], rep)
        text = self.notes(rep)
        self.assertNotIn("isn't loaded", text)
        self.assertNotIn("look kit", text)
        self.assertNotIn("no picture", text)
        self.assertNotIn("squeezed", text)

    def test_a_kit_that_isnt_linked_is_said(self):
        rep = B.test_workspace(self.site(PLAIN, kit=True), "r3")
        self.assertIn("doesn't link the look kit", self.notes(rep))


if __name__ == "__main__":
    unittest.main()
