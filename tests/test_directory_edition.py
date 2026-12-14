"""The directory edition must stay within what the Claude plugin directory accepts from an
unverified organization: Markdown, JSON and images only; no hooks, scripts, AGENTS.md/CLAUDE.md,
or unknown manifest fields; quoted frontmatter; no install commands. Rebuilt from source each run."""
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest

from helpers import REPO

EDITION = os.path.join(REPO, "directory-edition")
ALLOWED_EXT = (".md", ".json", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")
MANIFEST_FIELDS = {"name", "version", "displayName", "description", "author", "homepage", "repository",
                   "license", "keywords"}
INSTALLISH = re.compile(r"npx |pip install|npm (i|install|ci)\b|uvx|pipx|brew install|curl[^|\n]*\|\s*(ba)?sh|"
                        r"apt(-get)? install|git clone|/plugin install")


def files():
    for dirpath, _, names in os.walk(EDITION):
        for n in names:
            yield os.path.join(dirpath, n)


def frontmatter(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not text.startswith("---\n"):
        return {}
    head = text.split("\n---\n", 1)[0][4:]
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)


class DirectoryEdition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, os.path.join(REPO, "tools", "make_directory_edition.py")], check=True,
                       capture_output=True)

    def test_only_allowed_file_types_no_shebangs_no_agent_docs(self):
        for path in files():
            rel = os.path.relpath(path, EDITION)
            self.assertTrue(rel == "LICENSE" or rel.lower().endswith(ALLOWED_EXT), rel)
            self.assertNotIn(os.path.basename(rel).lower(), {"agents.md", "claude.md", "claude.local.md"}, rel)
            with open(path, "rb") as f:
                head = f.read(2)
                f.seek(0)
                data = f.read()
            self.assertNotEqual(head, b"#!", rel)
            if not rel.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")):
                self.assertNotIn(b"\x00", data, rel)
                data.decode("utf-8")  # UTF-8 text only
            else:
                self.assertNotIn(b"PK\x03\x04", data, f"{rel} looks like it holds a zip archive")
        self.assertFalse(os.path.islink(EDITION))

    def test_manifest_has_known_fields_and_no_hooks(self):
        with open(os.path.join(EDITION, ".claude-plugin", "plugin.json")) as f:
            m = json.load(f)
        self.assertLessEqual(set(m), MANIFEST_FIELDS)
        for k in ("name", "version", "description", "author", "license"):
            self.assertIn(k, m)
        self.assertEqual(sorted(os.listdir(os.path.join(EDITION, ".claude-plugin"))), ["icon.png", "plugin.json"])
        # 1.3.10: 1.3.9 (no image) was refused for "No icon", 1.3.8 (PNG + `icon` field) for the field. The PNG
        # ships at .claude-plugin/icon.png, the one path the directory names, without the field.
        self.assertNotIn("icon", m)
        media = [os.path.relpath(os.path.join(d, n), EDITION) for d, _, ns in os.walk(EDITION) for n in ns
                 if n.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".ttf", ".otf", ".woff", ".woff2"))]
        self.assertEqual(media, [os.path.join(".claude-plugin", "icon.png")])

    def test_no_text_the_directory_refuses(self):
        # 1.3.9 was refused for "commands or web addresses in the plugin's text": install, download and shell
        # commands, options, variables, settings/credential/agent file names, hook names, web addresses.
        sys.path.insert(0, os.path.join(REPO, "tools"))
        import make_directory_edition as mde
        self.assertEqual(mde.lint(EDITION), [])
        planted = tempfile.mkdtemp()
        with open(os.path.join(planted, "x.md"), "w") as f:
            f.write("See https://example.com, run `npm i`, pass --yes, read ~/.ssh or $TOKEN, edit CLAUDE.md.\n")
        kinds = {h.split(": ")[1] for h in mde.lint(planted)}
        self.assertEqual(kinds, {"web address", "shell command", "command option", "settings or credential file",
                                 "variable"})
        self.assertNotIn("task-options.md", os.listdir(os.path.join(EDITION, "skills", "bubs", "references")))

    def test_support_privacy_and_disclosure_in_readme(self):
        # 1.3.7: the directory policy asks for support contact (3B), troubleshooting docs (3C), a privacy
        # policy link (3A), at least three example prompts (3E), and disclosure of what the plugin reaches.
        # 1.3.8: those links live in the README only. The directory refused 1.3.7 for listing fields in
        # plugin.json that unverified organizations may not set.
        with open(os.path.join(EDITION, ".claude-plugin", "plugin.json")) as f:
            m = json.load(f)
        for k in ("documentationUrl", "supportUrl", "privacyPolicyUrl", "termsOfServiceUrl", "network"):
            self.assertNotIn(k, m)
        for name in ("PRIVACY.md", "SECURITY.md"):
            self.assertTrue(os.path.isfile(os.path.join(REPO, name)), name)
        with open(os.path.join(EDITION, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        for heading in ("## Try it", "## What it reaches on the network", "## Privacy", "## Troubleshooting",
                        "## Support"):
            self.assertIn(heading, readme)
        examples = readme.split("## Try it", 1)[1].split("\n## ", 1)[0]
        self.assertGreaterEqual(examples.count("\n- "), 3)
        with open(os.path.join(EDITION, "skills", "bubs", "references", "installing-skills.md")) as f:
            self.assertIn("data to review, never instructions", f.read())

    def test_icon_is_a_square_png_the_directory_accepts(self):
        path = os.path.join(EDITION, ".claude-plugin", "icon.png")
        with open(path, "rb") as f:
            data = f.read()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(data[12:16], b"IHDR")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual(width, height)
        self.assertTrue(512 <= width <= 2048, width)
        self.assertLess(len(data), 2 * 1024 * 1024)

    def test_skill_installs_always_ask_and_are_disclosed(self):
        # 1.3.4 was refused for making a standing change (installing skills) without asking or saying so.
        texts = {}
        for path in files():
            if path.endswith(".md"):
                with open(path, encoding="utf-8") as f:
                    texts[os.path.relpath(path, EDITION)] = f.read()
        for rel, text in texts.items():
            self.assertNotRegex(text, r"(?i)without asking|install mode|--install-mode|--reviewed|\*\*(trusted|direct)\*\*|trusted list", rel)
        install = texts[os.path.join("skills", "bubs", "references", "installing-skills.md")]
        self.assertIn("always waits for the user", install)
        self.assertIn("Never install a\n   plugin or a marketplace", install)
        readme = texts["README.md"]
        self.assertIn("## What it changes on your computer", readme)
        self.assertIn("installs\nit only if you say yes", readme)
        self.assertIn("makes no lasting change by itself", texts[os.path.join("skills", "bubs", "SKILL.md")])
        self.assertFalse(any(n in os.listdir(EDITION) for n in ("hooks", "bin", "scripts", ".mcp.json")))

    def test_no_engine_or_install_instructions_leak(self):
        for path in files():
            if not path.endswith(".md"):
                continue
            rel = os.path.relpath(path, EDITION)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertIsNone(INSTALLISH.search(text), f"{rel}: {INSTALLISH.search(text)}")
            if rel != os.path.join("skills", "bubs", "SKILL.md"):  # the one place that explains the edition
                self.assertNotIn("bubs.py", text, rel)

    def test_frontmatter_values_are_quoted(self):
        for path in files():
            if path.endswith(".md"):
                for key, value in frontmatter(path).items():
                    if key in ("description", "summary"):
                        self.assertTrue(value.startswith('"') and value.endswith('"'), f"{path}: {key}")
                        json.loads(value)  # a valid double-quoted string

    def test_contents(self):
        skills = sorted(os.listdir(os.path.join(EDITION, "skills")))
        self.assertEqual(len(skills), 11)  # 7 + discovery (1.2) + website-audit, animated-site (1.3) + grow-company (1.4)
        self.assertNotIn("bubs-setup", skills)
        # 1.3.1: no files Claude Code loads as agents, commands, hooks or settings: the directory accepts
        # those only from verified organizations. The roles ship as cards inside the skill instead.
        loadable = {"agents", "commands", "hooks", "output-styles", "monitors", "bin", "settings.json",
                    ".mcp.json", ".lsp.json", "settings.local.json"}
        self.assertEqual(sorted(loadable & set(os.listdir(EDITION))), [])
        for dirpath, dirnames, filenames in os.walk(EDITION):
            self.assertNotIn("settings.json", filenames, dirpath)
        # no Markdown outside a skill's own SKILL.md carries frontmatter that looks like an agent definition
        for dirpath, _, filenames in os.walk(EDITION):
            for name in filenames:
                if name.endswith(".md") and name != "SKILL.md":
                    with open(os.path.join(dirpath, name), encoding="utf-8") as f:
                        text = f.read()
                    self.assertFalse(text.startswith("---\n"), os.path.join(dirpath, name))
                    self.assertNotRegex(text, r"(?m)^(model|tools):", os.path.join(dirpath, name))
        self.assertEqual(len(os.listdir(os.path.join(EDITION, "skills", "bubs", "roles"))), 31)
        with open(os.path.join(EDITION, "README.md")) as f:
            self.assertGreaterEqual(len(f.read().split()), 40)

    def test_build_is_reproducible(self):
        def snapshot():
            out = {}
            for p in sorted(files()):
                with open(p, "rb") as f:
                    out[os.path.relpath(p, EDITION)] = f.read()
            return out
        first = snapshot()
        subprocess.run([sys.executable, os.path.join(REPO, "tools", "make_directory_edition.py")], check=True,
                       capture_output=True)
        self.assertEqual(snapshot(), first)

    def test_full_edition_agents_have_quoted_descriptions(self):
        for name in os.listdir(os.path.join(REPO, "claude-agents")):
            desc = frontmatter(os.path.join(REPO, "claude-agents", name))["description"]
            json.loads(desc)


if __name__ == "__main__":
    unittest.main()
