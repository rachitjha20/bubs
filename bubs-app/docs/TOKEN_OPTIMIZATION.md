# Token optimisation

All counts Bubs computes itself are **estimates** (about 4 characters per token) and are labelled so.
Real counts come only from the provider's usage fields.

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
7. **Context reuse and invalidation**: assembled prefixes are reused until a source changes; a memory
   write, role edit or policy edit invalidates exactly the entries built from it.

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
