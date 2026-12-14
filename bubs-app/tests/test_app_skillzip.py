"""The standalone skill zip (bubs-v2-skill.zip): deterministic build, layout check, CLI command, and the
install steps naming a file that really exists. Also the Gemini CLI route being labelled unverified."""
import io
import os
import shutil
import tempfile
import unittest
import zipfile

import app_helpers  # noqa: F401  (sets the import path)
from bubs_core import BubsError, install, skillzip
from bubs_core.catalog import skill_dir
from bubs_core.cli import main, wizard


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return path


GOOD = "---\nname: bubs\ndescription: \"Runs a team.\"\n---\n# Bubs\n"


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-sz-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_build_is_deterministic_and_passes_its_own_check(self):
        a = skillzip.build(os.path.join(self.tmp, "a", skillzip.NAME))
        b = skillzip.build(os.path.join(self.tmp, "b", skillzip.NAME))
        with open(a["path"], "rb") as fa, open(b["path"], "rb") as fb:
            self.assertEqual(fa.read(), fb.read())
        info = skillzip.check(a["path"])
        self.assertEqual((info["top"], info["name"]), ("bubs", "bubs"))
        with zipfile.ZipFile(a["path"]) as z:
            names = z.namelist()
            self.assertIn("bubs/SKILL.md", names)
            self.assertTrue(all(n.startswith("bubs/") for n in names))
            self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])
            self.assertEqual({i.date_time for i in z.infolist()}, {skillzip.FIXED})
        self.assertFalse(os.path.exists(a["path"] + ".part"))

    def test_build_skips_caches(self):
        src = os.path.join(self.tmp, "src")
        shutil.copytree(skill_dir(), src)
        os.makedirs(os.path.join(src, "__pycache__"))
        open(os.path.join(src, "__pycache__", "x.pyc"), "w").close()
        open(os.path.join(src, "y.tmp"), "w").close()
        out = skillzip.build(os.path.join(self.tmp, skillzip.NAME), src=src)
        with zipfile.ZipFile(out["path"]) as z:
            self.assertFalse([n for n in z.namelist() if "__pycache__" in n or n.endswith(".tmp")])

    @unittest.skipUnless(app_helpers.IN_REPO, "needs the repository's dist/")
    def test_matches_the_repository_zip_byte_for_byte(self):
        out = skillzip.build(os.path.join(self.tmp, skillzip.NAME), src=os.path.join(app_helpers.REPO, "bubs-v2"))
        repo_zip = os.path.join(app_helpers.REPO, "dist", skillzip.NAME)
        with open(os.path.join(app_helpers.REPO, "bubs-v2", "SKILL.md"), "rb") as f:
            crlf = b"\r\n" in f.read()
        if not crlf:
            with open(out["path"], "rb") as a, open(repo_zip, "rb") as b:
                self.assertEqual(a.read(), b.read())
            return
        # A checkout with Windows line endings (git core.autocrlf) changes the bytes of every text file, so
        # compare names and contents with line endings normalised instead.
        with zipfile.ZipFile(out["path"]) as a, zipfile.ZipFile(repo_zip) as b:
            self.assertEqual(a.namelist(), b.namelist())
            for n in a.namelist():
                self.assertEqual(a.read(n).replace(b"\r\n", b"\n"), b.read(n).replace(b"\r\n", b"\n"), n)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-sz-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def bad(self, files, needle):
        path = make_zip(os.path.join(self.tmp, "x.zip"), files)
        with self.assertRaises(BubsError) as e:
            skillzip.check(path)
        self.assertIn(needle, str(e.exception))

    def test_good_layout_passes(self):
        info = skillzip.check(make_zip(os.path.join(self.tmp, "ok.zip"), {"bubs/SKILL.md": GOOD, "bubs/roles/a.md": "x"}))
        self.assertEqual(info["files"], 2)

    def test_rejects_bad_layouts_and_metadata(self):
        self.bad({"SKILL.md": GOOD}, "one top folder")                         # files at the root
        self.bad({"bubs/SKILL.md": GOOD, "other/x.md": "x"}, "one top folder")
        self.bad({"bubs/README.md": "x"}, "no bubs/SKILL.md")
        self.bad({"bubs/inner/SKILL.md": GOOD}, "no bubs/SKILL.md")            # nested one level too deep
        self.bad({"bubs/SKILL.md": "# no frontmatter"}, "no frontmatter")
        self.bad({"bubs/SKILL.md": "---\ndescription: d\n---\n"}, "no name")
        self.bad({"bubs/SKILL.md": "---\nname: bubs\n---\n"}, "no description")
        self.bad({"bubs/SKILL.md": GOOD.replace("name: bubs", "name: other")}, "differs from folder")
        self.bad({"bubs/SKILL.md": f"---\nname: bubs\ndescription: {'d' * 1100}\n---\n"}, "max 1024")
        self.bad({"bubs/SKILL.md": GOOD, "bubs/../evil": "x"}, "unsafe path")
        self.bad({"bubs/SKILL.md": GOOD, "bubs/__pycache__/a.pyc": "x"}, "cache file")

    def test_not_a_zip(self):
        p = os.path.join(self.tmp, "n.zip")
        with open(p, "w") as f:
            f.write("nope")
        with self.assertRaises(BubsError):
            skillzip.check(p)


class CommandAndStepsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-sz-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cli_writes_a_checked_zip_where_asked(self):
        out = os.path.join(self.tmp, "here", skillzip.NAME)
        lines = []
        self.assertEqual(main(["skill-zip", "--out", out], say=lines.append), 0)
        self.assertTrue(os.path.isfile(out))
        self.assertIn(os.path.abspath(out), lines[-1])
        self.assertIn("checked", lines[-1])

    def test_upload_steps_name_a_path_that_exists_or_the_command(self):
        first = install.steps("chatgpt")[0]
        shipped = skillzip.find_shipped()
        if shipped:
            self.assertIn(shipped, first)
            self.assertTrue(os.path.isfile(shipped))
        else:
            self.assertIn("python -m bubs_core skill-zip", first)
        self.assertEqual(install.steps("claude-ai")[0], first)

    def test_wizard_offers_to_write_the_zip_when_none_is_shipped(self):
        import unittest.mock as mock
        answers = iter(["1", "1", "y"])            # skill mode, chatgpt, yes write it
        lines = []
        with mock.patch.object(skillzip, "find_shipped", return_value=None), \
                mock.patch.dict(os.environ, {"BUBS_HOME": os.path.join(self.tmp, "home")}):
            wizard(ask=lambda q="": next(answers, ""), say=lines.append, project_dir=self.tmp)
        path = os.path.join(self.tmp, skillzip.NAME)
        self.assertTrue(os.path.isfile(path))
        self.assertTrue(any(path in l for l in lines))
        skillzip.check(path)

    def test_gemini_route_is_labelled_unverified(self):
        r = install.RUNTIMES["gemini-cli"]
        self.assertFalse(r["verified"])
        self.assertIn("unverified", r["label"].lower())
        self.assertTrue(any("Unverified" in s for s in install.steps("gemini-cli")))

    @unittest.skipUnless(app_helpers.IN_REPO, "needs the repository root")
    def test_gemini_manifest_in_the_repository_has_the_fields_the_route_relies_on(self):
        import json
        with open(os.path.join(app_helpers.REPO, "gemini-extension.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(m["name"], "bubs")
        self.assertTrue(m.get("version"))
        self.assertTrue(os.path.isfile(os.path.join(app_helpers.REPO, m["contextFileName"])))
        self.assertTrue(os.path.isfile(os.path.join(app_helpers.REPO, "skills", "bubs", "SKILL.md")))


if __name__ == "__main__":
    unittest.main()
