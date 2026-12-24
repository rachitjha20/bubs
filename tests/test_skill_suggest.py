"""Suggesting a skill for a task: `skills suggest` ranks the skills already here (Bubs's quick-start skills,
then the user's and the project's installed ones), and the Captain asks the user before using one or
looking for another. Offline: nothing is searched or installed."""
import json
import os
import unittest

from helpers import REPO, Sandbox


def text(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return " ".join(f.read().split())


class SuggestTest(Sandbox):
    def suggest(self, task):
        return json.loads(self.run_bubs("skills", "suggest", task, "--json").stdout)["suggestions"]

    def test_bubs_skills_for_common_requests(self):
        cases = {"is this a good idea: an app for dog walkers in Pune": "bubs-idea-check",
                 "plan my launch and pricing": "bubs-launch-plan",
                 "make an investor deck for my startup": "bubs-pitch-deck",
                 "review my pull request for security bugs": "bubs-code-review",
                 "build me a website for my bakery": "bubs-discovery",
                 "my site looks off on mobile, can you check it": "bubs-website-audit",
                 "grow my business, here are our numbers": "bubs-grow-company"}
        for task, want in cases.items():
            got = self.suggest(task)
            self.assertTrue(got, task)
            self.assertEqual(got[0]["name"], want, task)
            self.assertEqual(got[0]["source"], "bubs")

    def test_nothing_fits_says_so_and_offers_to_look(self):
        self.assertEqual(self.suggest("translate this poem into French"), [])
        out = self.run_bubs("skills", "suggest", "translate this poem into French").stdout
        self.assertIn("No skill here fits", out)
        self.assertIn("look for one on GitHub", out)

    def test_an_installed_skill_is_suggested_with_its_source(self):
        folder = os.path.join(self.home, ".claude", "skills", "poem-translator")
        os.makedirs(folder)
        with open(os.path.join(folder, "SKILL.md"), "w") as f:
            f.write('---\nname: poem-translator\ndescription: "Translate poems and song lyrics into French, '
                    'Spanish or Hindi, keeping rhyme and metre. Use when someone says \\"translate this poem\\"."\n---\nBody\n')
        got = self.suggest("translate this poem into French")
        self.assertEqual(got[0]["name"], "poem-translator")
        self.assertEqual(got[0]["source"], "installed")
        out = self.run_bubs("skills", "suggest", "translate this poem into French").stdout
        self.assertIn("Ask the user before going on: use poem-translator, or look for another skill", out)

    def test_the_captain_asks_before_using_or_downloading(self):
        for t in (text("skills", "bubs", "SKILL.md"), text("directory-edition", "skills", "bubs", "SKILL.md"),
                  text("bubs-v2", "SKILL.md")):                   # whitespace collapsed
            self.assertIn("use it, or look for another", t)
            self.assertIn("Ask once per", t)
            self.assertIn("someone", t.split("use it, or look for another")[1][:900])   # whose instructions
        self.assertIn('SQ skills suggest "<the request>"', text("skills", "bubs", "SKILL.md"))
        self.assertNotIn("skills suggest", text("directory-edition", "skills", "bubs", "SKILL.md"))  # no commands there


if __name__ == "__main__":
    unittest.main()
