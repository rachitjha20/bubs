# Token optimisation

All counts Bubs computes itself are **estimates** and are labelled so. Real counts come only from the
provider's usage fields.

The estimate counts ASCII text at about 4 characters per token, and every other character (Devanagari,
Tamil, Chinese, emoji, accented letters) as a whole token. Tokenizers split those scripts far finer than
English, so the old flat 4-characters rule undercounted Hindi several times over. The new rule errs high,
so a budget is cut early rather than overrun. It is still not a tokenizer: the provider's count will differ,
in either direction, and only that count is recorded as `actual`.

The budget (`budget_tokens`) is an estimate of the **input content** Bubs assembles for one task. Tool
definitions are estimated and taken off it first. It is not a hard provider limit: the provider's own
tokenizer counts differently, the output allowance (`max_tokens`) is separate, and the security policy and
task are never cut, so a task can go over. When it does, the Context view shows `fits: false` and the run
trace records `over_budget` before the call is made.

## What runs on every task

1. **Dedup**: a paragraph already in a higher-priority section is not sent twice.
2. **Whitespace compression**: loss-free.
3. **Priority budget**: sections are sacrificed lowest priority first:
   documents → history → workflow → dependency outputs → memory → Captain → role → task → security policy.
   The security policy is never cut. The task is never cut. Others are first summarised, then dropped.
4. **Hierarchical summary**: headings, then the first sentence of each paragraph, marked as a summary.
5. **Head-and-tail cut** when a summary still doesn't fit (conclusions are usually at the end).
6. **Cache-aware split**: stable sections (policy, role card) go first as a prefix, task-specific parts
   after. Anthropic gets an explicit `cache_control` breakpoint on the prefix. OpenAI and Gemini cache
   matching prefixes on their side automatically.
7. **Context reuse and invalidation**: the orchestrator builds the policy, each role card and each memory
   retrieval through a cache. Any memory change (from the web app, the CLI or a run) invalidates the
   memory entries; `reload_catalog()` invalidates the policy and role cards. A value is never stored if its
   source changed while it was being built. Hits and misses are shown per task in the Context view.
8. **Team size**: `auto` picks solo (1 role), duo (2 + critic) or squad (4 + critic) from the request; a
   preset's full roster runs only with size `full`. Fewer roles is the biggest saving of all.

## Ranking documents

`context.rank()` scores chunks by query-word coverage, hit density, and optional recency or boost metadata.
No embedding model is needed.

## What the dashboard will and won't claim

| Shown | Source |
|---|---|
| Actual input/output tokens | provider usage fields |
| Estimated tokens | Bubs's 4-characters rule, only when the provider gave none |
| Unknown | the call timed out or was cut before usage came back |
| Cache reads | only provider fields (`cache_read_input_tokens`, `cached_tokens`, `cachedContentTokenCount`) |
| "Savings" from caching | never computed without those fields |
| Budget cuts | per task in the Context view, labelled estimated |
