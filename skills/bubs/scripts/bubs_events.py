"""Bubs event registry, wake requests and dispatcher (milestone A4).

Standard library only. The durable event store is the kernel journal (events.jsonl); this module
never keeps a second log. The dispatcher reads the journal from a saved byte offset, turns events
that need the Captain into ONE open wake request per project, and hands it to a waker.

Guarantees (tested):
- every event is put into at most one wake request, even across crashes and re-runs;
- progress events never wake the Captain; critical events always do;
- a wake request is delivered at least once; the Captain acknowledges it by id, so a repeated
  delivery after a crash causes no repeated work;
- nothing here starts an AI session. A4 wakers are "none" (queue in state) and "outbox" (a JSON
  file per wake request that any host can poll). Real host wakers are A5.
"""
import json
import os
import time
import uuid

import bubs_kernel as K

PRIORITIES = ("low", "normal", "high", "critical")
RANK = {p: i for i, p in enumerate(PRIORITIES)}

# type -> (priority, wakes the Captain?)
REGISTRY = {
    # brief §8.4
    "USER_REQUIREMENT_RECEIVED": ("high", True),
    "AGENT_SPAWN_REQUESTED": ("normal", True),
    "AGENT_INITIALIZED": ("low", False),
    "AGENT_TASK_STARTED": ("low", False),
    "AGENT_PROGRESS_UPDATED": ("low", False),
    "AGENT_TASK_COMPLETED": ("high", True),
    "AGENT_TASK_FAILED": ("high", True),
    "AGENT_BLOCKED": ("high", True),
    "APPROVAL_REQUIRED": ("critical", True),
    "VERIFICATION_REQUESTED": ("normal", True),
    # existing kernel journal types that need the Captain
    "task_failed": ("high", True),
    "approval_requested": ("critical", True),
    "verification_failed": ("normal", True),
    "verification_escalated": ("critical", True),
    "state_recovered": ("critical", True),
    "agent_over_limit": ("normal", True),
    # recorded, never wake
    "task_succeeded": ("low", False),
    "verification_passed": ("low", False),
    "agent_completed": ("low", False),
}
CUSTOM_PREFIX = "CUSTOM_"  # emit-able, normal priority, wakes; for host-specific signals
MAX_DELIVERY_ATTEMPTS = 5
WAKERS = ("none", "outbox")


class EventError(ValueError):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def policy(event_type):
    if event_type in REGISTRY:
        return REGISTRY[event_type]
    if event_type.startswith(CUSTOM_PREFIX):
        return ("normal", True)
    return None


def emittable(event_type):
    return event_type.isupper() and (event_type in REGISTRY or event_type.startswith(CUSTOM_PREFIX))


def wakes(event_type, threshold):
    p = policy(event_type)
    if not p or not p[1]:
        return False
    priority = p[0]
    return priority == "critical" or RANK[priority] >= RANK[threshold]  # critical is never suppressed


def open_request(st):
    return next((w for w in st["wake_requests"] if w["status"] in ("queued", "failed")
                 and w["attempts"] < MAX_DELIVERY_ATTEMPTS), None)


def collect(st, state_dir, threshold, journal):
    """Read new journal events and fold the ones that need the Captain into the open wake request.

    Call under the state lock. Returns (wake_request_or_None, events_seen, events_batched)."""
    d = st["dispatch"]
    events, new_offset = K.read_journal_from(state_dir, d.get("offset", 0))
    seen = set(d.get("seen", []))
    in_requests = {e for w in st["wake_requests"] for e in w["events"]}
    batch = []
    for ev in events:
        eid = ev["event_id"]
        if eid in seen or eid in in_requests:
            continue  # already handled: replay after truncation, or a re-run after a crash
        seen.add(eid)
        if wakes(ev["type"], threshold):
            batch.append(ev)
    d["offset"] = new_offset
    d["seen"] = list(seen)[-2000:]
    if not batch:
        return open_request(st), len(events), 0
    wr = open_request(st)
    if wr is None:
        wr = {"id": "W-" + uuid.uuid4().hex[:10], "created": time.time(), "status": "queued", "attempts": 0,
              "priority": "low", "events": [], "summary": [], "delivered_at": None, "acked_at": None,
              "waker": None, "result": None}
        st["wake_requests"].append(wr)
        journal(st, "wake_request_created", wake=wr["id"])
    for ev in batch:
        wr["events"].append(ev["event_id"])
        pr = policy(ev["type"])[0]
        if RANK[pr] > RANK[wr["priority"]]:
            wr["priority"] = pr
        data = ev.get("data") or {}
        wr["summary"].append({"type": ev["type"], "task": ev.get("task_id"), "priority": pr, "ts": ev["ts"],
                              "note": K.redact(str(data.get("summary") or data.get("category")
                                                   or data.get("reason") or ""), max_len=160) or None})
    if wr["status"] == "failed":
        wr["status"] = "queued"
    del st["wake_requests"][:-200]  # keep the queue bounded; acked history stays in the journal
    return wr, len(events), len(batch)


def deliver(state_dir, wr, waker):
    """Deliver OUTSIDE the state lock. Returns (status, result). Idempotent per wake request id."""
    if waker == "none":
        return "queued", "no waker configured: the request waits in `bubs.py wake list`"
    if waker == "outbox":
        out = os.path.join(state_dir, "wake-outbox")
        K.atomic_write_json(os.path.join(out, f"{wr['id']}.json"), wr, keep_backup=False)
        return "delivered", f"written to {os.path.join('wake-outbox', wr['id'] + '.json')}"
    raise EventError(f"unknown waker {waker!r}; wakers: {', '.join(WAKERS)}")
