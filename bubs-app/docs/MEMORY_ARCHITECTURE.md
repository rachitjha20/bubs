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

Only the words that can say what a memory is about are searched: common words ("the", "for", "and"...)
are dropped first, so a task about a flaky login test no longer pulls in every memory that contains
"the". Pinned memories always come.

### Memories that may disagree

Two active memories of the same kind and scope that share most of their subject words but say different
things ("I prefer British spelling" and "Always use American spelling") may disagree. Bubs never picks
for you: `memory conflicts` and the Memory page list them, and you keep one (the other becomes
superseded and stays in its history) or say both are right (the pair isn't listed again). Until you
choose, a brief gets the newer one and not both, unless the older one is pinned. The check is word
overlap, so it misses disagreements with no shared words ("use Postgres" and "use SQLite") and can list a
pair that doesn't disagree; "Both are right" settles that. `memory health` counts disagreements,
candidates waiting and memories unused for 90 days.

## Feedback and run summaries

- `feedback <run> "text" [--rating N]` (or the box under a run) feeds **your words** through the same
  pipeline. If nothing extractable is in it, it is kept as a `procedure` candidate you can confirm or delete.
- "Keep run summaries" (off by default) stores a short factual record of each run as a `summary`
  **candidate**: it is derived from model output, so it is never retrieved until you confirm it.
- Model output is never mined for memory directly.

## Limits

Extraction is rule-based and English-only: other languages are mostly skipped, not misfiled. Retrieval is
keyword (FTS5) only; no embeddings. Both are known gaps.

## Lifecycle and control

Create, retrieve, update importance/confidence/scope/expiry, correct (new row supersedes the old one),
confirm, pin, expire (retention sweep; pinned never expire), delete (row, search-index entry, zeroed pages, truncated write-ahead log; see SECURITY.md for what this
does not reach), delete all (optionally one scope; the CLI asks you to type DELETE), privacy purge, export JSON,
import JSON (the whole file is validated first: types, sizes, categories, statuses, scopes, dates;
any error refuses the import with nothing written; then it is written in one transaction, skipping
duplicates, secrets and superseded rows), backup and restore of the whole database (see
Application Mode, Backup, restore and upgrades), integrity check of the table and the index. Every change is logged in
`memory_events` without copying the text.

## Consent

The switches live in one place: the `settings` table in `bubs.db`. The wizard, the CLI and the web app all
write there, and a restart reads them back; `config.json` never overrides them. (2.0.0a1 kept two of
them in `config.json`; they are copied into the database once on first start, then ignored.)

Memory can be switched off (nothing retrieved, nothing learned). Learning from requests is off by
default. Retention days per category; summaries default to 90, everything else to keep until deleted.
