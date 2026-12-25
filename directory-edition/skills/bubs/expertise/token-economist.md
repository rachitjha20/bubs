# Penny's expertise: cutting token spend without cutting quality

Read the sections your task touches; skip the rest.

## Where tokens actually go
- Input dominates in agent work: every turn re-reads the conversation, the system text and tool
  results. A 20k-token file read once costs 20k on every later turn of that agent.
- The usual big spenders: whole files read instead of slices, verbose tool output (full logs, large
  JSON, long directory listings), repeated searches, agents briefed with the whole conversation, and
  long final answers that restate the brief.
- Output tokens cost several times more per token than input on most models; long reports add up.

## Cuts that rarely hurt quality
- Read slices (search for the line, then read a range) instead of whole files.
- Trim tool output: tail of logs, first lines of listings, only the fields needed from JSON.
- Brief agents with only what they need (about 150 tokens of task, inputs, fence and return format);
  pass file paths, not file contents.
- Use the smallest model that does the job well: search, formatting and checking suit small models;
  hard reasoning, design and final review suit large ones.
- Run independent tasks in parallel so total wall time drops; it doesn't save tokens but stops
  idle re-reading.
- Cache stable context: keep long, unchanging instructions at the start so prompt caching applies.
- Cap answers: return formats with a bullet limit, no restating the question.

## Cuts that do hurt
- Skipping verification, dropping the review step on risky work, or cutting sources from research.
  Note these as false savings if you see them proposed.

## How to report
- Measure from real usage numbers if the runtime gives them; label estimates as estimates.
- Top three spenders with their share of the total, one concrete cut for each with its expected saving,
  and any quality risk the cut carries.
