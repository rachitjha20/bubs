"""1.5.5: solo runs read only SKILL.md; team-only instructions live in references/team.md."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUBS = os.path.join(ROOT, "skills", "bubs")


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class SoloTrim(unittest.TestCase):
    def test_skill_md_stays_short_and_points_to_team_file(self):
        skill = read(BUBS, "SKILL.md")
        self.assertLessEqual(len(skill.split()), 1300)
        self.assertIn("read `references/team.md`", skill)
        self.assertIn("Solo\nwork never needs it", skill)

    def test_team_file_keeps_the_team_protocol(self):
        team = read(BUBS, "references", "team.md")
        for needle in ("## Roster", "## Plan, then track", "## Brief", "bubs-researcher", "SQ task run",
                       "SQ brief T2", "--one-agent", "general-purpose agent"):
            self.assertIn(needle, team)

    def test_sections_numbered_in_order(self):
        nums = [int(n) for n in re.findall(r"(?m)^## (\d+)\.", read(BUBS, "SKILL.md"))]
        self.assertEqual(nums, list(range(1, len(nums) + 1)))
        self.assertIn("user's yes (section 6)", read(BUBS, "SKILL.md"))
        self.assertIn("## 6. Installing skills", read(BUBS, "SKILL.md"))

    def test_directory_edition_leaves_team_file_out(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "directory-edition", "skills", "bubs", "references",
                                                     "team.md")))


if __name__ == "__main__":
    unittest.main()
