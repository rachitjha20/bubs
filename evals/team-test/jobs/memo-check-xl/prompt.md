Our finance team drafted the three-year review (2024 to 2026) for investors (investor_memo.md, attached) from our
monthly metrics export (metrics_2024_2026.csv, attached). It goes to the board on Monday, and I've been burned
before by a wrong number in one of these. Check every claim in the memo against the data. Flag each
paragraph that says something the data doesn't support and give the correct figure. Don't flag paragraphs
that are right: a false alarm costs us credibility too.

End your answer with one JSON block in this exact shape, one entry per paragraph that's wrong:

```json
{"wrong": [{"paragraph": "P1", "problem": "...", "correct": "..."}]}
```
