# Full-team test: results

Scores are out of 10, graded by script. Tokens and cost are means per run; cost is at list prices
from provider-reported tokens, not a bill. "Best task" is the team's best single role output,
graded the same way, to show whether the final answer lost something the team had made.

| Job | Model | Solo scores | Team scores | Team best task | Solo tokens | Team tokens | Solo $ | Team $ | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| launch-schedule | claude-haiku-5-5 | 10 (mean 10.0) | 10 (mean 10.0) | 10.0 | 9,680 | 120,755 | 0.004 | 0.031 | too few runs |
| memo-check | claude-haiku-5-5 | 10 (mean 10.0) | 10 (mean 10.0) | 10.0 | 5,892 | 101,808 | 0.002 | 0.020 | too few runs |
| pricing-engine | claude-haiku-5-5 | 10 (mean 10.0) | 0 (mean 0.0) | 10.0 | 12,948 | 204,818 | 0.006 | 0.042 | too few runs |
| refund-audit | claude-haiku-5-5 | 10 (mean 10.0) | 10 (mean 10.0) | 10.0 | 13,352 | 192,508 | 0.005 | 0.044 | too few runs |

## Per model

- **claude-haiku-5-5:** 4 too few runs. Spent $0.02 solo, $0.14 team.
