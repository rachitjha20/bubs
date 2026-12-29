"""Release files and install steps name the versions that are actually being shipped.

Before 2.0.0b1, several merged changes went into downloads still called 2.0.0a10, and the install guide
told people to unzip bubs-app-2.0.0a1.zip. These checks fail when a version number and the docs drift."""
import glob
import json
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP_NAME = re.compile(r"bubs-app-(\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?)\.zip")
# Where a person is told which file to download or unzip (history in changelogs is left alone).
INSTALL_DOCS = ("README.md", "RELEASE_NOTES.md", "bubs-app/README.md", "bubs-app/docs/INSTALLATION.md")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


def app_version():
    return re.search(r'__version__ = "([^"]+)"', read("bubs-app/bubs_core/__init__.py")).group(1)


def plugin_version():
    return json.loads(read(".claude-plugin/plugin.json"))["version"]


class ReleaseDocsTest(unittest.TestCase):
    def test_app_version_matches_the_package(self):
        self.assertIn(f'version = "{app_version()}"', read("bubs-app/pyproject.toml"))

    def test_install_docs_name_the_current_app_zip(self):
        v = app_version()
        for rel in INSTALL_DOCS:
            if not os.path.exists(os.path.join(REPO, rel)):
                continue
            text = read(rel)
            want = v
            if rel == "RELEASE_NOTES.md":
                # The release notes describe the published release (its tag, such as v2.0.0b32), which main
                # moves past before the next one: its downloads are that release's zip, not main's.
                tag = re.search(r"/blob/v(\d+\.\d+\.\d+(?:[ab]\d+)?)/", text)
                want = tag.group(1) if tag else v
            for found in ZIP_NAME.findall(text):
                self.assertEqual(found, want, f"{rel} names bubs-app-{found}.zip; expected {want}")

    def test_the_shipped_app_zip_is_the_current_version(self):
        zips = [os.path.basename(p) for p in glob.glob(os.path.join(REPO, "dist", "bubs-app-*.zip"))]
        self.assertEqual(zips, [f"bubs-app-{app_version()}.zip"])
        self.assertTrue(os.path.exists(os.path.join(REPO, "dist", f"bubs-app-{app_version()}.zip.sha256")))

    def test_plugin_versions_agree(self):
        v = plugin_version()
        market = json.loads(read(".claude-plugin/marketplace.json"))
        self.assertEqual([p["version"] for p in market["plugins"] if p["name"] == "bubs"], [v])
        self.assertEqual(json.loads(read("gemini-extension.json"))["version"], v)
        self.assertEqual(json.loads(read("directory-edition/.claude-plugin/plugin.json"))["version"], v)

    def test_changelog_top_entry_is_the_plugin_version(self):
        first = re.search(r"^## (.+)$", read("CHANGELOG.md"), re.M).group(1)
        self.assertTrue(first.startswith("Unreleased") or first.startswith(plugin_version() + ":"),
                        f"CHANGELOG.md starts with '{first}', but plugin.json says {plugin_version()}")

    def test_release_notes_name_both_versions(self):
        notes = read("RELEASE_NOTES.md")
        self.assertIn(app_version(), notes)
        self.assertIn(plugin_version(), notes)


if __name__ == "__main__":
    unittest.main()
