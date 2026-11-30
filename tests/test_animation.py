"""Animated storytelling sites (1.3): `frames check`, the frame-sequence reference and its player, the
bubs-animated-site skill. Deterministic and offline; the real-browser player test needs
BUBS_REAL_BROWSER=1 (Node + Playwright)."""
import json
import os
import re
import struct
import subprocess
import sys
import unittest
import zlib

from helpers import REPO, SCRIPTS, Sandbox

REF = os.path.join(REPO, "skills", "bubs", "references", "frame-sequence.md")


def png(path, w, h, pad=0):
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + (chunk(b"tEXt", b"pad\x00" + b"x" * pad) if pad else b"")
            + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(data)


class FramesCheck(Sandbox):
    def folder(self, name="frames"):
        d = os.path.join(self.proj, name)
        os.makedirs(d, exist_ok=True)
        return d

    def test_good_sequence_reports_motion_and_scroll(self):
        d = self.folder()
        for i in range(1, 25):
            png(os.path.join(d, f"stall-{i:03d}.png"), 40, 30)
        out = self.run_bubs("frames", "check", d, "--fps", "12", "--px-per-frame", "12").stdout
        self.assertIn("24 frames, 40x30", out)
        self.assertIn("2.0 s of motion", out)
        self.assertIn("288 px of scroll", out)
        self.assertIn("✓ ready for the player", out)

    def test_gaps_mixed_sizes_and_weight_fail(self):
        d = self.folder()
        for i in (1, 2, 4):
            png(os.path.join(d, f"f-{i:03d}.png"), 40, 30)
        png(os.path.join(d, "f-005.png"), 41, 30, pad=40000)
        r = self.run_bubs("frames", "check", d, "--max-frame-kb", "30", "--budget-kb", "35", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing frame number(s) 3", r.stdout)
        self.assertIn("frames differ in size (most are 40x30): f-005.png 41x30", r.stdout)
        self.assertIn("over 30 KB", r.stdout)
        self.assertIn("over the", r.stdout)

    def test_speed_settings_are_sanity_checked(self):
        d = self.folder()
        for i in range(1, 4):
            png(os.path.join(d, f"a-{i}.png"), 10, 10)
        out = self.run_bubs("frames", "check", d, "--fps", "60", "--px-per-frame", "3").stdout
        self.assertIn("60 fps is above what scrubbed frames need", out)
        self.assertIn("twitchy", out)

    def test_empty_or_missing_folder(self):
        self.assertNotEqual(self.run_bubs("frames", "check", self.folder("empty"), check=False).returncode, 0)
        self.assertNotEqual(self.run_bubs("frames", "check", "nope", check=False).returncode, 0)


class ContactSheet(Sandbox):
    def test_sheet_shows_every_nth_frame_and_the_last(self):
        d = os.path.join(self.proj, "frames")
        os.makedirs(d)
        for i in range(1, 15):
            png(os.path.join(d, f"s-{i:03d}.png"), 8, 8)
        out = self.run_bubs("frames", "sheet", d, "--every", "6").stdout
        self.assertIn("4 of 14 frames", out)
        with open(os.path.join(d, "contact-sheet.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertEqual(re.findall(r'src="([^"]+)"', page), ["s-001.png", "s-007.png", "s-013.png", "s-014.png"])
        self.assertIn("✓ ready", self.run_bubs("frames", "check", d).stdout)   # the sheet isn't a frame


class ImageSizes(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, SCRIPTS)
        import bubs
        self.size = bubs._image_size
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def write(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_formats(self):
        png(os.path.join(self.tmp, "a.png"), 7, 5)
        self.assertEqual(self.size(os.path.join(self.tmp, "a.png")), (7, 5))
        jpg = (b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
               + b"\xff\xc0" + struct.pack(">HBHH", 17, 8, 300, 400) + b"\x00" * 12)
        self.assertEqual(self.size(self.write("a.jpg", jpg)), (400, 300))
        vp8x = b"RIFF" + b"\x00" * 4 + b"WEBPVP8X" + b"\x00" * 8 + (1199).to_bytes(3, "little") + (1499).to_bytes(3, "little")
        self.assertEqual(self.size(self.write("a.webp", vp8x)), (1200, 1500))
        self.assertEqual(self.size(self.write("a.svg", b'<svg xmlns="x" width="800" height="450">')), (800, 450))
        self.assertEqual(self.size(self.write("b.svg", b'<?xml?><svg viewBox="0 0 1600 900">')), (1600, 900))
        self.assertIsNone(self.size(self.write("c.png", b"not an image")))


class SkillAndReference(unittest.TestCase):
    def test_image_generator_prompting_guide(self):
        with open(os.path.join(REPO, "skills", "bubs", "references", "image-prompting.md"), encoding="utf-8") as f:
            text = f.read()
        for needle in ("STYLE ANCHOR", "verbatim", "reference", "seed", "strength", "negative prompt",
                       "no text", "Keyframes first", "parallax", "prompt log", "Budget"):
            self.assertIn(needle.lower(), text.lower(), needle)
        with open(os.path.join(REPO, "skills", "bubs-animated-site", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        self.assertIn("image-prompting.md", skill)
        self.assertIn("image_tools", skill)
        self.assertIn("frames sheet", skill)

    def test_designer_gets_image_tools_from_config_only(self):
        sys.path.insert(0, SCRIPTS)
        import bubs
        base = "Read, Write, WebSearch, WebFetch, @image"
        self.assertEqual(bubs._tools_line(base), "tools: Read, Write, WebSearch, WebFetch\n")
        self.assertEqual(bubs._tools_line(base, image_tools=["mcp__imagegen__generate_image"]),
                         "tools: Read, Write, WebSearch, WebFetch, mcp__imagegen__generate_image\n")
        self.assertEqual(bubs._tools_line("Read, @browser, @image", ["B"], ["I"]), "tools: Read, B, I\n")
        with open(os.path.join(REPO, "claude-agents", "bubs-designer.md"), encoding="utf-8") as f:
            head = f.read().split("\n---\n", 1)[0]
        self.assertIn("tools: Read, Write, WebSearch, WebFetch\n", head + "\n")   # plugin files ignore local config
        with open(os.path.join(REPO, "claude-agents", "bubs-designer.md"), encoding="utf-8") as f:
            self.assertIn("image-prompting.md", f.read())


    def test_skill_and_team(self):
        with open(os.path.join(REPO, "skills", "bubs-animated-site", "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("---\nname: bubs-animated-site\n"))
        for needle in ("frame-sequence.md", "frames check", "fps", "px-per-frame", "reduced motion", "team use animated-site"):
            self.assertIn(needle, text)
        with open(os.path.join(REPO, "skills", "bubs", "teams.json")) as f:
            team = json.load(f)["animated-site"]["roles"]
        roles = set(os.listdir(os.path.join(REPO, "skills", "bubs", "roles")))
        self.assertTrue(all(f"{r}.md" in roles for r in team), team)

    def test_player_handles_frame_speed(self):
        with open(REF, encoding="utf-8") as f:
            code = re.search(r"```html\n(.*?)```", f.read(), re.S).group(1)
        for needle in ("1000 / o.fps", "o.maxStep", "prefers-reduced-motion", "IntersectionObserver",
                       "visibilitychange", "requestIdleCallback", "devicePixelRatio", "stats"):
            self.assertIn(needle, code)


@unittest.skipUnless(os.environ.get("BUBS_REAL_BROWSER") == "1", "needs Node + Playwright (BUBS_REAL_BROWSER=1)")
class PlayerInABrowser(Sandbox):
    def test_fps_cap_step_limit_idle_and_reduced_motion(self):
        import http.server
        import threading
        site = os.path.join(self.tmp, "site")
        os.makedirs(os.path.join(site, "frames"))
        for i in range(60):
            with open(os.path.join(site, "frames", f"ball-{i + 1:03d}.svg"), "w") as f:
                f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="225"><rect width="400" '
                        f'height="225" fill="#f6e6c8"/><circle cx="{20 + i * 6}" cy="112" r="20" fill="#b5321e"/></svg>')
        with open(REF, encoding="utf-8") as f:
            md = f.read()
        code = re.search(r"```html\n(.*?)```", md, re.S).group(1)
        use = (re.search(r"```js\n(.*?)```", md, re.S).group(1).replace("length: 96", "length: 60")
               .replace("frames/stall-", "frames/ball-").replace("keyframes: [0, 18, 42, 66, 95]", "keyframes: [0, 30, 59]"))
        with open(os.path.join(site, "index.html"), "w") as f:
            f.write('<!doctype html><meta name=viewport content="width=device-width"><body style="margin:0">'
                    f'<h1 style="height:50vh">intro</h1>{code}<script>{use}</script><p style="height:100vh">end</p>')
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=site, **k)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        script = r"""
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  for (const [name, extra] of [['normal', {}], ['reduced', { reducedMotion: 'reduce' }]]) {
    const ctx = await b.newContext({ viewport: { width: 375, height: 700 }, ...extra });
    const p = await ctx.newPage(); const errors = []; p.on('pageerror', e => errors.push(String(e)));
    await p.goto(process.argv[process.argv.length - 1]); await p.waitForTimeout(600);
    const d0 = await p.evaluate(() => player.stats.drawn);
    await p.evaluate(() => window.scrollTo(0, document.getElementById('story').offsetTop + 600));
    await p.waitForTimeout(1500);
    const flick = await p.evaluate(() => player.stats.drawn) - d0;
    await p.waitForTimeout(600);
    const i0 = await p.evaluate(() => player.stats.drawn); await p.waitForTimeout(800);
    out[name] = { flick, idle: (await p.evaluate(() => player.stats.drawn)) - i0,
                  maxJump: await p.evaluate(() => player.stats.maxJump), frame: await p.evaluate(() => player.frame), errors };
    await ctx.close();
  }
  console.log(JSON.stringify(out)); await b.close();
})();"""
        try:
            r = subprocess.run(["node", "-e", script, f"http://127.0.0.1:{srv.server_address[1]}/"],
                               capture_output=True, text=True, timeout=120)
        finally:
            srv.shutdown()
        res = json.loads(r.stdout.strip().splitlines()[-1])
        n = res["normal"]
        self.assertLessEqual(n["flick"], 12 * 1.5 + 2)   # at most the 12 fps cap over 1.5 s
        self.assertLessEqual(n["maxJump"], 3)            # a flick catches up, it never jumps
        self.assertEqual(n["idle"], 0)                   # no loop while nothing changes
        self.assertGreater(n["frame"], 30)
        self.assertEqual((res["reduced"]["idle"], res["reduced"]["frame"]), (0, 59))  # keyframe stills only
        self.assertEqual(n["errors"] + res["reduced"]["errors"], [])


if __name__ == "__main__":
    unittest.main()
