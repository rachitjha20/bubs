# Architecture

```mermaid
flowchart TB
  subgraph Skill["Skill Mode: bubs-v2/ (no install, no key)"]
    SK[SKILL.md Captain] --- RO[31 role cards] --- WF[10 workflows] --- TM[11 team presets] --- SP[security policy]
  end
  subgraph App["Application Mode (local, optional)"]
    UI[Web UI, 12 sections] -->|HTTP JSON, token, localhost only| API[bubs_app FastAPI]
    CLI[CLI + install wizard] --> CORE
    API --> CORE
    subgraph CORE["bubs_core (Python standard library)"]
      CAT[catalog] --> ORC[orchestrator]
      CAP[capabilities] --> ORC
      PLN[planning] --> ORC
      ORC --> CTX[context optimiser]
      CTX --> MEM[(memory: SQLite + FTS5)]
      ORC --> TLS[tools: registry, permissions, audit]
      ORC --> PRV[providers]
      PRV --> LED[(usage ledger)]
      KEY[keys: env / keyring] --> PRV
      SEC[security: redaction, untrusted wrapping] --> ORC
    end
  end
  CAT -->|reads, never copies| Skill
  PRV --> OA[OpenAI] & AN[Anthropic] & GE[Gemini] & OL[Ollama] & LM[LM Studio] & OC[OpenAI-compatible]
```

| Module | File | Job |
|---|---|---|
| catalog | `bubs_core/catalog.py` | Loads roles, workflows, presets and the policy from the skill package |
| capabilities | `bubs_core/capabilities.py` | Host-runtime abilities, execution modes, the `CAN:` line |
| planning | `bubs_core/planning.py` | Plan JSON parsing, validation, preset plans |
| db | `bubs_core/db.py` | Connection, data folder, versioned SQL migrations |
| memory | `bubs_core/memory.py` | Extraction, dedup, policy, retrieval, lifecycle, portability |
| context | `bubs_core/context.py` | Estimates, dedup, summaries, ranking, budget, cache split, reuse |
| providers | `bubs_core/providers/` | One adapter per provider over a shared interface |
| usage | `bubs_core/usage.py` | Ledger of calls labelled actual / estimated / unknown |
| tools | `bubs_core/tools.py` | Registry, levels, modes, rules, approvals, audit, workspace sandbox |
| orchestrator | `bubs_core/orchestrator.py` | Run lifecycle, retries with backoff, timeouts, cancel, tool loop, verification, the Captain's final answer, card |
| dispatch | `bubs_core/dispatch.py` | Event-driven dispatcher: starts each task when its dependencies, a worker and the limits allow; critic decisions and linked correction tasks ([scheduling](SCHEDULING.md)) |
| board | `bubs_core/board.py` | The shared task board: Kanban states, atomic claims, leases, reviews, board events |
| scheduler | `bubs_core/scheduler.py` | Workers, complexity, priority, workload score, resource limits |
| recovery | `bubs_core/recovery.py` | Marks stopped runs interrupted at start; retry preview and token |
| events | `bubs_core/events.py` | In-memory, bounded event bus per run for live streaming (SSE in the web app) |
| app / cli / config / install | `bubs_core/*.py` | Wiring, wizard, commands, settings file, skill copying |
| server | `bubs_app/server.py` | Local JSON API, approval bridge, localhost guard |

Data tables: `memories`, `memories_fts`, `memory_events`, `settings`, `runs` (with the Captain's `final_output`), `run_tasks`, `task_revisions`, `task_attempts`, `board_tasks`, `board_workers`, `board_reviews`, `board_events`, `usage`, `audit`, `trace`, `schema_version`.
