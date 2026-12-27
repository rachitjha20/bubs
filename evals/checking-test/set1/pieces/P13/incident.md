# Incident report INC-2291: checkout failures, 9 December 2026

**Status:** resolved. **Severity:** SEV-2 (partial outage). **Author:** payments on-call.

## Timeline (IST)
- 18:02 A config change raised the payment gateway client's connection pool limit from 50 to 500.
- 18:09 Error rate on /checkout rose from 0.2% to 7%. Alert fired at 18:11.
- 18:24 On-call suspected the database and failed over to the replica. No improvement.
- 18:41 The gateway provider reported we were being rate-limited (HTTP 429) for exceeding 300
  concurrent connections.
- 18:47 Config change rolled back. Errors fell to 0.4% by 18:52 and to baseline by 19:05.

## Impact
- 3,412 checkout attempts failed during 18:09 to 18:52. 61% of those customers retried and paid
  successfully within 30 minutes. No customer was charged twice; 14 payments were authorised but not
  captured and were released automatically within 7 days.
- Estimated lost revenue: ₹4.1 lakh (orders not retried), not counting customers who left.

## Root cause
The pool limit change was meant for the staging environment and was applied to production because
the deploy tool defaulted to "all environments". The change was not load-tested against the
provider's 300-connection cap, which was documented in the provider contract but not in our runbook.

## What went well / badly
- Alerting worked within 2 minutes.
- The database failover cost 17 minutes and was not needed; the dashboard showed DB latency normal.

## Actions
1. Deploy tool asks for an explicit environment (owner: platform, due 20 Dec).
2. Add provider limits to the runbook (owner: payments, due 13 Dec).
3. Alert on HTTP 429 from the gateway (owner: payments, due 16 Dec).
4. Review the failover decision in the next on-call training (owner: SRE lead, no date set).
