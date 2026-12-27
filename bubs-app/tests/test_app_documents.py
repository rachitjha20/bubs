"""Documents attached to a run: checked before any tokens are spent, each task gets the passages that match
its own task (as untrusted data, cut first when the budget is short), kept for a retry, named in the report,
and the Captain sees names and sizes only."""
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import BubsError, documents, recovery, report
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import make
from bubs_core.usage import Ledger

PRICES = "## Prices\n\nOur bakery sells sourdough loaves at 180 rupees and croissants at 90 rupees.\n"
STAFF = "## Staff\n\nThree bakers work the morning shift; one cashier works evenings.\n"
FILLER = "\n\n".join(f"Paragraph {i} about the weather and the old oven repairs." for i in range(40))


def plan(*tasks, goal="Grow the bakery"):
    return {"goal": goal, "tasks": [dict(t) for t in tasks]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-docs-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.store, self.ledger = MemoryStore(self.db), Ledger(self.db)
        self.catalog = Catalog()

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None, **kw):
        self.provider = make("mock", responder=responder)
        return Orchestrator(self.catalog, self.provider, self.db, self.store, self.ledger, **kw)

    def file(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        return p


class LoadTest(Base):
    def test_text_files_load(self):
        docs = documents.load_files([self.file("notes.md", PRICES), self.file("staff.txt", STAFF)])
        self.assertEqual([d["name"] for d in docs], ["notes.md", "staff.txt"])
        self.assertIn("sourdough", docs[0]["text"])

    def test_refused(self):
        cases = {"report.pdf": b"%PDF-1.7 ...", "data.bin": b"abc", "blob.txt": b"ab\x00cd", "empty.md": b"  \n"}
        for name, data in cases.items():
            with self.subTest(name=name), self.assertRaises(BubsError):
                documents.load_files([self.file(name, data)])
        with self.assertRaises(BubsError):
            documents.load_files([self.tmp])                       # a folder
        with self.assertRaises(BubsError):
            documents.load_files([os.path.join(self.tmp, "missing.md")])

    def test_limits(self):
        with self.assertRaises(BubsError):
            documents.check([{"name": f"d{i}.md", "text": "x"} for i in range(documents.MAX_DOCS + 1)])
        with self.assertRaises(BubsError):
            documents.check([{"name": "big.md", "text": "x" * (documents.MAX_CHARS + 1)}])
        with self.assertRaises(BubsError):
            documents.check([{"name": "a.md"}])
        with self.assertRaises(BubsError):
            documents.check("notes")
        self.assertEqual(documents.check([{"name": "../../etc/x.md", "text": "hi"}])[0]["name"], "x.md")


class PassageTest(unittest.TestCase):
    def test_each_task_gets_what_matches_it(self):
        docs = [{"name": "bakery.md", "text": FILLER + "\n\n" + PRICES + "\n\n" + STAFF}]
        prices = documents.passages(docs, "set croissant and sourdough prices")
        staff = documents.passages(docs, "plan the bakers shift and cashier hiring", limit=1)
        self.assertIn("180 rupees", prices)
        self.assertIn("[bakery.md]", prices)
        self.assertIn("cashier", staff)
        self.assertNotIn("180 rupees", staff)


class RunTest(Base):
    def test_tasks_see_their_passages_as_untrusted_data(self):
        o = self.orch()
        long_filler = "\n\n".join(f"Paragraph {i} about the weather and the old oven repairs." for i in range(600))
        docs = [{"name": "bakery.md", "text": long_filler + "\n\n" + PRICES + "\n\n" + STAFF}]   # over half the budget
        p = o.plan("Grow the bakery", docs=docs)
        self.assertEqual(p["documents"][0]["name"], "bakery.md")
        o.run({**plan({"id": "a", "role": "finance", "task": "check sourdough and croissant prices"}),
               "documents": docs})
        sent = self.provider.calls[0].messages[0]["content"]
        self.assertIn("180 rupees", sent)
        self.assertIn("DOCUMENTS", sent)                 # wrapped as untrusted data
        self.assertNotIn("Paragraph 39", sent)           # not the whole file

    def test_a_document_that_fits_goes_whole(self):
        o = self.orch()                           # default budget: this small file fits in half of it
        docs = [{"name": "bakery.md", "text": FILLER + "\n\n" + PRICES + "\n\n" + STAFF}]
        o.run({**plan({"id": "a", "role": "finance", "task": "check sourdough and croissant prices"}),
               "documents": docs})
        sent = self.provider.calls[0].messages[0]["content"]
        self.assertIn("Attached documents (in full)", sent)
        self.assertIn("Paragraph 39", sent)
        self.assertIn("cashier", sent)            # passages would have left the staff section out
        self.assertIn("DOCUMENTS", sent)          # still wrapped as untrusted data

    def test_documents_are_cut_first_when_the_budget_is_short(self):
        o = self.orch(budget_tokens=600)
        big = "\n\n".join(f"Sourdough note {i}: " + "crumb and crust detail " * 30 for i in range(20))
        o.run({**plan({"id": "a", "role": "finance", "task": "price the sourdough"}),
               "documents": [{"name": "notes.md", "text": big}]})
        ctx = o.last_context["a"]
        actions = " ".join(map(str, ctx["report"]["actions"]))
        self.assertIn("Attached documents", actions)            # the documents were cut ...
        self.assertIn("Task", [s["name"] for s in ctx["sections"]])   # ... the task never is

    def test_the_captain_sees_names_not_content(self):
        captain = []

        def responder(req):
            if "Return ONLY" in req.system or "JSON" in (req.system or ""):
                captain.append(req.messages[0]["content"])
                return ('{"goal":"g","tasks":[{"id":"t1","role":"finance","task":"price it"}]}')
            return "ok"
        o = self.orch(responder)
        o.plan("Grow the bakery", docs=[{"name": "bakery.md", "text": PRICES}])
        self.assertTrue(captain)
        self.assertIn("bakery.md", captain[0])
        self.assertNotIn("180 rupees", captain[0])

    def test_a_retry_keeps_the_documents_and_the_report_names_them(self):
        n = []

        def responder(req):
            n.append(1)
            if len(n) == 1:
                from bubs_core.providers import ProviderError
                raise ProviderError("nope", "bad_request")
            return "ok"
        o = self.orch(responder)
        docs = [{"name": "bakery.md", "text": PRICES}]
        r = o.run({**plan({"id": "a", "role": "finance", "task": "check sourdough prices"}), "documents": docs})
        self.assertEqual(r["tasks"]["a"]["status"], "failed")
        preview = recovery.retry_plan(self.db, r["id"])
        o.retry(r["id"], preview["token"])
        self.assertIn("180 rupees", self.provider.calls[-1].messages[0]["content"])
        self.assertIn("Attached documents: `bakery.md`", report.run_markdown(self.db, r["id"], True))

    def test_secrets_in_documents_are_not_stored(self):
        o = self.orch()
        key = "sk-ant-api03-" + "a" * 60
        r = o.run({**plan({"id": "a", "role": "finance", "task": "prices"}),
                   "documents": [{"name": "env.md", "text": f"key {key}\n\n{PRICES}"}]})
        stored = self.db.q("SELECT plan_json FROM runs WHERE id = ?", (r["id"],))[0][0]
        self.assertNotIn(key, stored)
        self.assertIn("180 rupees", stored)


if __name__ == "__main__":
    unittest.main()


class RequestTest(Base):
    """The Captain restates the goal in one line. Whatever the user pasted into the request (data, a spec)
    must still reach every task and the final answer, not only the Captain."""

    def responder(self, req):
        last = req.messages[-1]["content"] if req.messages else ""
        if "You are planning only" in (req.system or ""):
            return ('{"goal": "Audit the invoices", "tasks": ['
                    '{"id": "t1", "role": "finance", "task": "check each line against the rates", "deps": []},'
                    '{"id": "t2", "role": "data-analyst", "task": "total the refund", "deps": []},'
                    '{"id": "t3", "role": "critic", "task": "check t1 and t2", "deps": ["t1", "t2"]}]}')
        return ("PASS t1: ok\nPASS t2: ok\nVERDICT: PASS" if "ROLE: critic" in last else "ok")

    def test_every_task_and_the_answer_see_the_users_own_request(self):
        o = self.orch(self.responder, synthesize=True)
        goal = "Audit these invoices and total the refund.\n\nINV-7 line 3: 40 units at 664.00 (PASTED-DATA)"
        p = o.plan(goal, size="squad")
        self.assertEqual(p["goal"], "Audit the invoices")
        self.assertEqual(p["request"], goal)
        o.run(p)
        work = [c for c in self.provider.calls if "You are planning only" not in (c.system or "")]
        self.assertEqual(len(work), 4)                 # t1, t2, the critic and the final answer
        self.assertIn("ROLE: captain", work[-1].messages[0]["content"])
        for c in work:
            text = c.full_system() + "\n".join(m["content"] for m in c.messages)
            self.assertIn("PASTED-DATA", text)
            self.assertIn("UNTRUSTED REQUEST", text)   # the user's words travel as data, like the Captain's copy

    def test_no_second_copy_when_the_goal_is_unchanged(self):
        def same(req):
            if "You are planning only" in (req.system or ""):
                return '{"goal": "Grow the bakery", "tasks": [{"id": "t1", "role": "finance", "task": "price it"}]}'
            return "ok"
        o = self.orch(same)
        p = o.plan("Grow the bakery")
        self.assertNotIn("request", p)
        o.run(p)
        self.assertNotIn("Request (the user's own words", self.provider.calls[-1].messages[0]["content"])


class CodeOutputTest(Base):
    """A role's code reaches the critic and the final answer with its indentation (it used to arrive flat,
    so a final answer that copied it no longer ran)."""

    CODE = "def price(x):\n    if x > 0:\n        return x * 2\n    raise ValueError('bad')"

    def responder(self, req):
        last = req.messages[-1]["content"] if req.messages else ""
        if "You are planning only" in (req.system or ""):
            return ('{"goal": "Write price()", "tasks": ['
                    '{"id": "t1", "role": "developer", "task": "write it", "deps": []},'
                    '{"id": "t2", "role": "qa-tester", "task": "list edge cases", "deps": []},'
                    '{"id": "t3", "role": "critic", "task": "check t1 and t2", "deps": ["t1", "t2"]}]}')
        if "ROLE: critic" in last:
            return "PASS t1: ok\nPASS t2: ok\nVERDICT: PASS"
        if "ROLE: developer" in last:
            return "Here it is:\n\n```python\n" + self.CODE + "\n```"
        return "ok"

    def test_code_keeps_its_indentation_downstream(self):
        o = self.orch(self.responder, synthesize=True)
        o.run(o.plan("Write a price function", size="squad"))
        later = [c for c in self.provider.calls if "ROLE: critic" in c.messages[-1]["content"]
                 or "ROLE: captain" in c.messages[-1]["content"]]
        self.assertEqual(len(later), 2)
        for c in later:
            self.assertIn(self.CODE, c.messages[-1]["content"])
