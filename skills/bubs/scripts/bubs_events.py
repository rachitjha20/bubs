"""Bubs event registry, wake requests and dispatcher (milestone A4).

Standard library only. The durable event store is the kernel journal (events.jsonl); this module
never keeps a second log. The dispatcher reads the journal from a saved byte offset, turns events
that need the Captain into ONE open wake request per project, and hands it to a waker.

Guarantees (tested):
- every event is put into at most one wake request, even across crashes and re-runs;
- progress events never wake the Captain; critical events always do;
- a wake request is delivered at least once; the Captain acknowledges it by id, so a repeated
  delivery after a crash causes no repeated work;
- A4 wakers start nothing: "none" (queue in state) and "outbox" (a JSON file per wake request).
- A5 wakers reach a real Claude Code session, and are opt-in:
  "claude-hook"     the user's open session receives the wake request as hook context (no extra
                    model calls; delivered = Claude Code was handed the text);
  "claude-headless" runs `claude -p [--resume <captain session>]` with a dollar budget, a timeout,
                    a narrow tool allowlist and an hourly rate limit (this spends tokens).
"""
import json
import os
import subprocess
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
WAKERS = ("none", "outbox", "claude-hook", "claude-headless")
HEADLESS_DEFAULTS = {
    "claude_bin": "claude",
    "headless_max_budget_usd": 0.5,     # passed as --max-budget-usd (a client-side estimate; can overshoot)
    "headless_timeout": 600,            # seconds before the run is killed and the wake marked failed
    "headless_max_wakes_per_hour": 2,
    "headless_max_turns": 0,            # 0 = don't pass --max-turns (not in every Claude Code version)
    "headless_allowed_tools": "",       # "" = Read, Grep, Glob and only this project's bubs.py
    "wake_on_stop": False,              # claude-hook: keep the session going at Stop for urgent requests
    "wake_redeliver_after": 600,        # claude-hook: offer an unacknowledged request again after N s
}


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


def wake_text(wr, bubs_cmd, max_items=12):
    """What the Captain is told. Summaries are already redacted; this is context, not instructions."""
    lines = [f"Bubs wake request {wr['id']} ({wr['priority']}, {len(wr['events'])} event(s)):"]
    for item in wr["summary"][-max_items:]:
        lines.append(f"- {item['type']}" + (f" {item['task']}" if item.get("task") else "")
                     + (f": {item['note']}" if item.get("note") else ""))
    lines.append(f"As the Captain: run `{bubs_cmd} captain wake --request {wr['id']}`, review, decide, then "
                 f"`{bubs_cmd} captain sleep --ack --note \"<what you decided>\"`.")
    return "\n".join(lines)


def hook_offer(st, now, redeliver_after, min_priority="low"):
    """claude-hook: the wake request to hand to the open session now, if any (and mark it delivered)."""
    for wr in sorted(st["wake_requests"], key=lambda w: (-RANK[w["priority"]], w["created"])):
        if wr["attempts"] >= MAX_DELIVERY_ATTEMPTS or wr["status"] == "acked" or RANK[wr["priority"]] < RANK[min_priority]:
            continue
        stale = (wr["status"] == "delivered" and wr.get("waker") == "claude-hook"
                 and now - (wr.get("delivered_at") or now) >= redeliver_after)
        if wr["status"] in ("queued", "failed") or stale:
            wr["attempts"] += 1
            wr.update(status="delivered", waker="claude-hook", delivered_at=now,
                      result=f"handed to the open Claude Code session (attempt {wr['attempts']})")
            return wr
    return None


def headless_rate_ok(st, cfg, now):
    recent = [w for w in st["wake_requests"] if w.get("waker") == "claude-headless"
              and w.get("delivered_at") and now - w["delivered_at"] < 3600]
    return len(recent) < int(cfg.get("headless_max_wakes_per_hour", 2))


