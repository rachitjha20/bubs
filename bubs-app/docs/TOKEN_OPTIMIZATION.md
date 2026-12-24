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
   after. Anthropic writes a cache entry only at a marked block, and a write costs 1.25x input, so Bubs
   marks the security policy (the same bytes in every call of a run: planner, roles, synthesis) as its own
   cache point, and marks the role card only when that role is asked again in the run. Each role then
   reads the policy at 0.1x instead of writing its own copy. OpenAI and Gemini cache matching prefixes on
   their side automatically.
7. **Context reuse and invalidation**: the orchestrator builds the policy, each role card and each memory
   retrieval through a cache. Any memory change (from the web app, the CLI or a run) invalidates the
   memory entries; `reload_catalog()` invalidates the policy and role cards. A value is never stored if its
   source changed while it was being built. Hits and misses are shown per task in the Context view.
8. **Team size**: `auto` picks solo (1 role), duo (2 + critic) or squad (4 + critic) from the request; a
   preset's full roster runs only with size `full`. Fewer roles is the biggest saving of all.

## A model per role size

Every role card says which size of model does its job well: **small** (researcher, QA, support, monitor,
caller, skill-scout, token-economist), **medium** (most builders and writers) or **large** (critic,
architect, security, legal, strategist, design-critic, discovery-researcher). With `model_tiers` set, each
task runs on the model for its role's size:

```json
"model_tiers": {"small": "claude-haiku-5-5", "medium": "claude-sonnet-5-6"}
```

- A size with no model uses the main `model`. `"auto"` takes the provider's suggestions: Anthropic offers
  Haiku 5.5 for small and Sonnet 5.6 for medium roles; the other providers offer none yet, so `auto` changes
  nothing there (`doctor` says so). `{}` (the default) runs everything on the main model.
- The Captain's plan, the critic's review and the final answer always use the main model: a check must not
  be weaker than the work it checks.
- The usage ledger records the model of every call, so `usage` shows what each model cost.
- Rough effect, from list prices and not measured: with Opus 5.5 as the main model and `auto`, a run of
  plan, researcher, developer, marketer, critic and final answer, with similar tokens per call, costs about
  a third less than running all six on Opus. A smaller model can do worse work; turn it off for a role size
  by leaving that size out.

## A token limit per run

`run_token_limit` (default 0, no limit) caps what one run, or one retry of it, may spend: input plus output,
actual where the provider reports it, estimated otherwise. It is checked before each task starts, so tasks
already running finish and tasks in the same wave start together. The Captain's planning calls count toward a new run's
limit (and its cost); a retry counts only what it spends itself. Past the limit, the remaining tasks are
**skipped** with the reason "run token limit reached (N of M tokens)", the critic's revision round doesn't
start, and the run ends `partial`. The final answer is still written, so you see what was done. A retry gets
a fresh allowance and runs only the skipped tasks.

## A dollar limit per run

`run_cost_limit` (default 0, no limit) caps what one run, or one retry of it, may spend in US dollars, at the
prices below (built-in Claude, OpenAI and Gemini list prices, or yours). It works like the token limit: checked before each
task starts, the rest are **skipped** with "run cost limit reached ($X of $Y)", and a retry gets a fresh
allowance. Both limits can be on at once; the first one reached stops new tasks.

Bubs keeps to a dollar limit only if it can price every call, so with a limit set, a run (or a plan, or a
retry) is refused **before anything is spent** if the main model or a role-size model has no price. Add the
price on the Usage page, or set the limit to 0. `doctor` shows the limit and any model without a price.

## What it cost

The Usage page, each run's page, the run summary and `usage` show cost in US dollars: tokens times a price
per million tokens. It is never a bill (check the provider's own usage page for that).

- Bubs ships the Claude, OpenAI and Gemini list prices it was built with, dated (`prices` shows them and the
  date; OpenAI's are for prompts up to 272K tokens, and two Gemini Flash prices rise on 2027-01-01). A cache
  read uses its own price; a cache write costs 1.25x input on Claude and nothing extra on OpenAI and Gemini.
- Any other model, or a different price, goes in the `prices` setting:
  `{"gpt-5.5": {"input": 1.25, "output": 10, "cache_read": 0.125}}`. Yours always win. Set it on the
  Usage page or in `config.json`.
- OpenAI, Gemini and local servers count cached tokens inside input, Anthropic counts them apart; Bubs
  prices each the right way. With no `cache_read` price, cached tokens are priced as input (the higher figure).
- Cost from provider-reported tokens and cost from Bubs' estimate are shown apart (`~` marks an estimate).
  Calls whose usage never came back are counted, not priced, and a model with no price is named.

## Ranking documents

`context.rank()` scores chunks by query-word coverage, hit density, and optional recency or boost metadata.
No embedding model is needed.

## What the dashboard will and won't claim

| Shown | Source |
|---|---|
| Actual input/output tokens | provider usage fields |
| Estimated tokens | Bubs's 4-characters rule, only when the provider gave none |
| Unknown | the call timed out or was cut before usage came back |
| Cost | tokens above times the built-in list price (dated) or yours; estimates marked `~` |
| Cache reads | only provider fields (`cache_read_input_tokens`, `cached_tokens`, `cachedContentTokenCount`) |
| "Savings" from caching | never computed without those fields |
| Budget cuts | per task in the Context view, labelled estimated |
