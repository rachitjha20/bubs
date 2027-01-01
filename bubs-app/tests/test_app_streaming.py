"""Streaming: the per-run event bus, provider streams through the orchestrator (with fallback, errors and
cancellation), and the server-sent events endpoint (reconnect, several listeners, disconnects, isolation)."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest

import app_helpers  # noqa: F401
from bubs_core.catalog import Catalog
from bubs_core.db import Database
from bubs_core.events import EventBus
from bubs_core.memory import MemoryStore
from bubs_core.orchestrator import Orchestrator
from bubs_core.providers import ProviderError, Result, Usage
from bubs_core.usage import Ledger

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except (ImportError, RuntimeError):   # RuntimeError: Starlette 1.x without its test client package (httpx2)
    HAVE_WEB = False


def task_of(req):
    return req.messages[-1]["content"].split("TASK: ")[1].split()[0]


class Streamer:
    """A provider that streams words with a small pause, like a real API. fail_first makes the first
    stream for a task break after one chunk (a dropped connection)."""
    name, model, needs_key = "fake-stream", "fs-1", False
    capabilities = {"streaming": True}

    def __init__(self, delay=0.0, fail_first=(), words=None):
        self.delay, self.fail_first, self.words = delay, set(fail_first), words
        self.closed, self.generated, self.streams = [], [], []
        self.lock = threading.Lock()

    def text_for(self, req):
        tid = task_of(req)
        if "ROLE: critic" in req.messages[-1]["content"]:
            return "VERDICT: PASS fine"
        return self.words or f"answer from {tid} in several words"

    def generate(self, req):
        self.generated.append(task_of(req))
        return Result(self.text_for(req), Usage(), self.model, "end")

    def stream(self, req):
        tid = task_of(req)
        with self.lock:
            self.streams.append(tid)
            broken = tid in self.fail_first
            self.fail_first.discard(tid)
        text = self.text_for(req)
        try:
            for n, w in enumerate(text.split(" ")):
                if self.delay:
                    time.sleep(self.delay)
                yield (w if n == 0 else " " + w)
                if broken:
                    raise ProviderError("connection dropped", "network")
            yield Result(text, Usage("actual", 5, 5), self.model, "end")
        finally:
            self.closed.append(tid)


class NoStream(Streamer):
    capabilities = {"streaming": False}


class BusTest(unittest.TestCase):
    def test_events_in_order_and_after_filters(self):
        bus = EventBus()
        ids = [bus.publish("r1", "text", task="a", text=str(i)) for i in range(3)]
        self.assertEqual(ids, sorted(ids))
        evs, done = bus.wait("r1", after=ids[0], timeout=0)
        self.assertEqual([e["text"] for e in evs], ["1", "2"])
        self.assertFalse(done)

    def test_runs_are_isolated(self):
        bus = EventBus()
        bus.publish("A", "text", task="a", text="secret-from-A")
        bus.publish("B", "text", task="b", text="from-B")
        evs, _ = bus.wait("B", timeout=0)
        self.assertEqual([e["text"] for e in evs], ["from-B"])
        self.assertNotIn("secret-from-A", json.dumps(bus.snapshot("B")))

    def test_buffer_is_bounded_and_a_late_listener_is_told_about_the_gap(self):
        bus = EventBus(max_events=5)
        first = bus.publish("r", "task_start", task="a")
        for i in range(20):
            bus.publish("r", "text", task="a", text="x")
        self.assertEqual(len(bus.runs["r"]["events"]), 5)
        evs, _ = bus.wait("r", after=first, timeout=0)
        self.assertEqual(evs[0]["type"], "gap")
        self.assertEqual(len(evs), 6)
        self.assertEqual(bus.snapshot("r")["partial"]["a"], "x" * 20)    # the snapshot still has it all

    def test_only_finished_runs_are_evicted(self):
        bus = EventBus(max_runs=2)
        bus.publish("live", "run_start")
        bus.publish("old", "run_end", status="ok")
        bus.publish("new", "run_start")
        self.assertEqual(list(bus.runs), ["live", "new"])

    def test_snapshot_partial_text_and_end(self):
        bus = EventBus()
        bus.publish("r", "task_start", task="a")
        bus.publish("r", "text", task="a", text="Hel")
        bus.publish("r", "text", task="a", text="lo")
        snap = bus.snapshot("r")
        self.assertEqual(snap["partial"], {"a": "Hello"})
        bus.publish("r", "task_end", task="a", status="done")
        self.assertEqual(bus.snapshot("r")["partial"], {})
        end = bus.publish("r", "run_end", status="ok")
        evs, done = bus.wait("r", after=snap["last_id"], timeout=0)
        self.assertTrue(done)
        self.assertEqual(evs[-1]["id"], end)

    def test_two_listeners_get_the_same_events(self):
        bus, got = EventBus(), {1: [], 2: []}

        def listen(k):
            last = 0
            while True:
                evs, done = bus.wait("r", after=last, timeout=2)
                for e in evs:
                    got[k].append(e["id"])
                    last = e["id"]
                if done:
                    return
        ts = [threading.Thread(target=listen, args=(k,)) for k in got]
        for t in ts:
            t.start()
        for i in range(30):
            bus.publish("r", "text", task="a", text=str(i))
        bus.publish("r", "run_end", status="ok")
        for t in ts:
            t.join(5)
        self.assertEqual(got[1], got[2])
        self.assertEqual(len(got[1]), 31)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-stream-")
        self.db = Database(os.path.join(self.tmp, "bubs.db"))
        self.ledger = Ledger(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def orch(self, provider, **kw):
        self.provider = provider
        return Orchestrator(Catalog(), provider, self.db, MemoryStore(self.db), self.ledger, **kw)

    def events(self, o, rid):
        return o.events.wait(rid, after=0, timeout=0)[0]


PLAN = {"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"},
                               {"id": "b", "role": "finance", "task": "y"},
                               {"id": "c", "role": "critic", "task": "check", "deps": ["a", "b"]}]}


class OrchestratorStreamTest(Base):
    def test_text_arrives_in_chunks_per_task_and_matches_the_saved_output(self):
        o = self.orch(Streamer(), synthesize=True)
        r = o.run(PLAN, run_id="s1")
        evs = self.events(o, "s1")
        kinds = [e["type"] for e in evs]
        self.assertEqual(kinds[0], "run_start")
        self.assertEqual(kinds[-1], "run_end")
        for tid in ("a", "b", "c", "synthesis"):
            text = "".join(e["text"] for e in evs if e["type"] == "text" and e["task"] == tid)
            chunks = [e for e in evs if e["type"] == "text" and e["task"] == tid]
            self.assertGreater(len(chunks), 1, tid)                       # really incremental
            start = next(i for i, e in enumerate(evs) if e["type"] == "task_start" and e["task"] == tid)
            end = next(i for i, e in enumerate(evs) if e["type"] == "task_end" and e["task"] == tid)
            self.assertTrue(start < evs.index(chunks[0]) < end, tid)
            if tid != "synthesis":
                saved = self.db.q("SELECT output FROM run_tasks WHERE run_id = 's1' AND task_id = ?", (tid,))[0][0]
                self.assertEqual(text, saved)
        self.assertEqual({e["role"] for e in evs if e["type"] == "text"}, {"researcher", "finance", "critic", "captain"})
        self.assertEqual(evs[-1]["final"]["status"], "done")
        self.assertEqual(evs[-1]["final"]["output"],
                         "".join(e["text"] for e in evs if e["type"] == "text" and e["task"] == "synthesis"))
        ids = [e["id"] for e in evs]
        self.assertEqual(ids, sorted(set(ids)))                           # no duplicates
        self.assertEqual(r["tasks"]["a"]["status"], "verified")
        self.assertEqual(self.ledger.summary("s1")["totals"]["actual"]["calls"], 4)

    def test_provider_without_streaming_falls_back_to_one_call(self):
        p = NoStream()
        o = self.orch(p)
        r = o.run(PLAN, run_id="n1")
        self.assertEqual(sorted(p.generated), ["a", "b", "c"])
        self.assertEqual(p.streams, [])
        evs = self.events(o, "n1")
        self.assertFalse([e for e in evs if e["type"] == "text"])
        self.assertEqual([e["status"] for e in evs if e["type"] == "task_end" and e["task"] == "a"], ["done"])
        self.assertEqual(r["status"], "ok")

    def test_adapter_whose_stream_is_not_implemented_falls_back(self):
        class Half(Streamer):
            def stream(self, req):
                raise NotImplementedError
                yield  # noqa
        p = Half()
        r = self.orch(p).run(PLAN, run_id="h1")
        self.assertEqual(r["status"], "ok")
        self.assertEqual(sorted(p.generated), ["a", "b", "c"])

    def test_streaming_off_sends_no_text(self):
        p = Streamer()
        o = self.orch(p, streaming=False)
        o.run(PLAN, run_id="off1")
        self.assertEqual(p.streams, [])
        self.assertFalse([e for e in self.events(o, "off1") if e["type"] == "text"])

    def test_a_broken_stream_resets_its_text_and_the_retry_is_not_doubled(self):
        p = Streamer(fail_first={"a"})
        o = self.orch(p)
        r = o.run(PLAN, run_id="e1")
        evs = [e for e in self.events(o, "e1") if e.get("task") == "a"]
        kinds = [e["type"] for e in evs]
        self.assertIn("text_reset", kinds)
        after = kinds.index("text_reset")
        text = "".join(e["text"] for e in evs[after:] if e["type"] == "text")
        self.assertEqual(text, "answer from a in several words")
        self.assertEqual(r["tasks"]["a"]["output"], text)
        self.assertEqual(p.streams.count("a"), 2)
        self.assertEqual(o.events.snapshot("e1")["partial"], {})

    def test_cancel_stops_the_stream_between_chunks(self):
        p = Streamer(delay=0.05, words=" ".join(f"w{i}" for i in range(200)))
        o = self.orch(p, parallel=1)
        threading.Timer(0.4, lambda: o.cancel("c1")).start()
        t0 = time.monotonic()
        r = o.run({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"}]}, run_id="c1")
        self.assertLess(time.monotonic() - t0, 5)                        # not the 10 s the stream would take
        self.assertEqual(r["status"], "cancelled")
        self.assertEqual(r["tasks"]["a"]["status"], "cancelled")
        for _ in range(40):          # the worker sees the cancel at its next chunk, just after the run returns
            if "a" in p.closed:
                break
            time.sleep(0.05)
        self.assertIn("a", p.closed)                                      # the stream was closed, not left open
        evs = self.events(o, "c1")
        kinds = [e["type"] for e in evs]
        self.assertIn("cancel_requested", kinds)
        n_text = sum(1 for e in evs if e["type"] == "text")
        self.assertLess(n_text, 50)
        time.sleep(0.3)
        self.assertEqual(sum(1 for e in self.events(o, "c1") if e["type"] == "text"), n_text)   # nothing after
        self.assertTrue(self.db.q("SELECT 1 FROM trace WHERE run_id = 'c1' AND event = 'stopped'"))
        totals = self.ledger.summary("c1")["totals"]       # an estimate from what was sent and streamed (2.0.0b25)
        self.assertEqual((totals["estimated"]["calls"], totals["unknown"]["calls"]), (1, 0))


@unittest.skipUnless(HAVE_WEB, "optional web app: FastAPI not installed")
class SSETest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-sse-")
        self.old = os.environ.get("BUBS_HOME")
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        from bubs_app.server import create_app
        self.app = create_app(token="t", person="p-t")
        self.c, self.h = TestClient(self.app), {"x-bubs-token": "t", "x-bubs-person": "p-t"}
        self.b = self.app.state.bubs
        self.p = Streamer(delay=0.01)
        self.b.provider = self.b.orch.provider = self.p

    def tearDown(self):
        self.b.close()
        if self.old is None:
            os.environ.pop("BUBS_HOME", None)
        else:
            os.environ["BUBS_HOME"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, plan=PLAN):
        r = self.c.post("/api/runs", headers=self.h, json={"plan": plan})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def read(self, rid, after=0, limit=None, headers=None):
        out = []
        with self.c.stream("GET", f"/api/runs/{rid}/events?after={after}", headers={**self.h, **(headers or {})}) as r:
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.headers["content-type"].startswith("text/event-stream"))
            for line in r.iter_lines():
                if line.startswith("data:") and line[5:].strip() != "{}":
                    out.append(json.loads(line[5:]))
                    if limit and len(out) >= limit:
                        break
        return out

    def wait_done(self, rid):
        for _ in range(400):
            r = self.c.get(f"/api/runs/{rid}", headers=self.h).json()
            if r.get("status") not in ("running", "starting"):
                return r
            time.sleep(0.05)
        self.fail("run did not finish")

    def test_events_stream_to_the_end_with_ids(self):
        rid = self.start()
        evs = self.read(rid)
        kinds = [e["type"] for e in evs]
        self.assertIn("task_start", kinds)
        self.assertIn("text", kinds)
        self.assertEqual(kinds[-1], "run_end")
        self.assertEqual(evs[-1]["final"]["status"], "done")
        self.assertTrue(all(e["run_id"] == rid for e in evs))
        ids = [e["id"] for e in evs]
        self.assertEqual(ids, sorted(set(ids)))

    def test_reconnect_carries_on_without_repeats(self):
        rid = self.start()
        first = self.read(rid, limit=5)
        rest = self.read(rid, after=first[-1]["id"])
        self.assertFalse({e["id"] for e in first} & {e["id"] for e in rest})
        self.assertEqual(rest[-1]["type"], "run_end")
        again = self.read(rid, headers={"last-event-id": str(first[-1]["id"])})
        self.assertEqual([e["id"] for e in again], [e["id"] for e in rest])

    def test_two_listeners_and_a_disconnect_that_does_not_cancel(self):
        rid = self.start()
        got = {}

        def listen(k, limit=None):
            got[k] = self.read(rid, limit=limit)
        ts = [threading.Thread(target=listen, args=("full",)), threading.Thread(target=listen, args=("quitter", 2))]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        self.assertEqual(len(got["quitter"]), 2)
        r = self.wait_done(rid)
        self.assertEqual(r["status"], "ok")                             # the early disconnect cancelled nothing
        self.assertEqual(got["full"][-1]["type"], "run_end")
        self.assertEqual([e["id"] for e in got["quitter"]], [e["id"] for e in got["full"][:2]])

    def test_no_cross_run_leakage_and_unknown_runs(self):
        a = self.start({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"}]})
        self.read(a)
        b = self.start({"goal": "g", "tasks": [{"id": "z", "role": "finance", "task": "y"}]})
        evs_b = self.read(b)
        self.assertTrue(all(e["run_id"] == b for e in evs_b))
        self.assertNotIn("a", {e.get("task") for e in evs_b})
        self.assertEqual(self.c.get("/api/runs/nope/events", headers=self.h).status_code, 404)
        self.assertEqual(self.c.get(f"/api/runs/{a}/events").status_code, 401)          # token still required

    def test_snapshot_then_stream_gives_the_whole_text(self):
        self.p.delay = 0.03
        rid = self.start({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"}]})
        snap = None
        for _ in range(200):
            r = self.c.get(f"/api/runs/{rid}", headers=self.h).json()
            if (r.get("live") or {}).get("partial", {}).get("a"):
                snap = r["live"]
                break
            time.sleep(0.02)
        self.assertIsNotNone(snap)
        rest = self.read(rid, after=snap["last_id"])
        text = snap["partial"]["a"] + "".join(e["text"] for e in rest if e["type"] == "text" and e["task"] == "a")
        self.assertEqual(text, "answer from a in several words")

    def test_finished_run_without_live_events_ends_the_stream(self):
        rid = self.start({"goal": "g", "tasks": [{"id": "a", "role": "researcher", "task": "x"}]})
        self.wait_done(rid)
        self.b.orch.events.runs.clear()                                  # as after a restart
        with self.c.stream("GET", f"/api/runs/{rid}/events", headers=self.h) as r:
            body = "".join(r.iter_text())
        self.assertIn("event: idle", body)

    def test_page_has_the_live_view_and_a_polling_fallback(self):
        page = self.c.get("/").text
        for marker in ("function streamRun", "x-bubs-web", "text_reset", "Working now", "setTimeout(()=>openRun(id)"):
            self.assertIn(marker, page)


if __name__ == "__main__":
    unittest.main()
