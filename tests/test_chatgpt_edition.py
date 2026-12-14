"""The ChatGPT edition (1.4.0): one self-contained skill zip, since ChatGPT installs one skill per upload and
has no subagents, plus a knowledge file for a Custom GPT. Rebuilt from source each run."""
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
    for tool in ("make_directory_edition.py", "make_chatgpt_edition.py"):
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
                        if n.startswith("bubs-"))
        workflows = sorted(n[len("bubs/workflows/"):-3] for n in self.names if n.startswith("bubs/workflows/"))
        self.assertEqual(workflows, skills)
        self.assertIn("grow-company", workflows)
        table = self.read("bubs/SKILL.md").split("## 9. Workflows", 1)[1]
        for w in workflows:
            self.assertIn(f"`workflows/{w}.md`", table)

    def test_all_roles_and_no_install_reference(self):
        roles = [n for n in self.names if n.startswith("bubs/roles/") and n.endswith(".md")]
        self.assertEqual(len(roles), 31)
        self.assertNotIn("bubs/references/installing-skills.md", self.names)
        self.assertNotIn("bubs/scripts/", "".join(self.names))

    def test_no_links_to_other_skill_folders_or_engine(self):
        for n in self.names:
            if n.endswith(".md"):
                text = self.read(n)
                self.assertNotRegex(text, r"next to this skill|that folder's|\.\./bubs|subagent|\bSQ\b|bubs\.py", n)
                self.assertNotRegex(text, r"`bubs-[a-z-]+`(?! workflow)", n)

    def test_knowledge_file_has_every_role_and_workflow(self):
        with open(KNOWLEDGE, encoding="utf-8") as f:
            text = f.read()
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
