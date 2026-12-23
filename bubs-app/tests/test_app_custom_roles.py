"""Your own roles: Markdown cards in <BUBS_HOME>/roles/ join the catalog, the Captain can plan with them and
tasks run with their card, bad cards are skipped and reported, built-in roles can't be replaced, and the
starter card is written without overwriting anything."""
import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import app_helpers  # noqa: F401
from bubs_core import catalog as cat
from bubs_core import cli
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
from bubs_core.usage import Ledger

BAKER = """# 🍞 Baker

- **Does:** Plans tomorrow's bake from today's sales so less bread is thrown away
- **When to invoke:** the goal is about baking quantities, waste or production
- **Output:** a table of items and quantities
- **Model size:** small

You are 🍞 **Baker**. Read the sales in your brief, find each item's average and its worst day, and plan
tomorrow's quantities so the shelf runs out an hour before closing. Say which numbers you assumed.
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-roles-")
        self.folder = os.path.join(self.tmp, "roles")
        os.makedirs(self.folder)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def card(self, name, text):
        with open(os.path.join(self.folder, name), "w", encoding="utf-8") as f:
            f.write(text)


class LoadTest(Base):
    def test_a_good_card_joins_the_catalog(self):
        self.card("baker.md", BAKER)
        roles = Catalog(custom=self.folder).roles()
        self.assertIn("critic", roles)                     # the built-in ones are all still there
        b = roles["baker"]
        self.assertEqual((b["name"], b["emoji"], b["team"], b["size"], b["custom"]), ("Baker", "🍞", "custom", "small", True))
        self.assertIn("less bread", b["does"])
        self.assertIn("baking quantities", b["when"])

    def test_bad_cards_are_skipped_and_reported(self):
        cases = {
            "critic.md": BAKER,                                       # a built-in id
            "Bad Name.md": BAKER,
            "nodoes.md": BAKER.replace("- **Does:**", "- **Did:**"),
            "template.md": cat.TEMPLATE.format(emoji="🧩", name="Template"),
            "huge.md": BAKER + "x" * cat.CUSTOM_MAX,
            "secret.md": BAKER + "\nkey: sk-ant-api03-" + "a" * 60 + "\n",
            "size.md": BAKER.replace("Model size:** small", "Model size:** tiny"),
            "short.md": "# 🧪 Short\n\n- **Does:** something\n\nHi.\n",
        }
        for name, text in cases.items():
            self.card(name, text)
        self.card("notes.txt", "ignored: not a card")
        c = Catalog(custom=self.folder)
        roles = c.roles()
        self.assertFalse([r for r in roles.values() if r.get("custom")])
        self.assertEqual(set(c.custom_errors), set(cases))
        self.assertIn("built-in", c.custom_errors["critic.md"])
        self.assertNotIn("Baker", roles["critic"]["name"])          # the built-in critic is untouched

    def test_no_folder_no_custom_roles(self):
        self.assertEqual(len(Catalog(custom=False).roles()), 31)
        self.assertEqual(len(Catalog(custom=os.path.join(self.tmp, "missing")).roles()), 31)


class RunTest(Base):
    def setUp(self):
        super().setUp()
        self.db = Database(os.path.join(self.tmp, "bubs.db"))

    def tearDown(self):
        self.db.close()
        super().tearDown()

    def test_the_captain_can_pick_it_and_the_task_runs_with_its_card(self):
        self.card("baker.md", BAKER)
        menus = []

        def responder(req):
            if "JSON" in (req.system or ""):
                menus.append(req.system)
                return '{"goal":"g","tasks":[{"id":"t1","role":"baker","task":"plan tomorrow\'s bake"}]}'
            return "| item | qty |"
        provider = make("mock", responder=responder)
        o = Orchestrator(Catalog(custom=self.folder), provider, self.db, MemoryStore(self.db), Ledger(self.db),
                         model_tiers={"small": "tiny-1"})
        p = o.plan("Cut bread waste at my bakery")
        self.assertIn("baker: Plans tomorrow's bake", menus[0])
        r = o.run(p)
        self.assertEqual(r["tasks"]["t1"]["status"], "done")
        task_req = provider.calls[-1]
        self.assertIn("You are 🍞 **Baker**", task_req.full_system())
        self.assertEqual(task_req.model, "tiny-1")                 # its model size is used

    def test_the_offline_planner_can_pick_it_too(self):
        self.card("baker.md", BAKER)
        o = Orchestrator(Catalog(custom=self.folder), make("mock"), self.db, MemoryStore(self.db), Ledger(self.db))
        p = o.plan("Plan baking quantities to cut bread waste", size="solo")
        self.assertEqual([t["role"] for t in p["tasks"]], ["baker"])

    def test_reload_picks_up_a_new_card(self):
        o = Orchestrator(Catalog(custom=self.folder), make("mock"), self.db, MemoryStore(self.db), Ledger(self.db))
        self.assertNotIn("baker", o.catalog.roles())
        self.card("baker.md", BAKER)
        o.reload_catalog()
        self.assertIn("baker", o.catalog.roles())


class CliTest(Base):
    def run_cli(self, *args):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"BUBS_HOME": self.tmp}), redirect_stdout(out):
            code = cli.main(list(args))
        return code, out.getvalue()

    def test_new_writes_a_starter_and_never_overwrites(self):
        code, out = self.run_cli("roles", "new", "pastry-chef", "--emoji", "🥐")
        self.assertEqual(code, 0)
        path = os.path.join(self.folder, "pastry-chef.md")
        with open(path, encoding="utf-8") as f:
            self.assertIn("# 🥐 Pastry Chef", f.read())
        with open(path, "a", encoding="utf-8") as f:
            f.write("my edits\n")
        code, out = self.run_cli("roles", "new", "pastry-chef")
        self.assertNotEqual(code, 0)
        with open(path, encoding="utf-8") as f:
            self.assertIn("my edits", f.read())
        code, out = self.run_cli("roles")                # the unfilled starter is reported, not loaded
        self.assertIn("Skipped", out)
        self.assertIn("pastry-chef.md", out)

    def test_new_refuses_built_in_and_bad_ids(self):
        for rid in ("critic", "Bad_Id", "x"):
            code, _ = self.run_cli("roles", "new", rid)
            self.assertNotEqual(code, 0, rid)
        self.assertEqual(os.listdir(self.folder), [])

    def test_list_marks_your_roles(self):
        self.card("baker.md", BAKER)
        code, out = self.run_cli("roles")
        self.assertIn("baker", out)
        self.assertIn("[yours]", out)


if __name__ == "__main__":
    unittest.main()
