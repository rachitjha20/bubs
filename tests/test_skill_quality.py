"""Skill-writing rules Bubs adopted from the most-installed skills (1.3.1): descriptions say when to use
a skill rather than summarising its workflow, interviews carry recommended answers, the taste
checklist names today's generated-page defaults, and the Captain needs evidence before "done"."""
import os
import re
import unittest

from helpers import REPO

SKILLS = os.path.join(REPO, "skills")


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


class Descriptions(unittest.TestCase):
    def test_every_description_says_when_and_stays_short(self):
        for name in sorted(os.listdir(SKILLS)):
            path = os.path.join(SKILLS, name, "SKILL.md")
            if not os.path.isfile(path):
                continue
            desc = re.search(r'^description: "(.*)"$', read("skills", name, "SKILL.md"), re.M).group(1)
            self.assertLessEqual(len(desc), 700, name)          # metadata is always in context
            self.assertRegex(desc.lower(), r"\buse (it |this )?(when|whenever|for)\b|\bwhen\b", name)


class BorrowedPractices(unittest.TestCase):
    def test_interview_rounds_with_recommendations(self):
        card = read("skills", "bubs", "roles", "discovery-researcher.md")
        self.assertIn("Look before you ask", card)
        self.assertIn("Recommended", card)
        self.assertIn("recommended answer", read("skills", "bubs-discovery", "SKILL.md"))

    def test_taste_checklist_names_current_defaults(self):
        text = read("skills", "bubs", "references", "taste-checklist.md")
        for needle in ("#F4F1EA", "SaaS-card kit", "ALL-CAPS eyebrow", "Numbered markers", "subject's own world"):
            self.assertIn(needle, text)
        self.assertIn("taste-checklist.md", read("skills", "bubs", "roles", "designer.md"))

    def test_evidence_before_done_and_root_cause_first(self):
        self.assertIn("Red flags", read("skills", "bubs", "SKILL.md"))
        self.assertIn("touch different files", read("skills", "bubs", "SKILL.md"))
        dev = read("skills", "bubs", "roles", "developer.md")
        self.assertIn("find the cause before changing anything", dev)
        self.assertIn("two fixes have failed", dev)
