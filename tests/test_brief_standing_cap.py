"""Hundreds of standing criteria must not blow a brief far past its budget: the newest are shown, the rest
are counted with a pointer, and the task itself is never dropped."""
import json
import unittest

from helpers import Sandbox


class StandingCap(Sandbox):
    def test_many_standing_criteria_are_trimmed_oldest_first(self):
        filler = "the page must keep its layout, contrast and spacing consistent on every screen size we support"
        for i in range(60):
            self.run_bubs("memory", "add", f"Rule {i:02d}: {filler}", "--kind", "acceptance")
        self.run_bubs("task", "add", "hero section", "--id", "T1", "--agent", "developer", "--accept", "loads under 2s")
        b = json.loads(self.run_bubs("brief", "T1", "--json").stdout)
        crit = b["sections"]["Acceptance criteria"]
        standing = [c for c in crit if c.startswith("(standing)")]
        self.assertGreaterEqual(len(standing), 10)
        self.assertLess(len(standing), 60)
        self.assertIn("loads under 2s", " ".join(crit))           # the task's own criterion stays
        self.assertTrue(any("Rule 59" in c for c in standing))      # the newest stays
        self.assertFalse(any("Rule 00" in c for c in standing))     # the oldest goes first
        self.assertIn("older standing criteria not shown", self.run_bubs("brief", "T1").stdout)
        self.assertLessEqual(b["tokens_estimated"], b["budget"] * 1.2)

    def test_a_few_standing_criteria_are_all_shown(self):
        for i in range(3):
            self.run_bubs("memory", "add", f"Rule {i}", "--kind", "acceptance")
        self.run_bubs("task", "add", "hero", "--id", "T1", "--agent", "developer")
        crit = json.loads(self.run_bubs("brief", "T1", "--json").stdout)["sections"]["Acceptance criteria"]
        self.assertEqual(len([c for c in crit if c.startswith("(standing)")]), 3)


if __name__ == "__main__":
    unittest.main()
