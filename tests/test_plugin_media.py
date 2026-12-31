"""The Claude plugin directory refuses images and fonts it can't check (1.3.0 was refused for a demo
video and poster in the repository root). Only the files below may ship; anything else belongs on the
`media` branch, linked from the README."""
import os
import subprocess
import unittest

from helpers import REPO

MEDIA = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".avif", ".bmp", ".tif", ".tiff",
         ".ttf", ".otf", ".woff", ".woff2", ".eot", ".mp4", ".webm", ".mov", ".mp3", ".wav")
ALLOWED = {".claude-plugin/icon.png", "directory-edition/.claude-plugin/icon.png",
           "preview-dark.png", "preview-light.png", "preview-company.png",
           "media/bubs-team.svg", "media/pip.svg",
           "evals/round2/fixtures/site/hero.svg"}   # README's animated team; an eval fixture page's picture. Never in directory-edition
SITE = "site/img/"   # the website's own pictures (Cloudflare Pages); never part of either plugin edition
# Bubs Desktop's build inputs: its app and tray icons and the page's fonts. A separate program, built into
# an AppImage or .deb; never part of either plugin edition.
DESKTOP = ("desktop/src-tauri/icons/", "desktop/icons-src/", "desktop/src/fonts/",
           # The Bubs app's look kit: open fonts (SIL OFL 1.1, licence beside each) it copies into the apps
           # it builds (bubs_core/lookkit.py). Part of the app, never of either plugin edition.
           "bubs-app/bubs_core/look/fonts/")


class PluginMedia(unittest.TestCase):
    def test_only_allowlisted_images_and_fonts_ship(self):
        try:
            files = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True,
                                   check=True).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("not a git checkout")
        media = {f for f in files if f.lower().endswith(MEDIA) and not f.startswith(SITE)
                 and not f.startswith(DESKTOP)}
        self.assertEqual(media - ALLOWED, set(), "new image/font/video files: put them on the media branch")
        self.assertEqual({f for f in media if f.startswith("directory-edition/")},
                         {"directory-edition/.claude-plugin/icon.png"}, "the directory edition ships only its icon")

    def test_readme_links_demo_media_on_the_media_branch(self):
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn('src="demo-poster.png"', text)
        self.assertNotIn('href="bubs-demo.mp4"', text)
        self.assertIn("/media/demo-poster.png", text)
