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
