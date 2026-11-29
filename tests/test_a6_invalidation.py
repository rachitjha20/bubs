"""Milestone A6: context versions and invalidation. Deterministic and offline."""
import json
import os
import sys
import unittest

from helpers import SCRIPTS, Sandbox

sys.path.insert(0, SCRIPTS)
import bubs_kernel as K  # noqa: E402
import bubs_memory as M  # noqa: E402


class InvalidationSandbox(Sandbox):
    def setUp(self):
        super().setUp()
        b = self.run_bubs
        b("memory", "add", "Support CSV only", "--kind", "requirement")
        b("task", "add", "build importer", "--id", "T1", "--agent", "developer")
        b("agent", "spawn", "--role", "developer", "--task", "T1")
        b("task", "start", "T1")

    def mem(self, *args, check=True):
        return self.run_bubs("memory", *args, check=check)

    def add(self, text, *args):
        return self.mem("add", text, *args).stdout.strip()

    def agent_note(self, text, kind, task="T1"):
        return self.add(text, "--kind", kind, "--scope", "agent:developer-1", "--by", "developer", "--task", task)

    def view(self, scope="agent:developer-1"):
        rows = json.loads(self.mem("list", "--json", "--all", "--in", scope).stdout)
        return {r["id"]: r for r in rows}

    def versions(self):
        return json.loads(self.mem("versions").stdout)

    def brief(self, *args):
        return json.loads(self.run_bubs("brief", "T1", "--json", *args).stdout)


class Versions(InvalidationSandbox):
    def test_versions_move_with_authoritative_changes_only(self):
        v0 = self.versions()
        self.assertEqual((v0["requirements"], v0["architecture"]), (1, 0))
        self.agent_note("try pandas", "decision")
        self.add("maybe xlsx too", "--kind", "requirement", "--by", "researcher")  # an agent: not authoritative
        self.assertEqual(self.versions()["requirements"], 1)
        self.add("Also support Excel", "--kind", "requirement")
        self.add("Use SQLite", "--kind", "architecture")
        v = self.versions()
        self.assertEqual((v["requirements"], v["architecture"]), (2, 1))
        # the note, plus one flag from each authoritative change (decisions are affected by both topics)
        self.assertEqual(v["scopes"]["agent:developer-1"], 1 + 2)

    def test_task_graph_version_tracks_the_graph(self):
        g1 = self.versions()["task_graph"]
        self.run_bubs("task", "add", "tests", "--id", "T2", "--agent", "qa-tester", "--deps", "T1")
        g2 = self.versions()["task_graph"]
        self.assertNotEqual(g1, g2)
        self.run_bubs("task", "heartbeat", "T1")  # a lease extension is not a graph change
        self.assertEqual(self.versions()["task_graph"], g2)


