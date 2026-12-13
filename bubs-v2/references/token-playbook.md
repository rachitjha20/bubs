# Token playbook

> **V2 note:** token figures in this file are planning rules of thumb, not measurements. Never report them as usage. "Spawn" here means start an independent agent, which only some runtimes can do (see `SKILL.md`, section 6); elsewhere the same pattern runs in order, simulated.

| Trick | Typical saving |
|---|---|
| Pass a file path instead of pasting the file | 1k–20k per brief |
| `RETURN: ≤8 bullets` cap on every brief | 50–80% of return size |
| `grep -n` then read a 40-line range instead of a full file | 70–95% |
| Summarise a finished task to 2 lines before passing it on | 90% of carry-over |
| Run independent agents together, where the runtime can | 0 tokens, big wall-clock win |
| Cheap model for search/monitor/ledger roles | ~10× cost per token |
| Skip the Critic on low-risk lookups | ~3k per skipped review |
| Reuse a vetted skill instead of writing code | 5k–30k |
| Stop at 85% budget and finish solo | prevents overrun |

## Efficiency metric
`efficiency = completed_tasks / (tokens_used / 10000)`. Higher is better.
A healthy squad lands between 1.0 and 4.0. Below 0.5 means agents are being spawned for work
the Manager could have done inline: consolidate.

## Red flags the Token-Economist looks for
- Two agents reading the same large file
- Returns with no length cap
- A Critic round that found nothing (it was not needed)
- More than 2 fix rounds on one task
- Re-explaining the full goal in every brief instead of one line
