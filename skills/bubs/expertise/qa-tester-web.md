# Probe's web pack

Read this when you test a web app or page in a real browser. Load words: web, website, site, page,
pages, browser, frontend, ui, playwright, menu, form, checkout, dashboard.
Checked in December 2026.

## Start the app, then look before you act
- Start the server yourself if it isn't running, wait until its port answers, and stop it when you're
  done. Two servers (backend and frontend) start in order, each checked.
- Headless Chromium through Playwright is enough for most checks. After each navigation wait for the
  page to settle (network idle, or a known element visible) before reading it: a dynamic page read too
  early looks empty.
- Look first: a full-page screenshot and the rendered DOM, then choose selectors from what is really
  there. Prefer role and text locators (getByRole("button", { name: "Pay" })) over CSS paths that break.

## What to drive
- Each acceptance criterion as a user does it: click, type, submit, from a fresh start. One pass and one
  deliberate failure each.
- Phone width (360 or 390) and desktop (1280). Keyboard only through each form.
- Collect console errors and failed network requests on every page; each is a finding.
- Money and totals: compute the expected number yourself first, then compare with the page.

## Evidence
- Each check: the exact steps, what you expected, what you saw, and a screenshot path. "Looks fine"
  without a screenshot or a value isn't evidence.
- What you couldn't run (no keys, a third-party page, a real payment) is listed as untested.

Browser method adapted from Anthropic's webapp-testing skill (Apache-2.0).
