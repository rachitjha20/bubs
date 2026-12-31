"""The website's anonymous download-click counter (functions/api/dl.js, site/count.js, site/privacy/)."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SITE = REPO / "site"


class DownloadCounter(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_function_counts_only_allowed_totals_and_never_fails(self):
        r = subprocess.run(["node", str(REPO / "tests/js/download_counter_check.mjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        for case in ("ok", "foreign", "noorigin", "badsys", "badver", "notjson", "big", "nodb", "dbdown"):
            self.assertEqual(out[case], 204, case)
        self.assertEqual(out["get"], 405)
        self.assertEqual(out["callsAfterChecks"], 1, "only the one good request may reach the database")
        self.assertEqual(out["capped"], 2000, "a day's total for one combination stops at 2,000")
        self.assertEqual(out["rowKeys"], ["linux|deb|0.15.1"])

    def test_function_stores_nothing_about_the_visitor(self):
        src = (REPO / "functions/api/dl.js").read_text(encoding="utf-8")
        code = re.sub(r"//.*", "", src)
        for banned in ("CF-Connecting-IP", "X-Forwarded-For", "User-Agent", "Cookie", "Referer", "request.cf", "headers.get(\"cf"):
            self.assertNotIn(banned.lower(), code.lower(), f"dl.js must not read {banned}")

    def test_count_script_never_holds_up_a_download(self):
        js = (SITE / "count.js").read_text(encoding="utf-8")
        self.assertNotIn("preventDefault", js)
        self.assertIn("sendBeacon", js)
        self.assertIn("passive: true", js)
        self.assertIn("globalPrivacyControl", js)
        for banned in ("document.cookie", "localStorage", "sessionStorage", "userAgent"):
            self.assertNotIn(banned, js)

    def test_every_page_with_download_links_loads_the_counter_and_links_privacy(self):
        for page in SITE.rglob("*.html"):
            src = page.read_text(encoding="utf-8")
            if "/releases/download/" in src:
                self.assertRegex(src, r'<script src="(\.\./)*count\.js" defer></script>', f"{page} has download links but no count.js")
            if "<footer" in src and "Privacy" in src:
                self.assertNotIn('blob/main/PRIVACY.md">Privacy</a>', src, f"{page}: footer Privacy should go to the website privacy page")

    def test_privacy_page_says_what_is_counted(self):
        src = (SITE / "privacy/index.html").read_text(encoding="utf-8")
        for words in ("Cloudflare Web Analytics", "No IP address", "Global Privacy Control", "2,000", "two years"):
            self.assertIn(words, src)

    def test_bubs_apps_do_not_call_the_counter(self):
        for folder in ("bubs-app", "desktop", "bubs-v2", "plugins"):
            base = REPO / folder
            if not base.exists():
                continue
            r = subprocess.run(["grep", "-rIl", "--exclude-dir=node_modules", "--exclude-dir=target", "api/dl", str(base)], capture_output=True, text=True)
            self.assertEqual(r.stdout.strip(), "", f"the Bubs apps must not report anything: {r.stdout}")

    def test_every_page_loads_the_web_analytics_beacon_once(self):
        token = "2e128731400d4eb88495d83a6d5a27fe"
        for page in SITE.rglob("*.html"):
            src = page.read_text(encoding="utf-8")
            self.assertEqual(src.count("static.cloudflareinsights.com/beacon.min.js"), 1, f"{page}: needs exactly one Web Analytics beacon")
            self.assertIn(token, src, page)


if __name__ == "__main__":
    unittest.main()
