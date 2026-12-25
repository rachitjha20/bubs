"""The ChatGPT edition: one self-contained skill zip, since ChatGPT installs one skill per upload and has no
subagents, plus a knowledge file for a Custom GPT. Since 1.5.3 it is cut from Bubs V2, so it carries V2's
security policy, trust order, capability check and Contracts. Rebuilt from source each run."""
import hashlib
import os
import re
import subprocess
import sys
import unittest
import zipfile

from helpers import REPO

OUT = os.path.join(REPO, "dist", "chatgpt")
ZIP = os.path.join(OUT, "bubs.zip")
KNOWLEDGE = os.path.join(OUT, "bubs-knowledge.md")


def build():
    for tool in ("make_directory_edition.py", "make_bubs_v2.py", "make_chatgpt_edition.py"):
        subprocess.run([sys.executable, os.path.join(REPO, "tools", tool)], check=True, capture_output=True)


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class ChatGPTEdition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        cls.z = zipfile.ZipFile(ZIP)
        cls.names = cls.z.namelist()

    @classmethod
    def tearDownClass(cls):
        cls.z.close()

    def read(self, name):
        return self.z.read(name).decode("utf-8")

    def test_one_skill_folder_at_the_top(self):
        self.assertEqual({n.split("/")[0] for n in self.names}, {"bubs"})
        skill = self.read("bubs/SKILL.md")
        self.assertTrue(skill.startswith("---\nname: bubs\ndescription: \""))
        desc = re.search(r'^description: "(.*)"$', skill, re.M).group(1)
        self.assertLessEqual(len(desc), 1024)  # the Agent Skills limit

    def test_every_quick_start_skill_is_a_workflow_and_listed(self):
        skills = sorted(n[len("bubs-"):] for n in os.listdir(os.path.join(REPO, "directory-edition", "skills"))
                        if n.startswith("bubs-") and n != "bubs-setup")
        workflows = sorted(n[len("bubs/workflows/"):-3] for n in self.names if n.startswith("bubs/workflows/"))
        self.assertEqual(workflows, skills)
        table = self.read("bubs/SKILL.md").split("## 5. Select a workflow", 1)[1].split("\n## 6.", 1)[0]
        for w in workflows:
            self.assertIn(f"`workflows/{w}.md`", table)

    def test_all_roles_with_contracts_and_the_security_policy(self):
        roles = [n for n in self.names if n.startswith("bubs/roles/") and n.endswith(".md")]
        self.assertEqual(len(roles), 31)
        for n in roles:
            self.assertIn("## Contract (V2)", self.read(n), n)
        self.assertIn("bubs/security/security-policy.md", self.names)
        skill = self.read("bubs/SKILL.md")
        self.assertIn("## 0. Who outranks whom", skill)
        self.assertIn("CAN: agents=", skill)
        self.assertIn("Skip it for one-line questions", skill)

    def test_same_captain_as_bubs_v2(self):
        """One text to fix: the ChatGPT Captain is V2's, plus only the short ChatGPT note."""
        with open(os.path.join(REPO, "bubs-v2", "SKILL.md"), encoding="utf-8") as f:
            v2 = f.read()
        mine = self.read("bubs/SKILL.md")
        self.assertIn("**In ChatGPT.**", mine)
        for section in ("## 0. ", "## 6. ", "## 8. ", "## 9. ", "## 10. "):
            body = v2.split(section, 1)[1].split("\n## ", 1)[0]
            self.assertIn(body, mine, section)

    def test_lean_no_setup_tests_runner_or_other_runtimes(self):
        for prefix in ("bubs/chatgpt/", "bubs/openai-api/", "bubs/tests/", "bubs/scripts/"):
            self.assertFalse([n for n in self.names if n.startswith(prefix)], prefix)
        self.assertEqual([n for n in self.names if n.startswith("bubs/runtimes/")], ["bubs/runtimes/chatgpt.md"])
        for bad in ("bubs/README.md", "bubs/CHANGELOG.md", "bubs/MIGRATION.md"):
            self.assertNotIn(bad, self.names)

    def test_every_named_path_is_shipped(self):
        path = re.compile(r"`((?:security|roles|workflows|teams|references|runtimes|compatibility|chatgpt|tests|"
                          r"openai-api)/[A-Za-z0-9_./-]+)`")
        for n in self.names:
            if n.endswith(".md"):
                for ref in path.findall(self.read(n)):
                    self.assertIn("bubs/" + ref, self.names, f"{n} names {ref}")

    def test_no_old_port_contradictions(self):
        """The V1 port told ChatGPT it can't spawn agents, then to spawn them, and gave made-up token costs."""
        skill = self.read("bubs/SKILL.md")
        for old in ("A spawned agent costs", "60–120k tokens", "stop spawning", "spawned in parallel"):
            self.assertNotIn(old, skill)

    def test_no_engine_commands(self):
        for n in self.names:
            if n.endswith(".md"):
                self.assertNotRegex(self.read(n), r"bubs\.py|\bSQ\b", n)

    def test_knowledge_file_has_every_role_and_workflow(self):
        with open(KNOWLEDGE, encoding="utf-8") as f:
            text = f.read()
        for part in ("01-captain.md", "02-security-policy.md", "03-roles.md", "04-workflows.md",
                     "05-teams-and-references.md", "06-runtime-chatgpt.md"):
            self.assertIn(f"<!-- {part} -->", text)
        for n in self.names:
            if n.startswith(("bubs/roles/", "bubs/workflows/")):
                self.assertIn(f"<!-- {n[len('bubs/'):]} -->", text)

    def test_reproducible(self):
        before = (sha(ZIP), sha(KNOWLEDGE))
        build()
        self.assertEqual((sha(ZIP), sha(KNOWLEDGE)), before)

    def test_custom_gpt_instructions_fit(self):
        with open(os.path.join(REPO, "chatgpt", "custom-gpt-instructions.md"), encoding="utf-8") as f:
            text = f.read()
        body = text.split("\n---\n", 1)[1]
        self.assertLessEqual(len(body), 8000)  # the Custom GPT instructions limit
        self.assertIn("bubs-knowledge.md", body)


if __name__ == "__main__":
    unittest.main()