# What an unattended Captain may run without anyone watching: reading and updating the ledger only.
# Not saved checks, skill installs, setup or config, the browser, the server or memory approvals:
# with --permission-prompts none those are denied rather than left waiting for a human.
HEADLESS_SUBCOMMANDS = ("captain", "task", "event", "events", "report", "brief", "cost", "finding",
                        "agent", "dispatch", "wake", "recover", "set")


def headless_tools(bubs_cmd):
    return ",".join(["Read", "Grep", "Glob"] + [f"Bash({bubs_cmd} {c} *)" for c in HEADLESS_SUBCOMMANDS])


def _headless(state_dir, wr, cfg, captain, bubs_path):
    bin_ = os.environ.get("BUBS_CLAUDE_BIN") or cfg.get("claude_bin") or "claude"
    bubs_cmd = f"python3 {bubs_path}"
    tools = cfg.get("headless_allowed_tools") or headless_tools(bubs_cmd)
    cmd = [bin_, "-p", wake_text(wr, bubs_cmd), "--output-format", "json",
           "--max-budget-usd", str(cfg.get("headless_max_budget_usd", 0.5)),
           "--allowedTools", tools, "--permission-prompts", "none"]
    if int(cfg.get("headless_max_turns") or 0) > 0:
        cmd += ["--max-turns", str(int(cfg["headless_max_turns"]))]
    if captain.get("host_session"):
        cmd += ["--resume", captain["host_session"]]
    env = {**os.environ, "BUBS_DIR": state_dir}
    try:
        r = subprocess.run(cmd, cwd=os.path.dirname(os.path.abspath(state_dir)), env=env, capture_output=True,
                           text=True, timeout=float(cfg.get("headless_timeout", 600)))
    except FileNotFoundError:
        return "failed", f"Claude Code CLI not found ({bin_}); install it or set claude_bin", {}
    except subprocess.TimeoutExpired:
        return "failed", f"timeout after {cfg.get('headless_timeout', 600)}s; the run was stopped", {}
    out = None
    for line in reversed((r.stdout or "").strip().splitlines()):
        try:
            out = json.loads(line)
            break
        except ValueError:
            continue
    if r.returncode != 0:
        why = K.redact((r.stderr or r.stdout or "").strip()[-300:])
        return "failed", f"claude exited {r.returncode}: {why or 'no output'}", {}
    if not isinstance(out, dict):
        got = K.redact((r.stdout or "").strip()[-120:])
        return "failed", f"claude printed no JSON result (got: {got or 'nothing'})", {}
    usage = out.get("usage") if isinstance(out.get("usage"), dict) else {}
    tokens = int(sum(v for k, v in usage.items() if "tokens" in k and isinstance(v, (int, float))))
    extra = {"host_session": out.get("session_id"), "tokens": tokens, "tokens_source": "provider" if usage else None,
             "cost_usd": out.get("total_cost_usd"), "num_turns": out.get("num_turns")}
    if out.get("is_error"):
        return "failed", f"claude reported an error: {K.redact(str(out.get('result'))[:200])}", extra
    return "delivered", f"headless Captain ran (session {out.get('session_id')}, {tokens} tokens)", extra


def deliver(state_dir, wr, waker, cfg=None, captain=None, bubs_path="bubs.py"):
    """Deliver OUTSIDE the state lock. Returns (status, result, extra). Idempotent per wake request id."""
    if waker == "none":
        return "queued", "no waker configured: the request waits in `bubs.py wake list`", {}
    if waker == "outbox":
        out = os.path.join(state_dir, "wake-outbox")
        K.atomic_write_json(os.path.join(out, f"{wr['id']}.json"), wr, keep_backup=False)
        return "delivered", f"written to {os.path.join('wake-outbox', wr['id'] + '.json')}", {}
    if waker == "claude-hook":
        return "queued", "waiting for the next Claude Code hook in an open session", {}
    if waker == "claude-headless":
        return _headless(state_dir, wr, {**HEADLESS_DEFAULTS, **(cfg or {})}, captain or {}, bubs_path)
    raise EventError(f"unknown waker {waker!r}; wakers: {', '.join(WAKERS)}")
