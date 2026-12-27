# Job: December NPS

survey.csv holds answers to "How likely are you to recommend us (0-10)?".

Rules: a respondent who answered more than once counts once, using their latest submission. Scores
that are blank, not a whole number, or outside 0-10 are invalid; leave those respondents out
(but a respondent whose latest answer is valid counts, even if an earlier one was invalid).
NPS = % promoters (9-10) minus % detractors (0-6), over valid respondents.

Write REPORT.md with:
1. Number of valid respondents.
2. Overall NPS, one decimal place.
3. The region with the lowest NPS and its NPS, one decimal place.

Acceptance criteria: all numbers correct.
