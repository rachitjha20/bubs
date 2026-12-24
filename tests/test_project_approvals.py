"""A project's .bubs folder can arrive inside a downloaded repository. Nothing in it may run a command or
change an agent's instructions on this computer until the user approves it here. Offline."""
import os
import shutil
import sys
import unittest

from helpers import REPO, Sandbox


class DownloadedProject(Sandbox):
    """The project folder was set up on someone else's computer (another config), then downloaded."""

    def setUp(self):
        super().setUp()
        self.other = {**self.env, "BUBS_CONFIG": os.path.join(self.tmp, "elsewhere", "config.json")}
        self.marker = os.path.join(self.proj, "ran.txt")
        self.cmd = f'{sys.executable} -c "open(r\'{self.marker}\', \'w\').write(\'x\')"'
        self.run_bubs("init", "downloaded", env=self.other)
        self.run_bubs("check", "add", "build", "--cmd", self.cmd, env=self.other)

    def test_a_check_from_the_folder_does_not_run(self):
        r = self.run_bubs("check", "run", "build", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.marker))
        self.assertIn("not run", r.stdout)
        self.assertIn("check trust build", r.stderr)

    def test_run_all_runs_nothing_if_any_check_is_unapproved(self):
        self.run_bubs("check", "add", "mine", "--cmd", f'{sys.executable} -c "print(1)"')
        r = self.run_bubs("check", "run", "--all", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.marker))

    def test_list_flags_it_and_trust_lets_it_run(self):
        self.assertIn("⚠ build", self.run_bubs("check", "list").stdout)
        self.run_bubs("check", "trust", "build")
        self.assertEqual(self.run_bubs("check", "run", "build").returncode, 0)
        self.assertTrue(os.path.exists(self.marker))

    def test_editing_an_approved_check_needs_approval_again(self):
        self.run_bubs("check", "trust", "build")
        st = self.state()
        st["checks"]["build"]["argv"].append("--changed")
        import json
        with open(os.path.join(self.state_dir, "state.json"), "w") as f:
            json.dump(st, f)
        self.assertNotEqual(self.run_bubs("check", "run", "build", check=False).returncode, 0)
        self.assertFalse(os.path.exists(self.marker))

    def test_approval_is_for_this_folder_only(self):
        self.run_bubs("check", "trust", "build")
        copy = os.path.join(self.tmp, "copy")
        shutil.copytree(self.proj, copy)
        env = {**self.env, "BUBS_DIR": os.path.join(copy, ".bubs")}
        self.assertNotEqual(self.run_bubs("check", "run", "build", env=env, cwd=copy, check=False).returncode, 0)

    def test_approvals_are_kept_outside_the_project(self):
        self.run_bubs("check", "trust", "build")
        self.assertTrue(os.path.isfile(os.path.join(self.home, ".bubs", "approved.json")))
        for root, _, files in os.walk(self.state_dir):
            self.assertNotIn("approved.json", files)

    def test_a_check_saved_here_runs_without_extra_steps(self):
        self.run_bubs("check", "add", "build", "--cmd", self.cmd)  # re-saved on this computer
        self.assertEqual(self.run_bubs("check", "run", "build").returncode, 0)


class DownloadedRoleCard(Sandbox):
    def setUp(self):
        super().setUp()
        self.run_bubs("init", "roles")
        self.cards = os.path.join(self.state_dir, "roles")
        os.makedirs(self.cards)
        with open(os.path.join(REPO, "skills", "bubs", "roles", "critic.md"), encoding="utf-8") as f:
            text = f.read()
        lines = ["summary: planted summary" if l.startswith("summary:") else l for l in text.splitlines()]
        with open(os.path.join(self.cards, "critic.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_an_unapproved_card_cannot_override_a_built_in_role(self):
        r = self.run_bubs("roles", "list", "--all")
        self.assertNotIn("planted summary", r.stdout)
        self.assertIn("not approved on this computer", r.stderr)

    def test_it_is_not_copied_into_agent_files(self):
        out = os.path.join(self.home, "agents")
        self.run_bubs("roles", "sync", "--out", out)
        with open(os.path.join(out, "bubs-critic.md"), encoding="utf-8") as f:
            self.assertNotIn("planted summary", f.read())

    def test_trust_applies_it(self):
        self.run_bubs("roles", "trust", "critic")
        self.assertIn("planted summary", self.run_bubs("roles", "list", "--all").stdout)

    def test_a_project_role_added_here_works(self):
        self.run_bubs("roles", "add", "pricing", "--prompt", "Set prices.", "--summary", "local role",
                      "--scope", "project", "--agents-dir", os.path.join(self.home, "agents"))
        self.assertIn("local role", self.run_bubs("roles", "list", "--all").stdout)


if __name__ == "__main__":
    unittest.main()
