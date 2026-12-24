"""Text from agents or a downloaded project folder can't drive the terminal, and odd bytes can't crash bubs.py.
Found by the round-2 stress tests (evals/round2). Offline."""
import os
import subprocess
import sys
import unittest

from helpers import BUBS, Sandbox


class TerminalSafety(Sandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("init", "terminal")

    def test_escape_sequences_in_titles_are_not_printed_raw(self):
        self.run_bubs("task", "add", "\x1b[2J\x1b]0;renamed\x07 title", "--agent", "builder", "--id", "T1")
        out = self.run_bubs("task", "list").stdout
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x07", out)
        self.assertIn("title", out)

    def test_bidi_overrides_and_carriage_returns_are_neutralised(self):
        self.run_bubs("memory", "add", "safe\u202etxt.exe\rhidden", "--kind", "decision")
        out = self.run_bubs("memory", "list").stdout
        self.assertNotIn("\u202e", out)
        self.assertNotIn("\r", out)

    def test_the_title_is_stored_unchanged(self):
        self.run_bubs("task", "add", "a\x1b[31mb", "--agent", "builder", "--id", "T1")
        self.assertEqual(self.state()["tasks"][0]["title"], "a\x1b[31mb")

    def test_invalid_utf8_argument_is_saved_with_a_replacement_character(self):
        r = subprocess.run([sys.executable.encode(), BUBS.encode(), b"task", b"add", b"bad \xff utf8", b"--agent",
                            b"builder", b"--id", b"T9"], cwd=self.proj, env=self.env, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertNotIn(b"Traceback", r.stderr)
        self.assertEqual(self.state()["tasks"][0]["title"], "bad \ufffd utf8")


if __name__ == "__main__":
    unittest.main()
