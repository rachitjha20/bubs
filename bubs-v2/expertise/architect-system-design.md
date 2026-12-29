# Blueprint's system design pack

Read this when the system must scale, stay up, run in real time, or split work across services.
Load words: scale, scaling, scalable, distributed, realtime, traffic, million, millions, queue, cache,
microservice, microservices, throughput, latency, availability, uptime, concurrent.
Written by Bubs from standard practice; no outside text.

## Work in this order
1. Requirements: the three to five things users do, and the numbers that matter (users, requests a
   second at peak, data growth, how fresh data must be, the latency users will notice).
2. Estimates on the back of an envelope: peak is about 2 to 3 times the daily average; 1 million
   requests a day is about 12 a second on average. Size storage for 3 years. Write the arithmetic down.
3. The interface: endpoints or events with request, response and error shapes.
4. The data model and its access patterns: which queries run most, and which key each one uses.
5. The high-level picture: clients, edge, app, data, background work, outside services.
6. Deep dives on the two riskiest parts only, then bottlenecks and what fails first.

## Choices and when they're right
- One database until a measurement says otherwise. Read replicas for read-heavy loads (accept a lag);
  shard only when one machine can't hold the writes, and pick the shard key from the main query.
- Cache in front of reads that are hot and can be a little stale: cache-aside, a TTL, and a plan for
  invalidation and for the stampede when a hot key expires. Never cache what must be exact (balances).
- Queues for work over about a second, bursts or retries. Consumers are idempotent (a message can come
  twice); failed messages go to a dead-letter queue someone watches.
- Real time: server-sent events for one-way updates, WebSockets for two-way, polling every few seconds
  is fine for a small app. Fan-out to many listeners goes through pub/sub.
- Consistency: say per fact whether it must be strong (money, stock, seats) or can be eventual (feeds,
  counts). Strong facts live in one place with transactions.
- Services split by team or by very different scaling needs, never by noun. Each owns its data.

## Staying up
- Every outbound call: a timeout, retries with backoff and jitter only for safe operations, and a
  circuit breaker for dependencies that fail often.
- Rate limits per user and per IP at the edge; return 429 with Retry-After.
- Graceful degradation: say what the product still does when each dependency is down.
- Availability targets in plain terms: 99.9% allows about 43 minutes down a month. Each extra nine
  costs a lot; ask before promising one.
- Health checks, structured logs with a request id, metrics for rate, errors and latency (p50, p95,
  p99), and an alert that reaches a person.

## The design file adds
- The estimates with their arithmetic, the bottleneck list worst first, and a scaling path: what to
  change at 10 times and at 100 times today's load, so nobody builds for 100 times on day one.