class Invalidation(InvalidationSandbox):
    def test_requirement_change_flags_and_restales_agent_memory(self):
        dec = self.agent_note("chose the csv module", "decision")
        fnd = self.agent_note("files are UTF-8", "finding")
        nxt = self.agent_note("write CSV parser tests", "next_action")
        fil = self.agent_note("importer.py", "file")      # files aren't affected by requirement changes
        self.add("Also support Excel (.xlsx)", "--kind", "requirement")
        v = self.view()
        self.assertEqual(v[dec]["effective_status"], "needs_review")
        self.assertEqual(v[fnd]["effective_status"], "needs_review")
        self.assertEqual(v[nxt]["effective_status"], "stale")
        self.assertEqual(v[fil]["effective_status"], "unverified")
        self.assertEqual(len(v), 4)  # nothing deleted
        [ev] = [e for e in K.read_journal(self.state_dir) if e["type"] == "memory_invalidated"]
        self.assertEqual((ev["data"]["flagged"], ev["data"]["staled"], ev["data"]["topic"]), (2, 1, "requirements"))
        with open(os.path.join(self.state_dir, "events.jsonl")) as f:
            self.assertNotIn("Excel", f.read())  # journal keeps counts, never content

    def test_architecture_change_flags_files_and_tests(self):
        fil = self.agent_note("importer.py", "file")
        tst = self.agent_note("12 passed", "test_result")
        self.add("Switch storage to SQLite", "--kind", "architecture")
        v = self.view()
        self.assertEqual((v[fil]["effective_status"], v[tst]["effective_status"]), ("needs_review", "needs_review"))
        self.assertIn("architecture changed", v[fil]["review"][0]["reason"])

    def test_only_older_records_and_never_human_ones(self):
        self.add("Use Decimal", "--kind", "decision")  # human: never flagged
        self.add("Also support Excel", "--kind", "requirement")
        after = self.agent_note("plan for xlsx", "decision")
        v = self.view()
        self.assertEqual(v[after]["effective_status"], "unverified")
        proj = self.view("project")
        self.assertTrue(all(r["effective_status"] != "needs_review" for r in proj.values()))

    def test_agent_changes_do_not_invalidate(self):
        dec = self.agent_note("chose csv", "decision")
        self.add("drop CSV, use JSON", "--kind", "requirement", "--by", "architect", "--status", "proposed")
        self.assertEqual(self.view()[dec]["effective_status"], "unverified")

    def test_task_scoped_change_touches_only_that_task(self):
        self.run_bubs("task", "add", "export", "--id", "T2", "--agent", "developer")
        t1 = self.agent_note("t1 decision", "decision", task="T1")
        t2 = self.agent_note("t2 decision", "decision", task="T2")
        self.add("T2 must also export JSON", "--kind", "requirement", "--task", "T2")
        v = self.view()
        self.assertEqual((v[t1]["effective_status"], v[t2]["effective_status"]), ("unverified", "needs_review"))

    def test_tentative_project_records_are_flagged(self):
        prop = self.add("cache parsed files", "--kind", "decision", "--by", "architect", "--status", "proposed")
        self.add("Use SQLite for everything", "--kind", "architecture")
        self.assertEqual(self.view("project")[prop]["effective_status"], "needs_review")

    def test_supersede_of_a_requirement_invalidates_too(self):
        req = [r for r in self.view("project").values() if r["content"] == "Support CSV only"][0]["id"]
        dec = self.agent_note("chose csv", "decision")
        self.mem("supersede", req, "Support CSV and Excel")
        self.assertEqual(self.view()[dec]["effective_status"], "needs_review")

    def test_confirm_clears_the_flag_and_is_idempotent(self):
        dec = self.agent_note("chose the csv module", "decision")
        self.add("Also support Excel", "--kind", "requirement")
        out = self.mem("confirm", dec, "--by", "developer", "--reason", "csv module still fine for the CSV path").stdout
        self.assertIn("still holds", out)
        self.assertEqual(self.view()[dec]["effective_status"], "unverified")
        self.assertIn("was not flagged", self.mem("confirm", dec).stdout)
        self.assertEqual(self.mem("confirm", "m-nope", check=False).returncode, 2)
        self.add("And JSON", "--kind", "requirement")  # a later change flags it again
        self.assertEqual(self.view()[dec]["effective_status"], "needs_review")


class Briefings(InvalidationSandbox):
    def test_briefing_says_what_changed_since_last_time(self):
        self.agent_note("chose the csv module", "decision")
        self.agent_note("write CSV parser tests", "next_action")
        first = self.brief()
        self.assertFalse(any("CHANGED" in x for x in first["sections"]["User instructions"]))
        self.assertEqual(first["context_versions"]["topics"]["requirements"], 1)
        self.add("Also support Excel (.xlsx)", "--kind", "requirement")
        second = self.brief()["sections"]
        note = second["User instructions"][0]
        self.assertIn("CHANGED since your last briefing: requirements v1→v2", note)
        self.assertIn("Also support Excel (.xlsx)", note)
        self.assertIn("chose the csv module [unverified · by developer] [re-check: requirements changed]",
                      second["Decisions"])
        self.assertIn("Re-plan T1", second["Next action"][0])   # the old next action went stale
        third = self.brief()["sections"]                        # told once; not repeated
        self.assertFalse(any("CHANGED" in x for x in third["User instructions"]))

    def test_no_previous_briefing_no_change_note(self):
        self.add("Also support Excel", "--kind", "requirement")
        self.assertFalse(any("CHANGED" in x for x in self.brief()["sections"]["User instructions"]))

    def test_change_note_survives_tight_budget(self):
        self.brief()
        for i in range(30):
            self.add(f"convention {i} with padding words to use budget", "--kind", "convention")
        self.add("Also support Excel", "--kind", "requirement")
        b = self.brief("--budget", "200")
        self.assertTrue(b["sections"]["User instructions"][0].startswith("CHANGED"))


class Compatibility(InvalidationSandbox):
    def test_old_memory_files_without_new_ops_load(self):
        recs = [{"id": "m-1", "op": "add", "project_id": "p", "scope": "project", "kind": "note",
                 "content": "x", "status": "confirmed", "by": "human", "ts": 1}]
        v = M.current_view(recs)
        self.assertEqual((v["m-1"]["effective_status"], v["m-1"]["review"]), ("confirmed", []))
        self.assertEqual(M.versions(recs)["requirements"], 0)


if __name__ == "__main__":
    unittest.main()
