# Working on Bubs

Bubs is an Agent Skill plus a small Python ledger. Read `docs/v2/ARCHITECTURE.md` first.

- **Engine:** `skills/bubs/scripts/bubs.py` (CLI) and `bubs_kernel.py` (state, lock, lifecycle,
  journal). Python standard library only. Don't add dependencies.
- **Tests:** `python3 -m unittest discover -s tests`. Deterministic, offline, about 2 minutes. `claude` is faked (`tests/fake_claude.py`); the live test needs `BUBS_LIVE=1`. Every bug fix
  gets a regression test, and failure paths get tested, not just success.
- **Generated files:** after editing `skills/*/` or a role card, run `tools/build.sh`. It regenerates
  `claude-agents/`, `dist/*.zip` and `directory-edition/` (reproducibly) and runs `claude plugin validate` if `claude` is
  installed. Never hand-edit generated files.
- **Compatibility:** V1 names (`squad.py`, `SQUAD_DIR`, `.squad/`, `~/.agent-squad/`) must keep
  working. State must stay readable by V1: add fields, never rename or remove them. See
  `docs/v2/MIGRATION_PLAN.md`.
- **Hooks** must always exit 0 and finish fast.
- **Docs describe what exists.** Plans go in `docs/v2/IMPLEMENTATION_PLAN.md`, marked as plans.
