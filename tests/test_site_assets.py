"""Website checks: the content hash on CSS and JS links, and what search engines and AI assistants read
(sitemap, canonical addresses, structured data, llms.txt and llms-full.txt)."""
import hashlib
import html
import json
import pathlib
import re
import subprocess
import sys
import unittest

from helpers import REPO

SITE = pathlib.Path(REPO) / "site"
BASE = "https://bubs.getarq.in/"


def pages():
    """Every indexable page: site/index.html and each site/<guide>/index.html, nested ones included."""
    return [SITE / "index.html"] + sorted(p for p in SITE.rglob("*/index.html") if "img" not in p.parts)


def text_of(src):
    body = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", src, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body)))


def json_ld(src):
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', src, re.S)]


class SiteAssetVersion(unittest.TestCase):
    def test_css_and_js_links_carry_the_current_hash(self):
        want = hashlib.sha256((SITE / "style.css").read_bytes() + (SITE / "script.js").read_bytes()).hexdigest()[:8]
        for page in pages():
            html_ = page.read_text(encoding="utf-8")
            found = re.findall(r'(?:href|src)="(?:\.\./)*(style\.css|script\.js)(?:\?v=([0-9a-f]+))?"', html_)
            self.assertEqual(sorted(f for f, _ in found), ["script.js", "style.css"], f"{page} must link both files once")
            for name, v in found:
                self.assertEqual(v, want, f"{page}: {name}?v= is stale: set it to {want} (sha256 of style.css + script.js, first 8 hex)")


class SiteDiscovery(unittest.TestCase):
    def test_sitemap_lists_every_page_by_its_canonical_address(self):
        locs = re.findall(r"<loc>(.*?)</loc>", (SITE / "sitemap.xml").read_text(encoding="utf-8"))
        canon = []
        for page in pages():
            src = page.read_text(encoding="utf-8")
            rel = page.parent.relative_to(SITE).as_posix()
            want = BASE if rel == "." else f"{BASE}{rel}/"
            self.assertIn(f'<link rel="canonical" href="{want}">', src, f"{page}: canonical must be {want}")
            self.assertIn(f'<meta property="og:url" content="{want}">', src, page)
            canon.append(want)
        self.assertEqual(sorted(locs), sorted(canon), "sitemap.xml must list exactly the site's pages")

    def test_each_page_has_one_h1_a_title_and_a_description(self):
        for page in pages():
            src = page.read_text(encoding="utf-8")
            self.assertEqual(len(re.findall(r"<h1\b", src)), 1, page)
            title = re.search(r"<title>(.*?)</title>", src).group(1)
            desc = re.search(r'<meta name="description" content="(.*?)">', src).group(1)
            self.assertLessEqual(len(html.unescape(title)), 70, f"{page}: title over 70 characters")
            self.assertTrue(70 <= len(html.unescape(desc)) <= 160, f"{page}: description should be 70 to 160 characters, so search results show it whole")

    def test_structured_data_parses_and_faq_answers_are_visible(self):
        for page in pages():
            src = page.read_text(encoding="utf-8")
            blocks = json_ld(src)
            self.assertTrue(blocks, f"{page}: no JSON-LD")
            visible = re.sub(r"\s", "", text_of(src.split("</head>", 1)[1]))
            squash = lambda t: re.sub(r"\s", "", t)
            for block in blocks:
                for node in block.get("@graph", [block]):
                    if node.get("@type") != "FAQPage":
                        continue
                    for q in node["mainEntity"]:
                        self.assertIn(squash(q["name"]), visible, f"{page}: FAQ question not on the page")
                        self.assertIn(squash(q["acceptedAnswer"]["text"]), visible, f"{page}: FAQ answer must match the page word for word")

    def test_robots_points_to_the_sitemap_and_blocks_nothing(self):
        robots = (SITE / "robots.txt").read_text(encoding="utf-8")
        self.assertIn(f"Sitemap: {BASE}sitemap.xml", robots)
        self.assertNotRegex(robots, r"(?im)^\s*Disallow:\s*/\S*", "robots.txt should not block any crawler")

    def test_llms_txt_links_resolve_to_site_files(self):
        for name in ("llms.txt",):
            for url in re.findall(r"\((https://bubs\.getarq\.in/[^)]*)\)", (SITE / name).read_text(encoding="utf-8")):
                rel = url[len(BASE):]
                target = SITE / rel / "index.html" if rel == "" or rel.endswith("/") else SITE / rel
                self.assertTrue(target.exists(), f"{name} links {url}, but {target} is missing")

    def test_llms_full_txt_is_current(self):
        tool = pathlib.Path(REPO) / "tools" / "site_markdown.py"
        r = subprocess.run([sys.executable, str(tool), "--check"], capture_output=True)
        self.assertEqual(r.returncode, 0, "site/llms-full.txt is stale: run python3 tools/site_markdown.py")


if __name__ == "__main__":
    unittest.main()
