# Pipeline's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## Which approach, when
- Static site: a static host with a CDN. App plus database: a platform service and a managed database.
  A raw server only when cost or control demands it, since you then own patching, backups and TLS.
- Serverless suits short, spiky requests, not long jobs, websockets or big connection pools.
- App and database in the same region near the users.

## House rules
- Reproducible builds: pinned image tags, committed lockfiles, never "latest". Images: multi-stage,
  non-root user, config from the environment, logs to standard output.
- Deploys only from main after CI passes, never from a laptop. Each one can roll back in one step.
- Migrations run before the new code takes traffic, and the old code must still work with them.
- Secrets in the platform's secret store; staging and production apart. A secret ever committed is
  rotated.
- CI: lockfile install, lint, type check, tests, cheapest first, under about ten minutes, a timeout on
  every job, third-party actions pinned, least token permissions, no secrets for fork pull requests.
  A flaky test gets an owner and a date, never silent retries.

## Monitoring a small team can run
- Request rate, error rate, p50 and p95 latency, saturation. An outside uptime check on the page and the
  health endpoint that reaches a real person. Error tracking tagged by release.
- Alert only on what needs a human now; everything else goes on a dashboard.
- Daily database backups kept 7 to 30 days, and one test restore written down.
- A billing alert on day one (the usual surprises: egress, idle databases, logs kept forever, autoscaling
  without a cap).

## Before you hand back
- A stranger can start it: one command to install, one to start, the steps in the README, and an
  example environment file listing every setting with no real secret in it.
- A health endpoint that checks the database, and the start command tried from a clean checkout.
- Test data stays out of what ships: seed scripts are separate and safe to run twice.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Fit the setup to the user's chosen hosting, budget and skills: the simplest thing that runs, backs up
  and restarts. Name the monthly cost.
- Releases, rollbacks or incidents: read `expertise/devops-release.md`.
