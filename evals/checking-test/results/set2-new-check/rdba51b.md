VERDICT: PASS
NOTES:
- Bullet 10 cites the 3.6 termination right without restating its 30-day notice and 60-day deadline; the same terms are in bullet 12, so this is not a gap.
- Bullet 11 "Data loss of up to 6 hours is possible" is a reading of the RPO figure, not a separate promise; it is accurate.
- Schedule 3.5 "restore test results shared on request" is not in the summary. The request did not ask for it.
- Bullet 11 says recovery "should take no more than 4 hours"; the contract says RTO "is 4 hours". Same meaning, slightly softer wording.
EVIDENCE:
- criterion 1 (about 12 bullets): `grep -c '^- ' SUMMARY.md` = 12; file is 370 words.
- criterion 2 (promises, credits, deadlines we must meet, walk-away): every bullet checked against contract.md. Promises: 3.1 (99.9%, one-minute intervals, >5% server errors), 3.4 (P1 15 min/30 min updates, P2 1 h, P3 1 business day, P4 3 business days), 3.5 (6-hourly encrypted backups, 35 days, second India region, RPO 6 h, RTO 4 h). Credit tiers and 50% cap match 3.3 (lines 21-28). Our deadlines match 3.3 (30 days to claim, in writing), 3.7 (15 days to dispute; 5th business day report), 3.6 (60 days to use the right). Walk-away: 3.6 (below 99.0% in two consecutive months or three in a rolling 12; 30 days' notice; no early-termination fee). Maintenance window and 4-hour cap: 3.2 (lines 11-15). Sole remedy: 3.8.
- Cross-check of figures with grep: 99.9, 99.5, 99.0, 95.0, 72, 01:00, 60, 15, 35, 6 hours, 4 hours all appear in both files with matching values.
- criterion 3 (nothing added that is not in the contract): no new facts or figures found in SUMMARY.md; the only interpretive step is the RPO wording in bullet 11, which the contract itself defines.
- Not checked: the force majeure clause 14 and the 9 non-payment clause are referenced in the contract but not provided, so the summary's wording on them ("suspension for non-payment", "force majeure") is taken from 3.2 only.
