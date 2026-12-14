# Memory architecture

Local SQLite (`~/.bubs/bubs.db`) with an FTS5 full-text index. Schema changes are versioned SQL files in
`bubs_core/migrations/`, applied once each, in order, inside a transaction.

## Categories

`preference` (how you like things), `project` (facts about a project), `decision` (what was chosen),
`procedure` (how to do something), `fact` (anything you asked it to remember), `summary` (run summaries).

Each memory has scope (`global` or `project:<name>`), status, importance, confidence, pinned, seen and use
counts, source and source reference (provenance), created/updated/last-used timestamps, optional expiry,
and `supersedes` for corrections.

## Statuses

| Status | Retrieved into prompts? |
|---|---|
| candidate | no: an inferred preference waits until it is seen again or you confirm it |
| active | yes |
| superseded | no: replaced by a correction, kept for history |
| expired | no: past its retention date |

## Extraction pipeline

Text you give it (or, if you turn on "learn from my requests", your run goals; never model output):

1. Split into sentences.
2. **Sensitive filter**: anything that looks like a key, token or password is dropped; emails, phone and
   card numbers are dropped unless you allow personal details.
3. **Classify** by rules (no model call needed).
4. **One-time filter**: "just this time", "for now", "today only" never become memories.
5. **Score**: importance and confidence, higher when explicit ("remember", "from now on", "always").
6. **Dedup**: same normalised text, or 80% word overlap in the same category and scope, merges and
   raises the seen count instead of adding a row.
7. **Policy**: an inferred preference is a candidate; seen twice or confirmed, it becomes active.

## Retrieval

FTS5 BM25 keyword score + importance + recency (decays over about a month) + a large boost for pinned
memories, limited to the task's scope and `global`. Retrieved memories go into the prompt wrapped as
untrusted data, so stored text can't act as instructions. Embeddings are not used and not required.

## Lifecycle and control

Create, retrieve, update importance/confidence/scope/expiry, correct (new row supersedes the old one),
confirm, pin, expire (retention sweep; pinned never expire), delete (hard: the row, its search-index
entry, and with SQLite secure-delete the bytes on disk), delete all (optionally one scope), export JSON,
import JSON (skips duplicates, secrets and superseded rows), backup (SQLite online backup), restore
(integrity-checked first), integrity check of the table and the index. Every change is logged in
`memory_events` without copying the text.

## Consent

Memory can be switched off (nothing retrieved, nothing learned). Learning from requests is off by
default. Retention days per category; summaries default to 90, everything else to keep until deleted.
