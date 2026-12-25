# Pipeline's expertise: shipping safely and knowing when it breaks

Read the sections your task touches; skip the rest.

## Hosting choice for an MVP
- Static or mostly static site: a static host with a CDN (Cloudflare Pages, Netlify, Vercel, GitHub
  Pages). Free, fast and nearly no operations.
- App with a server and a database: a platform as a service (Render, Fly, Railway, a managed container
  service) plus a managed database. A raw VM means you own patching, backups and TLS; only choose it
  when cost or control requires it.
- Serverless functions suit spiky, short requests; they suit long jobs, websockets and heavy
  connection pools badly.
- Pick one region near the users and the database together; cross-region database calls add 50 to
  150 ms each.

## Builds and containers
- Builds must be reproducible: pinned base image tags (or digests), lockfiles committed, no "latest".
- Container images: multi-stage builds, a slim runtime base, a non-root user, one process per
  container, configuration through environment variables, logs to standard output.
- Order build steps so dependency installs are cached: copy the lockfile and install before copying
  the source.
- Health checks: a liveness check that is cheap, a readiness check that confirms dependencies.

## CI that people trust
- Every push runs: install from lockfile, lint, type check, tests. Fail fast, cheapest checks first.
- Keep CI under about ten minutes; cache dependency downloads, split slow suites, run them in parallel.
- A flaky test is a bug: quarantine it with an owner and a date, never retry it silently forever.
- Pin third-party CI actions to a version or commit, give the workflow token the least permissions it
  needs, and never print secrets. Pull requests from forks must not see secrets.
- Set a timeout on every job so a stuck runner doesn't burn hours.

## Deploys
- Deploy from the main branch automatically after CI passes, or by a single button; never by hand from
  a laptop.
- Database migrations run as a separate step before the new code takes traffic, and the old code must
  still work with the new schema (expand, then contract).
- Every deploy can be rolled back in one step to the previous version. Know how before you need it.
- Zero-downtime: rolling or blue-green with health checks; drain connections on shutdown.
- Feature flags separate deploying code from releasing a feature.

## Secrets and configuration
- Secrets live in the platform's secret store or a secrets manager, never in the repository, image or
  logs. Example config files use placeholders.
- Rotate any secret that has ever been committed, even if the commit was removed; history keeps it.
- Separate staging and production secrets and data.

## Monitoring that a small team can run
- Four signals: request rate, error rate, latency (p50 and p95), and saturation (CPU, memory,
  connections, queue depth).
- Uptime check from outside on the main page and the health endpoint, alerting a real person.
- Error tracking (Sentry or similar) with releases tagged, so a new error links to a deploy.
- Alert only on what needs a human now (site down, error rate high, disk nearly full); everything
  else goes to a dashboard. Noisy alerts get ignored, including the real one.
- Backups: automatic daily database backups, kept 7 to 30 days, and one test restore written down.

## Cost
- Set a billing alert on day one. The usual surprises are egress bandwidth, idle databases, logs kept
  forever, and autoscaling with no maximum.
