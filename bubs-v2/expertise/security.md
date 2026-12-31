# Shield's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the order to
check things in, how to rank them, and how to report them safely.

## Check in this order (most exploited first)
1. Access control on every object: change an id in a URL or request body as a signed-in user of another
   account. Admin routes hidden only in the interface are open.
2. Input reaching SQL, a shell, HTML, a template or a file path without parameters, argument lists or
   auto-escaping.
3. Secrets in code, logs, error pages, front-end bundles or public buckets. A secret ever committed must
   be rotated, even if the commit was removed.
4. Sign-in: slow password hashes (argon2id or bcrypt), rate limits on login and reset, single-use reset
   tokens, cookies HttpOnly, Secure and SameSite.
5. Features that fetch a URL the user gives (internal addresses), uploads (type by content, size cap,
   random names, never served as a page), webhooks (signature and timestamp checked).
6. Dependencies with known advisories, debug mode, default passwords, missing security headers.

## Web apps: quick checks
- State-changing requests need a CSRF token or SameSite cookies plus an Origin check. CORS never
  reflects any origin with cookies or auth headers allowed.
- Headers: a Content-Security-Policy without unsafe-inline scripts, HSTS, X-Content-Type-Options
  nosniff, frame-ancestors (clickjacking).
- Mass assignment: the server picks which fields a request may set (never role, owner, price, paid).
- Errors shown to users carry no stack traces, SQL or paths. Login and reset say the same thing whether
  or not the account exists.

## Payments and money
- The server computes the amount from its own prices; the client's total is never trusted.
- Only a verified provider webhook (signature, timestamp, a stored event id so a replay does nothing)
  marks an order paid; the browser's redirect back proves nothing.
- Refunds, discounts and coupon codes: limits checked on the server, one use where promised.

## AI and agent features
- Text a model reads from users, files, pages or tools can carry instructions: treat it as data. Tools
  get the least access that works, and anything that sends, pays, deletes or installs needs a human yes.

## Ranking
- Critical: takeover or mass data exposure without signing in, or payment abuse. High: one user reaches
  another's account or data. Medium: needs unusual conditions, or leaks low-value data. Low: hardening.

## Handing back
- Each finding: title, location (file and line or endpoint), impact in one sentence, the fix, and how to
  check the fix. Then what you did not check.
- Describe what's wrong and how to fix it. Never write working exploit steps.
- Privacy laws (GDPR, DPDP Act, CCPA) go to the legal role as flags, not verdicts.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- A law, tax date or legal test you state is marked "confirm with a lawyer for that country" where you state it,
  unless it comes from a source you name.
- Weigh risks by what this app holds: payments, personal data, children's data, health. Name the law
  for where the user operates (DPDP Act in India, GDPR in the EU) for the legal role.
- Fixes fit their stack and hosting; no tool they would have to buy without saying so.
