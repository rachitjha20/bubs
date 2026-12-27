# Master Services Agreement — Schedule 3: Service Levels

**Between** Cloudpeak Hosting Pvt Ltd ("Provider") and Brightloaf Foods LLP ("Customer").

## 3.1 Availability
The Provider will keep the Production Service available at least **99.9%** of each calendar month,
measured in one-minute intervals by the Provider's external monitoring. A minute counts as
unavailable when more than 5% of requests to the Customer's endpoints fail with a server error.

## 3.2 Exclusions
The following do not count as unavailability: (a) scheduled maintenance announced at least **72
hours** in advance and lasting no more than **4 hours** per month in total, held between 01:00 and
05:00 IST; (b) problems caused by the Customer's own code or configuration; (c) suspension under
clause 9 for non-payment; (d) force majeure events under clause 14. Maintenance beyond 4 hours in a
month counts as unavailability.

## 3.3 Service credits
If monthly availability falls below 99.9%, the Customer receives a credit against the monthly fee for
the affected service:

| Monthly availability | Credit |
| --- | --- |
| below 99.9% but at least 99.5% | 5% |
| below 99.5% but at least 99.0% | 10% |
| below 99.0% but at least 95.0% | 25% |
| below 95.0% | 50% |

Credits are capped at **50%** of that month's fee. The Customer must claim a credit in writing within
**30 days** after the end of the affected month; unclaimed credits lapse. Credits are applied to the
next invoice and are not paid out in cash, except on termination, when unused credits are refunded.

## 3.4 Support response times
| Priority | Meaning | First response | Updates |
| --- | --- | --- | --- |
| P1 | Production down or data loss | 15 minutes, 24×7 | every 30 minutes |
| P2 | Major feature degraded | 1 hour, 24×7 | every 2 hours |
| P3 | Minor issue | 1 business day | as agreed |
| P4 | Question or request | 3 business days | as agreed |

Business days are Monday to Friday excluding Indian national holidays. Response-time misses do not
earn service credits, but three or more missed P1 responses in any rolling 3-month period give the
Customer the right to terminate under 3.6.

## 3.5 Backups and recovery
The Provider takes encrypted backups every **6 hours** and keeps them for **35 days**. Recovery point
objective (RPO) is 6 hours; recovery time objective (RTO) is **4 hours** for P1 incidents. Backups are
stored in a second region within India. Restore tests are run quarterly and the results are shared
with the Customer on request.

## 3.6 Chronic failure
If availability is below **99.0%** in any **two** consecutive months, or in any three months of a
rolling twelve-month period, the Customer may terminate the affected service with **30 days'** notice
without early-termination fees. This right must be used within 60 days of the month that triggers it.

## 3.7 Reporting
The Provider publishes a monthly availability report by the **5th business day** of the following
month. Disputes about the report must be raised within 15 days of publication.

## 3.8 Sole remedy
Service credits and the termination right in 3.6 are the Customer's sole remedies for unavailability,
except where unavailability results from the Provider's gross negligence or wilful misconduct.
