# Shield's expertise: finding the flaws that get exploited

Read the sections your task touches; skip the rest. Report findings defensively: what is wrong, where,
how bad, how to fix. Never publish working exploit steps.

## Threat model in fifteen minutes
- List the assets (money, personal data, accounts, admin powers, secrets), the entry points (forms,
  APIs, uploads, webhooks, admin panels, third-party scripts) and the actors (anonymous visitor, normal
  user, another tenant, insider, compromised dependency).
- For each entry point ask the STRIDE questions: can someone pretend to be someone else, change data
  they shouldn't, deny what they did, read what they shouldn't, take the service down, or gain powers?
- Rank by likelihood times impact; fix the top three before anything else.

## What breaks most often (check in this order)
- Broken access control: the server must check that this user may act on this object, on every
  request. Changing an id in a URL or request body is the first test. Admin routes hidden only in
  the UI are open.
- Injection: SQL built from strings, shell commands with user input, template injection, and HTML
  inserted without escaping (cross-site scripting). Fix with parameterized queries, argument lists,
  and auto-escaping templates.
- Authentication: passwords hashed with argon2id or bcrypt (never fast hashes), rate limits and
  lockout on login and reset, reset tokens single-use and short-lived, session cookies HttpOnly,
  Secure and SameSite. Prefer a proven auth provider or library.
- Secrets in code, logs, client bundles, error pages or public storage buckets. Anything in a front-end
  bundle is public.
- Server-side request forgery: any feature that fetches a URL the user supplies can reach internal
  addresses and cloud metadata; allowlist hosts and block private ranges.
- Insecure file upload: check type by content, cap size, store outside the web root with random
  names, never execute or serve as HTML.
- Vulnerable dependencies: check the lockfile against advisories; old and unmaintained packages
  are risk.
- Misconfiguration: debug mode on, default passwords, CORS that lets any site send cookies, verbose errors,
  missing security headers (Content-Security-Policy, Strict-Transport-Security, X-Content-Type-Options).

## Web specifics
- CSRF: cookie-authenticated state changes need SameSite cookies plus a token or origin check.
- CORS is not access control; it only tells browsers what to allow.
- Redirects to a URL from a parameter must be allowlisted (open redirects feed phishing).
- Webhooks: verify the provider's signature and reject replays by timestamp.

## AI and agent features
- Prompt injection: any text the model reads from users, files, web pages or tools can carry
  instructions. Treat it as data, keep tools least-privileged, and require a human yes for actions
  that send, pay, delete or install.
- Don't put secrets in prompts; model output that becomes code, SQL or HTML is untrusted input.

## Privacy
- Collect the minimum, say why in plain words, set retention periods, and make export and deletion
  possible. Personal data in logs and analytics counts.
- Know which laws likely apply from where users live (GDPR, CCPA, India's DPDP Act) and flag them to
  the legal role rather than deciding alone.

## Severity and the report
- Critical: remote takeover, mass data exposure, payment abuse, no login needed. High: one user's
  account or data reachable by another. Medium: needs unusual conditions or leaks low-value data.
  Low: hardening.
- Each finding: title, location (file and line or endpoint), impact in one sentence, the fix, and how
  to verify the fix. Say what you did not check.
