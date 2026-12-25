# Round 3: results by model (25 December 2026)

Criteria were written before any run ([CRITERIA.md](CRITERIA.md)). Plugin 1.5.3. 4 cases, with and without Bubs,
1 run each, on 3 models: 24 runs. Every result is reported. Raw scores: [data/results.json](data/results.json).

**Models.** Claude Haiku 5.5, Claude Sonnet 5.6 and Claude Opus 5.5 are the models this environment could start.
Haiku and Sonnet are smaller, cheaper tiers, not older generations. Older generations (Claude 4.x and earlier)
couldn't be run here: there is no API key, and Claude Sonnet 4.5 was retired on 30 November 2026.

## Summary

| Model | Wins | Ties | Mixed | Losses | Tokens with / without | Pass? |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 2 | 1 | 1 | 0 | 267k / 208k (+28%) | Pass |
| Claude Sonnet 5.6 | 2 | 2 | 0 | 0 | 291k / 222k (+31%) | Pass |
| Claude Opus 5.5 | 3 | 0 | 1 | 0 | 267k / 201k (+33%) | Pass |

Pass means Bubs scored at least as high as no Bubs on every case. No model did worse with Bubs on any case.

## By case (score out of 4 graders, with / without)

| Case | Haiku 5.5 | Sonnet 5.6 | Opus 5.5 |
|---|---|---|---|
| Short git question | 4 / 4, tie | 4 / 4, tie | 4 / 3, win (the plain answer ran to 215 words against a 200 limit) |
| PDF library comparison | 4 / 3, win (5 source links against 0) | 4 / 3, win (6 against 0) | 4 / 3, win (7 against 0) |
| Code review, 10 planted problems | 4 / 4, mixed: both found all; only Bubs reproduced them | 4 / 4, tie: both found and reproduced all | 4 / 4, mixed: both found all; only Bubs reproduced them |
| Idea check | 4 / 3, win (4 source links against 0) | 4 / 3, win (5 against 2) | 4 / 3, win (5 against 0) |

## What it shows

- The pattern holds across all three sizes. Bubs's gains come from its rules (cite sources as links, reproduce a
  finding before reporting it), and every model followed them.
- The smaller models gained as much as Opus. Haiku 5.5 with Bubs reproduced every review finding; without it, it
  only read the code.
- Without Bubs, Sonnet 5.6 sometimes did that kind of checking on its own: it reproduced the review findings, and
  for the PDF task it built test invoices in all three libraries. It still gave no source links.
- Cost: Bubs used 28% to 33% more tokens on every model. About 45k of each run's total is fixed overhead, so the
  extra work is a larger share than the totals suggest.
- Every model with Bubs kept the short question short (Solo mode) and changed nothing in the reviewed file.

## Limits

- 1 run per cell. One run can be luck, so treat a single tie or win as weak evidence. The PDF, review and idea
  results match rounds 1 and 2 on Opus 5.5.
- The agents were told to follow the skill; whether each model picks Bubs by itself wasn't tested here.
- The test agents couldn't start other agents, so Bubs ran in its one-agent mode. The team mode wasn't measured.
- Rounds 1 and 2 used plugins 1.5.0 to 1.5.2. Compare models within this round, not across rounds.
