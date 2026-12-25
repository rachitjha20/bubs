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


class Budgets(unittest.TestCase):
    """What's sent on every run stays small; detail lives in references loaded when needed."""

    def words(self, *parts):
        text = read(*parts)
        if text.startswith("---\n"):
            text = text.split("\n---\n", 1)[1]
        return len(text.split())

    def test_captain_prompt_and_qa_card_stay_lean(self):
        self.assertLessEqual(self.words("skills", "bubs", "SKILL.md"), 2000)
        self.assertLessEqual(self.words("skills", "bubs", "roles", "qa-tester.md"), 450)

    def test_moved_detail_is_still_reachable(self):
        skill = read("skills", "bubs", "SKILL.md")
        for ref in ("task-options.md", "installing-skills.md", "company-mode.md"):
            self.assertIn(f"references/{ref}", skill)
            self.assertTrue(os.path.isfile(os.path.join(SKILLS, "bubs", "references", ref)), ref)
        opts = read("skills", "bubs", "references", "task-options.md")
        for needle in ("--minor", "--review", "probe", "check add", "recover", "unmeasured"):
            self.assertIn(needle, opts)
        self.assertIn("--reviewed", read("skills", "bubs", "references", "installing-skills.md"))
        self.assertIn("roles add", read("skills", "bubs", "references", "company-mode.md"))

    def test_plan_steps_name_their_check(self):
        self.assertIn("CHECK:", read("skills", "bubs", "references", "team.md"))
        self.assertIn('--accept "<its CHECK>"', read("skills", "bubs", "references", "team.md"))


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
        self.assertIn("touch different files", read("skills", "bubs", "references", "team.md"))
        dev = read("skills", "bubs", "roles", "developer.md")
        self.assertIn("find the cause before changing anything", dev)
        self.assertIn("two fixes have failed", dev)


class RoleInputs(unittest.TestCase):
    """A role that reads another role's file must still work when that file doesn't exist: in company mode
    there is no idea-verdict.md or architecture.md, and a Captain may run a role on its own."""

    HANDOFFS = ("idea-verdict.md", "architecture.md", "product.md", "marketing.md", "sales.md",
                "company-profile.md", "analysis.md", "strategy.md", "forecast.md")
    FALLBACK = re.compile(r"if there's no such file|if (it|they) exist|if the project has one|or (the|your) brief\b")

    def test_every_handoff_file_has_a_fallback(self):
        roles = os.path.join(SKILLS, "bubs", "roles")
        for name in sorted(os.listdir(roles)):
            body = read("skills", "bubs", "roles", name).split("\n---\n", 1)[1]
            for sentence in re.split(r"(?<=[.:])\s", body):
                reads = [h for h in self.HANDOFFS if f"`{h}`" in sentence
                         and not re.search(rf"(write|return|build) `{re.escape(h)}`", sentence, re.I)]
                if reads and not re.search(r"^(Never|Every)", sentence.strip()):
                    with self.subTest(role=name, file=reads[0]):
                        self.assertRegex(sentence, self.FALLBACK)

    def test_role_cards_read_as_english(self):
        for name in os.listdir(os.path.join(SKILLS, "bubs", "roles")):
            self.assertNotIn("in an Bubs", read("skills", "bubs", "roles", name), name)

    def test_critic_checks_acceptance_criteria(self):
        self.assertIn("acceptance criterion", read("skills", "bubs", "roles", "critic.md"))
