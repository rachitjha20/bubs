"""Every relative link in the repository's Markdown points at a file that exists.

Release files are renamed with each version (dist/bubs-app-<version>.zip), so a README link can go stale
without anything else failing. Links inside code blocks and template examples (paths a role will write,
such as screenshots/liked-1.png in the discovery brief) are not checked."""
import os
import re
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_PATHS = ("screenshots/",)     # example output paths in brief templates, not files in this repo


def tracked_markdown():
    try:
        out = subprocess.run(["git", "ls-files", "*.md"], cwd=REPO, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [f for f in out.splitlines() if f]


class DocLinksTest(unittest.TestCase):
    def test_relative_links_resolve(self):
        files = tracked_markdown()
        if files is None:
            self.skipTest("not a git checkout")
        broken = []
        for f in files:
            with open(os.path.join(REPO, f), encoding="utf-8") as fh:
                text = re.sub(r"```.*?```|~~~.*?~~~", "", fh.read(), flags=re.S)
            for m in re.finditer(r"\]\(([^)\s]+)\)", text):
                target = m.group(1)
                if re.match(r"[a-z][a-z0-9+.-]*:|#|<", target) or target.startswith(TEMPLATE_PATHS):
                    continue
                path = target.split("#")[0]
                if path and not os.path.exists(os.path.normpath(os.path.join(REPO, os.path.dirname(f), path))):
                    broken.append(f"{f}: {target}")
        self.assertEqual(broken, [], "broken relative links")


if __name__ == "__main__":
    unittest.main()
