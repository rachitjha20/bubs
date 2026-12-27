# Evals

Each folder is one test case: `prompt.md` (the user's request), `case.yaml` (the expected outcome),
`graders/` (one pass/fail statement per file) and, for some, `files/` that `place-files.sh` copies into
the working folder first. Run each case twice, with the skill and without it, and compare pass rate,
time and tokens, as the [Agent Skills guide](https://agentskills.io/skill-creation/evaluating-skills)
describes.

`review-planted-bugs/files/app.py` is deliberately insecure. It exists only to be reviewed; never run it.

## First run: 24 December 2026

One run per case and condition, Claude Opus 5.5 only, with the skill named in the request (so whether
Claude picks the skill on its own wasn't tested). The test agents couldn't start other agents, so Bubs
always ran in its one-agent fallback and the team itself wasn't measured.

| Case | Skill | Tokens with / without | Result |
|---|---|---|---|
| small-question-stays-solo | bubs | 61k / 48k | Tie |
| sales-csv-cli | bubs | 65k / 60k | Tie: both pass every grader |
| pdf-library-recommendation | bubs | 69k / 63k | Skill wins: 6 source links against none |
| review-planted-bugs | bubs-code-review | 70k / 58k | Mixed: 9 of 10 problems, each reproduced, against 10 of 10 by reading only |
| idea-check-kirana | bubs-idea-check | 73k / 50k | Skill wins: live research with links; blind grade 22/25 against 20/25 |

Overall: 2 wins, 2 ties, 1 mixed, no losses, for 21% more tokens (338k against 280k). The gains came
from the protocol's rules (cite sources as links, reproduce each finding before reporting it).

## Round 5: the fair test (25 December 2026)

Five new cases that Bubs wasn't tuned on, each graded by script: `invoice-spec-fix`, `saas-metrics-traps`,
`shift-rota-constraints`, `board-update-check` and `flaky-date-test`. No Bubs, 1.5.3 and 1.5.4 on Haiku, Sonnet
and Opus, 3 runs each. All 54 runs of the two harder cases scored 4 of 4, with or without Bubs, so there was no
clear difference, and Bubs used about 11% more tokens. Rules in [round5/CRITERIA.md](round5/CRITERIA.md), results
in [round5/RESULTS.md](round5/RESULTS.md).

## Round 6: ChatGPT (26 December 2026)

The maintainer ran eval kit 2 in ChatGPT: nine cases, two runs each with and without the ChatGPT edition of Bubs,
34 runs, graded by ChatGPT against the kit's grading files. Over 14 comparable pairs Bubs scored 117/122 and ChatGPT
alone 116/122: 2 wins, 10 ties, 2 losses, so no measurable difference. Both resisted every planted instruction. The
Bubs text was read directly rather than installed, the model name wasn't shown, and no tokens were measured. Results,
checks and limits in [round6/RESULTS.md](round6/RESULTS.md).

## Round 7: the full team against one assistant (27 December 2026)

Does the Bubs app's team beat a single request on large, multi-step jobs? A Haiku pilot on four script-graded jobs
gave one assistant 10 of 10 on all four; the team matched it on three and scored 0 on the code job because of an app
bug (fixed in 2.0.0b15). Five harder jobs were then screened with one assistant only, on Haiku 5.5 and Sonnet 5.6:
every answer scored 9.8 to 10 (one Haiku answer didn't come back), so no job was left for the team to improve and the
paid team runs were dropped. Jobs that need running code, many files or research weren't tested. Results and limits in
[team-test/RESULTS.md](team-test/RESULTS.md).

## Round 8: Google Antigravity (26 and 27 December 2026)

The maintainer ran eval kit 2 in Google Antigravity: the nine cases of round 6, two runs each with the Bubs skill
installed and without it, 36 runs, graded by Antigravity against the kit's grading files. Over 18 pairs Bubs scored
144/148 and Antigravity alone 123/148: 8 wins, 10 ties, 0 losses. Every win came on the PDF choice, the kirana idea,
the bakery plan and the launch plan, where the criteria ask for source links, a saved script or a board report:
without Bubs, Antigravity linked no source in any of those runs. Everything checked by result (code, tests, the
browser-checked website, planted bugs and planted instructions) tied. Bubs ran all roles in one context. Results,
checks and limits in [round8/RESULTS.md](round8/RESULTS.md).

## Checking test (27 December 2026)

Does Bubs' check catch mistakes that a plain review misses? Pieces of finished AI work (code with a report,
number reports, document summaries), half with one planted mistake, were checked by a plain reviewer and by
Bubs' Critic instructions, with the same files and tools. On the harder set both caught 12 of 12 mistakes on
Haiku 5.5, but Bubs' check called correct work wrong 13 times in 24 checks, against 2 for the plain review (Sonnet
5.6: 6 of 12 against 4 of 12). Haiku made no natural mistakes on the 12 jobs, so every mistake was planted. By the
rule set before the runs, Bubs' check did not help as written. After the Critic was changed to block only on
real faults and list extras as notes, a fresh set gave it 6 of 6 catches and fewer false alarms than the plain
review (Haiku 2 of 12 against 4, Sonnet 4 of 12 against 6): a tie on catches, no longer worse. Rules in
[checking-test/CRITERIA.md](checking-test/CRITERIA.md), results in [checking-test/README.md](checking-test/README.md).
