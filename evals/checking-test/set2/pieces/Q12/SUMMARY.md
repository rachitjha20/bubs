# Cloudpeak Schedule 3: service levels in brief

- **Uptime promise:** at least 99.9% availability every calendar month, measured minute by minute by Cloudpeak's external monitoring. A minute is "down" if more than 5% of requests fail with a server error.
- **Maintenance:** doesn't count as downtime if announced at least 72 hours ahead, held between 01:00 and 05:00 IST, and no more than 4 hours in total a month. Anything beyond 4 hours counts as downtime.
- **Other exclusions:** problems caused by our own code or configuration, suspension for non-payment, and force majeure.
- **Credits if they miss 99.9%:** 5% of the monthly fee (99.5% to under 99.9%), 10% (99.0% to under 99.5%), 25% (95.0% to under 99.0%), 50% (below 95.0%). Credits are capped at 50% of the month's fee.
- **Our deadline for credits:** we must claim in writing within 30 days after the end of the bad month, or the credit lapses.
- **How credits are paid:** taken off the next invoice, not paid in cash, except unused credits are refunded if the contract ends.
- **Support response:** P1 (production down or data loss) within 15 minutes, 24×7, with updates every 30 minutes; P2 within 1 hour, 24×7; P3 within 1 business day; P4 within 3 business days.
- **Missed response times:** earn no credits, but three or more missed P1 responses in any rolling 3 months let us terminate under the chronic-failure clause.
- **Backups:** encrypted every 6 hours, kept 35 days, stored in a second region in India. Data loss of up to 6 hours is possible (RPO), and recovery should take no more than 4 hours for P1 incidents (RTO).
- **Walking away:** if availability is below 99.0% in two consecutive months, or in any three months of a rolling year, we can end the affected service on 30 days' notice with no early-termination fee. We must use this within 60 days of the triggering month.
- **Reports:** a monthly availability report by the 5th business day of the next month; we have 15 days from publication to dispute it.
- **Limits:** credits and the walk-away right are our only remedies for downtime, unless the downtime came from Cloudpeak's gross negligence or wilful misconduct.
