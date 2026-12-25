# Round 3: results by model (pass criteria, written before any run, 25 December 2026)

Aditya asked for testing on older models with results published per model.

## Which models could be run
- Claude Opus 5.5, Claude Sonnet 5.6 and Claude Haiku 5.5. These are the models this environment can start as
  separate agents. Sonnet and Haiku are smaller, cheaper tiers, not older generations.
- Older generations (Claude 4.x and earlier) couldn't be run: there is no API key here, and Claude Sonnet 4.5 was
  retired on 30 November 2026. Other providers' models weren't available either.

## Setup
- Plugin 1.5.3 (main at the time of the run). Rounds 1 and 2 used 1.5.0 to 1.5.2, so Opus 5.5 is run again here
  on 1.5.3 for a fair comparison inside this round.
- 4 cases from evals/: small-question-stays-solo (skill: bubs), pdf-library-recommendation (bubs),
  review-planted-bugs (bubs-code-review), idea-check-kirana (bubs-idea-check).
- Each run is a fresh agent in its own folder. "With" agents are told to read and follow the skill's SKILL.md;
  "without" agents get the request alone. Same tools for both (files, shell, web search and fetch).
  The test agents can't start other agents, so Bubs runs in its one-agent fallback.
- 1 run per case, condition and model: 24 runs. Tokens are the agent's reported total, which includes about
  45k of fixed overhead per agent.

## Grading
- Each case's 4 graders in evals/<case>/graders, scored 1 or 0 by reading the output. Source-link counts are
  counted, not judged. For review-planted-bugs, also count the planted problems found (out of 10) and how many
  were reproduced.
- Pass for a model: Bubs scores at least as high as no Bubs on every case.
- Also reported per model: total tokens with and without, and any case where Bubs made the result worse.
