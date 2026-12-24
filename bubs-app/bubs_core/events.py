"""Live run events, in memory, for streaming to the web app.

The database stays the record of what happened (each task is saved as it ends). This bus only carries
what is happening now: which task started, the text a role is writing as it arrives, and how each task
ended. Each run has its own bounded buffer, so a slow or absent listener can never grow memory without
limit, and a listener only ever sees the run it asked for.

Event ids are one increasing sequence for the whole bus, so a listener that reconnects with the last id it
saw gets everything after it, with nothing repeated. If it was away so long that the buffer dropped events
it hadn't seen, it gets a ``gap`` event first and should reload the run from the database (which, with the
``partial`` text in a snapshot, has everything).
"""
import collections
import threading
import time

MAX_EVENTS = 2000      # per run
MAX_RUNS = 20          # finished runs' buffers are dropped oldest first
TERMINAL = "run_end"
KEEP_WHOLE = 3       # finished runs whose text events are kept


class EventBus:
    def __init__(self, max_events=MAX_EVENTS, max_runs=MAX_RUNS):
        self.max_events, self.max_runs = max_events, max_runs
        self.cond = threading.Condition()
        self.runs = collections.OrderedDict()     # run_id -> {"events": deque, "partial": {}, "done": bool, "dropped_upto": id}
        self.seq = 0

    def _run(self, run_id):
        r = self.runs.get(run_id)
        if r is None:
            r = self.runs[run_id] = {"events": collections.deque(maxlen=self.max_events), "partial": {},
                                     "done": False, "dropped_upto": 0}
            # Older finished runs keep their status events but drop the many small "text" events (one per
            # streamed chunk): that text is in the database. A listener that still wanted them gets a gap
            # and reloads the run. The newest finished runs stay whole, so a page that reconnects soon
            # after a run ends still replays it.
            done = [v for v in self.runs.values() if v["done"]]
            for v in done[:-KEEP_WHOLE]:
                if any(e["type"] == "text" for e in v["events"]):
                    texts = [e["id"] for e in v["events"] if e["type"] == "text"]
                    v["events"] = collections.deque((e for e in v["events"] if e["type"] != "text"),
                                                    maxlen=self.max_events)
                    v["dropped_upto"] = max(v["dropped_upto"], texts[-1])
            while len(self.runs) > self.max_runs:
                old = next((k for k, v in self.runs.items() if v["done"]), None)
                if old is None:
                    break
                del self.runs[old]
        return r

    def publish(self, run_id, kind, **data):
        """Add an event. Returns its id."""
        with self.cond:
            r = self._run(run_id)
            if kind == "run_start":      # a retry reuses the run id: a new round starts clean
                r["done"] = False
            self.seq += 1
            ev = {"id": self.seq, "run_id": run_id, "type": kind, "at": time.time(), **data}
            if len(r["events"]) == r["events"].maxlen:
                r["dropped_upto"] = r["events"][0]["id"]     # the deque is about to drop this one
            r["events"].append(ev)
            task = data.get("task")
            if kind == "task_start" or kind == "text_reset":
                r["partial"][task] = ""
            elif kind == "text":
                r["partial"][task] = r["partial"].get(task, "") + data.get("text", "")
            elif kind == "task_end":
                r["partial"].pop(task, None)
            elif kind == TERMINAL:
                r["done"] = True
                r["partial"].clear()
            self.cond.notify_all()
            return ev["id"]

    def snapshot(self, run_id):
        """Where a run's stream stands now: the last event id, the text each running task has written so
        far, and whether the run ended. Read it, then listen with after=last_id: nothing is missed or doubled."""
        with self.cond:
            r = self.runs.get(run_id)
            if r is None:
                return {"last_id": 0, "partial": {}, "done": None}
            last = r["events"][-1]["id"] if r["events"] else 0
            return {"last_id": last, "partial": dict(r["partial"]), "done": r["done"]}

    def wait(self, run_id, after=0, timeout=15.0):
        """Events of run_id with id > after, waiting up to timeout seconds for the first one. Returns
        (events, done): done is True once the run has ended and every event was delivered."""
        deadline = time.monotonic() + timeout
        with self.cond:
            while True:
                r = self.runs.get(run_id)
                if r is not None:
                    evs = [e for e in r["events"] if e["id"] > after]
                    if evs and after < r["dropped_upto"]:
                        evs.insert(0, {"id": after, "run_id": run_id, "type": "gap",
                                       "note": "older events were dropped; reload the run"})
                    if evs:
                        return evs, r["done"] and evs[-1]["type"] == TERMINAL
                    if r["done"]:
                        return [], True
                left = deadline - time.monotonic()
                if left <= 0:
                    return [], False
                self.cond.wait(left)
