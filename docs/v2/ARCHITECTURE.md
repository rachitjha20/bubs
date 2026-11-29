# Bubs V2 architecture

## What Bubs is, honestly

Bubs is a **protocol plus a ledger**. The host agent (Claude Code, Codex, Gemini CLI, …) is the
runtime: it reads Bubs' Markdown, makes the decisions, and runs any subagents. Bubs supplies:

1. **Protocol:** `SKILL.md`, role cards, team presets and quick-start skills, i.e. *how* to plan,
   brief, delegate and verify.
2. **Ledger and kernel:** `bubs.py` and `bubs_kernel.py`, a durable, validated record of what is
   happening, safe under crashes and concurrency.
3. **Surfaces:** status line, corner widget, reports.
4. **Packaging:** per-platform manifests and bundles.

V2 keeps that shape. The brief's subsystems are **logical boundaries inside these files**, not
separate services. Each gets its own module only once it holds real code.

## Layout

```
skills/bubs/
  SKILL.md, roles/, teams.json, references/   protocol (Markdown, portable to every platform)
  scripts/bubs.py          CLI: commands, hooks, widget server, roles, teams, skills installer
  scripts/bubs_kernel.py   reliability kernel: paths, lock, atomic store, schema, lifecycle, journal
  scripts/bubs_memory.py   project identity and project-scoped memory (append-only JSONL)
  scripts/bubs_agents.py   agent lifecycle manager: spawn/reuse/restore, limits, checkpoint, selection
  scripts/bubs_brief.py    startup briefings: 16 sections from ledger + memory, token-capped
  scripts/bubs_events.py   event registry, wake requests, one-shot dispatcher (Captain cycle in the kernel)
  scripts/squad.py         V1 entry-point shim
  ui/                      widget (vanilla JS, Shadow DOM)
skills/bubs-*/             quick-start skills and setup
.claude-plugin/, gemini-extension.json, GEMINI.md, claude-agents/, dist/   platform packaging
tests/                     deterministic tests (unittest, standard library only)
```

## Subsystems and their status

| Subsystem (brief §4) | Where it lives | Status |
|---|---|---|
| A. Core orchestrator | `SKILL.md` protocol, run by the host LLM; Captain cycle and wake requests recorded by the kernel and `bubs_events.py` | protocol V1; **event-driven cycle (A4) and opt-in Claude Code wakers (A5) implemented** |
| B. Agent registry | role cards (with `capabilities`) + `roster()`; sessions in `bubs_agents.py`, states in the kernel | **Implemented (A2)**: lifecycle, reuse and restore, limits, selection |
| C. Reliability engine | `bubs_kernel.py` + `task`/`recover` commands | **Implemented (M1–M3)** |
| C′. Verification and self-correction | verification machine in `bubs_kernel.py`; `task verify`, corrections and approvals in `bubs.py` | **Implemented (M5)** |
| D. Memory engine | `bubs_memory.py`: project identity plus scoped, append-only memory | **Implemented (A1)**; retrieval for briefings is A3, invalidation is A6 |
| E. Governance engine | install modes + review gate (V1); secret redaction in the journal (V2) | partial (M8) |
| F. Evaluation engine | `tests/` (95 deterministic tests), `evals/` (LLM-graded cases) | deterministic suite started; benchmark groups M10 |
| G. Observability | journal `events.jsonl`, `events` command, measured-vs-estimated tokens from hooks | partial (M9) |
| H. Platform adapters | static manifests per platform | V1. Capability registry M7 |
| I. User interface | CLI, status line, widget, reports | V1, plus new task and journal commands |

## Data flow

```
host agent ──bubs.py task add/start/done/fail──┐
Claude Code hooks ──bubs.py hook (2 s lock, exit 0)──┤
                                                     ▼
                         Store.mutate(): FileLock ▶ load_for_write (quarantine/.bak) ▶ migrate
                                                     ▶ change ▶ atomic save (+ .bak) ▶ journal append
                                                     ▼
       .bubs/state.json ◀── Store.read() (no lock, falls back to .bak) ── report · statusline · /status.json
       .bubs/events.jsonl ◀── events · task show
```

## Design rules

- Standard library only in the kernel, and no network in the kernel.
- State stays a superset of V1, so V1 code can always read it.
- Never overwrite or delete what we can't parse. Quarantine it instead.
- Hooks must never fail or stall the host.
- Self-reported success is recorded as unverified. "Verified" requires a record from a different
  agent, or a human, with evidence.
