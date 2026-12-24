"""The website links style.css and script.js with a content hash (?v=...), so browsers can cache them
for a long time and still get a new copy the moment either file changes. This keeps the hash honest."""
import hashlib
import pathlib
import re
import unittest

from helpers import REPO

SITE = pathlib.Path(REPO) / "site"


class SiteAssetVersion(unittest.TestCase):
    def test_css_and_js_links_carry_the_current_hash(self):
        want = hashlib.sha256((SITE / "style.css").read_bytes() + (SITE / "script.js").read_bytes()).hexdigest()[:8]
        html = (SITE / "index.html").read_text(encoding="utf-8")
        found = re.findall(r'(?:href|src)="(style\.css|script\.js)(?:\?v=([0-9a-f]+))?"', html)
        self.assertEqual(sorted(f for f, _ in found), ["script.js", "style.css"], "index.html must link both files once")
        for name, v in found:
            self.assertEqual(v, want, f"{name}?v= is stale: set it to {want} (sha256 of style.css + script.js, first 8 hex)")


if __name__ == "__main__":
    unittest.main()
