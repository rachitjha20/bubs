"""Expertise packs (skills/bubs/expertise/<role>.md): one per built-in role, named in its card, short
enough to read on demand, and shipped in every edition with the card pointing at a file that exists."""
import os
import re
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "skills", "bubs")
ROLES = sorted(n[:-3] for n in os.listdir(os.path.join(SRC, "roles")) if n.endswith(".md"))
PACKS = sorted(n[:-3] for n in os.listdir(os.path.join(SRC, "expertise")) if n.endswith(".md"))
EXTRAS = [p for p in PACKS if p not in ROLES]  # topic packs, <role>-<topic>.md, read when the main pack says so
MAX_BYTES = 4000  # a pack is read whole by the role that needs it; it holds only what models skip by default


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class Packs(unittest.TestCase):
    def test_one_pack_per_role_and_topic_packs_named_after_a_role(self):
        self.assertEqual(len(ROLES), 31)
        self.assertTrue(set(ROLES) <= set(PACKS))
        self.assertIn("developer-laravel", EXTRAS)
        for extra in EXTRAS:
            role = next((r for r in ROLES if extra.startswith(r + "-")), None)
            self.assertIsNotNone(role, extra)
            # its role's main pack says when to read it, so nobody pays for it otherwise
            self.assertIn(f"`expertise/{extra}.md`", read("skills", "bubs", "expertise", role + ".md"), extra)

    def test_laravel_pack_is_dated_and_names_the_current_version(self):
        text = read("skills", "bubs", "expertise", "developer-laravel.md")
        self.assertIn("Laravel 13", text)
        self.assertIn("December 2026", text)
        self.assertIn("composer.lock", text)

    def test_packs_are_sectioned_and_short(self):
        for rid in PACKS:
            text = read("skills", "bubs", "expertise", rid + ".md")
            self.assertLessEqual(len(text.encode()), MAX_BYTES, rid)
            self.assertTrue(text.startswith("# "), rid)
            self.assertGreaterEqual(len(re.findall(r"(?m)^## ", text)), 3 if rid != "monitor" else 2, rid)
            self.assertIn("Read th", text.split("\n## ")[0], rid)  # tells the role what to skip  # tells the role to skip what it doesn't need

    def test_each_card_names_its_own_pack_once(self):
        for rid in ROLES:
            card = read("skills", "bubs", "roles", rid + ".md")
            self.assertEqual(card.count(f"`$SKILL_DIR/expertise/{rid}.md`"), 1, rid)
            self.assertEqual(len(re.findall(r"expertise/[a-z-]+\.md", card)), 1, rid)

    def test_the_captain_reads_a_pack_only_when_one_craft_is_the_job(self):
        for path in (("skills", "bubs", "SKILL.md"), ("directory-edition", "skills", "bubs", "SKILL.md"),
                     ("bubs-v2", "SKILL.md")):
            text = read(*path)
            self.assertIn("`expertise/`", text, path)
            self.assertIn("Skip it", text, path)

    def test_borrowed_packs_name_their_source_and_licence(self):
        credits = {"developer-web": "CC BY 4.0", "db-engineer-postgres": "MIT", "designer-astryx": "MIT",
                   "qa-tester-web": "Apache-2.0", "designer": "Apache-2.0", "developer": "MIT"}
        for rid, licence in credits.items():
            self.assertIn(licence, read("skills", "bubs", "expertise", rid + ".md"), rid)
        self.assertIn("skill-sources.md", read("CONTRIBUTING.md"))

    def test_topic_packs_say_when_they_load(self):
        for extra in EXTRAS:
            text = read("skills", "bubs", "expertise", extra + ".md")
            self.assertTrue("Load words:" in text or extra == "developer-laravel", extra)


class Editions(unittest.TestCase):
    def test_plugin_agents_point_at_the_installed_pack(self):
        for rid in ROLES:
            agent = read("claude-agents", f"bubs-{rid}.md")
            self.assertIn(f"`${{CLAUDE_PLUGIN_ROOT}}/skills/bubs/expertise/{rid}.md`", agent, rid)

    def test_directory_edition_v2_and_chatgpt_ship_every_pack(self):
        for rid in PACKS:
            src = read("skills", "bubs", "expertise", rid + ".md")
            self.assertEqual(read("directory-edition", "skills", "bubs", "expertise", rid + ".md"), src, rid)
            self.assertEqual(read("bubs-v2", "expertise", rid + ".md"), src, rid)
        for rid in ROLES:
            self.assertIn("the `bubs` skill's `expertise/%s.md`" % rid,
                          read("directory-edition", "skills", "bubs", "roles", rid + ".md"))
            self.assertIn("`expertise/%s.md`" % rid, read("bubs-v2", "roles", rid + ".md"))
        with zipfile.ZipFile(os.path.join(ROOT, "dist", "chatgpt", "bubs.zip")) as z:
            names = set(z.namelist())
        self.assertTrue(all(f"bubs/expertise/{rid}.md" in names for rid in PACKS))
        with zipfile.ZipFile(os.path.join(ROOT, "dist", "bubs-v2-skill.zip")) as z:
            names = set(z.namelist())
        self.assertTrue(all(f"bubs/expertise/{rid}.md" in names for rid in PACKS))

    def test_custom_gpt_knowledge_carries_the_packs(self):
        k = read("bubs-v2", "chatgpt", "knowledge", "07-expertise.md")
        self.assertEqual(k.count("<!-- expertise/"), len(PACKS))
        self.assertIn("07-expertise.md", read("chatgpt", "custom-gpt-instructions.md"))
        self.assertIn("<!-- 07-expertise.md -->", read("dist", "chatgpt", "bubs-knowledge.md"))


if __name__ == "__main__":
    unittest.main()
