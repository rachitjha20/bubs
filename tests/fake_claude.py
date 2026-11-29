#!/usr/bin/env python3
"""Stand-in for the `claude` CLI in tests. Records how it was called; behaves per FAKE_CLAUDE_MODE.

Modes: ok (default), error (is_error: true), crash (exit 1), garbage (non-JSON), slow (sleeps),
ack (acts like a Captain: wakes, then sleeps with --ack via bubs.py), nousage (no usage field).
"""
import json
import os
import subprocess
import sys
import time

log = os.environ.get("FAKE_CLAUDE_LOG")
if log:
    with open(log, "a") as f:
        f.write(json.dumps({"argv": sys.argv[1:], "bubs_dir": os.environ.get("BUBS_DIR"), "cwd": os.getcwd()}) + "\n")
mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
if mode == "crash":
    print("boom: something broke", file=sys.stderr)
    sys.exit(1)
if mode == "garbage":
    print("this is not json")
    sys.exit(0)
if mode == "slow":
    time.sleep(30)
if mode == "ack":
    bubs = os.environ["FAKE_BUBS"]
    wake = sys.argv[sys.argv.index("-p") + 1].split()[3]  # "Bubs wake request W-… (…"
    subprocess.run([sys.executable, bubs, "captain", "wake", "--request", wake], check=True, capture_output=True)
    subprocess.run([sys.executable, bubs, "captain", "sleep", "--ack", "--note", "handled by fake captain"],
                   check=True, capture_output=True)
out = {"type": "result", "session_id": "fake-session-123", "result": "done", "is_error": mode == "error",
       "num_turns": 2, "total_cost_usd": 0.01}
if mode != "nousage":
    out["usage"] = {"input_tokens": 120, "output_tokens": 30, "cache_read_input_tokens": 50}
print(json.dumps(out))
