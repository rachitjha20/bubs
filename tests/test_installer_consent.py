"""install.sh asks before it changes Claude Code's settings.json (weekly policy check, Dec 2026)."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class InstallerAsksFirst(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="bubs-install-")
        self.addCleanup(shutil.rmtree, self.home, True)
        self.settings = os.path.join(self.home, ".claude", "settings.json")
        os.makedirs(os.path.dirname(self.settings))
        with open(self.settings, "w") as f:
            json.dump({"model": "opus"}, f)

    def install(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BUBS_", "SQUAD_", "CLAUDE_"))}
        env["HOME"] = self.home
        return subprocess.run(["bash", os.path.join(REPO, "install.sh"), "--install-mode=ask", *args],
                              env=env, cwd=self.home, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=120, check=True).stdout

    def read(self):
        with open(self.settings) as f:
            return json.load(f)

    def test_without_an_answer_settings_are_left_alone(self):
        out = self.install()
        self.assertEqual(self.read(), {"model": "opus"})
        self.assertFalse(os.path.exists(self.settings + ".bubs-backup"))
        self.assertIn("Bubs would like to add", out)
        self.assertIn("--yes", out)
        self.assertTrue(os.path.isdir(os.path.join(self.home, ".claude", "skills", "bubs")))

    def test_yes_adds_hooks_and_status_line_and_keeps_a_backup(self):
        self.install("--yes")
        cfg = self.read()
        self.assertEqual(cfg["model"], "opus")
        self.assertIn("bubs.py", cfg["statusLine"]["command"])
        for event in ("PreToolUse", "SubagentStop", "SessionEnd"):
            self.assertIn("bubs.py", json.dumps(cfg["hooks"][event]))
        with open(self.settings + ".bubs-backup") as f:
            self.assertEqual(json.load(f), {"model": "opus"})
        out = self.install("--yes")  # a second run adds nothing twice
        self.assertIn("nothing to change", out)
        self.assertEqual(len(self.read()["hooks"]["Stop"]), 1)

    def test_skipped_parts_are_not_offered(self):
        out = self.install("--no-hooks", "--no-statusline")
        self.assertNotIn("Bubs would like to add", out)
        self.assertEqual(self.read(), {"model": "opus"})


if __name__ == "__main__":
    unittest.main()
