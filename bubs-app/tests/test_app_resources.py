"""Resource use: memory that must not grow with every run, and the input Claude bills when the same
security policy goes with every role.

Measured on 2026-12-24 (300 demo runs of the full startup team in one process): peak memory went from
34 MB to 179 MB before these fixes, and from 32 MB to 37 MB after. For one such run on Claude, Bubs's
estimate of the billed input (cache writes at 1.25x, reads at 0.1x) went from about 43,000 token-equivalents
(more than the 35,000 sent: each role wrote its own cache entry that nothing read) to about 19,500."""
import copy
import hashlib
import json
import os
import shutil
import tempfile
import unittest

import app_helpers  # noqa: F401
from bubs_core import context, events
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import Request, Result, Usage, make
from bubs_core.providers.mock import _Recent
from bubs_core.usage import Ledger

GOAL = "Plan a launch for a dog-walking app in Pune: pricing, marketing, hiring and finance"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-res-")
        self.db = Database(os.path.join(self.tmp, "b.db"))

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, responder=None, **kw):
        self.provider = make("mock", responder=responder)
        return Orchestrator(Catalog(), self.provider, self.db, None, Ledger(self.db), **kw)


class MemoryTest(Base):
    def test_the_demo_model_keeps_only_recent_requests(self):
        r = _Recent()
        for i in range(500):
            r.append(i)
        self.assertEqual(len(r), _Recent.LIMIT)
        self.assertEqual(r[-1], 499)
        self.assertEqual(_Recent(), [])

    def test_call_counts_of_finished_runs_are_dropped(self):
        o = self.orch()
        for _ in range(5):
            o.run(o.plan(GOAL, "startup", "full"))
        self.assertEqual(len({k[0] for k in o._call_no}), 1)       # only the latest run's

    def test_old_finished_runs_drop_their_text_events(self):
        bus = events.EventBus()
        for n in range(6):
            rid = f"r{n}"
            bus.publish(rid, "run_start")
            for _ in range(50):
                bus.publish(rid, "text", task="a", text="word ")
            bus.publish(rid, "task_end", task="a")
            bus.publish(rid, "run_end")
        bus.publish("r6", "run_start")
        kinds = {rid: [e["type"] for e in r["events"]] for rid, r in bus.runs.items()}
        self.assertNotIn("text", kinds["r0"])
        self.assertEqual(kinds["r0"], ["run_start", "task_end", "run_end"])
        for rid in ("r3", "r4", "r5"):                                   # the newest finished runs stay whole
            self.assertEqual(kinds[rid].count("text"), 50, rid)
        evs, done = bus.wait("r0", after=1, timeout=0)
        self.assertEqual(evs[0]["type"], "gap")                          # a late listener reloads the run
        self.assertTrue(done)

    def test_web_results_are_bounded(self):
        try:
            from bubs_app.server import _Latest
        except ImportError:
            self.skipTest("optional web app: FastAPI not installed")
        d = _Latest()
        for i in range(100):
            d[i] = i
        self.assertEqual(list(d), list(range(100 - _Latest.KEEP, 100)))


def billed(provider, reqs):
    """Bubs's model of Claude's input billing (see the module docstring)."""
    seen, total = set(), 0.0
    for r in reqs:
        body = provider.build(r)[1]
        blocks = [(json.dumps(t), False) for t in body.get("tools", [])]
        blocks += [(s["text"], "cache_control" in s) for s in body.get("system", [])]
        blocks += [(json.dumps(m["content"]), False) for m in body["messages"]]
        h, toks, marks = hashlib.sha256(), [], []
        for i, (text, mark) in enumerate(blocks):
            h.update(text.encode())
            toks.append(context.estimate_tokens(text))
            if mark:
                marks.append((i, h.hexdigest()))
        hit = max([i for i, hx in marks if hx in seen], default=-1)
        cost, last = sum(toks[:hit + 1]) * 0.1, hit
        for i, hx in marks:
            if i > hit:
                cost += sum(toks[last + 1:i + 1]) * 1.25
                last = i
                seen.add(hx)
        total += cost + sum(toks[last + 1:])
    return total


class ClaudeCacheTest(Base):
    def setUp(self):
        super().setUp()
        self.claude = make("anthropic", model="claude-opus-5-5", env={"ANTHROPIC_API_KEY": "k"})

    def test_the_shared_policy_gets_its_own_cache_point(self):
        r = Request([{"role": "user", "content": "x"}], cache_prefix="POLICY\n\nROLE", cache_shared=8, cache_rest=False)
        sys = self.claude.build(r)[1]["system"]
        self.assertEqual([s["text"] for s in sys], ["POLICY\n\n", "ROLE"])
        self.assertIn("cache_control", sys[0])
        self.assertNotIn("cache_control", sys[1])
        r.cache_rest = True
        self.assertIn("cache_control", self.claude.build(r)[1]["system"][1])
        r.cache_shared = 0                                   # nothing shared known: one cached block, as before
        sys = self.claude.build(r)[1]["system"]
        self.assertEqual(len(sys), 1)
        self.assertIn("cache_control", sys[0])

    def test_every_call_of_a_run_starts_with_the_same_policy_bytes(self):
        def responder(req):
            if "PLAN" in req.system or "tasks" in req.system:
                return Result(json.dumps({"goal": GOAL, "tasks": [
                    {"id": "a", "role": "researcher", "task": "market"},
                    {"id": "b", "role": "researcher", "task": "rivals"},
                    {"id": "c", "role": "finance", "task": "costs", "deps": ["a"]}]}), Usage(), req.model, "end_turn")
            return Result("out", Usage(), req.model, "end_turn")
        o = self.orch(responder, synthesize=True)
        o.run(o.plan(GOAL, None, "auto"))
        calls = list(self.provider.calls)
        heads = {c.cache_prefix[:c.cache_shared] for c in calls}
        self.assertEqual(len(heads), 1, [c.cache_shared for c in calls])
        self.assertTrue(next(iter(heads)).startswith("## Security policy\n"))
        rest = {c.messages[0]["content"].split("TASK: ")[1].split()[0] if "TASK: " in c.messages[0]["content"] else "?":
                c.cache_rest for c in calls[1:]}
        self.assertTrue(rest.get("a") and rest.get("b"))     # the role asked twice caches its card
        self.assertFalse(rest.get("c"))                      # a role asked once doesn't pay for a cache write

    def test_a_full_run_bills_less_input_than_before(self):
        o = self.orch(synthesize=True)
        o.run(o.plan(GOAL, "startup", "full"))
        now = list(self.provider.calls)
        before = []
        for r in now:
            r0 = copy.copy(r)
            r0.cache_shared, r0.cache_rest = 0, True
            before.append(r0)
        sent = sum(context.estimate_tokens(r.full_system()) for r in now)
        self.assertGreater(billed(self.claude, before), sent)          # the old way paid extra for writes
        self.assertLess(billed(self.claude, now), 0.6 * billed(self.claude, before))


if __name__ == "__main__":
    unittest.main()
