"""Expertise packs: every built-in role has one (expertise/<id>.md in the skill), its card says to read it,
and because a model behind the app can't open files, the pack travels with each of that role's tasks.
Custom roles have none, and an odd role id never reaches the file system."""
import json
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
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


class ExpertiseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-expertise-")
        os.makedirs(os.path.join(self.tmp, "roles"))
        with open(os.path.join(self.tmp, "roles", "baker.md"), "w", encoding="utf-8") as f:
            f.write(BAKER)
        self.catalog = Catalog(custom=os.path.join(self.tmp, "roles"))
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_built_in_role_has_a_pack_and_its_card_points_at_it(self):
        built_in = [r for r in self.catalog.roles().values() if not r.get("custom")]
        self.assertEqual(len(built_in), 31)
        for r in built_in:
            pack = self.catalog.expertise(r["id"])
            self.assertGreater(len(pack), 800, r["id"])
            self.assertTrue(pack.startswith("# "), r["id"])
            self.assertIn(f"`expertise/{r['id']}.md`", r["text"], r["id"])

    def test_custom_roles_and_odd_ids_have_none(self):
        self.assertEqual(self.catalog.expertise("baker"), "")
        for rid in ("../SKILL", "developer/../../x", "Developer", "", "x"):
            self.assertEqual(self.catalog.expertise(rid), "", rid)

    def test_the_pack_goes_with_the_roles_task_only(self):
        seen = {}

        def responder(req):
            text = req.cache_prefix + req.system + json.dumps(req.messages, ensure_ascii=False)
            seen[text.count("ROLE: developer") and "developer" or "baker"] = text
            return "done"

        o = Orchestrator(self.catalog, make("mock", responder=responder), self.db, self.store, self.ledger)
        o.run({"goal": "Bake and build", "tasks": [{"id": "a", "role": "developer", "task": "fix the date bug"},
                                                  {"id": "b", "role": "baker", "task": "plan the bake"}]})
        self.assertIn("Expertise: expertise/developer.md", seen["developer"])
        self.assertIn(self.catalog.expertise("developer").splitlines()[0], seen["developer"])
        self.assertNotIn("Expertise:", seen["baker"])
        self.assertNotIn("Expertise: expertise/developer-laravel.md", seen["developer"])  # only when Laravel is named

    def test_the_laravel_pack_comes_only_for_laravel_work(self):
        self.assertIn("laravel", self.catalog.expertise_extras("developer"))
        self.assertEqual(self.catalog.expertise_extras("baker"), {})
        prompts = []
        o = Orchestrator(self.catalog, make("mock", responder=lambda req: prompts.append(
            req.cache_prefix + req.system + json.dumps(req.messages, ensure_ascii=False)) or "done"),
            self.db, self.store, self.ledger)
        o.run({"goal": "Fix the invoice page in our Laravel app", "tasks": [
            {"id": "a", "role": "developer", "task": "fix the total"}]})
        self.assertIn("Expertise: expertise/developer-laravel.md", prompts[-1])
        self.assertIn("Laravel 13", prompts[-1])

    def test_design_packs_come_for_their_kind_of_work_only(self):
        prompts = []
        o = Orchestrator(self.catalog, make("mock", responder=lambda req: prompts.append(
            req.cache_prefix + req.system + json.dumps(req.messages, ensure_ascii=False)) or "done"),
            self.db, self.store, self.ledger)
        cases = [("A booking site for my salon", "designer", "booking", {"shop", "print", "landing"}),
                 ("An online shop for handmade candles", "designer", "shop", {"booking", "dashboard"}),
                 ("A cafe website with our menu", "designer", None, {"print", "shop", "newsletter"}),
                 ("A pitch deck for investors", "designer", "slides", {"landing", "social"}),
                 ("Instagram carousel about our new menu", "content-writer", "social", {"email", "blog"}),
                 ("Admin dashboard for orders", "designer", "dashboard", {"shop", "mobile"})]
        for goal, role, want, never in cases:
            o.run({"goal": goal, "tasks": [{"id": "a", "role": role, "task": "first draft"}]})
            if want:
                self.assertIn(f"Expertise: expertise/{role}-{want}.md", prompts[-1], goal)
            for topic in never:
                self.assertNotIn(f"Expertise: expertise/{role}-{topic}.md", prompts[-1], goal)

    def test_topic_packs_come_by_their_load_words(self):
        from bubs_core.catalog import load_words
        self.assertIn("website", load_words(self.catalog.expertise_extras("developer")["web"]))
        self.assertIn("supabase", load_words(self.catalog.expertise_extras("db-engineer")["postgres"]))
        self.assertEqual(load_words("# No line here"), set())
        prompts = []
        o = Orchestrator(self.catalog, make("mock", responder=lambda req: prompts.append(
            req.cache_prefix + req.system + json.dumps(req.messages, ensure_ascii=False)) or "done"),
            self.db, self.store, self.ledger)
        o.run({"goal": "Build a cafe website", "tasks": [{"id": "a", "role": "developer", "task": "the menu"}]})
        self.assertIn("Expertise: expertise/developer-web.md", prompts[-1])
        self.assertNotIn("Expertise: expertise/developer-laravel.md", prompts[-1])
        o.run({"goal": "Price list", "tech": {"id": "other", "label": "Next.js and Supabase", "parts": ["Supabase"]}, "tasks": [
            {"id": "a", "role": "db-engineer", "task": "the tables"}]})
        self.assertIn("Expertise: expertise/db-engineer-postgres.md", prompts[-1])
        o.run({"goal": "Fix the CSV export", "tasks": [{"id": "a", "role": "developer", "task": "dates"}]})
        self.assertNotIn("Expertise: expertise/developer-web.md", prompts[-1])
        o.run({"goal": "An iPhone look for the app", "tasks": [{"id": "a", "role": "designer", "task": "home"}]})
        self.assertIn("Expertise: expertise/designer-apple.md", prompts[-1])
        self.assertNotIn("Expertise: expertise/designer-material.md", prompts[-1])


if __name__ == "__main__":
    unittest.main()
