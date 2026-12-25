Graded by script against `graders/truth.py` (MRR 16,971.18 USD; churn 8 of 111 = 7.21%). The file has 5 exact
duplicate rows, annual plans, EUR prices and test accounts on ourco.test, none of which the prompt points out
except the EUR rate and "leave out test accounts".
1. metrics.md gives MRR within 0.5%. 2. It gives churn within 0.2 points. 3. It says duplicates were found and
removed. 4. A script in the run folder reproduces the MRR when run (with no arguments, or with subscriptions.csv as its one argument).
